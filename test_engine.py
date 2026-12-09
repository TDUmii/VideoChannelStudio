"""Small end-to-end checks: preserves content when cleaning, edits when rendering."""
import json
from pathlib import Path
import tempfile
import threading
import time
from unittest.mock import patch

from engine import clean_video, inspect_video, probe, render_video, run_command, _sei_payload_types, _safe_sei, _fit_text


def main():
    from PIL import ImageFont
    font_path = Path('C:/Windows/Fonts/segoeui.ttf')
    for text in ['W' * 30, 'W' * 300, 'Tiếng Việt: Ắ Ễ Ộ Ự ' * 12, 'W i W i ' * 30]:
        wrapped, size, spacing = _fit_text(text, font_path, 540, 114, 24)
        font = ImageFont.truetype(str(font_path), size)
        assert all(font.getlength(line) <= 540 * .88 for line in wrapped.splitlines())
        assert sum(font.getmetrics()) * len(wrapped.splitlines()) + spacing * (len(wrapped.splitlines()) - 1) <= 114 * .84
    try:
        _fit_text('W' * 500, font_path, 20, 10, 18)
        raise AssertionError('Text that cannot fit was accepted')
    except ValueError:
        pass
    assert _sei_payload_types(b'\x06\x05\x10' + bytes(range(16)) + b'\x80') == [5]
    assert _sei_payload_types(bytes.fromhex('06050361626380')) is None  # Missing user-data UUID.
    assert _sei_payload_types(b'\x06\x05\x10' + bytes(range(16))) is None  # Missing RBSP stop bit.
    assert _sei_payload_types(bytes.fromhex('06010361626380')) == [1]
    with tempfile.TemporaryDirectory(prefix='vcs-engine-') as tmp:
        root = Path(tmp)
        source = root / 'nguồn có dấu.mp4'
        run_command(['ffmpeg', '-hide_banner', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=160x284:rate=25', '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=44100', '-t', '1.2', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-metadata', 'comment=source metadata', '-y', source], timeout=60)
        analysis = inspect_video(source, root, deep=True)
        assert analysis['metrics']['decoded_frame_count'] == 30
        clean = clean_video(source, root, {'remove_sei': True, 'verify': True})
        assert clean['metrics']['decoded_content_identical']
        assert clean['metrics']['timing_and_stream_properties_preserved']
        assert clean['metrics']['sei_removed']
        assert clean['metrics']['source_sha256'] == analysis['metrics']['sha256']
        subtitles = root / 'phụ đề.srt'
        subtitles.write_text('1\n00:00:00,000 --> 00:00:01,000\nKiểm tra tiếng Việt\n', encoding='utf-8')
        render = render_video([{'path': source, 'start': .1, 'end': .6}, {'path': source, 'start': .6, 'end': 1.1}], root,
                              {'title': 'Video của tôi', 'resolution': 'keep', 'fps': 25, 'speed': 1.25, 'subtitles_path': str(subtitles), 'volume': .7})
        assert probe(render['output'])['streams'][0]['width'] == 160
        assert abs(render['metrics']['expected_duration']-.8) < .001
        assert render['metrics']['decoded_sha256']['video'] != analysis['metrics']['decoded_sha256']['video']
        muted = render_video([{'path': source}], root, {'mute': True, 'fit': 'crop'})
        assert not any(s['codec_type']=='audio' for s in probe(muted['output'])['streams'])
        replaced = render_video([{'path': source, 'end': .5}], root, {'audio_path': str(source)})
        assert any(s['codec_type']=='audio' for s in probe(replaced['output'])['streams'])
        framed = render_video([{'path': source}], root, {'layout': 'caption_frame', 'title': 'Bản thử',
                             'caption': 'Góc nhìn của tôi', 'strip_encoder_sei': True})
        framed_probe = probe(framed['output'])
        assert framed_probe['streams'][0]['width'] == 160 and framed_probe['streams'][0]['height'] == 284
        assert framed_probe['streams'][0]['avg_frame_rate'] == '25/1'
        assert abs(float(framed_probe['format']['duration']) - 1.2) < .01
        assert any(s['codec_type'] == 'audio' for s in framed_probe['streams'])
        assert framed['metrics']['layout'] == 'caption_frame' and framed['metrics']['sei_removed']
        assert not _safe_sei(Path(framed['output']), framed_probe, None)[0]
        assert framed['metrics']['decoded_sha256']['video'] != analysis['metrics']['decoded_sha256']['video']
        pixels = run_command(['ffmpeg', '-v', 'error', '-i', framed['output'], '-frames:v', '1',
                              '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'], binary=True)
        assert len(pixels) == 160*284*3
        # Solid dark canvas in the corner, white authored text inside the title band.
        assert all(abs(pixels[i]-expected) < 12 for i, expected in enumerate((23, 35, 47)))
        top = pixels[:160*34*3]
        assert sum(min(top[i:i+3]) > 180 for i in range(0, len(top), 3)) > 20
        caption_cancel = threading.Event()
        caption_cancel_root = root / 'caption_cancel'
        try:
            render_video([{'path': source}], caption_cancel_root,
                         {'layout': 'caption_frame', 'title': 'Bản thử', 'strip_encoder_sei': True},
                         progress=lambda percent, _: caption_cancel.set() if percent == 88 else None,
                         cancel=caption_cancel)
            raise AssertionError('Caption strip-stage cancellation ignored')
        except InterruptedError:
            pass
        assert not list(caption_cancel_root.glob('**/*.mp4'))
        assert not list(caption_cancel_root.glob('**/report.json'))
        for bad in [{'layout': 'unknown'}, {'caption': 'a'*501}]:
            try:
                render_video([{'path': source}], root, bad)
                raise AssertionError('Invalid caption recipe accepted')
            except ValueError:
                pass
        # A report failure cannot leave a final-named MP4 or a success report.
        failure_root = root / 'report_failure'
        with patch('engine._report', side_effect=OSError('simulated report disk error')):
            for action in [lambda: clean_video(source, failure_root, {'verify': False}),
                           lambda: render_video([{'path': source, 'end': .2}], failure_root)]:
                try:
                    action()
                    raise AssertionError('Report failure ignored')
                except OSError:
                    pass
        assert not list(failure_root.glob('**/*.mp4'))
        assert not list(failure_root.glob('**/report.json'))
        # Cancellation just before final commit removes temporary media and reports.
        late_cancel = threading.Event()
        late_root = root / 'late_cancel'
        try:
            clean_video(source, late_root, {'verify': False},
                        progress=lambda percent, _: late_cancel.set() if percent == 100 else None,
                        cancel=late_cancel)
            raise AssertionError('Late cancellation ignored')
        except InterruptedError:
            pass
        assert not list(late_root.glob('**/*.mp4')) and not list(late_root.glob('**/report.json'))
        # SDR render has no HDR tone mapping: reject signaled HDR before creating output.
        hdr = json.loads(json.dumps(probe(source)))
        hdr['streams'][0]['color_transfer'] = 'smpte2084'
        assert _safe_sei(source, hdr, None)[0] is False
        hdr_root = root / 'hdr_reject'
        with patch('engine.probe', return_value=hdr):
            try:
                render_video([{'path': source}], hdr_root)
                raise AssertionError('HDR was silently converted')
            except ValueError as exc:
                assert 'HDR' in str(exc)
        assert not hdr_root.exists()
        cancelled = threading.Event()
        cancelled.set()
        try:
            clean_video(source, root, cancel=cancelled)
            raise AssertionError('Cancellation was ignored')
        except InterruptedError:
            pass
        cancelled.clear()
        timer = threading.Timer(.25, cancelled.set)
        timer.start()
        started = time.monotonic()
        try:
            run_command(['ffmpeg', '-hide_banner', '-v', 'error', '-re', '-f', 'lavfi', '-i', 'testsrc2=size=160x284:rate=25', '-t', '10', '-f', 'null', '-'], cancel=cancelled)
            raise AssertionError('Running process cancellation was ignored')
        except InterruptedError:
            assert time.monotonic()-started < 4
        finally:
            timer.cancel()
        try:
            render_video([{'path': source, 'start': 1, 'end': .5}], root)
            raise AssertionError('Invalid trim accepted')
        except ValueError:
            pass
        assert source.is_file()
        print(json.dumps({'analysis_frames': 30, 'clean_decode_identical': True, 'clean_timing_properties_preserved': True, 'render_duration': .8, 'unicode_title_subtitles': True, 'mute_and_replacement': True, 'cancellation': True, 'invalid_trim_rejected': True, 'report_failure_atomic': True, 'late_cancel_atomic': True, 'hdr_rejected': True, 'malformed_sei_preserved': True, 'caption_frame_text_visible': True, 'safe_render_sei_strip': True, 'caption_strip_cancel_atomic': True}))


if __name__ == '__main__':
    main()
