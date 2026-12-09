"""Controller validation and speech signals, without models or user account data."""
from pathlib import Path
import tempfile
import time
import types
from unittest.mock import patch
from PySide6.QtCore import QCoreApplication
from app import Controller
from store import Store
import engine

qt = QCoreApplication.instance() or QCoreApplication([])
def settle(c):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        qt.processEvents()
        if not c.worker and not c.pending:
            return
        time.sleep(.01)
    raise AssertionError('Queue did not settle')

with tempfile.TemporaryDirectory(prefix='vcs-av-controller-') as folder:
    root = Path(folder)
    video = root / 'video.mp4'
    longer_video = root / 'longer.mp4'
    track = root / 'nhạc.wav'
    engine.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=144x256:rate=12:duration=1.2', '-c:v', 'libx264', '-y', video])
    engine.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=144x256:rate=12:duration=2.4', '-c:v', 'libx264', '-y', longer_video])
    engine.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=700:duration=0.5', '-y', track])
    c = Controller(Store(root / 'profile'))
    c.update_settings({'output_dir': str(root / 'out')})
    c.add_files([str(video), str(longer_video)])
    settle(c)
    ident = next(key for key, item in c.library.items() if item['path'] == str(video))
    longer_ident = next(key for key, item in c.library.items() if item['path'] == str(longer_video))
    before = len(c.jobs)
    for opts in [{'audio_mix': [{'path': str(track), 'gain': float('nan')}]}, {'voice_fit': 'unknown'},
                 {'voice_path': 'missing.wav'}, {'quality': 'ultra'}, {'audio_mix': [{'path': str(track), 'loop': 'false'}]}]:
        assert c.rework_downloads([ident], 'channel-a', opts) == []
        assert len(c.jobs) == before
    # The first plan is valid; failure on a later source must enqueue neither.
    late_mix = [{'path': str(track), 'start': 1.5}]
    assert c.rework_downloads([longer_ident, ident], 'channel-a', {'audio_mix': late_mix}) == []
    assert len(c.jobs) == before
    # Start times use output time after trimming and changing playback speed.
    assert c.rework_downloads([longer_ident], 'channel-a', {'trim_start': .5, 'trim_end': 1.5,
        'speed': 2, 'audio_mix': [{'path': str(track), 'start': .5}]}) == []
    assert len(c.jobs) == before
    channel = c.store.get('channels', 'channel-a')
    saved_recipe = dict(channel.get('recipe', {}))
    channel['recipe'] = {'audio_mix': late_mix}
    c.store.put('channels', channel)
    assert c.render_batch([longer_ident, ident], ['channel-a']) == []
    assert len(c.jobs) == before
    channel['recipe'] = {'speed': 2, 'audio_mix': [{'path': str(track), 'start': .5}]}
    c.store.put('channels', channel)
    assert c.render_batch([longer_ident], ['channel-a'], {'trim_start': .5, 'trim_end': 1.5}) == []
    assert len(c.jobs) == before
    # Slowing playback extends the output, so a valid late start remains accepted.
    channel['recipe'] = {'speed': .5, 'audio_mix': [{'path': str(track), 'start': 2}]}
    c.store.put('channels', channel)
    with patch.object(c, '_queue_spec', return_value='validated') as enqueue:
        assert c.render_batch([ident], ['channel-a']) == ['validated']
        assert enqueue.call_count == 1
        assert c.rework_downloads([ident], 'channel-a', channel['recipe']) == ['validated']
        assert enqueue.call_count == 2
    assert len(c.jobs) == before
    channel['recipe'] = saved_recipe
    c.store.put('channels', channel)
    jobs = c.rework_downloads([ident], 'channel-a', {'layout': 'blur_background', 'quality': 'high',
        'voice_path': str(track), 'voice_fit': 'pad', 'audio_mix': [{'path': str(track), 'gain': .15, 'loop': True}],
        'auto_compare': False})
    assert len(jobs) == 1
    assert c.jobs[jobs[0]]['spec']['recipe']['source_audio_gain'] == 0
    settle(c)
    assert c.jobs[jobs[0]]['status'] == 'completed'
    received = []
    c.transcription_ready.connect(lambda result: received.append(('asr', result)))
    c.voice_ready.connect(lambda result: received.append(('tts', result)))
    def fake_asr(path, output_dir, **kwargs):
        return {'kind': 'transcription', 'source': str(path), 'output': '', 'transcript': 'Lời đọc để kiểm tra', 'summary': {}}
    def fake_voice(text, output_dir, **kwargs):
        return {'kind': 'voice', 'source': 'reviewed text', 'output': str(track), 'summary': {}}
    fake = types.SimpleNamespace(transcribe_video=fake_asr, synthesize_voice=fake_voice)
    with patch.dict('sys.modules', {'speech': fake}):
        assert c.transcribe([ident], {'language': 'vi'})
        assert c.synthesize('Lời đọc đã kiểm tra', {'voice_id': 'fixture'})
        settle(c)
    assert [kind for kind, _ in received] == ['asr', 'tts']
    assert all(result['job_id'] in c.jobs for _, result in received)
    assert c.store.all('history')[-1]['status'] == 'exported'
    before = len(c.jobs)
    c.import_history_output(c.store.all('history')[-1]['id'])
    assert len(c.jobs) == before, 'Voice WAV must not be imported as a video.'
    c.shutdown()
print('PASS: atomic per-plan mix timing, mix/voice validation, muted-original replacement, real AV render and queued speech signals.')
