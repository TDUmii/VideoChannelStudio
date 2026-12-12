"""Run with python test_visual_review.py. All test footage is synthetic."""
from pathlib import Path
import json
import tempfile
import threading
from unittest.mock import patch

from PIL import Image

import engine
import visual_review as review


def encode(path, *inputs):
    engine.run_command(['ffmpeg', '-v', 'error', '-nostdin', *inputs, '-an', '-c:v', 'libx264',
                        '-pix_fmt', 'yuv420p', '-preset', 'ultrafast', '-n', path], timeout=30)


def check_cancel(source, output, when):
    cancel = threading.Event()
    if when == 0:
        cancel.set()

    def progress(percent, _):
        if percent >= when:
            cancel.set()

    try:
        review.analyze_video(source, output, cancel=cancel, progress=progress)
        raise AssertionError('Cancellation ignored')
    except InterruptedError:
        assert not output.exists() or not list(output.iterdir()), 'Cancellation leaked review artifacts'


def main():
    with tempfile.TemporaryDirectory(prefix='vcs_visual_') as temp:
        root = Path(temp)
        source, compressed = root / 'Điện thoại.mp4', root / '25fps.mp4'
        static, tiny, frozen = root / 'cuts.mp4', root / 'single.mp4', root / 'held.mp4'
        scratch = root / 'bảng ảnh'
        encode(source, '-f', 'lavfi', '-i', 'testsrc2=size=216x384:rate=30:duration=4')
        encode(compressed, '-i', source, '-vf', 'fps=25,scale=144:256', '-crf', '30')
        encode(frozen, '-i', source, '-vf', 'tpad=stop_mode=clone:stop_duration=3')
        encode(static, '-f', 'lavfi', '-i', 'color=blue:size=288x162:r=24:d=1[blue];color=yellow:size=288x162:r=24:d=3[yellow];'
               '[blue][yellow]concat=n=2:v=1:a=0')
        encode(tiny, '-f', 'lavfi', '-i', 'color=blue:size=144x256:r=25:d=0.04')
        before = engine._sha(source)
        updates = []
        original = review.analyze_video(source, scratch, progress=lambda p, _: updates.append(p))
        assert updates == sorted(updates) and updates[-1] == 100
        assert engine._sha(source) == before
        assert len(original['contact_times']) == 8 and original['layout'] == 'plain'
        assert original['freeze_seconds'] < 1 and original['motion'] > 0
        assert original['preferred_text_band'] in ('top', 'bottom')
        assert len(json.dumps(original['fingerprint'])) < 1800
        assert json.loads(json.dumps(original, allow_nan=False)) == original
        with Image.open(original['contact_sheet']) as img:
            img.load()
            assert img.width >= 800 and img.height >= 600
        changed = review.analyze_video(compressed, scratch)
        held = review.analyze_video(frozen, scratch)
        cuts = review.analyze_video(static, scratch)
        single = review.analyze_video(tiny, scratch)
        assert single['sample_count'] == 1 and single['contact_times'] == [0]
        assert len(single['scenes']) == 1 and single['freeze_seconds'] == 0
        assert len(cuts['scenes']) == 2 and cuts['layout'] == 'blur_background', cuts['scenes']
        assert cuts['scenes'][0]['end'] == cuts['scenes'][1]['start'] == 1.
        assert abs(cuts['freeze_seconds'] - 3.) <= .13 and cuts['warnings']
        assert abs(held['freeze_seconds'] - 3.) <= .25 and held['warnings']
        assert abs(held['freeze_start'] - 4.) <= .25
        assert len(set(item['contact_sheet'] for item in [original, changed, held, cuts, single])) == 5
        assert len(list(scratch.iterdir())) == 5
        key = original['fingerprint']
        assert review.compare_fingerprints(key, key) == {'score': 1., 'similar': True}
        for variant in (changed, held):
            match = review.compare_fingerprints(key, variant['fingerprint'])
            assert match['similar'] and .74 <= match['score'] <= 1, match
            assert review.compare_fingerprints(variant['fingerprint'], key) == match
        assert not review.compare_fingerprints(key, cuts['fingerprint'])['similar']
        for bad in (None, '', {}, {'v': 2}, {'v': 1, 'samples': '!' * len(key['samples'])},
                    {'v': 1, 'samples': 'x' * 10000}):
            assert review.compare_fingerprints(bad, key) == {'score': 0., 'similar': False}
        for stage in (0, 1, 80, 100):
            check_cancel(source, root / f'cancel_{stage}', stage)

        # Existing images must not be replaced, even when the user sends two
        # drafts with the same source to the same review directory.
        out = root / 'existing'
        out.mkdir()
        preserved = out / 'storyboard.jpg'
        preserved.write_bytes(b'preserve')
        review.analyze_video(source, out)
        assert preserved.read_bytes() == b'preserve'
        with patch('visual_review._storyboard', side_effect=RuntimeError('test')):
            try:
                review.analyze_video(source, out)
                raise AssertionError('Expected storyboard failure')
            except RuntimeError as exc:
                assert str(exc) == 'test'
        assert len(list(out.iterdir())) == 2
        assert engine._sha(source) == before
    print('PASS: storyboard, order, resize and fps match, freeze and cuts, no audio, '
          'single frame, cancellation, bounded JSON, invalid history, source preservation.')


if __name__ == '__main__':
    main()
