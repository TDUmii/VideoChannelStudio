"""Run with python test_similarity.py. Small real-media and lag checks."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import sys
import time
from unittest.mock import patch

import numpy as np

from similarity import _audio_lag, _run, _tool, compare_videos


def main():
    rng = np.random.default_rng(123)
    a = rng.normal(0, .1, 8000).astype('float32')
    b = np.r_[np.zeros(173, dtype='float32'), a]
    lag = _audio_lag(a, b)
    assert lag['lag_samples'] == 173 and lag['aligned_correlation'] > .999999, lag
    reverse = _audio_lag(b, a)
    assert reverse['lag_samples'] == -173 and reverse['aligned_correlation'] > .999999, reverse
    assert _audio_lag(np.zeros(800), np.zeros(800))['lag_samples'] is None
    cancelled = threading.Event()
    cancelled.set()
    try:
        _run([_tool('ffmpeg'), '-version'], cancelled)
        raise AssertionError('Cancellation was ignored')
    except InterruptedError:
        pass
    mid_cancel = threading.Event()
    timer = threading.Timer(.15, mid_cancel.set)
    timer.start()
    started = time.monotonic()
    try:
        _run([sys.executable, '-c', 'import time; time.sleep(20)'], mid_cancel)
        raise AssertionError('Running child ignored cancellation')
    except InterruptedError:
        assert time.monotonic() - started < 5
    finally:
        timer.cancel()
    try:
        _run([sys.executable, '-c', 'import time; time.sleep(20)'], timeout=.15)
        raise AssertionError('Child ignored timeout')
    except TimeoutError:
        pass
    with tempfile.TemporaryDirectory(prefix='vcs_similarity_') as tmp:
        root = Path(tmp)
        source, copy, other = root / 'nguon co dau.mp4', root / 'copy.mp4', root / 'other.mp4'
        _run([_tool('ffmpeg'), '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=144x256:rate=12:duration=2',
              '-f', 'lavfi', '-i', 'sine=frequency=431:sample_rate=16000:duration=2', '-c:v', 'libx264',
              '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', '-y', source])
        shutil.copyfile(source, copy)
        same = compare_videos(source, copy, root, {'full_decode': True, 'quality': True})
        assert same['metrics']['file']['identical']
        assert same['metrics']['decoded']['video_identical'] and same['metrics']['decoded']['audio_identical']
        assert same['metrics']['video']['mean_dhash_distance_bits'] == 0
        assert same['metrics']['video']['mean_luma_mae'] == 0
        assert same['metrics']['quality']['ssim_all'] == 1., same['metrics']['quality']
        assert same['metrics']['audio']['lag_samples'] == 0
        tagged = root / 'changed metadata.mp4'
        _run([_tool('ffmpeg'), '-v', 'error', '-i', source, '-c', 'copy', '-metadata', 'comment=local fixture', '-y', tagged])
        metadata_only = compare_videos(source, tagged, root, {'full_decode': True})
        assert not metadata_only['metrics']['file']['identical']
        assert metadata_only['metrics']['decoded']['video_identical'] and metadata_only['metrics']['decoded']['audio_identical']
        delayed = root / 'delayed.mp4'
        _run([_tool('ffmpeg'), '-v', 'error', '-i', source, '-an', '-vf', 'tpad=start_duration=0.5',
              '-c:v', 'libx264', '-crf', '15', '-preset', 'ultrafast', '-y', delayed])
        shifted = compare_videos(source, delayed, root, {'quality': True})
        assert abs(shifted['metrics']['video']['reference_offset_seconds'] + .5) <= 1 / 12, shifted['metrics']['video']
        assert shifted['metrics']['quality']['ssim_all'] > .98, shifted['metrics']['quality']
        _run([_tool('ffmpeg'), '-v', 'error', '-f', 'lavfi', '-i', 'color=c=blue:size=144x256:rate=12:duration=2',
              '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-y', other])
        different = compare_videos(source, other, root)
        assert different['metrics']['video']['mean_luma_mae'] > 20
        assert not different['metrics']['audio']['available']
        saved = json.loads(Path(same['report_json']).read_text(encoding='utf-8'))
        assert saved['metrics']['decoded']['video_identical']
        assert all(Path(p).is_file() for p in same['artifacts'])
        assert same['metrics']['file']['source_files_unchanged']
        for config in [{'window_seconds': float('nan')}, {'window_seconds': float('inf')}, {'sample_count': float('inf')}]:
            target = root / 'invalid_options'
            try:
                compare_videos(source, copy, target, config)
                raise AssertionError('Nonfinite option accepted')
            except ValueError:
                pass
            assert not target.exists()
        # Do not certify a comparison if either source changes mid-analysis.
        import similarity
        original_sha = similarity._sha
        calls = [0]
        def modified_hash(path, cancel):
            calls[0] += 1
            return original_sha(path, cancel) if calls[0] <= 2 else 'changed during analysis'
        with patch('similarity._sha', side_effect=modified_hash):
            try:
                compare_videos(source, copy, root / 'modified_source')
                raise AssertionError('Changed source accepted')
            except RuntimeError as exc:
                assert 'thay đổi' in str(exc)
    print('PASS: bidirectional audio lag, silence, running cancellation/timeout, exact decode vs metadata change, known visual offset, SSIM, distinct image/no audio, exported reports, finite options and changed-source detection.')


if __name__ == '__main__':
    main()
