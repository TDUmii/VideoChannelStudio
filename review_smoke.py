"""Isolated end-to-end acceptance for the two-channel product review workflow.

Use a fresh test profile and a single local video with a matching product sidecar,
or supply VCS_REVIEW_PRODUCT. This test simulates human approval *only* in its
own test profile. It makes real text-only requests to Google for Filipino TTS.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time
import traceback

from PySide6.QtCore import QObject, QTimer, Qt
from PySide6.QtWidgets import QDialog

import engine
from version import VERSION


def _require(condition, message):
    if not condition:
        raise AssertionError(message)


class ReviewCheck(QObject):
    def __init__(self, app, window, controller, target, paths):
        super().__init__(window)
        self.app, self.window, self.controller = app, window, controller
        self.target = Path(target).expanduser().resolve()
        self.paths = list(paths)
        _require(self.target.suffix.casefold() == '.json' and
                 all(self.target != Path(p).expanduser().resolve() for p in self.paths),
                 'Use a separate .json report target.')
        if self.target.exists():
            previous = json.loads(self.target.read_text(encoding='utf-8'))
            _require(isinstance(previous, dict) and previous.get('simulated_review') is True,
                     'Choose a new acceptance report filename.')
        self.target.parent.mkdir(parents=True, exist_ok=True)
        self.started = time.monotonic()
        self.phase = 'start'
        self.frame = False
        self.preview_jobs = []
        self.export_jobs = []
        self.previews = {}
        self.results = {'version': VERSION, 'runtime': 'packaged' if getattr(sys, 'frozen', False) else 'source',
                        'simulated_review': True, 'previews': [], 'exports': []}
        self.timer = QTimer(self)
        self.timer.setInterval(120)
        self.timer.timeout.connect(self.tick)
        window.auto_video_widget.videoSink().videoFrameChanged.connect(self._got_frame)
        self.timer.start()

    def _start(self):
        c = self.controller
        _require(len(self.paths) == 1, 'Use exactly one test video.')
        self.source = engine._source(self.paths[0])
        default = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'VideoChannelStudio'
        _require(c.store.directory.resolve() != default.resolve(), 'Use a separate --data-dir for acceptance.')
        _require(not (c.jobs or c.library or c.drafts or c.store.all('history')),
                 'Use a fresh test profile without library items, drafts or jobs.')
        self.before = engine._sha(self.source)
        self.output = self.target.parent / 'review_exports'
        c.update_settings({'output_dir': str(self.output), 'auto_import_outputs': True,
                           'auto_compare_outputs': False})
        _require(Path(c.store.settings()['output_dir']).resolve() == self.output.resolve(),
                 'The isolated output directory could not be selected.')
        c.add_files([str(self.source)])
        self.phase = 'import'

    def _prepare(self):
        c, w = self.controller, self.window
        _require(len(c.library) == 1, 'Input video was not imported.')
        item, = c.library.values()
        _require(not item.get('error') and not item.get('importing'), 'Video import was incomplete.')
        self.source_id = item['id']
        w.library_table.selectRow(0)
        _require(w.library_duration_policy.currentData() == 'keep', 'New drafts must default to keeping duration.')
        _require(w.grab().save(str(self.target.parent / 'review_library.png')), 'Could not save library view.')
        def configure():
            dialog = self.app.activeModalWidget()
            try:
                _require(dialog and dialog.objectName() == 'pairPlanDialog', 'Pair selection dialog missing.')
                if product := os.environ.get('VCS_REVIEW_PRODUCT', '').strip():
                    dialog.fields.name.setText(product)
                _require(dialog.a.currentData() == 'channel-a' and dialog.b.currentData() == 'channel-b', 'Wrong channel defaults.')
                _require(dialog.grab().save(str(self.target.parent / 'review_pair.png')), 'Could not save pair view.')
                dialog.submit.click()
                _require(not dialog.isVisible(), 'Pair selection rejected valid options.')
                self.results['paired_via_ui'] = True
            except Exception:
                if isinstance(dialog, QDialog):
                    dialog.reject()
                self.results['dialog_error'] = traceback.format_exc()
        self.timer.stop()
        QTimer.singleShot(300, configure)
        w.pair_button.click()
        self.timer.start()
        _require(self.results.get('paired_via_ui'), self.results.get('dialog_error', 'Pair button failed.'))
        self.preview_jobs = [j['id'] for j in c.jobs.values() if j['kind']=='auto_preview']
        _require(len(self.preview_jobs) == 2, 'Preparing one pair should create two jobs.')
        w.nav.setCurrentRow(6)
        self.phase = 'previews'

    def _choose(self, ident):
        table = self.window.auto_table
        row = next(r for r in range(table.rowCount()) if table.item(r, 0).data(Qt.UserRole) == ident)
        table.setCurrentCell(row, 0)
        table.selectRow(row)
        _require(self.window._auto_draft()['id'] == ident, 'Wrong draft selected.')

    def _check_previews(self):
        c, w = self.controller, self.window
        _require(len(c.drafts) == 2 and len(c.library) == 1,
                 'The preview stage should leave one source in the library and two drafts.')
        _require(not any(j['kind'] == 'auto_export' for j in c.jobs.values()), 'Unexpected early export.')
        for job_id, goal, channel in zip(self.preview_jobs, ('guide', 'review'), ('channel-a', 'channel-b')):
            job = c.jobs[job_id]
            d = c.drafts[job['draft_id']]
            r = d['review']
            _require(job['status'] == 'completed' and d['status'] == 'ready', 'Draft not ready.')
            _require(d['source_id'] == self.source_id and d['source_sha256'] == self.before,
                     'The preview source changed.')
            _require(d['target_channel_id'] == channel and r['goal'] == goal, 'Incorrect goal or channel.')
            _require(d['market'] == 'ph' and d['language'] == 'auto' and d['target_language'] == 'tl',
                     'Incorrect speech settings.')
            _require(r['product']['name'], 'No product title. Provide a matched sidecar or VCS_REVIEW_PRODUCT.')
            _require(r['intent'] == goal and d['script_origin'] == 'product_' + goal and d['transcript'].strip(),
                     'The product-specific script was not used.')
            _require(d['content_review_required'] and r['review_required'], 'Missing content review gate.')
            _require(r['vision']['available'] and r['vision']['samples'] > 0, 'Local visual inference missing.')
            for stage in ('source_visual', 'output_visual'):
                _require(Path(r[stage]['contact_sheet']).is_file(), 'A requested storyboard is missing.')
            _require(d['duration_policy'] == 'keep' and not d['extension_seconds'] and not d['card_seconds'],
                     'The default preview should not append a held frame or outro.')
            preview = Path(d['preview_path'])
            actual_duration = engine._duration(engine.probe(preview))
            _require(abs(actual_duration - d['source_duration']) < .15, 'The preview duration changed.')
            _require('tpad=stop_mode=clone' not in str(job['result']['metrics']['render']['command']),
                     'The render graph cloned the last frame.')
            _require(d['narration_mode'] == 'ai' and d['tts_provider'] == 'google_translate_tts',
                     'Missing real Filipino voice. ' + ' '.join(d.get('warnings', []))[:900])
            voice = d['voice_metrics']
            _require(voice['network_used'] and voice['transmitted_content'] == 'text only' and
                     voice['voice_id'] == 'google_tl' and voice['requests'] >= 1 and voice['bytes_received'] > 0,
                     'Voice generation did not use real Google Filipino TTS.')
            _require(engine._sha(Path(d['voice_path'])) == voice['output_sha256'] and
                     voice['audio']['rms_dbfs'] > -60 and d['recipe']['source_audio_gain'] == 0,
                     'Missing AI narration or the source track was not replaced.')
            digest = engine._sha(preview)
            _require(digest == d['preview_sha256'], 'Preview checksum changed.')
            hits = r['history']['matches']
            if goal == 'review':
                _require(len(hits) == 1 and hits[0]['kind'] == 'preview' and hits[0]['score'] == 1 and
                         hits[0]['channel'] == self.previews['guide']['channel_name'] and 'reused' in r['issues'],
                         'Second channel did not identify the first draft using the same source.')
            else:
                _require(not hits, 'Unexpected history in an isolated first draft.')
            self.previews[goal] = d
            self.results['previews'].append({
                'goal': goal, 'channel': channel, 'digest': digest, 'duration': actual_duration,
                'source_duration': d['source_duration'], 'duration_policy': d['duration_policy'],
                'held_frame_extension': d['extension_seconds'], 'history_matches': len(hits),
                'product_origin': r['product'].get('origin'), 'script': d['transcript'],
                'vision': r['vision'], 'issues': r['issues'], 'source_relevance': r['source_check']['relevance'],
                'output_relevance': r['output_check']['relevance'], 'voice_provider': d['tts_provider'],
                'voice_duration': voice['audio']['duration_seconds'], 'google_requests': voice['requests'],
                'voice_sha256': voice['output_sha256'], 'preview': str(preview)})
        for key in ('transcript', 'preview_sha256', 'voice_path'):
            _require(len({d[key] for d in self.previews.values()}) == 2, 'Drafts did not differ in ' + key)
        _require(len({d['voice_metrics']['output_sha256'] for d in self.previews.values()}) == 2,
                 'The two channels used identical narration.')
        _require(engine._sha(self.source) == self.before, 'Source was modified during preview.')
        self._choose(self.previews['review']['id'])
        _require(not w.auto_review.isChecked() and not w.auto_export_all_button.isEnabled(),
                 'Review gate was bypassed.')
        self._blocked()
        ids = [d['id'] for d in self.previews.values()]
        before = len(c.jobs)
        _require(not c.export_auto(ids, 'channel-a', {'planned_channels': True, 'reviewed_ids': ids[:1]})
                 and len(c.jobs) == before, 'Controller accepted a partially reviewed batch.')
        self.results['unreviewed_blocked'] = True
        _require(w.auto_play_button.isEnabled(), 'Preview player is unavailable.')
        self.phase = 'play'
        self.play_started = time.monotonic()
        w.auto_play_button.click()

    def _blocked(self):
        before = len(self.controller.jobs)
        self.window._export_auto(True)
        _require(len(self.controller.jobs) == before, 'An unreviewed draft entered the export queue.')

    def _got_frame(self, frame):
        if self.phase != 'play' or self.frame or not frame.isValid():
            return
        if Path(self.window.auto_player.source().toLocalFile()) != Path(self.previews['review']['preview_path']):
            return
        image = frame.toImage()
        if not image.isNull():
            self.frame = image.save(str(self.target.parent / 'review_frame.png'))

    def _open_dialog(self):
        w = self.window
        w.auto_player.pause()
        _require(w.grab().save(str(self.target.parent / 'review_auto.png')), 'Could not save desktop image.')
        self.results['frame_received'] = self.frame
        self.phase = 'dialog'
        _require(w.auto_product_button.isEnabled(), 'Review dialog button is unavailable.')
        # The button may run QDialog.exec(), which starts a nested event loop.
        # Suspend the main phase timer until the modal has been captured.
        self.timer.stop()
        QTimer.singleShot(450, self._capture_dialog)
        w.auto_product_button.click()

    def _capture_dialog(self):
        dialog = self.app.activeModalWidget()
        try:
            if not dialog:
                dialog = self.window.findChild(QDialog, 'productReviewDialog')
            _require(dialog and dialog.isVisible() and dialog.objectName() == 'productReviewDialog',
                     'Product review dialog did not open.')
            _require(dialog.grab().save(str(self.target.parent / 'review_product.png')),
                     'Failed to capture product review dialog.')
            dialog.tabs.setCurrentIndex(3)
            self.app.processEvents()
            _require(dialog.grab().save(str(self.target.parent / 'review_script.png')), 'Failed to capture product editing tab.')
            self.results['review_dialog'] = True
            dialog.reject()
            self.phase = 'approve'
            self.timer.start()
        except Exception:
            if isinstance(dialog, QDialog):
                dialog.reject()
            self.finish(False, traceback.format_exc())

    def _approve(self):
        c, w = self.controller, self.window
        for index, draft in enumerate(self.previews.values()):
            self._choose(draft['id'])
            _require(w.auto_review.isEnabled() and not w.auto_review.isChecked(),
                     'Each draft must be reviewed independently.')
            w.auto_review.click()
            _require(w._auto_reviewed(draft), 'Review selection did not bind to the current draft.')
            if not index:
                _require(not w.auto_export_all_button.isEnabled(), 'One approval covered both drafts.')
                self._blocked()
        self.results['independent_review'] = True
        w.auto_table.selectAll()
        _require(w.auto_export_all_button.isEnabled(), 'Approved batch remains blocked.')
        w._export_auto(True)
        self.export_jobs = [j['id'] for j in c.jobs.values() if j['kind'] == 'auto_export']
        _require(len(self.export_jobs) == 2, 'Expected two separate local exports.')
        self.phase = 'exports'

    def _check_exports(self):
        c = self.controller
        for job_id in self.export_jobs:
            job = c.jobs[job_id]
            d = c.drafts[job['draft_id']]
            history = c.store.get('history', job_id)
            m = job['result']['metrics']
            dest = d['target_channel_id']
            _require(job['status'] == 'completed' and d['status'] == 'exported', 'Incomplete export.')
            _require(job['channel_id'] == m['channel_id'] == history['channel_id'] == dest,
                     'Export history did not preserve the assigned channel.')
            _require(m['exact_preview_copy'] and m['content_review_confirmed'], 'Approval was not recorded.')
            output = Path(d['output']).resolve()
            _require(output.is_relative_to(self.output.resolve()) and output != Path(d['preview_path']),
                     'Export did not use a separate local output.')
            digest = engine._sha(output)
            _require(digest == d['preview_sha256'] == engine._sha(Path(d['preview_path'])) == m['output_sha256'],
                     'The exported bytes differ from the approved preview.')
            self.results['exports'].append({'channel': dest, 'digest': digest, 'path': str(output)})
        _require({row['channel'] for row in self.results['exports']} == {'channel-a', 'channel-b'},
                 'Two distinct channels were not used.')
        _require(engine._sha(self.source) == self.before, 'Source was modified during export.')
        self.results.update(source_unchanged=True, source_sha256=self.before, exact_export=True)
        self.finish(True)

    def finish(self, success, message=''):
        self.timer.stop()
        self.results.update({'pass': success, 'phase': self.phase, 'message': message,
                             'elapsed_seconds': round(time.monotonic() - self.started, 2)})
        try:
            self.target.write_text(json.dumps(self.results, ensure_ascii=False, indent=2), encoding='utf-8')
        except (OSError, TypeError, ValueError):
            success = False
            raise
        finally:
            self.window.auto_player.stop()
            self.app.exit(0 if success else 1)

    def tick(self):
        try:
            now = time.monotonic()
            if now - self.started > 600:
                raise TimeoutError('Two-channel acceptance exceeded ten minutes.')
            c = self.controller
            if self.phase != 'start':
                failed = [j for j in c.jobs.values() if j['status'] in ('failed', 'cancelled')]
                if failed:
                    raise RuntimeError(failed[-1].get('message', 'Job failed.'))
                if c.worker is not None or c.pending:
                    return
            if self.phase == 'start':
                self._start()
            elif self.phase == 'import':
                self._prepare()
            elif self.phase == 'previews':
                self._check_previews()
            elif self.phase == 'play':
                if now - self.play_started > 20:
                    raise TimeoutError('Qt did not decode the selected preview.')
                if self.frame and now - self.play_started >= 1.2:
                    self._open_dialog()
            elif self.phase == 'approve':
                self._approve()
            elif self.phase == 'exports':
                self._check_exports()
        except Exception:
            self.finish(False, traceback.format_exc())
