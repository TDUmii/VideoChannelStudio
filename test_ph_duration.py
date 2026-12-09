"""Explicit last-frame extension keeps the source sequence and complete audio."""
from pathlib import Path
import hashlib
import tempfile
import numpy as np
import engine

with tempfile.TemporaryDirectory(prefix='vcs-ph-duration-') as name:
    root = Path(name)
    source, voice = root / 'source.mp4', root / 'voice.wav'
    engine.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=144x256:rate=12:duration=1', '-c:v', 'libx264', '-y', source])
    engine.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=880:duration=2.4', '-y', voice])
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    recipe = {'layout': 'plain', 'voice_path': str(voice), 'voice_fit': 'fit', 'source_audio_gain': 0}
    try:
        engine.render_video([{'path': str(source)}], root / 'too_short', recipe)
        raise AssertionError('Voice beyond the fit limit was accepted without extending video.')
    except ValueError:
        pass
    for extension in (float('nan'), -1, 31, True):
        try:
            engine.render_video([{'path': str(source)}], root / 'bad', {**recipe, 'extend_last_frame': extension})
            raise AssertionError('Invalid extension was accepted.')
        except ValueError:
            pass
    result = engine.render_video([{'path': str(source)}], root / 'valid', {**recipe, 'extend_last_frame': 1})
    data = engine.probe(result['output'])
    assert abs(engine._duration(data) - 2) < .1
    assert result['metrics']['source_duration'] == 1 and result['metrics']['extended_last_frame_seconds'] == 1
    assert abs(result['metrics']['audio_processing']['voice_tempo'] - 1.2) < .01
    frames = engine.run_command(['ffmpeg', '-v', 'error', '-i', result['output'], '-map', '0:v:0', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], binary=True)
    video = np.frombuffer(frames, dtype=np.uint8).reshape(-1, 256, 144)
    assert len(video) == 24
    assert np.abs(video[11].astype(float) - video[-1].astype(float)).mean() < 4
    raw = engine.run_command(['ffmpeg', '-v', 'error', '-i', result['output'], '-map', '0:a:0', '-ac', '1', '-ar', '16000', '-f', 's16le', '-'], binary=True)
    audio = np.frombuffer(raw, dtype='<i2').astype(float) / 32768
    assert np.sqrt(np.mean(audio[-3200:] ** 2)) > .01, 'The final part of narration was lost.'
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before
print('PASS: explicit extension, preserved last frame, complete narration, unchanged source and fit limits.')
