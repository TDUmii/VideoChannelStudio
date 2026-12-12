"""Bounded, local visual review for drafts and the user's own export library."""
from __future__ import annotations

import base64
import math
import os
from pathlib import Path
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import engine


_RATE = 8
_EDGE = 24
_PICKS = 16
_MAX_TILES = 12
_MAX_SCENES = 64


def _fingerprint(frames, end):
    # Use a uniform timeline without a long motionless outro. Each observation
    # stores coarse spatial luma and mean RGB, so flat blue and red differ too.
    picks = np.rint(np.linspace(0, end - 1, _PICKS)).astype(int)
    rgb = frames[picks].reshape(_PICKS, 8, 3, 8, 3, 3).mean(axis=(2, 4))
    luma = (rgb @ [.299, .587, .114]).reshape(_PICKS, 64)
    values = np.concatenate([luma, rgb.mean(axis=(1, 2))], axis=1)
    encoded = base64.b64encode(np.rint(values).astype('u1').tobytes()).decode('ascii')
    return {'v': 1, 'samples': encoded}


def _decode(value):
    if not isinstance(value, dict) or value.get('v') != 1:
        return None
    samples = value.get('samples')
    if not isinstance(samples, str) or len(samples) != 4 * math.ceil(_PICKS * 67 / 3):
        return None
    try:
        raw = base64.b64decode(samples, validate=True)
        return np.frombuffer(raw, np.uint8).reshape(_PICKS, 67).astype('f4')
    except ValueError:
        return None


def compare_fingerprints(a, b):
    """Compare local appearance and order. No moderation or authorship inference."""
    left, right = _decode(a), _decode(b)
    if left is None or right is None:
        return {'similar': False, 'score': 0.0}
    diff = np.abs(left - right)
    # Cap isolated changes e.g. a single frame crossing a cut after fps conversion.
    error = .8 * diff[:, :64].mean(axis=1) + .2 * diff[:, 64:].mean(axis=1)
    score = float(1 - np.minimum(error / 64., 1.).mean())
    return {'similar': score >= .74, 'score': round(score, 4)}


def _orientation(stream):
    width, height = int(stream['width']), int(stream['height'])
    for side in stream.get('side_data_list', []):
        if abs(round(float(side.get('rotation', 0)) / 90)) % 2:
            return height, width
    return width, height


def _sample(source, root, duration, stream, progress, cancel):
    width, height = _orientation(stream)
    tw, th = (202, 322) if width < height else (300, 192)
    count = min(_MAX_TILES, max(1, math.ceil(duration * 2)))
    interval = duration / count
    # One decode. At 30 minutes the compact analysis stream takes <25 MB.
    # Limit each output independently in case timestamps disagree with duration.
    split = (
        '[0:v:0]setpts=PTS-STARTPTS,split=2[measure][tiles];'
        f'[measure]fps={_RATE}:round=up:eof_action=pass,'
        f'scale={_EDGE}:{_EDGE}:flags=area,format=rgb24[small];'
        f'[tiles]fps={1 / interval:.12f}:round=up:eof_action=pass,'
        f'scale={tw}:{th}:force_original_aspect_ratio=decrease:flags=area,'
        f'pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2:color=0x122535,format=rgb24[thumbs]')
    with tempfile.TemporaryDirectory(prefix='visual_', dir=root) as scratch:
        raw = Path(scratch) / 'samples.rgb'
        thumbs = engine.run_command(
            ['ffmpeg', '-nostdin', '-hide_banner', '-v', 'error', '-stats',
             '-i', source, '-filter_complex', split,
             '-map', '[small]', '-frames:v', str(math.ceil(duration * _RATE)),
             '-c:v', 'rawvideo', '-f', 'rawvideo', raw,
             '-map', '[thumbs]', '-frames:v', str(count),
             '-c:v', 'rawvideo', '-f', 'rawvideo', 'pipe:1'],
            binary=True, cancel=cancel, timeout=max(90, duration * 3), duration=duration,
            progress=lambda p, _: engine._tell(progress, 4 + p * .73, 'Đang lấy mẫu hình và chuyển cảnh...'))
        engine._cancel(cancel)
        frames = np.fromfile(raw, dtype=np.uint8).reshape(-1, _EDGE, _EDGE, 3)
    tiles = np.frombuffer(thumbs, np.uint8).reshape(-1, th, tw, 3)
    if not len(frames) or not len(tiles):
        raise RuntimeError('Không lấy được hình để duyệt cảnh. Kiểm tra lại tệp video.')
    return frames, tiles, interval


def _motion(frames, duration, cancel):
    """Estimate near-still spans and substantial visual changes at sample cadence."""
    changes = np.zeros(len(frames))
    band_score = np.zeros(2)
    still_from = 0
    best_start = best_end = 0
    for start in range(0, len(frames), 128):
        engine._cancel(cancel)
        group = frames[max(0, start - 1):start + 128].astype('i2')
        delta = np.abs(np.diff(group, axis=0))
        first = max(start, 1)
        changes[first:first + len(delta)] = delta.mean(axis=(1, 2, 3))
        for pos, band in enumerate((slice(0, 5), slice(-5, None))):
            # Prefer the area with less detail and movement for optional text.
            band_score[pos] += np.abs(np.diff(group[:, band], axis=2)).sum() + delta[:, band].sum()
        still = (changes[first:first + len(delta)] <= .75) & ((delta > 6).mean(axis=(1, 2, 3)) < .004)
        for i, adjacent in enumerate(still, first):
            # Compare with the run's first image to avoid labelling slow pans as freezes.
            if not adjacent or np.abs(frames[i].astype('i2') - frames[still_from]).mean() > 1.25:
                still_from = i
            if i - still_from > best_end - best_start:
                best_start, best_end = still_from, i
    hold_end = min(duration, (best_end + 1) / _RATE)
    hold = max(0., hold_end - best_start / _RATE) if best_end > best_start else 0.
    if hold < .5:
        hold, best_start = 0., 0
    active = best_start if hold >= 2 and best_end == len(frames) - 1 and best_start >= 2 * _RATE else len(frames)
    # Strong isolated changes give more useful boundaries than every fast pan.
    cuts = []
    for i in np.argsort(-changes):
        if changes[i] < 25 or len(cuts) == _MAX_SCENES - 1:
            break
        if min(i, len(frames) - i) < 3 or any(abs(i - j) < 4 for j in cuts):
            continue
        if changes[i] > 1.6 * np.median(changes[max(0, i - 4):i + 5]):
            cuts.append(int(i))
    bounds = [0, *sorted(cuts), len(frames)]
    scenes = []
    for a, b in zip(bounds, bounds[1:]):
        moving = changes[a + 1:b]
        scenes.append({'start': a / _RATE, 'end': round(duration, 4) if b == len(frames) else b / _RATE,
                       'motion': round(float(moving.mean()), 3) if moving.size else 0.})
    return {'scenes': scenes, 'motion': round(float(changes[1:].mean()), 3) if len(changes) > 1 else 0.,
            'freeze_seconds': round(hold, 3), 'freeze_start': best_start / _RATE,
            'preferred_text_band': 'top' if band_score[0] <= band_score[1] else 'bottom',
            'fingerprint': _fingerprint(frames, active)}


def _storyboard(tiles, interval, cancel):
    count, h, w, _ = tiles.shape
    cols = min(count, 4 if w < h else 3)
    gap, label = 12, 42
    size = (gap + cols * (w + gap), gap + math.ceil(count / cols) * (h + gap + label))
    image = Image.new('RGB', size, '#122535')
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype(str(Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts/segoeuib.ttf'), 18)
    except OSError:
        font = ImageFont.load_default()
    for i, tile in enumerate(tiles):
        engine._cancel(cancel)
        x, y = gap + (i % cols) * (w + gap), gap + (i // cols) * (h + label + gap)
        image.paste(Image.fromarray(tile), (x, y))
        draw.rectangle((x, y + h, x + w - 1, y + h + label - 1), fill='#1C3B4D')
        draw.text((x + 11, y + h + 8), f'#{i+1:02d}', font=font, fill='#A6F3D7')
        minutes, remainder = divmod(round(i * interval, 1), 60)
        draw.text((x + 77, y + h + 8), f'{int(minutes):02d}:{remainder:04.1f}', font=font, fill='white')
    return image


def analyze_video(path, folder, cancel=None, progress=None):
    """Return JSON-safe local review data and a numbered sampling sheet."""
    engine._cancel(cancel)
    source = engine._source(path)
    stamp = source.stat()
    engine._tell(progress, 1, 'Đang kiểm tra hình ảnh...')
    info = engine.probe(source, cancel)
    stream = engine._video(info)
    duration = engine._duration(info)
    try:
        video_duration = float(stream.get('duration'))
        if 0 < video_duration < duration:
            duration = video_duration
    except (TypeError, ValueError):
        pass
    if duration > 1800:
        raise ValueError('Duyệt cảnh hỗ trợ tối đa 30 phút mỗi video.')
    root = Path(folder).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    frames, tiles, interval = _sample(source, root, duration, stream, progress, cancel)
    engine._tell(progress, 80, 'Đang tìm cảnh chuyển và đoạn ít chuyển động...')
    result = _motion(frames, duration, cancel)
    engine._tell(progress, 92, 'Đang ghép bảng ảnh để duyệt...')
    sheet = _storyboard(tiles, interval, cancel)
    warnings = []
    if result['freeze_seconds'] >= 2.:
        warnings.append(f"Hình gần như đứng yên khoảng {result['freeze_seconds']:.1f} giây "
                        f"từ giây {result['freeze_start']:.1f}. Xem lại đoạn này trước khi xuất.")
    current = source.stat()
    if (current.st_size, current.st_mtime_ns) != (stamp.st_size, stamp.st_mtime_ns):
        raise RuntimeError('Tệp nguồn đã thay đổi trong khi duyệt cảnh.')
    width, height = _orientation(stream)
    engine._cancel(cancel)
    with tempfile.NamedTemporaryFile(dir=root, suffix='.jpg', prefix='storyboard_', delete=False) as f:
        target = Path(f.name)
    try:
        sheet.save(target, quality=92)
        result.update(contact_sheet=str(target), warnings=warnings, duration=duration,
                      layout='plain' if width < height else 'blur_background',
                      sample_rate=_RATE, sample_count=len(frames),
                      contact_times=[round(i * interval, 3) for i in range(len(tiles))])
        engine._tell(progress, 100, 'Đã tạo bảng ảnh và kiểm tra chuyển động.')
        engine._cancel(cancel)
        return result
    except BaseException:
        target.unlink(missing_ok=True)
        raise
