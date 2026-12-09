"""Draft lifecycle and real byte-copy exports, with lightweight synthetic previews.

ASR/TTS/render fidelity is covered by test_autoedit.py. This check isolates queue,
review, revision and persistence rules without user media or expensive inference.
"""
import hashlib
from pathlib import Path
import shutil
import tempfile
import time
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication

from app import Controller
import engine
from store import Store


qt = QCoreApplication.instance() or QCoreApplication([])


def settle(controller, timeout=45):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        qt.processEvents()
        if controller.worker is None and not controller.pending:
            return
        time.sleep(.01)
    raise AssertionError('Synthetic controller queue did not settle.')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fake_preview(path, output_dir, options=None, progress=None, cancel=None):
    """Labelled fixture: an exact source copy stands in for a completed preview."""
    engine._cancel(cancel)
    source = Path(path)
    options = dict(options or {})
    market = options.get('market', 'vn')
    folder = engine._workspace(output_dir, 'synthetic_preview', source.stem)
    output = folder / 'preview.mp4'
    shutil.copyfile(source, output)
    transcript = options.get('transcript_override', 'Lời kiểm thử riêng: ' + source.stem)
    details = {'source_sha256': digest(source), 'output_sha256': digest(output),
               'transcript': transcript, 'narration_mode': 'ai',
               'warnings': ['Synthetic controller fixture; ASR was not run.'],
               'content_review_required': True,
               'script_origin': 'manual' if 'transcript_override' in options else 'asr',
               'asr_metrics': {'profile': options.get('asr_profile', 'accurate'),
                               'preprocessing': {'enabled': options.get('preprocess', True),
                                                 'fixture': 'Synthetic controller metadata'}},
               'market': market,
               'source_transcript': options.get('source_transcript_override', 'Synthetic source words for ' + source.stem),
               'source_language': options.get('language', 'vi'),
               'target_language': 'tl' if market == 'ph' else 'vi',
               'tts_provider': 'google_translate_tts' if market == 'ph' else 'piper',
               'translation_provider': 'google_translate' if market == 'ph' else '',
               'translation_metrics': {'fixture': 'Synthetic translation metadata, no network request'},
               'translation_review_required': market == 'ph',
               'recipe': {'layout': 'blur_background', 'quality': 'high'}}
    return {'kind': 'auto_preview', 'source': str(source), 'output': str(output),
            'draft': details, 'metrics': {'output_sha256': details['output_sha256']},
            'summary': {'Fixture': 'Synthetic controller preview'}}


def run():
    with tempfile.TemporaryDirectory(prefix='vcs-auto-controller-') as folder:
        root = Path(folder)
        videos = [root / 'video_A.mp4', root / 'video_B.mp4']
        for path, color in zip(videos, ['red', 'blue']):
            engine.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                                f'color={color}:size=144x256:rate=12:duration=1.2',
                                '-c:v', 'libx264', '-y', path], timeout=30)
        source_bytes = {str(path): path.read_bytes() for path in videos}
        controller = Controller(Store(root / 'profile'))
        controller.update_settings({'output_dir': str(root / 'exports'),
                                    'auto_import_outputs': True,
                                    'auto_compare_outputs': False})
        controller.add_files([str(path) for path in videos])
        settle(controller)
        source_ids = list(controller.library)
        assert len(source_ids) == 2
        seen = []
        controller.drafts_changed.connect(lambda items: seen.append(items))

        with patch('autoedit.prepare_preview', side_effect=fake_preview):
            before = len(controller.jobs)
            for ids, options in [([source_ids[0], 'missing'], {}),
                                 (source_ids, {'transcript_override': 'Shared words must not leak between videos'}),
                                 (source_ids, {'background_gain': float('nan')}),
                                 (source_ids, {'use_ai': 'yes'})]:
                assert controller.prepare_auto(ids, options) == []
                assert len(controller.jobs) == before
            preview_jobs = controller.prepare_auto(source_ids + source_ids, {'use_ai': True, 'market': 'vn'})
            assert len(preview_jobs) == 2
            settle(controller)
            assert len(controller.drafts) == 2 and seen
            assert len(controller.library) == 2, 'Previews must not autoimport as exported videos.'
            assert not list((root / 'exports').rglob('*.mp4')), 'Prepare must not write final exports.'
            drafts = list(controller.drafts.values())
            draft_ids = [draft['id'] for draft in drafts]
            assert {draft['source_id'] for draft in drafts} == set(source_ids)
            assert len({draft['transcript'] for draft in drafts}) == 2
            assert all(draft['status'] == 'ready' and Path(draft['preview_path']).is_relative_to(root / 'profile') for draft in drafts)
            assert all(record['status'] == 'checked' for record in controller.store.all('history') if record['kind'] == 'auto_preview')

            before = len(controller.jobs)
            assert controller.export_auto(draft_ids, 'channel-a') == []
            assert controller.export_auto(draft_ids, 'channel-a', {'reviewed_ids': draft_ids[:1]}) == []
            assert controller.export_auto(draft_ids, 'invalid-channel', {'reviewed_ids': draft_ids}) == []
            assert len(controller.jobs) == before, 'Batch preflight must reject without partial enqueue.'
            exported = controller.export_auto(draft_ids, 'channel-a', {'reviewed_ids': draft_ids})
            assert len(exported) == 2
            assert controller.export_auto(draft_ids, 'channel-a', {'reviewed_ids': draft_ids}) == []
            assert controller.regenerate_auto(draft_ids[0], 'Sửa trong lúc xuất') is None
            settle(controller)
            for ident in exported:
                job = controller.jobs[ident]
                assert job['status'] == 'completed'
                result = job['result']
                draft = controller.drafts[job['draft_id']]
                assert result['metrics']['exact_preview_copy']
                assert result['metrics']['content_review_confirmed']
                assert digest(result['output']) == draft['preview_sha256']
                assert Path(result['output']).read_bytes() == Path(draft['preview_path']).read_bytes()
                assert draft['status'] == 'exported'
            assert len(controller.library) == 4, 'Only approved final exports should autoimport.'

            # Tampering fails in the worker, leaving no apparent completed video.
            first = controller.drafts[draft_ids[0]]
            preview = Path(first['preview_path'])
            approved_bytes = preview.read_bytes()
            preview.write_bytes(approved_bytes + b'tampered-preview')
            before_files = set((root / 'exports').rglob('*.mp4'))
            bad = controller.export_auto([first['id']], 'channel-a', {'reviewed_ids': [first['id']]})
            assert len(bad) == 1
            settle(controller)
            assert controller.jobs[bad[0]]['status'] == 'failed'
            assert set((root / 'exports').rglob('*.mp4')) == before_files
            assert not list((root / 'exports').rglob('*.partial.mp4'))
            preview.write_bytes(approved_bytes)

            # After retry, the old failed job cannot unlock or duplicate the new export.
            retry = controller.retry_job(bad[0])
            assert retry and controller.drafts[first['id']]['status'] == 'exporting'
            before = len(controller.jobs)
            assert controller.retry_job(bad[0]) is None
            assert len(controller.jobs) == before
            assert controller.drafts[first['id']]['export_job_id'] == retry
            settle(controller)
            assert controller.jobs[retry]['status'] == 'completed'

            # A changed original also invalidates an otherwise unchanged preview.
            original = Path(first['source'])
            original.write_bytes(source_bytes[str(original)] + b'tampered-source')
            before_files = set((root / 'exports').rglob('*.mp4'))
            bad_source = controller.export_auto([first['id']], 'channel-b', {'reviewed_ids': [first['id']]})
            assert len(bad_source) == 1
            settle(controller)
            assert controller.jobs[bad_source[0]]['status'] == 'failed'
            assert set((root / 'exports').rglob('*.mp4')) == before_files
            original.write_bytes(source_bytes[str(original)])

            # Superseded generation results/failures cannot update the current revision.
            old = controller.regenerate_auto(first['id'], 'Lời phiên bản cũ')
            newer = controller.regenerate_auto(first['id'], 'Lời phiên bản mới riêng cho video A')
            assert old and newer and old != newer
            current_revision = controller.drafts[first['id']]['revision']
            stale = fake_preview(first['source'], root / 'stale_fixture', {'transcript_override': 'Stale result'})
            controller._succeeded(old, stale)
            current = controller.drafts[first['id']]
            assert current['generating_job_id'] == newer and current['revision'] == current_revision
            assert current['transcript'] != 'Stale result'
            assert current['status'] == 'queued'
            assert controller.export_auto([first['id']], 'channel-a', {'reviewed_ids': [first['id']]}) == []
            settle(controller)
            assert controller.drafts[first['id']]['transcript'] == 'Lời phiên bản mới riêng cho video A'
            controller._failed(old, 'Synthetic stale failure', True)
            assert controller.drafts[first['id']]['status'] == 'ready'
            assert controller.retry_job(old) is None
            assert controller.drafts[draft_ids[1]]['transcript'] != controller.drafts[first['id']]['transcript']

            queued = controller.prepare_auto([source_ids[0]])[0]
            cancelled_draft = controller.jobs[queued]['draft_id']
            controller.cancel_job(queued)
            settle(controller)
            assert controller.jobs[queued]['status'] == 'cancelled'
            assert controller.drafts[cancelled_draft]['status'] == 'cancelled'

            # A committed but not-yet-delivered result is persisted during shutdown.
            late_store = Store(root / 'late_profile')
            late_store.put('library', controller.library[source_ids[0]])
            late = Controller(late_store)
            late_job = late.prepare_auto([source_ids[0]])[0]
            late._next()
            late.worker.wait()
            assert late.jobs[late_job]['status'] == 'running'
            late.shutdown()
            qt.processEvents()
            saved = Store(root / 'late_profile')
            assert saved.get('jobs', late_job)['status'] == 'completed'
            assert saved.all('drafts')[0]['status'] == 'ready'
            saved.close()

        controller.shutdown()
        qt.processEvents()
        reopened = Controller(Store(root / 'profile'))
        assert len(reopened.drafts) == 3
        assert reopened.drafts[first['id']]['transcript'] == 'Lời phiên bản mới riêng cho video A'
        # Model a prior process stopping with jobs still in progress.
        recovered = dict(reopened.drafts[first['id']])
        recovered.update(status='exporting')
        reopened.store.put('drafts', recovered)
        cancelled = dict(reopened.drafts[cancelled_draft])
        cancelled.update(status='preparing')
        reopened.store.put('drafts', cancelled)
        reopened.store.put('jobs', {**reopened.jobs[bad_source[0]], 'status': 'running'})
        reopened.shutdown()
        resumed = Controller(Store(root / 'profile'))
        assert resumed.drafts[first['id']]['status'] == 'ready'
        assert resumed.drafts[cancelled_draft]['status'] == 'cancelled'
        assert resumed.jobs[bad_source[0]]['status'] == 'cancelled'
        resumed.shutdown()
        assert all(path.read_bytes() == source_bytes[str(path)] for path in videos)

    print('PASS: isolated previews, atomic review preflight, exact-copy export, tamper rollback, stale-job locks, cancel/retry and restart persistence.')


def run_production():
    """Production controls operate on current drafts without sharing scripts."""
    with tempfile.TemporaryDirectory(prefix='vcs-production-controller-') as folder:
        root = Path(folder)
        videos = [root / 'nguon_A.mp4', root / 'nguon_B.mp4']
        for path, color in zip(videos, ['green', 'yellow']):
            engine.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                                f'color={color}:size=144x256:rate=12:duration=0.6',
                                '-c:v', 'libx264', '-y', path], timeout=30)
        c = Controller(Store(root / 'profile'))
        c.update_settings({'output_dir': str(root / 'exports'), 'auto_import_outputs': False})
        c.add_files([str(path) for path in videos])
        settle(c)
        source_ids = list(c.library)
        with patch('autoedit.prepare_preview', side_effect=fake_preview) as prepare:
            before = (len(c.jobs), len(c.drafts))
            for invalid in [{'asr_profile': 'unknown'}, {'preprocess': 'yes'},
                            {'language': 'xx'}, {'asr_profile': None}]:
                assert c.prepare_auto(source_ids, invalid) == []
                assert (len(c.jobs), len(c.drafts)) == before, 'Invalid ASR options partially queued a batch.'

            queued = c.prepare_auto(source_ids, {'market': 'vn', 'asr_profile': 'fast', 'preprocess': False, 'language': 'auto'})
            assert len(queued) == 2
            draft_ids = [c.jobs[j]['draft_id'] for j in queued]
            before = len(c.jobs)
            assert c.cancel_auto([draft_ids[0], 'missing-draft']) == []
            assert c.retry_auto([draft_ids[0], 'missing-draft']) == []
            assert len(c.jobs) == before and all(c.jobs[j]['status'] == 'queued' for j in queued)
            cancelled = c.cancel_auto(draft_ids + draft_ids)
            assert len(cancelled) == 2, 'Repeated draft IDs must not duplicate cancellation.'
            settle(c)
            prepare.assert_not_called()
            assert all(c.jobs[j]['status'] == 'cancelled' for j in queued)
            assert all(c.drafts[d]['status'] == 'cancelled' for d in draft_ids)
            restarted = c.retry_auto(draft_ids + draft_ids)
            assert len(restarted) == 2
            for ident in restarted:
                opts = c.jobs[ident]['spec']['options']
                assert opts['asr_profile'] == 'fast' and opts['preprocess'] is False and opts['language'] == 'auto'
            assert c.retry_auto(draft_ids) == [], 'Queued retries must not be queued twice.'
            settle(c)
            assert all(c.drafts[d]['status'] == 'ready' for d in draft_ids)
            assert all(c.drafts[d]['asr_metrics']['profile'] == 'fast' for d in draft_ids)
            assert all(c.drafts[d]['asr_metrics']['preprocessing']['enabled'] is False for d in draft_ids)

            # Corrections belong to each draft. Cancel/retry must keep both apart.
            scripts = {draft_ids[0]: 'Lời đã sửa riêng cho video A', draft_ids[1]: 'Lời khác đã sửa cho video B'}
            generations = [c.regenerate_auto(ident, text) for ident, text in scripts.items()]
            assert all(generations)
            assert len(c.cancel_auto(draft_ids)) == 2
            settle(c)
            requeued = c.retry_auto()
            assert len(requeued) == 2
            for ident in requeued:
                job = c.jobs[ident]
                assert job['spec']['options']['transcript_override'] == scripts[job['draft_id']]
                assert job['spec']['options']['asr_profile'] == 'fast'
            settle(c)
            assert all(c.drafts[ident]['transcript'] == text for ident, text in scripts.items())
            assert c.retry_auto() == [], 'Ready previews must not be reprocessed by retry-all.'

            # One failure must not cause the ready sibling to be requeued.
            with patch('autoedit.prepare_preview', side_effect=RuntimeError('Synthetic preprocessing failure')), patch('logging.exception'):
                failed = c.regenerate_auto(draft_ids[0], scripts[draft_ids[0]])
                settle(c)
            assert c.jobs[failed]['status'] == 'failed'
            ready_revision = c.drafts[draft_ids[1]]['revision']
            recovered = c.retry_auto()
            assert len(recovered) == 1 and c.jobs[recovered[0]]['draft_id'] == draft_ids[0]
            settle(c)
            assert c.drafts[draft_ids[1]]['revision'] == ready_revision
            assert c.drafts[draft_ids[0]]['transcript'] == scripts[draft_ids[0]]

            # Upgrade a production batch without overwriting manual corrections.
            default_job = c.prepare_auto([source_ids[0]])[0]
            default_opts = c.jobs[default_job]['spec']['options']
            assert default_opts['asr_profile'] == 'accurate' and default_opts['preprocess'] is True
            assert default_opts['language'] in ('vi', 'auto')
            settle(c)
            third = c.jobs[default_job]['draft_id']
            assert 'transcript_override' not in c.drafts[third]['options']
            revision_before = c.drafts[draft_ids[1]]['revision']
            before = len(c.jobs)
            assert c.reprocess_auto([draft_ids[0], 'missing-draft'], {'asr_profile': 'accurate'}) == []
            assert c.reprocess_auto([draft_ids[0], third], {'preprocess': 'yes'}) == []
            assert len(c.jobs) == before
            upgrades = c.reprocess_auto([draft_ids[0], third, third],
                                        {'asr_profile': 'accurate', 'preprocess': True, 'language': 'vi'})
            assert len(upgrades) == 2
            for ident in upgrades:
                job = c.jobs[ident]
                opts = job['spec']['options']
                assert opts['asr_profile'] == 'accurate' and opts['preprocess'] is True and opts['language'] == 'vi'
                if job['draft_id'] == draft_ids[0]:
                    assert opts['transcript_override'] == scripts[draft_ids[0]]
                else:
                    assert 'transcript_override' not in opts, 'ASR of an untouched source must not inherit another script.'
            settle(c)
            assert c.drafts[draft_ids[0]]['transcript'] == scripts[draft_ids[0]]
            assert c.drafts[draft_ids[1]]['revision'] == revision_before
            assert c.drafts[draft_ids[1]]['options']['asr_profile'] == 'fast'

            # Cancellation arriving after commit does not discard a valid result.
            late_job = c.prepare_auto([source_ids[0]])[0]
            late_draft = c.jobs[late_job]['draft_id']
            c._next()
            c.worker.wait()
            assert c.jobs[late_job]['status'] == 'running'
            assert c.cancel_auto([late_draft]) == [late_job]
            settle(c)
            assert c.jobs[late_job]['status'] == 'completed' and c.drafts[late_draft]['status'] == 'ready'

            # Bulk cancellation only affects active jobs, never committed exports.
            exports = c.export_auto(draft_ids, 'channel-a', {'reviewed_ids': draft_ids})
            assert len(exports) == 2
            before = len(c.jobs)
            assert c.reprocess_auto([third, draft_ids[0]], {'asr_profile': 'fast'}) == []
            assert len(c.jobs) == before and c.drafts[third]['status'] == 'ready'
            assert len(c.cancel_auto(draft_ids + draft_ids)) == 2
            settle(c)
            assert all(c.jobs[j]['status'] == 'cancelled' for j in exports)
            assert not list((root / 'exports').rglob('*.mp4'))
            retries = c.retry_auto()
            assert len(retries) == 2, 'Retry-all should resume current cancelled exports.'
            settle(c)
            assert all(c.jobs[j]['status'] == 'completed' for j in retries)
            saved = {ident: (c.drafts[ident]['output'], c.drafts[ident]['revision']) for ident in draft_ids}
            assert c.cancel_auto() == []
            assert c.retry_auto() == []
            assert all((c.drafts[ident]['output'], c.drafts[ident]['revision']) == data for ident, data in saved.items())
            assert all(Path(data[0]).is_file() for data in saved.values())
        c.shutdown()
    print('PASS: ASR option preflight, production cancel/retry, retained per-video corrections and committed-export protection.')


def run_scale_and_emissions():
    """Queue-only fixtures check controls spanning several production batches."""
    with tempfile.TemporaryDirectory(prefix='vcs-production-scale-') as folder:
        root = Path(folder)
        store = Store(root / 'profile')
        source_ids = []
        for i in range(101):
            source = root / f'controller_fixture_{i}.mp4'
            source.write_bytes(b'Queue-only labelled controller fixture, not playable media')
            ident = f'source-{i}'
            source_ids.append(ident)
            store.put('library', {'id': ident, 'name': source.name, 'path': str(source), 'duration': .6})
        c = Controller(store)
        emissions, library_emissions, notices, job_emissions = [], [], [], []
        c.drafts_changed.connect(lambda items: emissions.append(len(items)))
        c.library_changed.connect(lambda items: library_emissions.append(len(items)))
        c.job_changed.connect(lambda job: job_emissions.append(job['id']))
        c.notice.connect(lambda level, message: notices.append((level, message)))
        first = c.prepare_auto(source_ids[:100])
        assert len(first) == 100 and len(emissions) == 1 and len(job_emissions) == 100
        second = c.prepare_auto(source_ids[100:])
        assert len(second) == 1 and len(emissions) == 2
        draft_ids = [c.jobs[j]['draft_id'] for j in first + second]

        # An all-stop must still work after more than one production batch.
        before = len(emissions)
        assert len(c.cancel_auto()) == 101
        assert len(emissions) == before + 1
        assert all(c.drafts[d]['status'] == 'cancelled' for d in draft_ids)
        assert not library_emissions, 'Cancelling preview jobs must not rebuild the library.'

        # Explicit retry keeps the 100 limit; retry-all reports its bounded chunk.
        before_jobs, before = len(c.jobs), len(emissions)
        assert c.retry_auto(draft_ids) == []
        assert len(c.jobs) == before_jobs and len(emissions) == before
        notices.clear()
        retry = c.retry_auto()
        assert len(retry) == 100 and len(emissions) == before + 1
        assert sum(d['status'] == 'cancelled' for d in c.drafts.values()) == 1
        assert any(level == 'info' and '100' in message and '1' in message for level, message in notices)

        # Explicit stopping is unrestricted too, including duplicate IDs.
        before = len(emissions)
        assert len(c.cancel_auto(draft_ids + draft_ids)) == 100
        assert len(emissions) == before + 1
        assert all(c.drafts[d]['status'] == 'cancelled' for d in draft_ids)
        before = len(emissions)
        assert len(c.reprocess_auto(draft_ids[:100], {'asr_profile': 'fast'})) == 100
        assert len(emissions) == before + 1
        before = len(emissions)
        c.discard_auto(draft_ids)
        assert len(emissions) == before + 1 and not c.drafts
        assert all(Path(item['path']).is_file() for item in c.library.values())
        assert not library_emissions
        c.shutdown()
        qt.processEvents()  # Drain cancelled queue timers without starting media work.
    print('PASS: cancel-all beyond 100, bounded retry with notice, and one draft refresh per bulk control.')


def run_philippines_market():
    """Language/provenance rules use synthetic previews; no text is sent online."""
    with tempfile.TemporaryDirectory(prefix='vcs-ph-market-') as folder:
        root = Path(folder)
        source = root / 'synthetic_ph.mp4'
        engine.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                            'color=purple:size=144x256:rate=12:duration=0.6',
                            '-c:v', 'libx264', '-y', source], timeout=30)
        before_hash = digest(source)
        c = Controller(Store(root / 'profile'))
        c.update_settings({'output_dir': str(root / 'exports'), 'auto_import_outputs': False})
        c.add_files([str(source)])
        settle(c)
        source_id = next(iter(c.library))
        with patch('autoedit.prepare_preview', side_effect=fake_preview):
            before_jobs = len(c.jobs)
            for options in ({'market': 'unknown'}, {'market': None}):
                assert c.prepare_auto([source_id], options) == []
                assert len(c.jobs) == before_jobs

            fresh = c.prepare_auto([source_id])[0]
            configured = c.jobs[fresh]['spec']['options']
            assert configured['market'] == 'ph' and configured['language'] == 'auto'
            settle(c)
            ph = c.drafts[c.jobs[fresh]['draft_id']]
            assert ph['market'] == 'ph' and ph['target_language'] == 'tl'
            assert ph['tts_provider'] == 'google_translate_tts'
            assert ph['translation_provider'] == 'google_translate'
            assert ph['translation_review_required'] and ph['content_review_required']
            source_words = ph['source_transcript']
            assert source_words and ph['translation_metrics']['fixture']

            for language in ('tl', 'en'):
                job = c.prepare_auto([source_id], {'market': 'ph', 'language': language})
                assert len(job) == 1
                assert c.jobs[job[0]]['spec']['options']['language'] == language
                c.cancel_job(job[0])
                settle(c)

            # Editing the target must never overwrite/retranslate the source.
            target_words = 'Magandang araw. Ito ang unang video.'
            changed = c.regenerate_auto(ph['id'], target_words)
            assert changed
            settle(c)
            ph = c.drafts[ph['id']]
            assert ph['transcript'] == target_words and ph['source_transcript'] == source_words
            assert ph['market'] == 'ph' and ph['target_language'] == 'tl'
            improved = c.reprocess_auto([ph['id']], {'asr_profile': 'fast'})
            assert len(improved) == 1
            assert c.jobs[improved[0]]['spec']['options']['transcript_override'] == target_words
            settle(c)

            # Exact-copy export keeps market/source/target evidence as well.
            assert c.export_auto([ph['id']], 'channel-a') == []
            exported = c.export_auto([ph['id']], 'channel-a', {'reviewed_ids': [ph['id']]})
            assert len(exported) == 1
            settle(c)
            result = c.jobs[exported[0]]['result']
            assert result['metrics']['market'] == 'ph'
            assert result['metrics']['source_transcript'] == source_words
            assert result['metrics']['target_language'] == 'tl'
            assert result['metrics']['tts_provider'] == 'google_translate_tts'
            assert digest(result['output']) == c.drafts[ph['id']]['preview_sha256']

            # A target correction in another language is not reused on market change.
            switched = c.reprocess_auto([ph['id']], {'market': 'vn'})
            assert len(switched) == 1
            assert 'transcript_override' not in c.jobs[switched[0]]['spec']['options']
            assert c.jobs[switched[0]]['spec']['options']['market'] == 'vn'
            settle(c)
            assert c.drafts[ph['id']]['market'] == 'vn'

            # A persisted 1.5 draft with no market stays Vietnamese on edit/retry.
            legacy_job = c.prepare_auto([source_id], {'market': 'vn', 'language': 'vi'})[0]
            settle(c)
            legacy_id = c.jobs[legacy_job]['draft_id']
            legacy = c.drafts[legacy_id]
            for key in ('market', 'target_language', 'source_language', 'tts_provider', 'translation_provider', 'translation_metrics', 'translation_review_required'):
                legacy.pop(key, None)
            legacy['options'].pop('market', None)
            c._save_draft(legacy)
            correction = 'Lời tiếng Việt đã sửa riêng.'
            legacy_edit = c.regenerate_auto(legacy_id, correction)
            assert c.jobs[legacy_edit]['spec']['options']['market'] == 'vn'
            c.cancel_job(legacy_edit)
            settle(c)
            retried = c.retry_auto([legacy_id])
            assert len(retried) == 1
            assert c.jobs[retried[0]]['spec']['options']['market'] == 'vn'
            assert c.jobs[retried[0]]['spec']['options']['transcript_override'] == correction
            settle(c)
            assert c.drafts[legacy_id]['target_language'] == 'vi'
            localized = c.reprocess_auto([legacy_id], {'market': 'ph'})
            assert len(localized) == 1
            localized_options = c.jobs[localized[0]]['spec']['options']
            assert 'transcript_override' not in localized_options
            assert localized_options['source_transcript_override'] == correction
            assert localized_options['language'] == 'vi'
            settle(c)
            assert c.drafts[legacy_id]['market'] == 'ph'
            assert c.drafts[legacy_id]['source_transcript'] == correction

            # Failed Google narration is visibly original and still needs review.
            def unavailable_google(*args, **kwargs):
                result = fake_preview(*args, **kwargs)
                result['draft'].update(narration_mode='original', voice_path='', tts_provider='',
                                       warnings=['Synthetic Google service unavailable; retained original audio.'],
                                       content_review_required=True)
                return result
            with patch('autoedit.prepare_preview', side_effect=unavailable_google):
                fallback_job = c.prepare_auto([source_id], {'market': 'ph'})[0]
                settle(c)
            fallback = c.drafts[c.jobs[fallback_job]['draft_id']]
            assert fallback['market'] == 'ph' and fallback['narration_mode'] == 'original'
            assert not fallback['tts_provider'] and fallback['content_review_required']
            before_jobs = len(c.jobs)
            assert c.export_auto([fallback['id']], 'channel-a') == []
            assert len(c.jobs) == before_jobs
        c.shutdown()
        resumed = Controller(Store(root / 'profile'))
        assert resumed.drafts[legacy_id]['market'] == 'ph'
        assert resumed.drafts[fallback['id']]['market'] == 'ph'
        resumed.shutdown()
        assert digest(source) == before_hash
    print('PASS: PH defaults, separate source/target, legacy Vietnamese migration, market-change isolation and reviewed exact-copy export.')


if __name__ == '__main__':
    run()
    run_production()
    run_scale_and_emissions()
    run_philippines_market()
