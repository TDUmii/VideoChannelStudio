"""Offline video analysis and editing, with source preservation and measured outputs."""
from __future__ import annotations

import csv
from datetime import datetime
import hashlib
import html
import json
import math
import os
from pathlib import Path
import queue
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import uuid


_TOOL_CACHE = {}


def resolve_tool(name):
    if name not in ('ffmpeg', 'ffprobe'):
        raise ValueError('Công cụ không được hỗ trợ.')
    explicit = os.environ.get('VCS_' + name.upper())
    roots = [Path(getattr(sys, '_MEIPASS', Path(__file__).parent)), Path(sys.executable).parent, Path(__file__).parent]
    # Successful results are keyed by configuration so each worker avoids PATH
    # filesystem scans while an edited tool path takes effect immediately.
    key = (name, explicit, os.environ.get('PATH', ''), os.environ.get('PATHEXT', ''),
           os.environ.get('LOCALAPPDATA', ''), tuple(str(root) for root in roots))
    if key in _TOOL_CACHE:
        return _TOOL_CACHE[key]
    if explicit:
        if Path(explicit).is_file():
            found = str(Path(explicit).resolve())
            _TOOL_CACHE[key] = found
            return found
        raise FileNotFoundError(f'Đường dẫn {name} không tồn tại: {explicit}')
    for root in roots:
        for candidate in [root / 'bin' / (name + '.exe'), root / (name + '.exe')]:
            if candidate.is_file():
                found = str(candidate)
                _TOOL_CACHE[key] = found
                return found
    if os.name == 'nt' and os.environ.get('LOCALAPPDATA'):
        candidate = Path(os.environ['LOCALAPPDATA']) / 'Microsoft' / 'WinGet' / 'Links' / (name + '.exe')
        if candidate.is_file():
            found = str(candidate)
            _TOOL_CACHE[key] = found
            return found
    found = shutil.which(name)
    if not found:
        raise FileNotFoundError(f'Chưa tìm thấy {name}. Chọn đường dẫn trong Cài đặt.')
    _TOOL_CACHE[key] = found
    return found


def tool_status():
    result = {}
    for name in ('ffmpeg', 'ffprobe'):
        try:
            path = resolve_tool(name)
            version = run_command([path, '-version'], timeout=10).splitlines()[0]
            result[name] = {'available': True, 'path': path, 'version': version}
        except Exception as exc:
            result[name] = {'available': False, 'path': '', 'error': str(exc)}
    return result


def _cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise InterruptedError('Đã hủy tác vụ.')


def _tell(progress, percent, message):
    if progress:
        progress(max(0., min(100., float(percent))), message)


def run_command(args, *, cancel=None, progress=None, duration=None, log_path=None,
                cwd=None, binary=False, timeout=None):
    """Drain both pipes while checking cancellation; no shell is ever used."""
    _cancel(cancel)
    args = [str(arg) for arg in args]
    if args and args[0] in ('ffmpeg', 'ffprobe'):
        args[0] = resolve_tool(args[0])
    if not args:
        raise ValueError('Lệnh rỗng.')
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    events = queue.Queue()
    output = bytearray()
    errors = bytearray()
    start = time.monotonic()
    child = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             stdin=subprocess.DEVNULL, cwd=cwd, creationflags=flags)
    def read_pipe(pipe, kind):
        try:
            for chunk in iter(lambda: pipe.read1(8192), b''):
                events.put((kind, chunk))
        finally:
            events.put((kind, None))
            pipe.close()
    readers = [threading.Thread(target=read_pipe, args=(child.stdout, 'out'), daemon=True),
               threading.Thread(target=read_pipe, args=(child.stderr, 'err'), daemon=True)]
    for reader in readers:
        reader.start()
    done = 0
    recent = ''
    last_update = 0.
    try:
        while done < 2:
            _cancel(cancel)
            if timeout is not None and time.monotonic() - start > timeout:
                raise TimeoutError('Tác vụ quá thời gian cho phép. Thử clip ngắn hơn.')
            try:
                kind, chunk = events.get(timeout=.1)
            except queue.Empty:
                continue
            if chunk is None:
                done += 1
                continue
            if kind == 'out':
                output.extend(chunk)
            else:
                errors.extend(chunk)
                recent = (recent + chunk.decode('utf-8', errors='replace'))[-3000:]
                times = re.findall(r'time=(\d+):(\d+):(\d+(?:\.\d+)?)', recent)
                if times and duration and time.monotonic() - last_update > .3:
                    h, m, s = times[-1]
                    _tell(progress, (int(h) * 3600 + int(m) * 60 + float(s)) / duration * 100, 'Đang xử lý video...')
                    last_update = time.monotonic()
        child.wait(timeout=10)
    except BaseException:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=5)
        raise
    finally:
        for reader in readers:
            reader.join(timeout=2)
        if log_path:
            Path(log_path).write_text(json.dumps(args, ensure_ascii=False) + '\n\n' + errors.decode('utf-8', errors='replace'), encoding='utf-8')
    if child.returncode:
        raise RuntimeError('FFmpeg/FFprobe không hoàn thành:\n' + errors.decode('utf-8', errors='replace')[-4000:])
    return bytes(output) if binary else output.decode('utf-8', errors='replace')


def _source(path):
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f'Không tìm thấy tệp: {path}')
    return path


def probe(path, cancel=None):
    path = _source(path)
    data = json.loads(run_command(['ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', path], timeout=60, cancel=cancel))
    if not any(stream.get('codec_type') == 'video' for stream in data.get('streams', [])):
        raise ValueError('Tệp không có luồng video.')
    return data


def _sha(path, cancel=None):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        while chunk := stream.read(1024 * 1024):
            _cancel(cancel)
            digest.update(chunk)
    return digest.hexdigest()


def _duration(data):
    try:
        duration = float(data['format']['duration'])
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError
        return duration
    except (KeyError, ValueError, TypeError):
        raise ValueError('Không xác định được thời lượng video.')


def _video(data):
    return next(stream for stream in data['streams'] if stream.get('codec_type') == 'video')


def _audio(data):
    return next((stream for stream in data['streams'] if stream.get('codec_type') == 'audio'), None)


def _is_hdr(stream):
    return (stream.get('color_transfer') in ('smpte2084', 'arib-std-b67')
            or any(re.search(r'HDR|Mastering|DOVI|Dolby Vision|Content light', str(side), re.I)
                   for side in stream.get('side_data_list', [])))


def _clean_invariants(before, after):
    """Sample hashes alone do not contain timing, color labels or channel layout."""
    fields = ('codec_type', 'codec_name', 'profile', 'width', 'height', 'pix_fmt',
              'sample_rate', 'channels', 'channel_layout', 'avg_frame_rate',
              'color_range', 'color_space', 'color_transfer', 'color_primaries')
    left, right = before['streams'], after['streams']
    if len(left) != len(right):
        return False
    for a, b in zip(left, right):
        if any(a.get(key) != b.get(key) for key in fields):
            return False
        if a.get('duration') is not None and b.get('duration') is not None:
            if abs(float(a['duration']) - float(b['duration'])) > .002:
                return False
        rotations = lambda stream: [side.get('rotation') for side in stream.get('side_data_list', []) if 'rotation' in side]
        if rotations(a) != rotations(b):
            return False
    return abs(_duration(before) - _duration(after)) <= .002


def _workspace(output_dir, kind, source_name):
    root = Path(output_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r'[^\w .-]', '_', str(source_name), flags=re.UNICODE).strip(' .')[:70] or 'video'
    folder = root / f'{kind}_{stem}_{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}'
    folder.mkdir()
    return folder


def _json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def _report(folder, result, title):
    result['report_json'] = str(folder / 'report.json')
    result['report_html'] = str(folder / 'report.html')
    paths = list(dict.fromkeys(result.get('artifacts', []) + [result['report_json'], result['report_html']]))
    result['artifacts'] = paths
    _json(result['report_json'], result)
    rows = ''.join(f'<tr><th>{html.escape(str(k))}</th><td>{html.escape(str(v))}</td></tr>' for k, v in result['summary'].items())
    links = ''.join(f'<li><a href="{html.escape(Path(path).name, quote=True)}">{html.escape(Path(path).name)}</a></li>' for path in paths)
    details = html.escape(json.dumps(result.get('metrics', {}), ensure_ascii=False, indent=2))
    source = html.escape(str(result['source']))
    (folder / 'report.html').write_text(f'''<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{html.escape(title)}</title>
<style>body{{font:16px/1.65 "Segoe UI",Arial,sans-serif;background:#f3f5f8;color:#172b3b;margin:0}}main{{max-width:1100px;margin:auto;padding:36px}}h1{{font-size:28px}}table{{border-collapse:collapse;width:100%;background:white}}th,td{{text-align:left;border:1px solid #d5dee7;padding:10px;overflow-wrap:anywhere}}th{{width:32%;background:#eaf0f5}}pre{{background:#fff;padding:20px;white-space:pre-wrap;overflow-wrap:anywhere}}a{{color:#185c98}}p{{overflow-wrap:anywhere}}</style>
<main><h1>{html.escape(title)}</h1><p>Nguồn: {source}</p><p>Đo và xử lý cục bộ. Báo cáo không dự đoán kết quả xét duyệt hoặc nhận diện trùng của Shopee.</p><table>{rows}</table><h2>Tệp kết quả</h2><ul>{links}</ul><h2>Dữ liệu kiểm chứng</h2><pre>{details}</pre></main></html>''', encoding='utf-8')
    return result


def _hex(data, offset=0):
    return '\n'.join(f'{offset+i:08x}  {data[i:i+16].hex(" "):<47}  ' + ''.join(chr(c) if 32 <= c < 127 else '.' for c in data[i:i+16]) for i in range(0, len(data), 16))


def _boxes(path, cancel=None):
    result = []
    size = Path(path).stat().st_size
    with Path(path).open('rb') as stream:
        offset = 0
        while offset < size:
            _cancel(cancel)
            if size - offset < 8:
                result.append({'type': 'trailing', 'offset': offset, 'size': size-offset})
                break
            stream.seek(offset)
            length, kind = struct.unpack('>I4s', stream.read(8))
            header = 8
            if length == 1:
                raw = stream.read(8)
                if len(raw) != 8:
                    raise ValueError('Header MP4 mở rộng bị thiếu.')
                length = struct.unpack('>Q', raw)[0]
                header = 16
            elif length == 0:
                length = size-offset
            if length < header or offset+length > size:
                raise ValueError(f'Box MP4 có kích thước sai tại {offset}.')
            result.append({'type': kind.decode('latin1'), 'offset': offset, 'size': length, 'header_size': header, 'payload_size': length-header})
            offset += length
    return result


def _stream_hashes(path, folder, cancel=None, progress=None):
    output = run_command(['ffmpeg', '-hide_banner', '-nostdin', '-v', 'error', '-err_detect', 'explode', '-i', path,
                          '-map', '0:v:0', '-map', '0:a:0?', '-c:v', 'rawvideo',
                          '-c:a', 'pcm_f32le', '-fps_mode', 'passthrough', '-f', 'streamhash', '-hash', 'sha256', '-'],
                         cancel=cancel, progress=progress, timeout=1800, log_path=folder / ('decode_' + Path(path).stem[:30] + '.log'))
    hashes = {}
    for line in output.splitlines():
        match = re.match(r'\d+,([va]),SHA256=([a-f0-9]+)', line)
        if match:
            hashes['video' if match[1] == 'v' else 'audio'] = match[2]
    if 'video' not in hashes:
        raise RuntimeError('Không nhận được mã kiểm chứng dữ liệu hình.')
    return hashes


def inspect_video(path, output_dir, progress=None, cancel=None, deep=True):
    source = _source(path)
    folder = _workspace(output_dir, 'analysis', source.stem)
    _tell(progress, 2, 'Đọc metadata...')
    data = probe(source, cancel)
    duration = _duration(data)
    v, a = _video(data), _audio(data)
    before = _sha(source, cancel)
    _json(folder / 'probe.json', data)
    artifacts = [str(folder / 'probe.json')]
    metrics = {'probe': data, 'sha256': before, 'limitations': ['Phân tích cục bộ không xác định được watermark vô hình hay thuật toán nhận diện của máy chủ.']}
    with source.open('rb') as f:
        head = f.read(512)
        f.seek(max(0, source.stat().st_size-512))
        tail = f.read()
    (folder / 'hex_excerpt.txt').write_text('FIRST 512 BYTES\n' + _hex(head) + '\n\nLAST 512 BYTES\n' + _hex(tail, source.stat().st_size-len(tail)), encoding='utf-8')
    artifacts.append(str(folder / 'hex_excerpt.txt'))
    if source.suffix.lower() in ('.mp4', '.mov', '.m4v'):
        try:
            metrics['top_level_boxes'] = _boxes(source, cancel)
            _json(folder / 'boxes.json', metrics['top_level_boxes'])
            artifacts.append(str(folder / 'boxes.json'))
        except ValueError as exc:
            metrics['box_warning'] = str(exc)
    _tell(progress, 15, 'Đọc cấu hình codec và nhãn encoder...')
    # ffprobe shows extradata without decoding or allocating whole media.
    extra = json.loads(run_command(['ffprobe', '-v', 'error', '-show_streams', '-show_data', '-of', 'json', source], cancel=cancel, timeout=60))
    _json(folder / 'codec_config.json', extra)
    artifacts.append(str(folder / 'codec_config.json'))
    clues = []
    # Scan text with overlap, bounded RAM even for large media.
    with source.open('rb') as stream:
        overlap = b''
        while chunk := stream.read(1024*1024):
            _cancel(cancel)
            scan = overlap + chunk
            for match in re.finditer(rb'(?:SHOPEE s264|Lavf|x264|x265|Core Media)[\x20-\x7e]{0,1000}', scan):
                clue = match.group().decode('ascii')
                if clue not in clues:
                    clues.append(clue)
            overlap = scan[-1200:]
    metrics['encoder_text_clues'] = clues
    if deep:
        if duration > 1800:
            raise ValueError('Phân tích sâu giới hạn clip 30 phút. Chọn phân tích nhanh cho video dài hơn.')
        _tell(progress, 25, 'Đếm khung và keyframe...')
        frames = json.loads(run_command(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_frames', '-show_entries',
                                         'frame=key_frame,pict_type,best_effort_timestamp_time,pkt_size', '-of', 'json', source], cancel=cancel, timeout=900))['frames']
        counts = {}
        keys = []
        for index, frame in enumerate(frames):
            kind = frame.get('pict_type', '?')
            counts[kind] = counts.get(kind, 0)+1
            if frame.get('key_frame'):
                keys.append({'frame': index, 'pts': frame.get('best_effort_timestamp_time')})
        metrics['frame_types'] = counts
        metrics['decoded_frame_count'] = len(frames)
        metrics['keyframes'] = keys
        _json(folder / 'frames.json', frames)
        with (folder / 'frames.csv').open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['frame_index', 'pts_seconds', 'type', 'keyframe'])
            writer.writerows([i, fr.get('best_effort_timestamp_time'), fr.get('pict_type'), fr.get('key_frame')] for i, fr in enumerate(frames))
        artifacts.extend([str(folder / 'frames.json'), str(folder / 'frames.csv')])
        _tell(progress, 55, 'Giải mã và kiểm tra toàn vẹn...')
        metrics['decoded_sha256'] = _stream_hashes(source, folder, cancel, progress=None)
    metrics['source_sha256_after'] = _sha(source, cancel)
    if before != metrics['source_sha256_after']:
        raise RuntimeError('Nguồn đã thay đổi trong lúc phân tích. Chạy lại với bản nguồn cố định.')
    summary = {'Tệp': source.name, 'Dung lượng byte': source.stat().st_size, 'Thời lượng giây': duration,
               'Độ phân giải': f'{v.get("width")}×{v.get("height")}', 'FPS': v.get('avg_frame_rate'),
               'Codec hình': v.get('codec_name'), 'Codec tiếng': a.get('codec_name') if a else 'Không có',
               'SHA-256': before, 'Giải mã kiểm chứng': 'Thành công' if deep else 'Chưa chạy (phân tích nhanh)', 'Nguồn giữ nguyên': True}
    _tell(progress, 100, 'Đã phân tích và lưu báo cáo.')
    return _report(folder, {'kind': 'analysis', 'source': str(source), 'summary': summary, 'metrics': metrics, 'artifacts': artifacts}, 'Phân tích video')


def _sei_payload_types(nal):
    """Return SEI payload types from RBSP, or None for an invalid/unknown payload."""
    rbsp = nal[1:].replace(b'\x00\x00\x03', b'\x00\x00')
    types, i = [], 0
    while i < len(rbsp):
        if rbsp[i] == 0x80 and all(x == 0 for x in rbsp[i+1:]):
            return types
        payload_type = 0
        while i < len(rbsp) and rbsp[i] == 255:
            payload_type += 255
            i += 1
        if i >= len(rbsp):
            return None
        payload_type += rbsp[i]
        i += 1
        payload_size = 0
        while i < len(rbsp) and rbsp[i] == 255:
            payload_size += 255
            i += 1
        if i >= len(rbsp):
            return None
        payload_size += rbsp[i]
        i += 1
        if i + payload_size > len(rbsp) or (payload_type == 5 and payload_size < 16):
            return None
        types.append(payload_type)
        i += payload_size
    # A valid byte-aligned SEI RBSP ends with rbsp_stop_one_bit. Do not discard
    # malformed data merely because its initial bytes resemble user data.
    return None


def _safe_sei(source, data, cancel):
    v = _video(data)
    if v.get('codec_name') != 'h264':
        return False, 'Giữ SEI: chỉ hỗ trợ lọc an toàn với H.264.', {}
    if _is_hdr(v):
        return False, 'Giữ SEI: nguồn có tín hiệu HDR.', {}
    if not v.get('is_avc') or int(v.get('nal_length_size', 0)) not in (1, 2, 4):
        return False, 'Giữ SEI: cấu trúc AVC không hỗ trợ.', {}
    packets = json.loads(run_command(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_packets', '-show_entries', 'packet=pos,size', '-of', 'json', source], cancel=cancel, timeout=600))['packets']
    prefix = int(v['nal_length_size'])
    counts, total = {}, 0
    with source.open('rb') as f:
        for packet in packets:
            _cancel(cancel)
            try:
                f.seek(int(packet['pos']))
                raw = f.read(int(packet['size']))
            except (KeyError, ValueError):
                return False, 'Giữ SEI: không xác định được vị trí packet.', counts
            i = 0
            while i < len(raw):
                length = int.from_bytes(raw[i:i+prefix], 'big')
                i += prefix
                if length < 1 or i+length > len(raw):
                    return False, 'Giữ SEI: packet NAL không hợp lệ.', counts
                nal = raw[i:i+length]
                i += length
                if nal[0] & 31 == 6:
                    types = _sei_payload_types(nal)
                    if not types:
                        return False, 'Giữ SEI: không đọc được payload SEI.', counts
                    total += 1
                    for payload_type in types:
                        counts[str(payload_type)] = counts.get(str(payload_type), 0)+1
                        if payload_type != 5:
                            return False, f'Giữ SEI: có payload loại {payload_type}, có thể chứa timing/caption/HDR.', counts
    return total > 0, 'Chỉ bỏ SEI user-data loại 5.' if total else 'Không tìm thấy SEI để bỏ.', counts


def clean_video(path, output_dir, options=None, progress=None, cancel=None):
    options = options or {}
    source = _source(path)
    folder = _workspace(output_dir, 'clean', source.stem)
    before = _sha(source, cancel)
    data = probe(source, cancel)
    if _duration(data) > 1800:
        raise ValueError('Tác vụ làm sạch giới hạn video 30 phút.')
    media = [s for s in data['streams'] if s.get('codec_type') in ('video', 'audio')]
    if len(data['streams']) != len(media) or sum(s['codec_type'] == 'video' for s in media) != 1 or sum(s['codec_type'] == 'audio' for s in media) > 1:
        raise ValueError('Làm sạch hiện hỗ trợ một luồng hình và tối đa một luồng tiếng, không có track phụ. Nguồn này có thêm track; hãy giữ bản gốc và chọn Dựng phiên bản để xuất các track cần dùng.')
    _tell(progress, 5, 'Kiểm tra cấu trúc và loại SEI...')
    remove_sei, reason, types = _safe_sei(source, data, cancel) if options.get('remove_sei', True) else (False, 'Giữ SEI theo lựa chọn.', {})
    target = folder / 'video_clean.mp4'
    temp = folder / 'video_clean.partial.mp4'
    command = ['ffmpeg', '-hide_banner', '-nostdin', '-v', 'warning', '-i', source,
               '-map', '0:v:0', '-map', '0:a:0?', '-c', 'copy', '-map_metadata', '-1',
               '-map_metadata:s:v', '-1', '-map_metadata:s:a', '-1', '-map_chapters', '-1']
    if remove_sei:
        command += ['-bsf:v', 'filter_units=remove_types=6']
    command += ['-fflags', '+bitexact', '-movflags', '+faststart', '-n', temp]
    committed = False
    try:
        _tell(progress, 20, 'Bỏ metadata tùy chọn, giữ nguyên hình và tiếng nén...')
        run_command(command, cancel=cancel, timeout=900, log_path=folder / 'clean.log')
        metrics = {'source_sha256': before, 'sei_removed': remove_sei, 'sei_note': reason, 'sei_payload_type_counts': types,
                   'command': [str(x) for x in command], 'decoded_verification_performed': bool(options.get('verify', True)),
                   'limitations': ['Không xác lập việc xóa watermark vô hình.', 'Không dự đoán kết quả nhận diện hoặc xét duyệt của Shopee.']}
        output_probe = probe(temp, cancel)
        metrics['timing_and_stream_properties_preserved'] = _clean_invariants(data, output_probe)
        if not metrics['timing_and_stream_properties_preserved']:
            raise RuntimeError('Thông số luồng, màu hoặc thời lượng thay đổi sau đóng gói. Bản xuất chưa được chấp nhận.')
        if options.get('verify', True):
            _tell(progress, 40, 'Kiểm chứng dữ liệu giải mã nguồn...')
            first = _stream_hashes(source, folder, cancel)
            _tell(progress, 65, 'Kiểm chứng dữ liệu giải mã bản xuất...')
            second = _stream_hashes(temp, folder, cancel)
            metrics['decoded_sha256_before'] = first
            metrics['decoded_sha256_after'] = second
            metrics['decoded_content_identical'] = first == second
            if first != second:
                raise RuntimeError('Dữ liệu hình/tiếng giải mã khác nguồn. Bản xuất chưa được chấp nhận.')
        _cancel(cancel)
        if before != _sha(source, cancel):
            raise RuntimeError('Nguồn đã thay đổi trong lúc xử lý.')
        metrics['output_sha256'] = _sha(temp, cancel)
        metrics['output_probe'] = output_probe
        metrics['output_probe']['format']['filename'] = str(target)
        summary = {'Nguồn': source.name, 'Bản xuất': target.name, 'Byte trước': source.stat().st_size, 'Byte sau': temp.stat().st_size,
                   'SEI': reason, 'Hình/tiếng giải mã': 'Giống hệt nguồn' if options.get('verify', True) else 'Chưa kiểm chứng',
                   'Timeline và thông số luồng giữ nguyên': True, 'Nguồn giữ nguyên': True, 'Đã thử đăng Shopee': False}
        result = _report(folder, {'kind': 'clean', 'source': str(source), 'output': str(target), 'summary': summary,
                                  'metrics': metrics, 'artifacts': [str(target), str(folder / 'clean.log')]}, 'Làm sạch thông tin video')
        _tell(progress, 100, 'Đã làm sạch và lưu kết quả kiểm chứng.')
        _cancel(cancel)
        temp.rename(target)
        committed = True
        return result
    finally:
        if temp.exists():
            temp.unlink()
        if not committed:
            for name in ('report.json', 'report.html'):
                (folder / name).unlink(missing_ok=True)


def _filter_path(path):
    return str(Path(path).resolve()).replace('\\', '/').replace(':', '\\:').replace("'", "\\'").replace(',', '\\,').replace('[', '\\[').replace(']', '\\]')


def _number(value, label, low, high):
    try:
        value = float(value)
    except (ValueError, TypeError):
        raise ValueError(f'{label} không hợp lệ.')
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f'{label} phải nằm trong khoảng {low} đến {high}.')
    return value


def _fit_text(text, font_path, width, height, initial_size):
    """Wrap using the actual glyph extents, including wide letters and accents."""
    import unicodedata
    from PIL import ImageFont

    text = unicodedata.normalize('NFC', text)
    limit = width * .88
    for size in range(initial_size, 7, -1):
        font = ImageFont.truetype(str(font_path), size)
        def measured(line):
            box = font.getbbox(line)
            return max(box[2] - box[0], font.getlength(line))
        lines = []
        for paragraph in text.splitlines():
            current = ''
            for word in paragraph.split():
                candidate = current + (' ' if current else '') + word
                if measured(candidate) <= limit:
                    current = candidate
                    continue
                if current:
                    lines.append(current)
                    current = ''
                if measured(word) <= limit:
                    current = word
                    continue
                # A single unbroken word may be wider than a whole line.
                clusters = []
                for char in word:
                    if unicodedata.combining(char) and clusters:
                        clusters[-1] += char
                    else:
                        clusters.append(char)
                for cluster in clusters:
                    if current and measured(current + cluster) > limit:
                        lines.append(current)
                        current = ''
                    current += cluster
            lines.append(current)
        spacing = max(1, int(size * .2))
        ascent, descent = font.getmetrics()
        used_height = len(lines) * (ascent + descent) + max(0, len(lines) - 1) * spacing
        if lines and used_height <= height * .84 and all(measured(line) <= limit for line in lines):
            return '\n'.join(lines), size, spacing
    raise ValueError('Chữ quá dài so với khung xuất. Rút ngắn chữ hoặc chọn khung lớn hơn.')


def _band_text(folder, name, text, width, height, y, initial_size):
    """Fit authored text in a fixed band; never silently crop or invent copy."""
    font = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts' / 'segoeui.ttf'
    if not font.exists():
        raise FileNotFoundError('Không tìm thấy font Segoe UI để vẽ tiếng Việt.')
    wrapped, size, spacing = _fit_text(text, font, width, height, initial_size)
    (folder / name).write_text(wrapped, encoding='utf-8', newline='\n')
    return (f"drawtext=fontfile='{_filter_path(font)}':textfile='{name}':expansion=none:"
            f"fontsize={size}:line_spacing={spacing}:fontcolor=white:"
            f"x=(w-text_w)/2:y={y}+({height}-text_h)/2:fix_bounds=1")


def _audio_info(path, cancel=None):
    data = json.loads(run_command(['ffprobe', '-v', 'error', '-show_format', '-show_streams',
                                   '-of', 'json', path], cancel=cancel, timeout=60))
    if not _audio(data):
        raise ValueError('Tệp không có âm thanh: ' + str(path))
    return data, _duration(data)


def render_video(segments, output_dir, recipe=None, progress=None, cancel=None):
    recipe = recipe or {}
    if not segments or len(segments) > 100:
        raise ValueError('Chọn từ 1 đến 100 đoạn video.')
    layout = recipe.get('layout', 'plain')
    if layout not in ('plain', 'caption_frame', 'blur_background'):
        raise ValueError('Bố cục phải là giữ hình, khung chú thích hoặc nền mờ.')
    caption = str(recipe.get('caption', '')).strip()
    if len(caption) > 500:
        raise ValueError('Chú thích tối đa 500 ký tự.')
    speed = _number(recipe.get('speed', 1), 'Tốc độ', .5, 2)
    volume = _number(recipe.get('volume', 1), 'Âm lượng', 0, 2)
    quality = recipe.get('quality', 'standard')
    if quality not in ('standard', 'high'):
        raise ValueError('Chất lượng phải là tiêu chuẩn hoặc cao.')
    fit = recipe.get('fit', 'pad')
    if fit not in ('pad', 'crop'):
        raise ValueError('Kiểu khớp khung không hợp lệ.')
    fps_value = recipe.get('fps', 'keep')
    if fps_value not in ('keep', 25, 30, '25', '30'):
        raise ValueError('FPS phải là giữ nguyên, 25 hoặc 30.')
    parsed = []
    _tell(progress, 1, 'Kiểm tra các đoạn nguồn...')
    for segment in segments:
        _cancel(cancel)
        source = _source(segment.get('path', ''))
        data = probe(source, cancel)
        if _is_hdr(_video(data)):
            raise ValueError('Nguồn HDR chưa được hỗ trợ khi dựng SDR. Hãy chuyển tone map sang SDR bằng công cụ phù hợp trước để tránh sai màu.')
        duration = _duration(data)
        start = _number(segment.get('start', 0), 'Điểm bắt đầu', 0, duration)
        end_value = segment.get('end')
        end = duration if end_value is None or end_value == '' else _number(end_value, 'Điểm kết thúc', 0, duration)
        if end-start < .04:
            raise ValueError('Mỗi đoạn cần dài ít nhất 0,04 giây và kết thúc sau bắt đầu.')
        parsed.append({'path': source, 'probe': data, 'start': start, 'end': end, 'sha256': _sha(source, cancel)})
    total = sum((segment['end']-segment['start'])/speed for segment in parsed)
    source_duration = total
    if isinstance(recipe.get('extend_last_frame', 0), bool):
        raise ValueError('Thời gian nối khung cuối phải là số giây, không phải bật/tắt.')
    extension = _number(recipe.get('extend_last_frame', 0), 'Nối khung cuối', 0, 30)
    cards = _number(recipe.get('reading_card_seconds', 0), 'Thời lượng thẻ lời', 0, 30)
    if cards and (extension or not recipe.get('subtitles_path') or not recipe.get('voice_path')):
        raise ValueError('Thẻ lời cần lời đọc và phụ đề riêng, không dùng chung với nối khung cuối.')
    total += extension + cards
    if total > 1800:
        raise ValueError('Bản dựng giới hạn 30 phút.')
    first = _video(parsed[0]['probe'])
    resolution = recipe.get('resolution', 'keep')
    if resolution == 'keep':
        width, height = int(first['width']), int(first['height'])
        # FFmpeg auto-rotation occurs before filters.
        rotation = next((side.get('rotation', 0) for side in first.get('side_data_list', []) if 'rotation' in side), 0)
        if abs(int(rotation)) % 180 == 90:
            width, height = height, width
    elif resolution in ('540x960', '720x1280', '1080x1920'):
        width, height = map(int, resolution.split('x'))
    else:
        raise ValueError('Độ phân giải không hợp lệ.')
    width, height = width // 2 * 2, height // 2 * 2
    if width < 2 or height < 2 or width * height > 3840 * 2160:
        raise ValueError('Kích thước đầu ra không được hỗ trợ (tối đa tương đương 4K).')
    fps = first.get('avg_frame_rate', '30/1') if fps_value == 'keep' else str(fps_value)
    try:
        numerator, denominator = (fps.split('/')+['1'])[:2] if '/' in fps else (fps, '1')
        numeric_fps = float(numerator)/float(denominator)
    except (ValueError, ZeroDivisionError):
        numeric_fps = 30
    if not 1 <= numeric_fps <= 120:
        numeric_fps = 30
    fps = f'{numeric_fps:.8f}'
    folder = _workspace(output_dir, 'render', parsed[0]['path'].stem)
    title = str(recipe.get('title', '')).strip()
    if len(title) > 300:
        raise ValueError('Tiêu đề tối đa 300 ký tự.')
    overlay = []
    top_band, bottom_band = 0, 0
    if layout == 'caption_frame':
        top_band = max(2, int(height*.12)//2*2)
        bottom_band = max(2, int(height*.16)//2*2)
        if height-top_band-bottom_band < 2:
            raise ValueError('Khung quá nhỏ để tạo bố cục chú thích.')
        if title:
            overlay.append(_band_text(folder, 'title.txt', title, width, top_band, 0, max(18, width//22)))
        if caption:
            overlay.append(_band_text(folder, 'caption.txt', caption, width, bottom_band,
                                      height-bottom_band, max(16, width//25)))
    elif title:
        overlay.append(_band_text(folder, 'title.txt', title, width, max(32, int(height*.22)),
                                  int(height*.04), max(18, width//25)) +
                       ':box=1:boxcolor=black@0.65:boxborderw=12')
    if caption and layout in ('plain', 'blur_background'):
        overlay.append(_band_text(folder, 'caption.txt', caption, width, max(32, int(height*.18)),
                                  int(height*.8), max(16, width//25)))
    subtitles = str(recipe.get('subtitles_path') or '').strip()
    if subtitles:
        subtitle_source = _source(subtitles)
        if subtitle_source.suffix.lower() not in ('.srt', '.ass', '.vtt'):
            raise ValueError('Phụ đề phải là SRT, ASS hoặc VTT.')
        # Copy to a safe local name to keep libass path syntax independent of source names.
        subtitle_name = 'subtitles' + subtitle_source.suffix.lower()
        shutil.copyfile(subtitle_source, folder / subtitle_name)
        overlay.append(f"subtitles=filename='{subtitle_name}'")
    audio_path = str(recipe.get('audio_path') or '').strip()
    replacement = _source(audio_path) if audio_path else None
    voice_path = str(recipe.get('voice_path') or '').strip()
    voice = _source(voice_path) if voice_path else None
    duck = recipe.get('duck_original', True)
    if not isinstance(duck, bool):
        raise ValueError('Tùy chọn giữ âm thanh nguồn không hợp lệ.')
    source_gain = _number(recipe.get('source_audio_gain', 0 if voice and duck else 1), 'Âm lượng nguồn', 0, 2)
    voice_gain = _number(recipe.get('voice_gain', 1), 'Âm lượng giọng đọc', 0, 2)
    voice_fit = recipe.get('voice_fit', 'pad')
    if voice_fit not in ('pad', 'fit'):
        raise ValueError('Cách căn giọng đọc phải là giữ tốc độ hoặc khớp thời lượng.')
    extra_sources = []
    if replacement:
        _audio_info(replacement, cancel)
        extra_sources.append({'path': replacement, 'sha256': _sha(replacement, cancel)})
    voice_duration, voice_tempo = 0., 1.
    if voice:
        _, voice_duration = _audio_info(voice, cancel)
        extra_sources.append({'path': voice, 'sha256': _sha(voice, cancel)})
        if voice_fit == 'fit':
            voice_tempo = voice_duration / total
            if not .75 <= voice_tempo <= 1.35:
                raise ValueError('Giọng đọc lệch thời lượng quá nhiều để căn tự nhiên (chỉ 0,75 đến 1,35 lần). Sửa lời đọc hoặc chọn giữ tốc độ.')
        elif voice_duration > total + .1:
            raise ValueError('Giọng đọc dài hơn video. Rút ngắn lời hoặc chọn khớp thời lượng; ứng dụng không tự cắt mất lời.')
    mix = recipe.get('audio_mix', [])
    if not isinstance(mix, list) or len(mix) > 16:
        raise ValueError('Chọn tối đa 16 tệp nhạc hoặc hiệu ứng.')
    mix_tracks = []
    for item in mix:
        if not isinstance(item, dict):
            raise ValueError('Thông tin nhạc hoặc hiệu ứng không hợp lệ.')
        path = _source(item.get('path', ''))
        _, duration = _audio_info(path, cancel)
        start = _number(item.get('start', 0), 'Thời điểm thêm âm thanh', 0, 1800)
        if start >= total:
            raise ValueError('Âm thanh thêm phải bắt đầu trước khi video kết thúc.')
        loop = item.get('loop', False)
        if not isinstance(loop, bool):
            raise ValueError('Tùy chọn lặp âm thanh không hợp lệ.')
        mix_tracks.append({'path': path, 'duration': duration, 'gain': _number(item.get('gain', 1), 'Âm lượng tệp thêm', 0, 2),
                           'start': start, 'loop': loop,
                           'fade_in': _number(item.get('fade_in', 0), 'Thời gian tăng âm', 0, 10),
                           'fade_out': _number(item.get('fade_out', 0), 'Thời gian giảm âm', 0, 10)})
        extra_sources.append({'path': path, 'sha256': _sha(path, cancel)})
    mute = bool(recipe.get('mute', False))
    original_audio = not mute and replacement is None and source_gain > 0
    command = ['ffmpeg', '-hide_banner', '-nostdin', '-v', 'info']
    for segment in parsed:
        command += ['-i', segment['path']]
    next_input = len(parsed)
    replacement_index = voice_index = None
    if replacement and not mute and source_gain > 0:
        replacement_index = next_input
        command += ['-i', replacement]
        next_input += 1
    if voice and not mute:
        voice_index = next_input
        command += ['-i', voice]
        next_input += 1
    for track in mix_tracks:
        if not mute:
            track['input_index'] = next_input
            if track['loop']:
                command += ['-stream_loop', '-1']
            command += ['-i', track['path']]
            next_input += 1
    filters = []
    for i, segment in enumerate(parsed):
        if layout == 'caption_frame':
            content_height = height-top_band-bottom_band
            scale = (f'scale={width}:{content_height}:force_original_aspect_ratio=decrease,'
                     f'pad={width}:{content_height}:(ow-iw)/2:(oh-ih)/2:color=0x17232f,'
                     f'pad={width}:{height}:0:{top_band}:color=0x17232f')
        elif layout == 'blur_background':
            scale = None
        else:
            scale = f'scale={width}:{height}:force_original_aspect_ratio=' + ('increase' if fit == 'crop' else 'decrease')
            scale += f',crop={width}:{height}' if fit == 'crop' else f',pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black'
        prefix = f'[{i}:v:0]trim=start={segment["start"]:.9f}:end={segment["end"]:.9f},setpts=(PTS-STARTPTS)/{speed}'
        if layout == 'blur_background':
            filters.append(prefix + f',split=2[front{i}][back{i}]')
            filters.append(f'[back{i}]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},boxblur=20:2[blur{i}]')
            front_width, front_height = max(2, int(width*.92)//2*2), max(2, int(height*.92)//2*2)
            filters.append(f'[front{i}]scale={front_width}:{front_height}:force_original_aspect_ratio=decrease[sharp{i}]')
            filters.append(f'[blur{i}][sharp{i}]overlay=(W-w)/2:(H-h)/2,setsar=1,fps={fps},format=yuv420p[v{i}]')
        else:
            filters.append(prefix + f',{scale},setsar=1,fps={fps},format=yuv420p[v{i}]')
        if original_audio:
            length = (segment['end']-segment['start'])/speed
            if _audio(segment['probe']):
                filters.append(f'[{i}:a:0]atrim=start={segment["start"]:.9f}:end={segment["end"]:.9f},asetpts=PTS-STARTPTS,atempo={speed},aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,apad,atrim=duration={length:.9f}[a{i}]')
            else:
                filters.append(f'anullsrc=r=44100:cl=stereo,atrim=duration={length:.9f},asetpts=PTS-STARTPTS[a{i}]')
    if len(parsed) > 1:
        if not original_audio:
            filters.append(''.join(f'[v{i}]' for i in range(len(parsed))) + f'concat=n={len(parsed)}:v=1:a=0[basev]')
        else:
            filters.append(''.join(f'[v{i}][a{i}]' for i in range(len(parsed))) + f'concat=n={len(parsed)}:v=1:a=1[basev][basea]')
    else:
        filters.append('[v0]null[basev]')
        if original_audio:
            filters.append('[a0]anull[basea]')
    base_video = '[basev]'
    if cards:
        filters.append(f'color=c=0x102f3d:s={width}x{height}:r={fps}:d={cards:.9f},format=yuv420p,setsar=1[card]')
        filters.append(f'[basev][card]concat=n=2:v=1:a=0,fps={fps}[cardv]')
        base_video = '[cardv]'
    if extension:
        filters.append(f'[basev]tpad=stop_mode=clone:stop_duration={extension:.9f}[extendedv]')
        base_video = '[extendedv]'
    if overlay:
        filters.append(base_video + ','.join(overlay) + '[outv]')
    else:
        filters.append(base_video + 'null[outv]')
    if not mute:
        tracks = []
        if replacement_index is not None:
            filters.append(f'[{replacement_index}:a:0]asetpts=PTS-STARTPTS,aresample=44100,aformat=channel_layouts=stereo,volume={volume*source_gain},apad,atrim=duration={total:.9f}[mixbase]')
            tracks.append('[mixbase]')
        elif original_audio:
            padding = f',apad,atrim=duration={total:.9f}' if extension or cards else ''
            filters.append(f'[basea]volume={volume*source_gain}{padding}[mixbase]')
            tracks.append('[mixbase]')
        if voice_index is not None:
            filters.append(f'[{voice_index}:a:0]asetpts=PTS-STARTPTS,atempo={voice_tempo:.9f},aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={voice_gain},apad,atrim=duration={total:.9f}[mixvoice]')
            tracks.append('[mixvoice]')
        for n, track in enumerate(mix_tracks):
            duration = total-track['start'] if track['loop'] else min(track['duration'], total-track['start'])
            fade_in, fade_out = min(track['fade_in'], duration), min(track['fade_out'], duration)
            chain = f'[{track["input_index"]}:a:0]asetpts=PTS-STARTPTS,aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,atrim=duration={duration:.9f}'
            if fade_in:
                chain += f',afade=t=in:st=0:d={fade_in:.9f}'
            if fade_out:
                chain += f',afade=t=out:st={max(0,duration-fade_out):.9f}:d={fade_out:.9f}'
            chain += f',volume={track["gain"]},adelay={round(track["start"]*1000)}:all=1,apad,atrim=duration={total:.9f}[mix{n}]'
            filters.append(chain)
            tracks.append(f'[mix{n}]')
        if tracks:
            filters.append(''.join(tracks) + f'amix=inputs={len(tracks)}:duration=longest:normalize=0,alimiter=limit=0.96:level=0:latency=1,aresample=44100,atrim=duration={total:.9f}[outa]')
        else:
            filters.append(f'anullsrc=r=44100:cl=stereo,atrim=duration={total:.9f}[outa]')
    (folder / 'filter.txt').write_text(';\n'.join(filters), encoding='utf-8')
    target = folder / 'video_render.mp4'
    temp = folder / 'video_render.partial.mp4'
    stripped = folder / 'video_render.strip.partial.mp4'
    command += ['-filter_complex', ';'.join(filters), '-map', '[outv]']
    if not mute:
        command += ['-map', '[outa]', '-c:a', 'aac', '-b:a', '192k' if quality == 'high' else '128k']
    command += ['-c:v', 'libx264', '-preset', 'fast', '-crf', '18' if quality == 'high' else '20', '-pix_fmt', 'yuv420p', '-map_metadata', '-1', '-map_chapters', '-1', '-movflags', '+faststart', '-t', f'{total:.9f}', '-n', temp.name]
    committed = False
    try:
        _tell(progress, 10, 'Đang dựng phiên bản...')
        run_command(command, cancel=cancel, progress=lambda n,m:_tell(progress,10+n*.7,m), duration=total, log_path=folder/'render.log', cwd=folder, timeout=3600)
        _tell(progress, 83, 'Giải mã kiểm tra bản dựng...')
        output_probe = probe(temp, cancel)
        hashes = _stream_hashes(temp, folder, cancel)
        strip_requested = bool(recipe.get('strip_encoder_sei', False))
        sei_removed, sei_note, sei_types = False, 'Không yêu cầu bỏ SEI nhãn encoder.', {}
        if strip_requested:
            safe, sei_note, sei_types = _safe_sei(temp, output_probe, cancel)
            if safe:
                _tell(progress, 88, 'Bỏ SEI nhãn encoder và kiểm chứng bản xuất...')
                run_command(['ffmpeg', '-hide_banner', '-nostdin', '-v', 'warning', '-i', temp,
                             '-map', '0:v:0', '-map', '0:a:0?', '-c', 'copy', '-map_metadata', '-1',
                             '-map_metadata:s:v', '-1', '-map_metadata:s:a', '-1', '-map_chapters', '-1',
                             '-bsf:v', 'filter_units=remove_types=6', '-fflags', '+bitexact',
                             '-movflags', '+faststart', '-n', stripped], cancel=cancel, timeout=900,
                            log_path=folder/'strip_encoder.log')
                stripped_probe = probe(stripped, cancel)
                stripped_hashes = _stream_hashes(stripped, folder, cancel)
                if not _clean_invariants(output_probe, stripped_probe) or hashes != stripped_hashes:
                    raise RuntimeError('Bỏ nhãn encoder làm thay đổi dữ liệu giải mã hoặc thông số luồng. Bản xuất chưa được chấp nhận.')
                _cancel(cancel)
                stripped.replace(temp)
                output_probe, hashes = stripped_probe, stripped_hashes
                sei_removed = True
                sei_note = 'Đã bỏ SEI user-data loại 5; hash giải mã và thông số luồng giữ nguyên.'
        if abs(_duration(output_probe)-total) > max(.25, 2/numeric_fps):
            raise RuntimeError('Thời lượng bản xuất khác kế hoạch quá giới hạn kiểm tra.')
        for segment in parsed:
            if _sha(segment['path'], cancel) != segment['sha256']:
                raise RuntimeError('Nguồn đã thay đổi trong lúc dựng.')
        for extra in extra_sources:
            if _sha(extra['path'], cancel) != extra['sha256']:
                raise RuntimeError('Tệp âm thanh đã thay đổi trong lúc dựng.')
        _cancel(cancel)
        output_probe['format']['filename'] = str(target)
        metrics = {'recipe': recipe, 'segments': [{'path': str(s['path']), 'start': s['start'], 'end': s['end'], 'source_sha256': s['sha256']} for s in parsed],
                   'expected_duration': total, 'source_duration': source_duration, 'extended_last_frame_seconds': extension, 'reading_card_seconds': cards,
                   'output_probe': output_probe, 'output_sha256': _sha(temp, cancel), 'decoded_sha256': hashes,
                   'command': [str(x) for x in command], 'source_unchanged': True,
                   'layout': layout, 'caption': caption, 'sei_strip_requested': strip_requested,
                   'audio_processing': {'source_audio_gain': source_gain, 'legacy_volume': volume, 'voice_path': str(voice) if voice else '',
                                        'voice_gain': voice_gain, 'voice_fit': voice_fit, 'voice_duration': voice_duration,
                                        'voice_tempo': voice_tempo, 'source_track_muted_for_voice': bool(voice and source_gain == 0),
                                        'note': 'Tắt hoặc giảm toàn bộ tiếng nguồn, không tách riêng giọng nói khỏi nhạc.',
                                        'mix_tracks': [{k: str(v) if isinstance(v, Path) else v for k,v in t.items() if k != 'input_index'} for t in mix_tracks],
                                        'limiter_ceiling': .96}, 'quality': quality,
                   'sei_removed': sei_removed, 'sei_note': sei_note, 'sei_payload_type_counts': sei_types,
                   'modifications': {'layout': layout, 'full_source_image_preserved_in_layout': layout in ('caption_frame', 'blur_background') or fit == 'pad',
                                     'title': title, 'caption': caption, 'input_metadata_removed': True,
                                     'reencoded_video': True, 'reencoded_audio': not mute,
                                     'encoder_sei_removed': sei_removed},
                   'limitations': ['Bản dựng mới là kết quả chỉnh sửa được mô tả, không có cam kết tránh nhận diện trùng hay được Shopee chấp nhận.']}
        summary = {'Số đoạn': len(parsed), 'Thời lượng kế hoạch giây': round(total, 6), 'Thời lượng xuất giây': _duration(output_probe),
                   'Kích thước': f'{width}×{height}', 'FPS': numeric_fps, 'Tốc độ': speed, 'Tiếng': 'Tắt' if mute else ('Có giọng đọc riêng' if voice else ('Thay bằng tệp' if replacement else 'Nguồn')),
                   'Tiêu đề': title or 'Không', 'Phụ đề': bool(subtitles), 'Giải mã kiểm tra': 'Thành công', 'Nguồn giữ nguyên': True}
        summary.update({'Bố cục': {'caption_frame': 'Khung chú thích, giữ đủ hình nguồn', 'blur_background': 'Nền mờ, giữ đủ hình nguồn', 'plain': 'Giữ hình'}[layout],
                        'Tệp âm thanh lồng thêm': len(mix_tracks), 'Chất lượng xuất': quality,
                        'Chú thích': caption or 'Không', 'SEI nhãn encoder': sei_note})
        artifacts = [str(target), str(folder/'filter.txt'), str(folder/'render.log')]
        if title:
            artifacts.append(str(folder/'title.txt'))
        if caption:
            artifacts.append(str(folder/'caption.txt'))
        if (folder/'strip_encoder.log').is_file():
            artifacts.append(str(folder/'strip_encoder.log'))
        if subtitles:
            artifacts.append(str(folder/subtitle_name))
        result = _report(folder, {'kind': 'render', 'source': [str(s['path']) for s in parsed], 'output': str(target), 'summary': summary, 'metrics': metrics, 'artifacts': artifacts}, 'Bản dựng video')
        _tell(progress, 100, 'Đã dựng và kiểm tra bản xuất.')
        _cancel(cancel)
        temp.rename(target)
        committed = True
        return result
    finally:
        if temp.exists():
            temp.unlink()
        if stripped.exists():
            stripped.unlink()
        if not committed:
            for name in ('report.json', 'report.html'):
                (folder / name).unlink(missing_ok=True)
