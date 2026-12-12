"""Run with python test_review_history.py. Uses isolated stores and synthetic video."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import tempfile
import threading
from unittest.mock import patch

import engine
import review_history as history
from store import Store
from visual_review import analyze_video


def export(store, ident, kind, output, metrics, channel='Kênh B', status='exported'):
    store.put('history', {'id': ident, 'kind': kind, 'channel_name': channel, 'status': status,
                          'source': [f'folder/{ident}.mp4'] if kind == 'render' else f'folder/{ident}.mp4',
                          'output': str(output), 'result': {'metrics': metrics}})


def check_records(root, digest, src, preview, other):
    s = Store(root)
    db = root / 'studio.db'
    try:
        def draft(ident, fp, status='ready', sha=''):
            s.put('drafts', {'id': ident, 'name': ident + '.mp4', 'status': status, 'source_sha256': sha,
                             'target_channel_id': 'channel-a', 'review': {'source_visual': {'fingerprint': fp},
                                                                         'output_visual': {'fingerprint': other}}})
        draft('own', src, sha=digest)
        draft('ready', preview)
        draft('old', src, status='exported')
        draft('not-ready', src, status='preparing')
        draft('unrelated', other)
        draft('exact', other, sha=digest)
        draft('broken', None)
        s.put('drafts', {'id': 'missing', 'status': 'ready', 'source': str(root / 'missing.mp4')})
        export(s, 'voice', 'voice', '', {'source_sha256': digest})
        export(s, 'failed', 'clean', '', {'source_sha256': digest}, status='failed')
        for status in ('posted', 'restricted', 'checked'):
            export(s, status, 'auto_export', '', {'source_sha256': digest}, status=status)
        export(s, 'own-export', 'auto_export', '', {'draft_id': 'own', 'output_sha256': digest})
        export(s, 'discarded', 'auto_export', '', {
            'draft_id': 'gone', 'review': {'output_visual': {'fingerprint': preview},
                                           'source_visual': {'fingerprint': other}}})
        export(s, 'source-only', 'auto_export', '', {
            'review': {'output_visual': {'fingerprint': other}, 'source_visual': {'fingerprint': src}}})
        export(s, 'multi', 'render', '', {'segments': [{'source_sha256': 'a' * 64}, {'source_sha256': digest}]})
        export(s, 'legacy', 'clean', '', {'source_sha256': digest}, channel='Kênh C')
        before = engine._sha(db)
        notices = []
        with ThreadPoolExecutor(max_workers=1) as worker:
            check = worker.submit(history.find_matches, db, 'own', digest, src, preview,
                                  progress=lambda p, _: notices.append(p)).result(timeout=20)
        assert engine._sha(db) == before
        assert s.get('drafts', 'ready')['name'] == 'ready.mp4'
        assert notices[0] == 0 and notices[-1] == 100 and notices == sorted(notices)
        names = {m['name'] for m in check['matches']}
        assert names == {x + '.mp4' for x in ('ready', 'old', 'exact', 'own-export', 'discarded',
                                              'source-only', 'multi', 'legacy', 'posted', 'restricted', 'checked')}, check
        assert check['checked'] == 13 and check['skipped'] == 1, check
        assert {m['channel'] for m in check['matches']} == {'Kênh A', 'Kênh B', 'Kênh C'}
        assert check['matches'][0]['kind'] == 'export'
        assert check['warnings'] and 'folder/' not in json.dumps(check)
        assert all(0 <= m['score'] <= 1 for m in check['matches'])
        assert any('Bản mới' in m['basis'] for m in check['matches'])
        assert any('đoạn' in m['basis'] for m in check['matches'])
        # Hash hits remain useful if the historical output no longer exists.
        assert all(m['score'] == 1. for m in check['matches'] if 'SHA-256' in m['basis'])
    finally:
        s.close()


def check_backfill(root, file1, file2, fp, other):
    s = Store(root)
    db = root / 'studio.db'
    try:
        export(s, 'old-draft-removed', 'auto_export', file1, {'output_sha256': engine._sha(file1)})
        export(s, 'without-digest', 'render', file2, {})
        export(s, 'missing', 'clean', root / 'moved.mp4', {'output_sha256': 'a' * 64})
        before = engine._sha(db)

        def run(cancel=None):
            return history.find_matches(db, 'new', 'f' * 64, fp, other, cancel=cancel)

        with patch.object(history, '_MAX_DECODES', 1), patch.object(history, 'analyze_video', wraps=analyze_video) as spy:
            one = run()
            assert one['checked'] == 1 and one['skipped'] == 2 and spy.call_count == 1, one
            assert any('lần đối chiếu sau' in w for w in one['warnings'])
            two = run()
            assert two['checked'] == 2 and two['skipped'] == 1 and spy.call_count == 2, two
            assert {m['name'] for m in two['matches']} == {'without-digest.mp4', 'old-draft-removed.mp4'}
            assert run() == two and spy.call_count == 2
        assert engine._sha(db) == before
        caches = list((root / 'review_cache_v1').iterdir())
        assert len(caches) == 2
        for path in caches:
            content = path.read_text(encoding='utf-8')
            assert path.suffix == '.json' and set(json.loads(content)) == {'v', 'samples'}
            assert not any(value in content for value in (str(root), file1.name, file2.name))
        valid = root / 'review_cache_v1' / (engine._sha(file1) + '.json')
        valid.write_text('malformed', encoding='utf-8')
        assert run() == two and json.loads(valid.read_text(encoding='utf-8'))['v'] == 1
        export(s, 'replaced', 'render', file1, {'output_sha256': 'b' * 64})
        result = run()
        assert result['skipped'] == 2 and len(result['matches']) == 2
        assert not (root / 'review_cache_v1' / ('b' * 64 + '.json')).exists()

        cancel = threading.Event()
        cancel.set()
        try:
            run(cancel)
            raise AssertionError('Cancelled check continued')
        except InterruptedError:
            pass
        cancel.clear()
        valid.unlink()

        def interrupt(*args, **kwargs):
            cancel.set()
            engine._cancel(kwargs['cancel'])

        with patch.object(history, 'analyze_video', side_effect=interrupt):
            try:
                run(cancel)
                raise AssertionError('Cancelled decode continued')
            except InterruptedError:
                pass
        assert not valid.exists() and not list((root / 'review_cache_v1').glob('read_*'))
    finally:
        s.close()


def main():
    with tempfile.TemporaryDirectory(prefix='history_') as tmp:
        root = Path(tmp)
        blue, yellow, demo = [root / (name + '.mp4') for name in ('blue', 'yellow', 'demo')]
        for path, filt in ((blue, 'color=blue'), (yellow, 'color=yellow'), (demo, 'testsrc2=size=144x256')):
            engine.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', filt,
                                '-t', '1.5', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-n', path])
        a, b, c = (analyze_video(f, root)['fingerprint'] for f in (blue, demo, yellow))
        check_records(root / 'kênh #1', engine._sha(blue), a, b, c)
        check_backfill(root / 'cũ', blue, demo, a, b)
        missing = root / 'absent.db'
        result = history.find_matches(missing, 'own', '', a, b)
        assert not missing.exists() and result['checked'] == 0 and result['warnings']
    print('PASS: separate read-only history, channel names, source/output comparisons, own draft exclusion, '
          'discarded exports, bounded legacy scans, path-free cache, stale file, cancellation and missing DB.')


if __name__ == '__main__':
    main()
