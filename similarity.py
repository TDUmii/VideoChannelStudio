"""Local media comparisons. These diagnostics do not predict platform moderation."""
from __future__ import annotations

import csv
import hashlib
import html
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _tool(name):
    try:
        from engine import resolve_tool
        return str(resolve_tool(name))
    except ImportError:
        pass
    explicit = os.environ.get('VCS_' + name.upper())
    if explicit and Path(explicit).is_file():
        return explicit
    bases = [Path(getattr(sys, '_MEIPASS', Path(__file__).parent)), Path(sys.executable).parent]
    for base in bases:
        for candidate in [base / 'bin' / (name + '.exe'), base / (name + '.exe')]:
            if candidate.is_file():
                return str(candidate)
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f'Chưa tìm thấy {name}. Chọn đường dẫn trong Cài đặt.')
    return found


def _check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise InterruptedError('Đã hủy tác vụ đối chiếu.')


def _run(args, cancel=None, timeout=1200, cwd=None):
    _check_cancel(cancel)
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    started = time.monotonic()
    with subprocess.Popen([str(x) for x in args], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, creationflags=flags, cwd=cwd) as child:
        try:
            while True:
                _check_cancel(cancel)
                if time.monotonic() - started > timeout:
                    raise TimeoutError('Tác vụ quá thời gian cho phép. Thử video ngắn hơn.')
                try:
                    stdout, stderr = child.communicate(timeout=.2)
                    break
                except subprocess.TimeoutExpired:
                    continue
        except BaseException:
            child.terminate()
            try:
                child.communicate(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.communicate()
            raise
        if child.returncode:
            detail = stderr.decode('utf-8', errors='replace')[-2000:]
            raise RuntimeError('Không đọc được media: ' + detail)
    return stdout, stderr.decode('utf-8', errors='replace')


def _probe(path, cancel):
    raw, _ = _run([_tool('ffprobe'), '-v', 'error', '-show_streams', '-show_format',
                   '-of', 'json', path], cancel, timeout=60)
    result = json.loads(raw)
    if not any(s.get('codec_type') == 'video' for s in result.get('streams', [])):
        raise ValueError('Tệp không có luồng video: ' + str(path))
    return result


def _sha(path, cancel):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        while chunk := f.read(1024 * 1024):
            _check_cancel(cancel)
            h.update(chunk)
    return h.hexdigest()


def _corr(a, b):
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    if not a.size or not b.size or a.size != b.size:
        return None
    a = a - a.mean()
    b = b - b.mean()
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / denom) if denom > 1e-15 else None


def _rms_dbfs(a):
    if not np.size(a):
        return None
    return float(20 * np.log10(max(float(np.sqrt(np.mean(np.asarray(a, dtype=float) ** 2))), 1e-15)))


def _audio_lag(a, b, rate=8000, max_lag=1.0):
    """Positive lag means B's waveform is later than A's waveform."""
    if len(a) < 64 or len(b) < 64 or np.std(a) < 1e-8 or np.std(b) < 1e-8:
        return {'lag_samples': None, 'lag_ms': None, 'aligned_correlation': None,
                'note': 'Không đủ âm thanh có tín hiệu để căn thời gian.'}
    a = np.asarray(a, dtype=np.float64) - np.mean(a)
    b = np.asarray(b, dtype=np.float64) - np.mean(b)
    n = 1 << (len(a) + len(b) - 1).bit_length()
    cc = np.fft.irfft(np.fft.rfft(b, n) * np.conj(np.fft.rfft(a, n)), n)
    limit = min(int(rate * max_lag), len(a) - 64, len(b) - 64)
    lags = np.arange(-limit, limit + 1)
    # Normalize the actual overlap, avoiding a preference for longer overlaps.
    sa = np.r_[0., np.cumsum(a * a)]
    sb = np.r_[0., np.cumsum(b * b)]
    ia = np.maximum(0, -lags)
    ib = np.maximum(0, lags)
    lengths = np.minimum(len(a) - ia, len(b) - ib)
    norms = np.sqrt((sa[ia + lengths] - sa[ia]) * (sb[ib + lengths] - sb[ib]))
    scores = np.divide(cc[lags % n], norms, out=np.zeros_like(norms), where=norms > 1e-15)
    lag = int(lags[np.argmax(scores)])
    start_a, start_b = max(0, -lag), max(0, lag)
    count = min(len(a) - start_a, len(b) - start_b)
    return {'lag_samples': lag, 'lag_ms': lag * 1000 / rate,
            'aligned_correlation': _corr(a[start_a:start_a + count], b[start_b:start_b + count]),
            'aligned_samples': count, 'sample_rate': rate,
            'note': 'Lag dương nghĩa là tiếng B muộn hơn tiếng A. Không phải phép đo đồng bộ hình-tiếng.'}


def _dhash(frame):
    small = np.asarray(Image.fromarray(frame).resize((9, 8), Image.Resampling.BOX))
    bits = (small[:, 1:] > small[:, :-1]).ravel()
    return int.from_bytes(np.packbits(bits).tobytes(), 'big')


def _gray_frames(path, duration, rate, cancel):
    raw, _ = _run([_tool('ffmpeg'), '-hide_banner', '-nostdin', '-v', 'error',
                   '-i', path, '-t', str(duration), '-map', '0:v:0', '-an',
                   '-vf', f'fps={rate},scale=96:54:flags=area', '-pix_fmt', 'gray',
                   '-f', 'rawvideo', '-'], cancel)
    frames = np.frombuffer(raw, dtype=np.uint8)
    if len(frames) % (96 * 54):
        raise RuntimeError('Kích thước dữ liệu khung hình không hợp lệ.')
    return frames.reshape(-1, 54, 96)


def _decoded_hashes(path, cancel):
    raw, _ = _run([_tool('ffmpeg'), '-hide_banner', '-nostdin', '-v', 'error',
                   '-err_detect', 'explode', '-i', path, '-map', '0:v:0',
                   '-map', '0:a:0?', '-c:v', 'rawvideo', '-pix_fmt', 'yuv420p',
                   '-c:a', 'pcm_f32le', '-fps_mode', 'passthrough', '-f', 'streamhash',
                   '-hash', 'sha256', '-'], cancel)
    result = {}
    for line in raw.decode('ascii').splitlines():
        match = re.match(r'\d+,([va]),SHA256=([0-9a-f]+)', line)
        if match:
            result['video' if match[1] == 'v' else 'audio'] = match[2]
    return result


def _quality(a, b, duration, offset, directory, cancel):
    """A bounded same-cadence diagnostic; no display-color or perceptual claim."""
    length = min(120., duration - abs(offset))
    if length < .5:
        return {'performed': False, 'reason': 'Thời lượng chồng lấp dưới 0,5 giây.'}
    # CWD-relative stat paths avoid Windows drive-colon escaping in filter syntax.
    af = f"fps=12,scale=540:960:force_original_aspect_ratio=decrease,pad=540:960:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p,settb=1/12,setpts=N,split=2"
    graph = (f'[0:v]{af}[a1][a2];[1:v]{af}[b1][b2];'
             '[b1][a1]ssim=stats_file=ssim.log:shortest=1[s];'
             '[b2][a2]psnr=stats_file=psnr.log:shortest=1[p]')
    _, log = _run([_tool('ffmpeg'), '-hide_banner', '-nostdin', '-v', 'info',
                   '-ss', str(max(0., offset)), '-i', a,
                   '-ss', str(max(0., -offset)), '-i', b, '-t', str(length),
                   '-filter_complex', graph, '-map', '[s]', '-map', '[p]',
                   '-an', '-f', 'null', '-'], cancel, cwd=directory)
    (directory / 'quality_ffmpeg.log').write_text(log, encoding='utf-8')
    ss = re.findall(r'SSIM Y:.*?All:([\d.]+)', log)
    pp = re.findall(r'PSNR y:.*?average:([\d.]+|inf)', log)
    return {'performed': bool(ss and pp), 'ssim_all': float(ss[-1]) if ss else None,
            'psnr_average_db': (float(pp[-1]) if pp[-1] != 'inf' else 'infinite') if pp else None,
            'width': 540, 'height': 960, 'fps': 12, 'duration_seconds': length,
            'reference_offset_seconds': offset,
            'note': 'Ảnh được fit/pad về 540x960 ở 12 fps; căn thời gian từ mẫu thô. Chênh lệch cadence/màu ảnh hưởng điểm. Không phải điểm kiểm duyệt Shopee.'}


def _contact_sheet(a, b, mapping, directory):
    font_path = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts' / 'arial.ttf'
    font = ImageFont.truetype(str(font_path), 16) if font_path.is_file() else ImageFont.load_default()
    picks = np.unique(np.linspace(0, len(mapping) - 1, min(6, len(mapping))).astype(int))
    sheet = Image.new('RGB', (768, len(picks) * 250), '#152635')
    draw = ImageDraw.Draw(sheet)
    for row, pick in enumerate(picks):
        r = mapping[int(pick)]
        for col, frames, index, label in [(0, a, r['a_frame'], 'A'), (1, b, r['b_frame'], 'B')]:
            image = Image.fromarray(frames[index]).resize((384, 216), Image.Resampling.NEAREST).convert('RGB')
            y = row * 250
            draw.text((col * 384 + 8, y + 6), f'{label} | {r[label.lower()+"_time_seconds"]:.3f}s', font=font, fill='white')
            sheet.paste(image, (col * 384, y + 30))
    path = directory / 'sample_comparison.png'
    sheet.save(path)
    return path


def _write_report(result, directory):
    json_path, html_path = directory / 'comparison.json', directory / 'comparison.html'
    result['report_json'], result['report_html'] = str(json_path), str(html_path)
    result['artifacts'] = sorted(set(result['artifacts'] + [str(json_path), str(html_path)]))
    rows = []
    for group, values in result['metrics'].items():
        for key, value in values.items():
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
            rows.append((group, key, value))
    metrics_csv = directory / 'comparison_metrics.csv'
    with metrics_csv.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Nhom', 'Chi_tieu', 'Ket_qua'])
        writer.writerows(rows)
    result['artifacts'].append(str(metrics_csv))
    result['artifacts'] = sorted(set(result['artifacts']))
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    def esc(value):
        return html.escape(str(value))
    content = ''.join('<tr>' + ''.join(f'<td>{esc(x)}</td>' for x in row) + '</tr>' for row in rows)
    image = '<img src="sample_comparison.png" alt="Các cặp khung hình mẫu A và B">' if (directory / 'sample_comparison.png').is_file() else ''
    summary = ''.join(f'<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>' for k, v in result['summary'].items())
    html_path.write_text('<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Đối chiếu video</title><style>body{font:15px/1.6 Segoe UI,Arial,sans-serif;margin:32px;color:#182b3b;max-width:1200px}table{border-collapse:collapse;width:100%}td,th{padding:8px;border:1px solid #d5dfe7;text-align:left;overflow-wrap:anywhere}th{background:#edf2f5}img{max-width:100%}p{max-width:90ch}.scroll{overflow:auto}a{color:#205d91}</style><h1>Đối chiếu video cục bộ</h1><p><strong>Kết quả này không dự đoán việc Shopee chấp nhận hoặc đánh dấu video.</strong> Hash tệp và hash dữ liệu giải mã là phép đo chính xác; dHash, tương quan ảnh và audio là chẩn đoán trên phạm vi mẫu đã ghi.</p><p>A: ' + esc(result['source'][0]) + '<br>B: ' + esc(result['source'][1]) + '</p><h2>Kết quả chính</h2><table>' + summary + '</table><p><a href="comparison.json">Dữ liệu JSON</a> · <a href="comparison_metrics.csv">Bảng chỉ tiêu CSV</a> · <a href="frame_samples.csv">Các cặp khung hình CSV</a></p><h2>Phép đo chi tiết</h2><div class="scroll"><table><thead><tr><th>Nhóm</th><th>Chỉ tiêu</th><th>Kết quả</th></tr></thead><tbody>' + content + '</tbody></table></div><h2>Ảnh mẫu</h2><p>Ảnh xám thu nhỏ, kéo về 96x54 để đo cấu trúc. Không phải minh họa chi tiết ở độ phân giải gốc.</p>' + image + '</html>', encoding='utf-8')


def compare_videos(a, b, output_dir, options=None, progress=None, cancel=None):
    """Compare local files; callback gets percent and Vietnamese status text.

    options: full_decode=False, quality=False, sample_count=48, window_seconds=120.
    reference_offset_seconds: sampled A frame time minus corresponding B frame time.
    """
    options = options or {}
    def tell(percent, message):
        _check_cancel(cancel)
        if progress:
            progress(percent, message)
    a, b = Path(a).expanduser().resolve(), Path(b).expanduser().resolve()
    if not a.is_file() or not b.is_file():
        raise FileNotFoundError('Không tìm thấy một trong hai video. Chọn lại tệp nguồn.')
    if a.stat().st_size == 0 or b.stat().st_size == 0:
        raise ValueError('Video rỗng, không thể đối chiếu.')
    tell(2, 'Đang đọc thông tin hai video')
    probes = [_probe(path, cancel) for path in [a, b]]
    videos = [next(s for s in p['streams'] if s.get('codec_type') == 'video') for p in probes]
    try:
        durations = [float(p['format'].get('duration') or v.get('duration') or 0) for p, v in zip(probes, videos)]
        requested_window = float(options.get('window_seconds', 120))
        requested_samples = float(options.get('sample_count', 48))
    except (TypeError, ValueError, OverflowError):
        raise ValueError('Thời lượng và cấu hình lấy mẫu phải là số hợp lệ.')
    if any(not math.isfinite(value) or value <= 0 for value in durations):
        raise ValueError('Không đọc được thời lượng video để lấy mẫu.')
    if not math.isfinite(requested_window) or not math.isfinite(requested_samples):
        raise ValueError('Cấu hình lấy mẫu phải là số hữu hạn.')
    common = min(durations)
    directory = Path(output_dir).expanduser().resolve() / ('comparison_' + time.strftime('%Y%m%d_%H%M%S') + '_' + uuid.uuid4().hex[:6])
    directory.mkdir(parents=True, exist_ok=False)
    tell(6, 'Đang tính SHA-256 của tệp')
    hashes = [_sha(path, cancel) for path in [a, b]]
    result = {'kind': 'comparison', 'source': [str(a), str(b)], 'output': str(directory), 'artifacts': [], 'summary': {}, 'metrics': {}}
    result['metrics']['file'] = {'sha256_a': hashes[0], 'sha256_b': hashes[1], 'identical': hashes[0] == hashes[1], 'bytes_a': a.stat().st_size, 'bytes_b': b.stat().st_size}
    result['metrics']['metadata'] = {'duration_a_seconds': durations[0], 'duration_b_seconds': durations[1],
                                     'resolution_a': f'{videos[0]["width"]}x{videos[0]["height"]}',
                                     'resolution_b': f'{videos[1]["width"]}x{videos[1]["height"]}',
                                     'fps_a': videos[0].get('avg_frame_rate'), 'fps_b': videos[1].get('avg_frame_rate')}
    window = min(common, max(.5, min(requested_window, 120.)))
    rate = 12
    tell(12, 'Đang giải mã ảnh thu nhỏ của video A')
    frames_a = _gray_frames(a, min(durations[0], window + 1), rate, cancel)
    tell(28, 'Đang giải mã ảnh thu nhỏ của video B')
    frames_b = _gray_frames(b, min(durations[1], window + 1), rate, cancel)
    if min(len(frames_a), len(frames_b)) < 2:
        raise ValueError('Không đủ khung hình để đối chiếu.')
    sample_count = max(2, min(int(requested_samples), 96))
    last = min(len(frames_a), len(frames_b), max(2, int(window * rate))) - 1
    indices = np.unique(np.linspace(0, last, min(sample_count, last + 1)).astype(int))
    tell(42, 'Đang căn khung hình trong khoảng +/-1 giây')
    af = frames_a.astype(float).reshape(len(frames_a), -1)
    bf = frames_b.astype(float).reshape(len(frames_b), -1)
    az = af - af.mean(1)[:, None]
    bz = bf - bf.mean(1)[:, None]
    an, bn = np.linalg.norm(az, axis=1), np.linalg.norm(bz, axis=1)
    candidates = []
    for shift in range(-rate, rate + 1):
        bi = indices[(indices + shift >= 0) & (indices + shift < len(frames_a)) & (indices < len(frames_b))]
        if len(bi) < max(2, len(indices) * .75):
            continue
        ai = bi + shift
        denom = an[ai] * bn[bi]
        cor = np.divide((az[ai] * bz[bi]).sum(1), denom, out=np.zeros(len(bi)), where=denom > 1e-15)
        mae = np.mean(abs(af[ai] - bf[bi]), axis=1)
        # Flat frames use MAE; otherwise normalized structure drives alignment.
        scores = np.where(denom > 1e-15, cor, 1 - mae / 255)
        candidates.append((float(scores.mean()), -abs(shift), shift))
    shift = max(candidates)[2] if candidates else 0
    mapping = []
    for bi in indices:
        ai = int(bi) + shift
        if not 0 <= ai < len(frames_a):
            continue
        da, db = _dhash(frames_a[ai]), _dhash(frames_b[int(bi)])
        mapping.append({'a_frame': ai, 'b_frame': int(bi), 'a_time_seconds': ai / rate,
                        'b_time_seconds': int(bi) / rate, 'dhash_distance_bits': (da ^ db).bit_count(),
                        'luma_correlation': _corr(af[ai], bf[int(bi)]),
                        'luma_mae': float(np.mean(abs(af[ai] - bf[int(bi)])))})
    correlations = [r['luma_correlation'] for r in mapping if r['luma_correlation'] is not None]
    result['metrics']['video'] = {'sample_count': len(mapping), 'sampling_fps': rate,
        'reference_offset_seconds': shift / rate, 'reference_offset_definition': 'Thời điểm A = thời điểm B + offset',
        'mean_dhash_distance_bits': float(np.mean([r['dhash_distance_bits'] for r in mapping])),
        'mean_luma_correlation': float(np.mean(correlations)) if correlations else None,
        'mean_luma_mae': float(np.mean([r['luma_mae'] for r in mapping])),
        'common_width': 96, 'common_height': 54, 'coverage_seconds': window,
        'coverage_full_duration': window >= max(durations) - .01,
        'note': 'dHash có 64 bit, khoảng cách nhỏ biểu thị cấu trúc mẫu gần nhau. Ảnh xám bị đổi tỷ lệ về 96x54. Căn thô theo bước 1/12 giây, cảnh tĩnh/lặp dễ mơ hồ. Không phải tỷ lệ nội dung còn lại hay điểm Shopee.'}
    frame_csv = directory / 'frame_samples.csv'
    with frame_csv.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(mapping[0]))
        writer.writeheader()
        writer.writerows(mapping)
    result['artifacts'] += [str(frame_csv), str(_contact_sheet(frames_a, frames_b, mapping, directory))]
    tell(53, 'Đang đối chiếu âm thanh mono')
    has_audio = [any(s.get('codec_type') == 'audio' for s in p['streams']) for p in probes]
    if all(has_audio):
        samples = []
        for path in [a, b]:
            raw, _ = _run([_tool('ffmpeg'), '-hide_banner', '-nostdin', '-v', 'error', '-i', path,
                           '-t', str(window), '-map', '0:a:0', '-vn', '-ac', '1', '-ar', '8000',
                           '-acodec', 'pcm_f32le', '-f', 'f32le', '-'], cancel)
            samples.append(np.frombuffer(raw, dtype='<f4').copy())
        audio = _audio_lag(*samples)
        audio.update({'available': all(len(s) >= 64 for s in samples), 'coverage_seconds': window, 'sample_rate': 8000,
                      'rms_a_dbfs': _rms_dbfs(samples[0]), 'rms_b_dbfs': _rms_dbfs(samples[1]),
                      'decoded_samples_a': len(samples[0]), 'decoded_samples_b': len(samples[1]),
                      'raw_correlation': _corr(samples[0][:min(map(len, samples))], samples[1][:min(map(len, samples))])})
        result['metrics']['audio'] = audio
    else:
        result['metrics']['audio'] = {'available': False, 'has_audio_a': has_audio[0], 'has_audio_b': has_audio[1], 'note': 'Ít nhất một video không có audio; không thực hiện phép đo âm thanh.'}
    decoded = {'performed': bool(options.get('full_decode', False))}
    if decoded['performed']:
        tell(65, 'Đang tính hash dữ liệu giải mã toàn bộ video A')
        dh = [_decoded_hashes(a, cancel)]
        tell(78, 'Đang tính hash dữ liệu giải mã toàn bộ video B')
        dh.append(_decoded_hashes(b, cancel))
        decoded.update({'hashes_a': dh[0], 'hashes_b': dh[1],
                        'video_identical': dh[0].get('video') == dh[1].get('video'),
                        'audio_identical': (dh[0].get('audio') == dh[1].get('audio')) if all(has_audio) else None,
                        'video_timing_metadata_equal': all(videos[0].get(k) == videos[1].get(k) for k in ['width', 'height', 'avg_frame_rate', 'duration', 'start_time']),
                        'note': 'Hash toàn bộ chuỗi mẫu giải mã, video chuẩn yuv420p và audio float32 theo FFmpeg hiện tại. Hash không chứa PTS, FPS, nhãn màu hoặc cách phát; cùng hash mẫu chưa đủ xác nhận trình chiếu giống hệt. Khác độ phân giải hoặc lấy mẫu có thể khác hash dù cùng cảnh.'})
    result['metrics']['decoded'] = decoded
    if options.get('quality', False):
        tell(88, 'Đang đo SSIM và PSNR ở cùng kích thước')
        result['metrics']['quality'] = _quality(a, b, window, shift / rate, directory, cancel)
        result['artifacts'] += [str(p) for p in directory.glob('*.log')]
    else:
        result['metrics']['quality'] = {'performed': False, 'note': 'Chưa bật phép đo SSIM/PSNR.'}
    result['summary'] = {'Tệp giống hệt': 'Có' if hashes[0] == hashes[1] else 'Không',
        'Số cặp khung mẫu': len(mapping), 'Khoảng cách dHash trung bình / 64': round(result['metrics']['video']['mean_dhash_distance_bits'], 3),
        'Tương quan ảnh mẫu': round(result['metrics']['video']['mean_luma_correlation'], 6) if correlations else 'Không xác định',
        'Đã kiểm tra hash giải mã toàn bộ': 'Có' if decoded['performed'] else 'Chưa',
        'Kết quả kiểm duyệt Shopee': 'Chưa kiểm chứng trên nền tảng'}
    if decoded['performed']:
        result['summary']['Hình giải mã giống hệt'] = 'Có' if decoded['video_identical'] else 'Không'
        result['summary']['Tiếng giải mã giống hệt'] = 'Có' if decoded.get('audio_identical') else ('Không' if all(has_audio) else 'Không áp dụng')
    if [_sha(path, cancel) for path in (a, b)] != hashes:
        raise RuntimeError('Tệp nguồn đã thay đổi trong lúc đối chiếu. Chạy lại với bản nguồn cố định.')
    result['metrics']['file']['source_files_unchanged'] = True
    tell(97, 'Đang xuất báo cáo và dữ liệu đối chiếu')
    _write_report(result, directory)
    tell(100, 'Đã đối chiếu xong hai video')
    return result
