"""Optional Google Translate text services for reviewed Philippines narration.

These public endpoints are not Google Cloud APIs and provide no availability
guarantee. Only submitted text is sent; video and source audio stay local.
"""
from __future__ import annotations

from collections import Counter
import email.utils
import json
import math
from pathlib import Path
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

from engine import _cancel, _report, _sha, _tell, run_command
from speech import _wav_metrics

TRANSLATION_URL = 'https://translate.googleapis.com/translate_a/single'
VOICE_URL = 'https://translate.google.com/translate_tts'
TRANSLATION_PROVIDER = 'Google Translate public endpoint (unofficial client)'
VOICE_PROVIDER = 'Google Translate TTS public endpoint (unofficial client)'
VOICE_ID = 'google_tl'
GOOGLE_VOICE_ID = VOICE_ID
VOICE_NAME = 'Filipino / Tagalog - Google online'
MAX_CHARACTERS = 5000
REQUEST_TIMEOUT = 12
MAX_ATTEMPTS = 2


class GoogleAudioError(RuntimeError):
    """Clear recoverable failure, without URLs containing the submitted text."""


def _text(value):
    if not isinstance(value, str):
        raise ValueError('Nội dung dịch/đọc phải là văn bản.')
    value = value.replace('\r\n', '\n').replace('\r', '\n').strip()
    if not value or len(value) > MAX_CHARACTERS or not any(c.isalnum() for c in value):
        raise ValueError('Nhập văn bản có nội dung, từ 1 đến 5.000 ký tự.')
    if any(ord(c) < 32 and c not in '\n\t' for c in value):
        raise ValueError('Văn bản chứa ký tự điều khiển không hợp lệ.')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError as exc:
        raise ValueError('Văn bản Unicode không hợp lệ.') from exc
    return value


def _language(value, *, source=False):
    value = {'fil': 'tl', 'fil-PH': 'tl', 'tl-PH': 'tl'}.get(value, value)
    if value not in (('auto', 'vi', 'en', 'tl') if source else ('vi', 'en', 'tl')):
        raise ValueError('Ngôn ngữ hỗ trợ: Filipino/Tagalog, tiếng Anh hoặc tiếng Việt.')
    return value


def _chunks(text, limit):
    """Split on text boundaries; concatenation retains every non-space symbol."""
    result = []
    remaining = text.strip()
    while remaining:
        if len(remaining) <= limit:
            result.append(remaining)
            break
        candidate = remaining[:limit + 1]
        boundaries = [candidate.rfind(mark) for mark in ('\n', '. ', '! ', '? ', '; ', ', ', ' ')]
        split = max(boundaries)
        if split < limit // 3:
            split = limit
        elif candidate[split:split + 1] in '.!?;,':
            split += 1
        result.append(remaining[:split].strip())
        remaining = remaining[split:].strip()
    return result


def _wait(seconds, cancel):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        _cancel(cancel)
        time.sleep(min(.1, max(0, until - time.monotonic())))


def _retry_delay(headers):
    value = headers.get('Retry-After', '') if headers else ''
    try:
        seconds = float(value)
    except (ValueError, TypeError):
        try:
            seconds = email.utils.parsedate_to_datetime(value).timestamp() - time.time()
        except (ValueError, TypeError, OverflowError):
            seconds = 1.
    return max(0., seconds) if math.isfinite(seconds) else 60.


def _request(url, params, *, accept, max_bytes, cancel=None):
    """Two bounded attempts; never work around access blocks or CAPTCHA."""
    query = urllib.parse.urlencode(params)
    for attempt in range(MAX_ATTEMPTS):
        _cancel(cancel)
        request = urllib.request.Request(url + '?' + query, headers={
            'User-Agent': 'VideoChannelStudio/1.6 (+https://github.com/TDUmii/VideoChannelStudio)',
            'Accept': accept,
        })
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
                mime = response.headers.get_content_type()
                payload = bytearray()
                while chunk := response.read(65536):
                    _cancel(cancel)
                    payload.extend(chunk)
                    if len(payload) > max_bytes:
                        raise GoogleAudioError('Phản hồi Google vượt giới hạn cho phép.')
                _cancel(cancel)
                if not payload:
                    raise GoogleAudioError('Google trả về kết quả rỗng. Thử lại sau.')
                return bytes(payload), mime, attempt + 1
        except urllib.error.HTTPError as exc:
            status = exc.code
            delay = _retry_delay(exc.headers)
            exc.close()
            if status in (401, 403):
                raise GoogleAudioError('Google từ chối truy cập. Không thử vượt chặn; hãy thử lại sau hoặc giữ tiếng nguồn.') from None
            if status == 429 or 500 <= status <= 599:
                if attempt + 1 < MAX_ATTEMPTS and delay <= 10:
                    _wait(max(.5, delay), cancel)
                    continue
                raise GoogleAudioError('Google đang giới hạn hoặc chưa sẵn sàng. Dừng yêu cầu và thử lại sau.') from None
            raise GoogleAudioError(f'Google không hoàn thành yêu cầu (HTTP {status}).') from None
        except InterruptedError:
            raise
        except (urllib.error.URLError, TimeoutError, OSError):
            if attempt + 1 < MAX_ATTEMPTS:
                _wait(1., cancel)
                continue
            raise GoogleAudioError('Không kết nối được dịch vụ Google. Kiểm tra mạng hoặc thử lại sau.') from None
    raise GoogleAudioError('Dịch vụ Google chưa sẵn sàng.')


def translate_text(text, target='tl', source='auto', progress=None, cancel=None):
    """Translate text only, preserving the original draft for human comparison."""
    _cancel(cancel)
    text = _text(text)
    target, source = _language(target), _language(source, source=True)
    started = time.monotonic()
    if target == source:
        return {'source_text': text, 'text': text, 'source_language': source,
                'target_language': target, 'provider': 'No translation (same language)',
                'warnings': ['Kiểm tra lại nội dung trước khi tạo giọng.'],
                'metrics': {'network_used': False, 'requests': 0, 'review_required': True}}
    pieces = _chunks(text, 1000)
    translated, detected, requests = [], [], 0
    for index, piece in enumerate(pieces):
        _tell(progress, index * 90 / len(pieces), 'Đang gửi văn bản để dịch bằng Google...')
        payload, mime, attempts = _request(TRANSLATION_URL,
            {'client': 'gtx', 'sl': source, 'tl': target, 'dt': 't', 'q': piece},
            accept='application/json', max_bytes=1024 * 1024, cancel=cancel)
        requests += attempts
        try:
            data = json.loads(payload.decode('utf-8'))
            parts = data[0]
            if not isinstance(parts, list) or not parts or any(not isinstance(part, list) or not part or not isinstance(part[0], str) for part in parts):
                raise ValueError('incomplete translation')
            value = ''.join(part[0] for part in parts)
            if not value.strip():
                raise ValueError('empty translation')
            if len(data) > 2 and isinstance(data[2], str):
                detected.append(data[2])
        except (ValueError, TypeError, IndexError, KeyError, UnicodeError):
            raise GoogleAudioError('Google trả bản dịch không hợp lệ. Không dùng kết quả này để thay giọng.') from None
        translated.append(value.strip())
    output = '\n'.join(translated)
    if len(output) > MAX_CHARACTERS:
        raise GoogleAudioError('Bản dịch vượt 5.000 ký tự. Chia video hoặc rút gọn lời sau khi kiểm tra.')
    warnings = ['Bản dịch máy chưa duyệt. Kiểm tra ý nghĩa, tên sản phẩm, số và giá trước khi xuất.',
                'Dịch online gửi văn bản tới Google; video và âm thanh nguồn không được gửi.']
    numbers_before = Counter(re.findall(r'\d+(?:[.,]\d+)*', text))
    numbers_after = Counter(re.findall(r'\d+(?:[.,]\d+)*', output))
    numbers_changed = numbers_before != numbers_after
    if numbers_changed:
        warnings.append('Số hoặc định dạng số khác bản gốc. Cần đối chiếu thủ công trước khi dùng.')
    _cancel(cancel)
    _tell(progress, 100, 'Đã dịch văn bản. Đọc và kiểm tra trước khi tạo giọng.')
    return {'source_text': text, 'text': output,
            'source_language': Counter(detected).most_common(1)[0][0] if detected else source,
            'target_language': target, 'provider': TRANSLATION_PROVIDER, 'warnings': warnings,
            'metrics': {'network_used': True, 'transmitted_content': 'text only',
                        'characters_in': len(text), 'characters_out': len(output),
                        'chunks': len(pieces), 'requests': requests, 'numbers_changed': numbers_changed,
                        'review_required': True, 'elapsed_seconds': round(time.monotonic() - started, 3),
                        'service_limitations': 'Public Google Translate endpoint; not a Google Cloud API or availability guarantee.'}}


def synthesize_google(text, output_dir, options=None, progress=None, cancel=None):
    """Create reviewed Filipino/English Google narration as local PCM16 WAV."""
    _cancel(cancel)
    text = _text(text)
    options = dict(options or {})
    language = _language(options.get('language', options.get('lang', options.get('target_language', 'tl'))))
    slow = options.get('slow', False)
    if not isinstance(slow, bool):
        raise ValueError('Tùy chọn đọc chậm phải là bật hoặc tắt.')
    speed = float(options.get('speed', 1.0))
    if not math.isfinite(speed) or not .75 <= speed <= 1.35:
        raise ValueError('Tốc độ giọng đọc phải từ 0,75 đến 1,35.')
    root = Path(output_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix='gvoice_', dir=root))
    script, mp3, partial, output = (folder / name for name in ('script.txt', 'voice.partial.mp3', 'voice.partial.wav', 'voice.wav'))
    started, committed, requests, bytes_received = time.monotonic(), False, 0, 0
    try:
        script.write_text(text, encoding='utf-8')
        pieces = _chunks(text, 180)
        with mp3.open('xb') as stream:
            for index, piece in enumerate(pieces):
                _tell(progress, 5 + index * 70 / len(pieces), 'Đang tạo giọng Google online...')
                payload, mime, attempts = _request(VOICE_URL,
                    {'ie': 'UTF-8', 'client': 'tw-ob', 'tl': language, 'q': piece,
                     'total': len(pieces), 'idx': index, 'textlen': len(piece), 'ttsspeed': .24 if slow else 1},
                    accept='audio/mpeg', max_bytes=2 * 1024 * 1024, cancel=cancel)
                if mime not in ('audio/mpeg', 'audio/mp3', 'application/octet-stream') or not (payload.startswith(b'ID3') or payload[:1] == b'\xff'):
                    raise GoogleAudioError('Google không trả âm thanh hợp lệ. Có thể dịch vụ đang chặn; không tiếp tục.')
                stream.write(payload)
                requests += attempts
                bytes_received += len(payload)
                if index + 1 < len(pieces):
                    _wait(.25, cancel)
        _tell(progress, 80, 'Đang kiểm tra và chuyển giọng thành WAV trên máy...')
        command = ['ffmpeg', '-hide_banner', '-nostdin', '-v', 'error', '-i', mp3]
        if speed != 1.:
            command += ['-af', f'atempo={speed}']
        command += ['-ar', '22050', '-ac', '1', '-c:a', 'pcm_s16le', '-y', partial]
        run_command(command, cancel=cancel, timeout=120, log_path=folder / 'conversion.log')
        audio = _wav_metrics(partial)
        if audio['duration_seconds'] < .05 or audio['rms_dbfs'] < -60:
            raise GoogleAudioError('Giọng Google không có âm thanh rõ. Không dùng tệp này để ghép video.')
        digest = _sha(partial, cancel)
        result = {'kind': 'voice', 'source': str(script), 'output': str(output), 'voice_path': str(output),
                  'summary': {'Kết quả': 'Giọng Google online - cần nghe và kiểm tra trước khi xuất',
                              'Ngôn ngữ': language, 'Nhà cung cấp': VOICE_PROVIDER,
                              'Thời lượng giây': round(audio['duration_seconds'], 3),
                              'Dữ liệu gửi online': 'Chỉ văn bản, không gửi video/âm thanh nguồn'},
                  'metrics': {'engine': VOICE_PROVIDER, 'provider': VOICE_PROVIDER,
                              'voice_id': 'google_' + language, 'language': language, 'slow': slow, 'speed': speed,
                              'characters': len(text), 'chunks': len(pieces), 'requests': requests,
                              'bytes_received': bytes_received, 'network_used': True,
                              'transmitted_content': 'text only', 'review_required': True,
                              'audio': audio, 'output_sha256': digest,
                              'elapsed_seconds': round(time.monotonic() - started, 3),
                              'limitations': 'Public Google Translate TTS endpoint, not Google Cloud or a guaranteed voice/gender/accent. Internet/service access is required. No speaker cloning or semantic accuracy guarantee.'},
                  'artifacts': [str(output), str(script), str(folder / 'conversion.log')]}
        result = _report(folder, result, 'Giọng Google online cho Philippines')
        report = Path(result['report_html'])
        report.write_text(report.read_text(encoding='utf-8').replace('Đo và xử lý cục bộ.', 'Giọng online: chỉ văn bản được gửi tới Google; chuyển WAV và kiểm tra tệp chạy trên máy.'), encoding='utf-8')
        mp3.unlink(missing_ok=True)
        _cancel(cancel)
        partial.replace(output)
        committed = True
        return result
    finally:
        if not committed:
            for path in (script, mp3, partial, output, folder / 'conversion.log', folder / 'report.json', folder / 'report.html'):
                path.unlink(missing_ok=True)
            try:
                folder.rmdir()
            except OSError:
                pass
