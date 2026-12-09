"""Local recognition and selectable Vietnamese/Google Filipino narration.

The desktop executable never imports ML frameworks. FFmpeg handles ASR and a
separate CPU helper handles synthesis. This module never accesses the network.
The explicit Google voice branch delegates text-only online requests.
"""
from __future__ import annotations

import array
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import wave

from engine import (_cancel, _filter_path, _report, _sha, _source, _tell,
                    _workspace, resolve_tool, run_command)

VOICE_ID = 'vi_vais1000_medium'

def _runtime():
    explicit = os.environ.get('VCS_SPEECH_RUNTIME')
    if explicit:
        return Path(explicit).expanduser().resolve()
    roots = [Path(sys.executable).parent / 'speech_runtime',
             Path(__file__).resolve().parent / 'speech_runtime']
    if getattr(sys, '_MEIPASS', None):
        roots.append(Path(sys._MEIPASS) / 'speech_runtime')
    return next((root for root in roots if (root / 'models').is_dir()), roots[1])

def _helper(root):
    for path in (root / 'piper' / 'PiperVoice.exe', root / 'PiperVoice' / 'PiperVoice.exe'):
        if path.is_file():
            return [str(path)]
    source = root / 'piper_voice_helper.py'
    if not getattr(sys, 'frozen', False) and source.is_file() and (root / 'vendor' / 'piper_tts').is_dir():
        return [sys.executable, str(source)]
    return []

def speech_status():
    """Cheap startup inventory. No processes, downloads or model loading."""
    root = _runtime()
    models = {'accurate': root / 'models' / 'ggml-large-v3-turbo-q5_0.bin',
              'fast': root / 'models' / 'ggml-base.bin'}
    model = models['accurate']
    vad = root / 'models' / 'ggml-silero-v5.1.2.bin'
    voice = root / 'voices' / 'vi_VN-vais1000-medium.onnx'
    config = Path(str(voice) + '.json')
    try:
        ffmpeg = resolve_tool('ffmpeg')
    except FileNotFoundError:
        ffmpeg = ''
    helper = _helper(root)
    voices = [{'id': VOICE_ID, 'name': 'Tiếng Việt - VAIS1000 (offline)',
               'model': str(voice), 'config': str(config),
               'language': 'vi', 'sample_rate': 22050, 'license': 'CC BY 4.0 (model card)'}] if voice.is_file() and config.is_file() else []
    offline_available = bool(helper and voices)
    voices.append({'id': 'google_tl', 'name': 'Google Filipino / Tagalog (online)',
                   'language': 'tl', 'provider': 'google_translate_tts', 'online': True,
                   'description': 'Cần Internet; gửi văn bản để đọc bằng Google Translate TTS.'})
    profiles = [{'id': 'accurate', 'name': 'Chính xác - Whisper large-v3-turbo Q5',
                 'model': str(models['accurate']), 'available': bool(models['accurate'].is_file() and ffmpeg)},
                {'id': 'fast', 'name': 'Nhanh - Whisper base',
                 'model': str(models['fast']), 'available': bool(models['fast'].is_file() and ffmpeg)}]
    return {'runtime': str(root), 'asr_available': bool(any(p['available'] for p in profiles)),
            'tts_available': True,
            'asr': {'available': bool(any(p['available'] for p in profiles)), 'model': str(model),
                    'default_profile': 'accurate', 'profiles': profiles,
                    'vad_model': str(vad) if vad.is_file() else '',
                    'engine': 'FFmpeg whisper.cpp / OpenAI large-v3-turbo Q5 (accurate), base (fast)',
                    'ffmpeg': ffmpeg, 'language': 'vi'},
            'tts': {'available': True, 'offline_available': offline_available, 'online_available': True,
                    'helper': helper[0] if helper else '', 'engine': 'Piper 1.9.0 / ONNX Runtime CPU',
                    'online_engine': 'Google Translate TTS (Filipino, unofficial endpoint)'},
            'voices': voices}

def _wav_metrics(path):
    with wave.open(str(path), 'rb') as stream:
        rate, channels, width, frames = stream.getframerate(), stream.getnchannels(), stream.getsampwidth(), stream.getnframes()
        if width != 2 or not rate or not frames:
            raise ValueError('Âm thanh đầu ra không phải PCM 16 bit hợp lệ.')
        square = 0
        count = 0
        peak = 0
        while data := stream.readframes(65536):
            samples = array.array('h', data)
            if sys.byteorder != 'little':
                samples.byteswap()
            square += sum(sample * sample for sample in samples)
            count += len(samples)
            peak = max(peak, max((abs(sample) for sample in samples), default=0))
    rms = math.sqrt(square / count) / 32768 if count else 0
    return {'duration_seconds': frames / rate, 'sample_rate': rate, 'channels': channels,
            'pcm_bits': width * 8, 'peak_amplitude': peak / 32768,
            'rms_dbfs': round(20 * math.log10(rms), 2) if rms > 0 else -120.0}

def _srt_time(seconds):
    ms = max(0, round(seconds * 1000))
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'

def _srt_segments(text, duration):
    pattern = re.compile(r'(\d{2}:\d{2}:\d{2}[,.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[,.]\d{3})\s*\n(.*?)(?=\n\s*\n|\Z)', re.S)
    def seconds(value):
        h, m, s, ms = re.split(r'[:,.]', value)
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000
    result = []
    for match in pattern.finditer(text.replace('\r\n', '\n')):
        cleaned = re.sub(r'\s+', ' ', match[3]).strip()
        if not cleaned or cleaned in ('[BLANK_AUDIO]', '[MUSIC]', '[Music]', '(music)'):
            continue
        start, end = max(0.0, seconds(match[1])), min(duration, seconds(match[2]))
        if end > start:
            result.append({'start': round(start, 3), 'end': round(end, 3), 'text': cleaned})
    return result


def _audible_segments(path, segments, cancel=None):
    """Discard only segments wholly over near-silence in the untouched audio.

    Whisper can invent an outro in a padded silent tail. The 20 ms margin
    tolerates estimated timestamps; audible words are never rewritten here.
    This is an acoustic rejection check, not a semantic confidence score.
    """
    kept, discarded = [], []
    with wave.open(str(path), 'rb') as stream:
        rate, channels, width, frames = stream.getframerate(), stream.getnchannels(), stream.getsampwidth(), stream.getnframes()
        if width != 2 or channels != 1:
            raise ValueError('Kiểm tra lời nhận dạng cần âm thanh PCM16 mono.')
        for segment in segments:
            _cancel(cancel)
            start = max(0, int((segment['start'] - .02) * rate))
            end = min(frames, math.ceil((segment['end'] + .02) * rate))
            stream.setpos(min(start, frames))
            remaining, square, count, peak = max(0, end - start), 0, 0, 0
            while remaining:
                _cancel(cancel)
                data = stream.readframes(min(65536, remaining))
                if not data:
                    break
                samples = array.array('h', data)
                if sys.byteorder != 'little':
                    samples.byteswap()
                count += len(samples)
                remaining -= len(samples)
                square += sum(sample * sample for sample in samples)
                peak = max(peak, max((abs(sample) for sample in samples), default=0))
            rms = math.sqrt(square / count) / 32768 if count else 0.
            rms_dbfs = 20 * math.log10(rms) if rms > 0 else -120.
            if peak <= 1 or rms_dbfs < -75:
                discarded.append({**segment, 'reason': 'Không có tiếng rõ trong khoảng thời gian nguồn tương ứng',
                                  'raw_rms_dbfs': round(rms_dbfs, 2), 'raw_peak_amplitude': peak / 32768,
                                  'margin_seconds': .02})
            else:
                kept.append(segment)
    return kept, discarded


def _noise_analysis(path, cancel=None):
    """Reject only stationary broadband noise; never score word correctness.

    Stream 20 ms envelopes for the entire clip, with one small FFT per chunk.
    This bounds memory/CPU and avoids treating an initial noisy intro as the
    whole recording. Tonal music and nonstationary sounds are not certified.
    """
    import numpy as np
    envelopes, flatness = [], []
    with wave.open(str(path), 'rb') as stream:
        rate = stream.getframerate()
        frame_size = max(1, rate // 50)
        tail = np.empty(0, dtype=np.float64)
        window = np.hanning(1024)
        while data := stream.readframes(65536):
            _cancel(cancel)
            samples = np.frombuffer(data, dtype='<i2').astype(np.float64) / 32768.
            samples = np.concatenate((tail, samples))
            count = samples.size // frame_size
            if count:
                framed = samples[:count * frame_size].reshape(count, frame_size)
                envelopes.extend(np.sqrt(np.mean(framed * framed, axis=1)).tolist())
            tail = samples[count * frame_size:]
            if samples.size >= 1024:
                excerpt = samples[:1024] - float(np.mean(samples[:1024]))
                power = np.abs(np.fft.rfft(excerpt * window)) ** 2
                if float(np.mean(power)) > 1e-18:
                    flatness.append(float(np.exp(np.mean(np.log(np.maximum(power, 1e-20)))) / np.mean(power)))
    if not envelopes:
        return {'stationary_broadband_noise': False, 'sampled_spectra': len(flatness)}
    median = float(np.median(envelopes))
    p05, p95 = (float(x) for x in np.percentile(envelopes, [5, 95]))
    maximum_ratio = max(envelopes) / max(1e-12, median)
    spread = p95 / max(1e-12, p05)
    spectral = float(np.median(flatness)) if flatness else 0.
    rejected = len(envelopes) >= 30 and bool(flatness) and spectral > .45 and maximum_ratio < 1.8 and spread < 1.6
    return {'stationary_broadband_noise': bool(rejected), 'spectral_flatness_median': round(spectral, 6),
            'envelope_max_over_median': round(maximum_ratio, 6), 'envelope_p95_over_p05': round(spread, 6),
            'envelope_frames': len(envelopes), 'sampled_spectra': len(flatness)}

def transcribe_video(path, output_dir, options=None, progress=None, cancel=None):
    """Extract a draft in the source language; never replace words automatically."""
    _cancel(cancel)
    options = options or {}
    language = str(options.get('language', 'vi'))
    if language not in ('vi', 'en', 'tl', 'auto'):
        raise ValueError('Ngôn ngữ nhận lời hỗ trợ: vi, en, tl hoặc auto.')
    profile = str(options.get('profile', 'accurate'))
    if profile not in ('accurate', 'fast'):
        raise ValueError('Chế độ nhận lời phải là accurate hoặc fast.')
    preprocess = options.get('preprocess', True)
    if not isinstance(preprocess, bool):
        raise ValueError('Tùy chọn tăng âm/lọc nhiễu phải là bật hoặc tắt.')
    status = speech_status()
    selected = next((p for p in status['asr']['profiles'] if p['id'] == profile), None)
    if not selected or not selected['available']:
        raise FileNotFoundError('Thiếu mô hình nhận lời ' + profile + '. Giữ thư mục speech_runtime/models đầy đủ cạnh ứng dụng; có thể chủ động chọn chế độ Nhanh nếu chỉ có base.')
    source = _source(path)
    started = time.monotonic()
    before = _sha(source, cancel)
    info = json.loads(run_command(['ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', source], cancel=cancel, timeout=30))
    if not any(stream.get('codec_type') == 'audio' for stream in info.get('streams', [])):
        raise ValueError('Tệp không có âm thanh để nhận lời.')
    duration = float(info.get('format', {}).get('duration', 0))
    if not math.isfinite(duration) or not 0 < duration <= 1800:
        raise ValueError('Nhận lời hỗ trợ tệp dài tối đa 30 phút.')
    output_root = Path(output_dir).expanduser().resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix='asr_', dir=output_root))
    audio = folder / 'audio.wav'
    raw_audio = folder / 'source_audio.wav'
    raw = folder / 'recognition.srt'
    committed = False
    _tell(progress, 5, 'Đang trích âm thanh để nhận lời trên máy...')
    try:
        run_command(['ffmpeg', '-hide_banner', '-nostdin', '-v', 'error', '-i', source,
                     '-map', '0:a:0', '-vn', '-ar', '16000', '-ac', '1', '-c:a', 'pcm_s16le',
                     '-y', raw_audio], cancel=cancel, timeout=300)
        original_audio = _wav_metrics(raw_audio)
        noise_analysis = _noise_analysis(raw_audio, cancel)
        # Inspect the untouched extraction before amplifying anything. This is a
        # silence gate only, never a certificate that audible words are correct.
        silent = original_audio['rms_dbfs'] < -75 or original_audio['peak_amplitude'] <= 1 / 32768
        noise_only = noise_analysis['stationary_broadband_noise']
        gain_db = min(24., max(0., -22. - original_audio['rms_dbfs'])) if preprocess and not silent else 0.
        audio_filter = ''
        if preprocess and not silent:
            audio_filter = (f'highpass=f=70,lowpass=f=7600,afftdn=nr=6:nf=-55:tn=1,'
                            f'volume={gain_db:.3f}dB,dynaudnorm=f=250:g=15:p=0.90:m=2:r=0.126:n=1,'
                            'alimiter=limit=0.95:level=0:latency=1')
            _tell(progress, 9, 'Đang tăng tiếng nhỏ, cân âm và giảm nhiễu nhẹ...')
            run_command(['ffmpeg', '-hide_banner', '-nostdin', '-v', 'error', '-i', raw_audio,
                         '-af', audio_filter, '-ar', '16000', '-ac', '1', '-c:a', 'pcm_s16le',
                         '-y', audio], cancel=cancel, timeout=max(120, duration * 2))
        else:
            # A second named artifact keeps A/B links stable even in raw mode.
            import shutil
            shutil.copyfile(raw_audio, audio)
        audio_metrics = _wav_metrics(audio)
        preprocessing = {'enabled': preprocess, 'filter': audio_filter, 'gain_db': round(gain_db, 3),
                         'raw_audio': original_audio, 'processed_audio': audio_metrics,
                         'raw_path': str(raw_audio), 'processed_path': str(audio),
                         'silence_skipped': silent, 'noise_only_skipped': noise_only,
                         'noise_analysis': noise_analysis}
        segments = []
        if not silent and not noise_only:
            _tell(progress, 15, 'Đang nhận lời offline; hãy kiểm tra lại bản nháp khi xong...')
            settings = status['asr']
            # Relative destinations avoid FFmpeg filter escaping of Unicode paths.
            filter_text = (f"whisper=model='{_filter_path(selected['model'])}':language={language}"
                           ':translate=0:queue=20:use_gpu=0:destination=recognition.srt:format=srt')
            if settings['vad_model']:
                filter_text += f":vad_model='{_filter_path(settings['vad_model'])}':vad_threshold=0.6:vad_min_speech_duration=0.2:vad_min_silence_duration=0.5"
            run_command(['ffmpeg', '-hide_banner', '-nostdin', '-filter_threads', '4',
                         '-i', 'audio.wav', '-af', filter_text, '-f', 'null', '-'],
                        cwd=str(folder), cancel=cancel, duration=duration,
                        progress=lambda percent, message: _tell(progress, 15 + percent * .75, 'Đang nhận lời offline...'),
                        timeout=max(300, duration * 15), log_path=folder / 'recognition.log')
            if raw.exists():
                segments = _srt_segments(raw.read_text(encoding='utf-8', errors='replace'), duration)
        segments, discarded_segments = _audible_segments(raw_audio, segments, cancel)
        _cancel(cancel)
        transcript = '\n'.join(segment['text'] for segment in segments)
        transcript_path = folder / 'transcript.txt'
        srt_path = folder / 'transcript.srt'
        after = _sha(source, cancel)
        if before != after:
            raise RuntimeError('Tệp nguồn đã thay đổi trong lúc nhận lời. Hãy chạy lại.')
        transcript_path.write_text(transcript, encoding='utf-8')
        srt_path.write_text('\n\n'.join(f"{index}\n{_srt_time(segment['start'])} --> {_srt_time(segment['end'])}\n{segment['text']}" for index, segment in enumerate(segments, 1)) + ('\n' if segments else ''), encoding='utf-8-sig')
        result = {'kind': 'transcription', 'source': str(source), 'output': str(transcript_path),
                  'transcript': transcript, 'segments': segments, 'srt_path': str(srt_path),
                  'raw_audio_path': str(raw_audio), 'processed_audio_path': str(audio),
                  'summary': {'Kết quả': 'Bản nháp cần đọc và sửa lại trước khi tạo giọng' if transcript else 'Chưa nhận được lời nói rõ; hãy nhập hoặc sửa kịch bản thủ công',
                              'Số đoạn': len(segments), 'Ngôn ngữ': language,
                              'Mô hình': selected['name'], 'Tăng âm/lọc nhiễu': preprocess,
                              'Xử lý': 'Offline trên CPU', 'Tệp nguồn': 'Giữ nguyên (SHA-256 đã kiểm tra)'},
                  'metrics': {'engine': status['asr']['engine'], 'language': language,
                              'profile': profile, 'model_path': selected['model'], 'model_name': selected['name'],
                              'review_required': True, 'confidence': None, 'silence_skipped': silent,
                              'noise_only_skipped': noise_only,
                              'silent_segments_dropped': len(discarded_segments),
                              'discarded_segments': discarded_segments,
                              'audio': audio_metrics, 'original_audio': original_audio, 'preprocessing': preprocessing,
                              'source_sha256_before': before, 'source_sha256_after': after,
                              'elapsed_seconds': round(time.monotonic() - started, 3),
                              'limitations': 'Tăng âm/lọc nhiễu và mô hình lớn hơn không bảo đảm đúng mọi từ, tên riêng hoặc con số. Không tự sửa nghĩa. Mốc thời gian là ước lượng. Chưa được người dùng duyệt.'},
                  'artifacts': [str(transcript_path), str(srt_path), str(raw_audio), str(audio)]}
        raw.unlink(missing_ok=True)
        _tell(progress, 97, 'Đang lưu bản nháp và báo cáo...')
        result = _report(folder, result, 'Bản nháp nhận lời offline')
        _cancel(cancel)
        # Commit point: outputs and reports are complete; no more cancellation.
        committed = True
        return result
    finally:
        if not committed:
            for name in ('transcript.txt', 'transcript.srt', 'report.json', 'report.html', 'source_audio.wav', 'audio.wav'):
                (folder / name).unlink(missing_ok=True)
        raw.unlink(missing_ok=True)

def synthesize_voice(text, output_dir, options=None, progress=None, cancel=None):
    """Create standard Vietnamese narration from user-reviewed UTF-8 text."""
    _cancel(cancel)
    options = options or {}
    if options.get('voice_id') == 'google_tl':
        from google_audio import synthesize_google
        return synthesize_google(text, output_dir, options=options, progress=progress, cancel=cancel)
    text = str(text).strip()
    if not text or not any(char.isalnum() for char in text):
        raise ValueError('Nhập hoặc nhận lời rồi kiểm tra kịch bản trước khi tạo giọng.')
    if len(text) > 20000:
        raise ValueError('Kịch bản tối đa 20.000 ký tự. Hãy chia thành các phần ngắn hơn.')
    speed = float(options.get('speed', 1.0))
    if not math.isfinite(speed) or not .75 <= speed <= 1.35:
        raise ValueError('Tốc độ giọng đọc phải từ 0,75 đến 1,35.')
    voice_id = options.get('voice_id') or VOICE_ID
    status = speech_status()
    if not status['tts']['available']:
        raise FileNotFoundError('Thiếu bộ giọng đọc offline. Giữ thư mục speech_runtime cạnh ứng dụng.')
    voice = next((voice for voice in status['voices'] if voice['id'] == voice_id), None)
    if voice is None:
        raise ValueError('Giọng đọc đã chọn không có trong bộ offline.')
    folder = _workspace(output_dir, 'voice', 'tieng_viet')
    script = folder / 'script.txt'
    script.write_text(text, encoding='utf-8')
    partial, output = folder / 'voice.partial.wav', folder / 'voice.wav'
    committed = False
    started = time.monotonic()
    _tell(progress, 10, 'Đang tạo giọng AI tiếng Việt trên máy...')
    try:
        command = _helper(_runtime()) + ['--model', voice['model'], '--config', voice['config'],
                                       '--text-file', str(script), '--output', str(partial), '--speed', str(speed)]
        run_command(command, cancel=cancel, timeout=max(120, len(text) * .25), log_path=folder / 'voice.log')
        _cancel(cancel)
        audio = _wav_metrics(partial)
        if audio['rms_dbfs'] < -60 or audio['duration_seconds'] < .05:
            raise RuntimeError('Bộ giọng đọc chưa tạo được âm thanh rõ. Kiểm tra lại kịch bản.')
        digest = _sha(partial, cancel)
        partial.replace(output)
        result = {'kind': 'voice', 'source': str(script), 'output': str(output), 'voice_path': str(output),
                  'summary': {'Kết quả': 'Đã tạo WAV giọng AI tiếng Việt - nghe lại trước khi ghép video',
                              'Giọng': voice['name'], 'Tốc độ': speed,
                              'Thời lượng (giây)': round(audio['duration_seconds'], 3), 'Xử lý': 'Offline trên CPU'},
                  'metrics': {'engine': status['tts']['engine'], 'voice_id': voice_id, 'speed': speed,
                              'characters': len(text), 'audio': audio, 'output_sha256': digest,
                              'elapsed_seconds': round(time.monotonic() - started, 3),
                              'voice_model_license': 'Model card: VAIS1000 dataset, CC BY 4.0',
                              'attribution': 'VAIS1000 Vietnamese speech synthesis corpus / rhasspy piper-voices, vi_VN-vais1000-medium. Piper 1.9.0, GPL-3.0. Model card and notices are included in speech_runtime/licenses.',
                              'limitations': 'Giọng tiêu chuẩn tổng hợp; không sao chép giọng người trong tệp nguồn. Cách phát âm và thời lượng có thể khác lời gốc.'},
                  'artifacts': [str(output), str(script)]}
        _tell(progress, 97, 'Đang lưu giọng đọc và báo cáo...')
        result = _report(folder, result, 'Giọng AI tiếng Việt offline')
        _cancel(cancel)
        # Commit point: outputs and reports are complete; no more cancellation.
        committed = True
        return result
    finally:
        if not committed:
            for name in ('voice.wav', 'report.json', 'report.html'):
                (folder / name).unlink(missing_ok=True)
        partial.unlink(missing_ok=True)
