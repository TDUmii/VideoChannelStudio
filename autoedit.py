"""Prepare local full-quality drafts. Publishing is a separate reviewed byte copy."""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
import shutil
import tempfile
import time
import unicodedata
import wave

import numpy as np

import engine
import speech


def _script_warning(text, asr=None, market='vn'):
    """A conservative reject filter, never a claim that accepted words are correct."""
    if asr and asr.get('metrics', {}).get('noise_only_skipped'):
        return 'Chỉ phát hiện nhiễu nền đều, chưa có lời nói rõ. Giữ tiếng nguồn; không tạo giọng từ nhiễu.'
    words = re.findall(r"[^\W\d_]+", text.casefold(), re.UNICODE)
    if not words:
        return 'Chưa nhận được lời nói rõ. Giữ toàn bộ tiếng nguồn.'
    if len(text) > 5000:
        return 'Bản chép lời vượt 5.000 ký tự. Giữ tiếng nguồn; hãy chia hoặc sửa kịch bản.'
    letters = [c for c in text if c.isalpha()]
    if market == 'vn' and any('LATIN' not in unicodedata.name(c, '') for c in letters):
        return 'Lời nhận được có chữ ngoài bộ giọng tiếng Việt. Giữ tiếng nguồn, không tự dịch nội dung.'
    if len(words) > 12 and len(set(words)) / len(words) < .25:
        return 'Bản chép lời lặp nhiều, chưa đủ tin cậy. Giữ tiếng nguồn.'
    if asr is not None:
        metrics = asr.get('metrics', {})
        if metrics.get('silence_skipped'):
            return 'Nguồn im lặng hoặc không có lời rõ. Không tự tạo thêm lời đọc.'
        if metrics.get('audio', {}).get('rms_dbfs', -120) < -45:
            return 'Âm thanh sau xử lý vẫn quá nhỏ. Giữ tiếng nguồn và bản chép lời để bạn kiểm tra.'
        common = {'và', 'là', 'của', 'cho', 'một', 'đây', 'xin', 'chào', 'các', 'bạn', 'được', 'có',
                  'không', 'trên', 'để', 'tôi', 'với', 'này', 'giọng', 'tiếng', 'việt', 'máy', 'tính'}
        if market == 'vn' and (len(words) < 2 or not common.intersection(words)):
            return 'Chưa xác nhận được lời tiếng Việt phù hợp với bộ giọng. Giữ tiếng nguồn, không tự đoán hoặc dịch.'
        span = sum(max(0., float(s.get('end', 0)) - float(s.get('start', 0))) for s in asr.get('segments', []))
        if span <= 0 or len(text) / span > 60:
            return 'Lời nhận được và thời gian nói chưa hợp lý. Giữ tiếng nguồn.'
    return ''


def _background(path, seed, cancel=None):
    """Eight-second original soft chord bed; no samples or network resources."""
    rate, seconds = 22050, 8
    chords = [(261.63, 329.63, 392., 493.88), (220., 261.63, 329.63, 392.),
              (174.61, 220., 261.63, 329.63), (196., 246.94, 293.66, 329.63)]
    rotation = int(seed[:4], 16) % 4
    with wave.open(str(path), 'wb') as out:
        out.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
        for chord_index in range(4):
            engine._cancel(cancel)
            t = np.arange(rate * 2, dtype=np.float64) / rate
            envelope = np.sin(np.pi * t / 2) ** 2
            samples = np.zeros(t.size, dtype=np.float64)
            for hz in chords[(rotation + chord_index) % 4]:
                samples += np.sin(2 * np.pi * hz * t) + .15 * np.sin(4 * np.pi * hz * t)
            samples *= envelope * (.23 / 4.6)
            out.writeframes(np.rint(np.clip(samples, -1, 1) * 32767).astype('<i2').tobytes())
    return {'kind': 'original_procedural_chord_bed', 'sample_rate': rate, 'duration': seconds,
            'seed': seed[:4], 'sha256': engine._sha(path, cancel),
            'description': 'Hợp âm tổng hợp cục bộ, không dùng bản thu hoặc nhạc tải từ mạng.'}


def prepare_preview(path, staging_dir, options=None, progress=None, cancel=None):
    """Make one independent draft; content must be checked before final export.

    Quiet/unsupported/unclear speech keeps its original track. Accepted ASR is
    still an unreviewed draft and never proves semantic fidelity.
    """
    engine._cancel(cancel)
    options = dict(options or {})
    use_ai = options.get('use_ai', True)
    if not isinstance(use_ai, bool):
        raise ValueError('Tùy chọn dùng giọng AI phải là bật hoặc tắt.')
    asr_profile = options.get('asr_profile', 'accurate')
    preprocess = options.get('preprocess', True)
    market = options.get('market', 'vn')
    language = options.get('language', 'auto' if market == 'ph' else 'vi')
    duration_policy = options.get('duration_policy', 'extend' if market == 'ph' else 'keep')
    if market not in ('ph', 'vn') or duration_policy not in ('extend', 'keep') or asr_profile not in ('accurate', 'fast') or not isinstance(preprocess, bool) or language not in ('vi', 'en', 'tl', 'auto'):
        raise ValueError('Thiết lập nhận lời không hợp lệ.')
    gain = float(options.get('background_gain', .12))
    if not math.isfinite(gain) or not 0 <= gain <= .5:
        raise ValueError('Âm lượng nền tự động phải từ 0 đến 0,5.')
    override = options.get('transcript_override') if 'transcript_override' in options else None
    if override is not None and (not isinstance(override, str) or len(override) > 5000):
        raise ValueError('Kịch bản sửa phải là văn bản, tối đa 5.000 ký tự.')
    source_override = options.get('source_transcript_override')
    if source_override is not None and (not isinstance(source_override, str) or len(source_override) > 5000):
        raise ValueError('Lời nguồn sửa phải là văn bản, tối đa 5.000 ký tự.')
    source = engine._source(path)
    before = engine._sha(source, cancel)
    info = engine.probe(source, cancel)
    duration = engine._duration(info)
    if not .04 <= duration <= 1800:
        raise ValueError('Dựng tự động hỗ trợ video từ 0,04 giây đến 30 phút.')
    # Reject unsupported HDR before spending time on speech work.
    if engine._is_hdr(engine._video(info)):
        raise ValueError('Video HDR chưa hỗ trợ dựng tự động; cần chuyển SDR có kiểm soát trước.')
    root = Path(staging_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    # Speech/render create their own descriptive subfolders. Keep this parent
    # short so ordinary Windows MAX_PATH/cwd limits still allow long source names.
    folder = Path(tempfile.mkdtemp(prefix='auto_', dir=root)).resolve()
    committed = False
    started = time.monotonic()
    warnings, transcript, asr = [], '', None
    source_transcript, translation_result = '', None
    source_language, target_language = language, 'tl' if market == 'ph' else 'vi'
    tts_provider = translation_provider = ''
    extension = 0.
    render_duration = duration
    script_origin = 'none'
    voice_path, voice_result, narration_mode = '', None, 'original'
    try:
        engine._tell(progress, 2, 'Đang kiểm tra nguồn và chuẩn bị bản xem trước...')
        if override is not None:
            transcript, script_origin = override.strip(), 'manual'
            source_transcript = source_override or (transcript if market == 'vn' else '')
            if market == 'ph':
                translation_provider = 'manual_target_edit'
        elif source_override is not None:
            source_transcript, script_origin = source_override.strip(), 'manual_source'
        elif use_ai and engine._audio(info):
            try:
                asr = speech.transcribe_video(source, folder, {'language': language, 'profile': asr_profile, 'preprocess': preprocess},
                    progress=lambda p, m: engine._tell(progress, 3 + p * .27, m), cancel=cancel)
                source_transcript, script_origin = asr.get('transcript', '').strip(), 'asr'
                dropped = asr.get('metrics', {}).get('silent_segments_dropped', 0)
                if dropped:
                    warnings.append(f'Đã loại {dropped} đoạn nhận lời nằm trong khoảng nguồn im lặng. Kiểm tra bản nháp còn lại trước khi dùng giọng AI.')
                if asr.get('metrics', {}).get('preprocessing', {}).get('enabled'):
                    warnings.append('Đã cân âm và lọc nhiễu trước khi nhận lời. Kết quả vẫn cần kiểm tra tên riêng, con số và nội dung.')
            except (FileNotFoundError, RuntimeError, ValueError) as exc:
                warnings.append('Chưa nhận lời được; giữ tiếng nguồn. ' + str(exc).splitlines()[0][:250])
        elif not engine._audio(info):
            warnings.append('Video không có tiếng nguồn. Chỉ thêm nền, không tự bịa lời đọc.')

        if use_ai and (override is not None or source_override is not None or asr is not None):
            reason = _script_warning(transcript if override is not None else source_transcript, asr if script_origin == 'asr' else None, market)
            if reason:
                warnings.append(reason)
            else:
                try:
                    if override is None:
                        if market == 'ph':
                            from google_audio import translate_text
                            translation_result = translate_text(source_transcript, target='tl', source=language,
                                progress=lambda p, m: engine._tell(progress, 30 + p * .08, m), cancel=cancel)
                            transcript = translation_result['text']
                            source_language = translation_result['source_language']
                            translation_provider = translation_result['provider']
                            warnings.extend(translation_result.get('warnings', []))
                        else:
                            transcript = source_transcript
                    voice_result = speech.synthesize_voice(transcript, folder,
                        {'voice_id': 'google_tl' if market == 'ph' else (options.get('voice_id') or speech.VOICE_ID), 'speed': 1.0},
                        progress=lambda p, m: engine._tell(progress, 31 + p * .19, m), cancel=cancel)
                    voice_duration = voice_result['metrics']['audio']['duration_seconds']
                    if market == 'ph' and duration_policy == 'extend' and voice_duration > duration * 1.35:
                        wanted = voice_duration / 1.2
                        if wanted <= min(duration * 2, duration + 30, 1800):
                            extension = max(0., wanted - duration)
                            render_duration = duration + extension
                            warnings.append(f'Đọc đủ lời Filipino: nối dài khung cuối {extension:.2f} giây, tổng {render_duration:.2f} giây; giữ nguyên thứ tự cảnh nguồn.')
                    if voice_duration > render_duration * 1.35:
                        warnings.append('Lời AI dài quá mức căn tự nhiên; giữ tiếng nguồn để không cắt mất lời. Sửa ngắn kịch bản rồi dựng lại.')
                    else:
                        voice_path = voice_result['output']
                        narration_mode = 'ai'
                        tts_provider = 'google_translate_tts' if market == 'ph' else 'piper'
                        warnings.append('Lời AI chưa được duyệt. Xem, nghe và đối chiếu kịch bản với nguồn trước khi xuất.')
                        warnings.append('Giọng mới đọc liên tục từ đầu video, chưa đồng bộ môi hoặc từng câu theo thời điểm gốc.')
                except (FileNotFoundError, RuntimeError, ValueError) as exc:
                    warnings.append('Chưa tạo được giọng phù hợp; giữ tiếng nguồn. ' + str(exc).splitlines()[0][:250])

        if market == 'ph':
            warnings.append('Thị trường Philippines: kiểm tra bản dịch và giọng Filipino trước khi xuất; dịch/tạo giọng gửi văn bản tới Google, không gửi video hoặc âm thanh nguồn.')
            if narration_mode != 'ai':
                warnings.append('Chưa tạo được giọng Filipino cho bản này; tiếng nguồn còn được giữ, không xem là bản Philippines đã hoàn tất.')
        engine._cancel(cancel)
        transcript_path = folder / 'transcript.txt'
        transcript_path.write_text(transcript, encoding='utf-8')
        source_text_path = folder / 'source_transcript.txt'
        source_text_path.write_text(source_transcript, encoding='utf-8')
        background = folder / 'background.wav'
        background_info = _background(background, before, cancel)
        # Keep the bed below an uncertain/quiet original track.
        effective_gain = min(gain, .025) if narration_mode == 'original' and engine._audio(info) else gain
        recipe = {'layout': 'blur_background', 'quality': 'high', 'resolution': 'keep', 'fps': 'keep',
                  'speed': 1., 'volume': 1., 'fit': 'pad', 'mute': False,
                  'title': '', 'caption': '', 'strip_encoder_sei': True,
                  'voice_path': voice_path, 'voice_gain': 1., 'duck_original': True,
                  'voice_fit': 'fit' if voice_path and voice_result['metrics']['audio']['duration_seconds'] > render_duration + .1 else 'pad',
                  'extend_last_frame': extension,
                  'source_audio_gain': 0. if voice_path else 1.,
                  'audio_mix': [{'path': str(background), 'gain': effective_gain, 'start': 0., 'loop': True,
                                 'fade_in': min(.5, duration / 4), 'fade_out': min(.8, duration / 3)}]}
        engine._tell(progress, 52, 'Đang dựng toàn bộ video để xem trước...')
        rendered = engine.render_video([{'path': str(source), 'start': 0, 'end': None}], folder, recipe,
            progress=lambda p, m: engine._tell(progress, 52 + p * .43, m), cancel=cancel)
        if engine._sha(source, cancel) != before:
            raise RuntimeError('Nguồn thay đổi trong lúc dựng. Bản xem trước chưa được chấp nhận.')
        engine._cancel(cancel)
        preview = folder / 'preview.mp4'
        Path(rendered['output']).rename(preview)
        # The complete render evidence is embedded below; avoid stale links after
        # moving the approved-media candidate next to its final draft report.
        for report_name in ('report_json', 'report_html'):
            Path(rendered[report_name]).unlink(missing_ok=True)
        rendered['metrics']['output_probe']['format']['filename'] = str(preview)
        draft = {'source': str(source), 'source_sha256': before, 'output_sha256': rendered['metrics']['output_sha256'],
                 'preview_path': str(preview), 'duration': render_duration, 'transcript': transcript,
                 'market': market, 'source_transcript': source_transcript,
                 'source_language': source_language, 'target_language': target_language,
                 'tts_provider': tts_provider, 'translation_provider': translation_provider,
                 'translation_metrics': translation_result.get('metrics', {}) if translation_result else {'network_used': False, 'review_required': market == 'ph'},
                 'translation_review_required': market == 'ph',
                 'source_duration': duration, 'output_duration': render_duration, 'extension_seconds': extension,
                 'duration_policy': duration_policy,
                 'script_origin': script_origin, 'narration_mode': narration_mode, 'voice_path': voice_path,
                 'warnings': warnings, 'content_review_required': narration_mode == 'ai' or market == 'ph',
                 'recipe': recipe, 'background': background_info,
                 'asr_metrics': asr.get('metrics', {}) if asr else {},
                 'asr_profile': asr_profile, 'preprocess': preprocess, 'language': language,
                 'voice_metrics': voice_result.get('metrics', {}) if voice_result else {},
                 'status': 'preview_ready', 'approved': False}
        result = {'kind': 'auto_preview', 'source': str(source), 'output': str(preview), 'draft': draft,
                  'summary': {'Kết quả': 'Bản xem trước, chưa xuất chính thức', 'Lời đọc': 'Giọng AI cần kiểm tra' if voice_path else 'Giữ tiếng nguồn',
                              'Bố cục': 'Giữ đủ hình trên nền mờ', 'Nhạc nền': 'Hợp âm tổng hợp cục bộ, mức nhỏ',
                              'Thời lượng giây': round(render_duration, 3), 'Thời lượng nguồn giây': round(duration, 3),
                              'Nối khung cuối giây': round(extension, 3), 'Thị trường': market.upper(), 'Nguồn': 'Giữ nguyên SHA-256',
                              'Cần chú ý': '\n'.join(warnings) or 'Xem lại trước khi xuất'},
                  'metrics': {'source_unchanged': True, 'source_sha256': before,
                              'output_sha256': draft['output_sha256'], 'render': rendered['metrics'],
                              'background': background_info, 'narration_mode': narration_mode,
                 'content_review_required': narration_mode == 'ai' or market == 'ph',
                              'elapsed_seconds': round(time.monotonic() - started, 3),
                              'limitations': ['ASR không chứng minh lời đúng. Người dùng cần kiểm tra nội dung bản xem trước.',
                                              'Giữ thứ tự và thời lượng hình ảnh; không đồng bộ môi khi thay giọng.']},
                  'artifacts': [str(preview), str(transcript_path), str(source_text_path), str(background)]}
        engine._tell(progress, 97, 'Đang lưu bản xem trước và thông tin kiểm tra...')
        result = engine._report(folder, result, 'Bản xem trước tự động - chưa xuất chính thức')
        engine._cancel(cancel)
        committed = True
        return result
    finally:
        if not committed:
            resolved = folder.resolve()
            if resolved != root and resolved.is_relative_to(root):
                shutil.rmtree(resolved)
