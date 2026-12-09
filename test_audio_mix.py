"""Real-media checks for mixing, explicit source muting and narration duration."""
from pathlib import Path
import hashlib
import tempfile
import threading
import numpy as np
from engine import run_command, render_video, probe


def audio(path):
    raw = run_command(['ffmpeg','-v','error','-i',path,'-map','0:a:0','-ac','1','-ar','16000',
                       '-f','f32le','-'], binary=True)
    return np.frombuffer(raw,dtype='<f4').copy()


def power_at(signal, hz):
    signal = signal.astype(float)
    n = len(signal)
    bins = np.abs(np.fft.rfft(signal*np.hanning(n)))
    freq = np.fft.rfftfreq(n,1/16000)
    return float(bins[np.abs(freq-hz)<8].max())


def main():
    with tempfile.TemporaryDirectory(prefix='vcs-audio-') as tmp:
        root=Path(tmp)
        source=root/'nguồn.mp4'
        run_command(['ffmpeg','-hide_banner','-v','error','-f','lavfi','-i','testsrc2=size=160x284:rate=25:duration=2',
                     '-f','lavfi','-i','sine=frequency=440:sample_rate=44100:duration=2',
                     '-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-shortest','-y',source],timeout=60)
        original_hash=hashlib.sha256(source.read_bytes()).hexdigest()
        music=root/'nhạc 880.wav'
        voice=root/'giọng 1200.wav'
        long_voice=root/'dài.wav'
        for path,hz,duration in [(music,880,.8),(voice,1200,1.8),(long_voice,1200,2.4)]:
            run_command(['ffmpeg','-v','error','-f','lavfi','-i',f'sine=frequency={hz}:sample_rate=44100:duration={duration}',
                         '-c:a','pcm_s16le','-y',path],timeout=30)
        mixed=render_video([{'path':source}],root,{'audio_mix':[{'path':str(music),'gain':.4,'start':.5,'loop':True,'fade_in':.1,'fade_out':.2}],
                           'quality':'high','layout':'blur_background'})
        signal=audio(mixed['output'])
        assert power_at(signal[16000:24000],440)>2
        assert power_at(signal[16000:24000],880)>2
        assert power_at(signal[:6000],880)<power_at(signal[16000:24000],880)*.1
        assert max(abs(signal))<1
        loud=render_video([{'path':source}],root,{'source_audio_gain':2,'volume':2,
                         'audio_mix':[{'path':str(music),'gain':2,'loop':True} for _ in range(8)],'quality':'high'})
        # Check native stereo samples. FFmpeg's default stereo->mono downmix can
        # add 3 dB for identical channels, which is a measurement transform.
        loud_signal=np.frombuffer(run_command(['ffmpeg','-v','error','-i',loud['output'],
                                 '-map','0:a:0','-f','f32le','-'],binary=True),dtype='<f4')
        assert max(abs(loud_signal)) < 1.0, float(max(abs(loud_signal)))
        assert max(abs(loud_signal)) > .85
        vp=probe(mixed['output'])['streams'][0]
        assert (vp['width'],vp['height'],vp['avg_frame_rate'])==(160,284,'25/1')
        assert mixed['metrics']['modifications']['full_source_image_preserved_in_layout']
        narrated=render_video([{'path':source}],root,{'voice_path':str(voice),'voice_fit':'pad','duck_original':True,
                              'audio_mix':[{'path':str(music),'gain':.25,'loop':True}]})
        signal=audio(narrated['output'])
        assert narrated['metrics']['audio_processing']['source_audio_gain']==0
        assert power_at(signal[:16000],1200)>10
        assert power_at(signal[:16000],440)<power_at(signal[:16000],1200)*.01
        assert power_at(signal[:16000],880)>2
        try:
            render_video([{'path':source}],root,{'voice_path':str(long_voice)})
            raise AssertionError('Long narration was silently cut')
        except ValueError as exc:
            assert 'Giọng đọc dài' in str(exc)
        fitted=render_video([{'path':source}],root,{'voice_path':str(long_voice),'voice_fit':'fit'})
        assert abs(fitted['metrics']['audio_processing']['voice_tempo']-1.2)<.001
        assert abs(float(probe(fitted['output'])['format']['duration'])-2)<.05
        for options in [{'audio_mix':[{'path':str(music),'start':2.1}]},
                        {'audio_mix':[{'path':str(music),'gain':float('nan')}]},
                        {'voice_path':str(music),'voice_fit':'fit'},
                        {'audio_mix':[{'path':str(source),'loop':'false'}]},
                        {'quality':'imaginary'}]:
            try:
                render_video([{'path':source}],root,options)
                raise AssertionError('Invalid audio options accepted')
            except ValueError:
                pass
        cancel=threading.Event();cancel.set()
        try:
            render_video([{'path':source}],root,{'voice_path':str(voice)},cancel=cancel)
            raise AssertionError('Cancellation ignored')
        except InterruptedError:
            pass
        assert hashlib.sha256(source.read_bytes()).hexdigest()==original_hash
        print('PASS: source+music frequencies, delayed looping fades, limiter, whole-track mute with voice, narration duration rejection/fit, preserved frames/layout, validation and cancellation.')


if __name__=='__main__':main()
