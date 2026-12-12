"""Read-only draft/export history checks and a separate local visual cache."""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import sqlite3
import tempfile
import time

import engine
from visual_review import analyze_video, compare_fingerprints


# Bound only new legacy decodes, not comparisons against stored fingerprints.
_MAX_DECODES = 8
_MAX_SECONDS = 12
_MAX_RESULTS = 24
# Avoid a broken or exceptionally long file consuming the backfill budget on
# every draft in a batch. A changed file stamp bypasses the short cooldown.
_RETRY_AFTER = {}


def _dict(value):
    return value if isinstance(value, dict) else {}


def _text(value):
    return value.strip() if isinstance(value, str) else ''


def _valid(fp):
    return isinstance(fp, dict) and compare_fingerprints(fp, fp)['similar']


def _entry(row, preview, channels):
    result = _dict(row.get('result'))
    metrics = row if preview else _dict(result.get('metrics'))
    review = _dict(metrics.get('review'))
    options = _dict(row.get('options'))
    source = row.get('source') or result.get('source')
    if isinstance(source, list):
        source = source[0] if source else ''
    source = _text(source)
    name = _text(row.get('name')) or source
    output = _text(row.get('preview_path') if preview else row.get('output') or result.get('output'))
    channel_id = (_text(row.get('target_channel_id')) or _text(row.get('channel_id'))
                  or _text(options.get('target_channel_id')))
    segments = metrics.get('segments')
    return dict(kind='preview' if preview else 'export',
                channel=_text(row.get('channel_name')) or channels.get(channel_id) or 'Chưa chọn kênh',
                name=PureWindowsPath(name or output).name or 'Video',
                source=source, output=output,
                source_hash=_text(metrics.get('source_sha256')).lower(),
                output_hash=_text(metrics.get('output_sha256') or metrics.get('preview_sha256')).lower(),
                segment_hashes={_text(_dict(s).get('source_sha256')).lower()
                                for s in segments if isinstance(s, dict)} if isinstance(segments, list) else set(),
                source_fp=_dict(review.get('source_visual')).get('fingerprint'),
                output_fp=_dict(review.get('output_visual')).get('fingerprint'))


def _snapshot(db, draft_id, cancel):
    # Release the read transaction before probing files. A GUI commit should
    # never be held up by decoding a legacy export.
    entries, channels, invalid = [], {}, 0
    with closing(sqlite3.connect(db.as_uri() + '?mode=ro', uri=True, timeout=.5)) as conn:
        conn.execute('PRAGMA query_only=ON')
        for ident, data in conn.execute("SELECT id,data FROM records WHERE collection='channels'"):
            engine._cancel(cancel)
            try:
                channels[ident] = _text(_dict(json.loads(data)).get('name'))
            except (ValueError, TypeError):
                pass
        for collection, ident, data in conn.execute(
                "SELECT collection,id,data FROM records WHERE collection IN ('drafts','history') ORDER BY rowid DESC"):
            engine._cancel(cancel)
            preview = collection == 'drafts'
            if preview and ident == draft_id:
                continue
            try:
                row = json.loads(data)
                if not isinstance(row, dict):
                    raise ValueError
            except (ValueError, TypeError):
                invalid += 1
                continue
            if preview:
                if row.get('status') not in ('ready', 'exported'):
                    continue
            elif (row.get('kind') not in ('clean', 'render', 'auto_export')
                  # Users can re-label a previously successful export from History.
                  or row.get('status') not in ('exported', 'completed', 'checked', 'posted', 'restricted')):
                continue
            entries.append(_entry(row, preview, channels))
    return entries, invalid


class _Backfill:
    """Only derived numbers are cached, never a path, storyboard or transcript."""

    def __init__(self, folder, cancel):
        self.root = folder / 'review_cache_v1'
        self.cancel = cancel
        self.deadline = time.monotonic() + _MAX_SECONDS
        self.remaining = _MAX_DECODES
        self.deferred = 0
        self.seen = {}

    def is_set(self):
        return (self.cancel is not None and self.cancel.is_set()) or time.monotonic() >= self.deadline

    def lookup(self, filename, expected):
        engine._cancel(self.cancel)
        attempt = None
        # A validated output digest identifies the saved export even if the user
        # has since moved it. Older records without a digest need a file stamp.
        try:
            path = Path(filename)
            if len(expected) == 64 and all(c in '0123456789abcdef' for c in expected):
                key = expected
            else:
                expected = ''
                stats = path.stat()
                token = f'{path.resolve()}\0{stats.st_size}\0{stats.st_mtime_ns}'
                key = hashlib.sha256(token.encode('utf-8')).hexdigest()
            if key in self.seen:
                return self.seen[key]
            file = self.root / (key + '.json')
            if file.is_file() and file.stat().st_size <= 4096:
                try:
                    fp = json.loads(file.read_text(encoding='utf-8'))
                    if _valid(fp):
                        self.seen[key] = fp
                        return fp
                except (ValueError, OSError):
                    pass
            if not filename or not path.is_file():
                return None
            stamp = path.stat()
            token = f'{key}\0{path.resolve()}\0{stamp.st_size}\0{stamp.st_mtime_ns}'
            attempt = hashlib.sha256(token.encode('utf-8')).digest()
            if _RETRY_AFTER.get(attempt, 0) > time.monotonic():
                return None
            if self.remaining <= 0 or self.is_set():
                self.deferred += 1
                return None
            self.remaining -= 1
            self.root.mkdir(exist_ok=True)
            if len(_RETRY_AFTER) >= 512:
                _RETRY_AFTER.pop(next(iter(_RETRY_AFTER)), None)
            _RETRY_AFTER[attempt] = time.monotonic() + 60
            if expected and engine._sha(path, self) != expected:
                # Never cache a replacement file as if it were the saved export.
                return None
            with tempfile.TemporaryDirectory(dir=self.root, prefix='read_') as scratch:
                fp = analyze_video(path, scratch, cancel=self)['fingerprint']
                current = path.stat()
                if (current.st_size, current.st_mtime_ns) != (stamp.st_size, stamp.st_mtime_ns):
                    return None
                self.seen[key] = fp
                _RETRY_AFTER.pop(attempt, None)
                temp = Path(scratch) / 'fp.json'
                temp.write_text(json.dumps(fp), encoding='utf-8')
                temp.replace(file)
                return fp
        except InterruptedError:
            if self.cancel is not None and self.cancel.is_set():
                _RETRY_AFTER.pop(attempt, None)
            engine._cancel(self.cancel)
            if time.monotonic() < self.deadline:
                raise
            self.deferred += 1
        except (OSError, ValueError, RuntimeError, OverflowError):
            # Missing, incompatible, read-only and damaged legacy media should
            # affect only the coverage count, not preparation of this draft.
            pass
        return None


def _check(item, digest, source_fp, preview_fp, backfill):
    if digest and digest == item['source_hash']:
        return 1., 'Trùng SHA-256 với tệp nguồn'
    if digest and digest == item['output_hash']:
        return 1., 'Nguồn trùng SHA-256 với video đã dựng'
    if digest and digest in item['segment_hashes']:
        return 1., 'Tệp nguồn đã được dùng trong một đoạn dựng'
    if source_fp is None and preview_fp is None:
        return None, ''
    best, basis = 0., ''
    covered = False
    for side, label in [('output', 'bản dựng cũ'), ('source', 'nguồn cũ')]:
        fp = item[side + '_fp']
        # Old exports store only their finished file. Multi-clip render source
        # hashes were checked above, not treated as the content of the output.
        if not _valid(fp):
            if side != 'output' and item['kind'] != 'preview':
                continue
            fp = backfill.lookup(item[side], item[side + '_hash'])
            if fp is None:
                continue
        covered = True
        for current, name in ((source_fp, 'Nguồn'), (preview_fp, 'Bản mới')):
            comp = compare_fingerprints(current, fp)
            if comp['similar'] and comp['score'] > best:
                best, basis = comp['score'], f'{name} có hình gần giống {label}'
    return (best, basis) if covered else (None, '')


def find_matches(db_path, draft_id, source_sha256, source_fp, preview_fp, cancel=None, progress=None):
    """Scan all ready drafts and recorded video exports, including other channels.

    'checked' counts exact hits or records with comparable images. Cold legacy
    files that cannot be compared in this pass are counted separately.
    """
    engine._cancel(cancel)
    engine._tell(progress, 0, 'Đang đọc lịch sử dựng trên máy...')
    answer = {'matches': [], 'checked': 0, 'skipped': 0, 'warnings': []}
    try:
        db = Path(db_path).expanduser().resolve()
        entries, invalid = _snapshot(db, draft_id, cancel)
    except InterruptedError:
        raise
    except (sqlite3.Error, OSError, TypeError, ValueError):
        answer['warnings'].append('Chưa đọc được lịch sử trên máy. Chưa thể đối chiếu với các bản trước.')
        return answer
    answer['skipped'] = invalid
    backfill = _Backfill(db.parent, cancel)
    digest = _text(source_sha256).lower()
    source_fp = source_fp if _valid(source_fp) else None
    preview_fp = preview_fp if _valid(preview_fp) else None
    for i, item in enumerate(entries):
        engine._cancel(cancel)
        if i % 10 == 0 or i < _MAX_DECODES:
            engine._tell(progress, 5 + 90 * i / len(entries),
                         f"Đang đối chiếu lịch sử {i + 1}/{len(entries)}...")
        score, basis = _check(item, digest, source_fp, preview_fp, backfill)
        if score is None:
            answer['skipped'] += 1
            continue
        answer['checked'] += 1
        if basis:
            answer['matches'].append({'name': item['name'], 'channel': item['channel'],
                                      'kind': item['kind'], 'basis': basis, 'score': score})
    count = len(answer['matches'])
    if count:
        answer['matches'].sort(key=lambda m: (-m['score'], m['kind'] != 'export'))
        answer['matches'] = answer['matches'][:_MAX_RESULTS]
        best = answer['matches'][0]
        answer['warnings'].append(
            f"Có {count} bản dùng chung nguồn hoặc có hình gần giống trong lịch sử. "
            f"Kiểm tra {best['name']} ({best['channel']}) trước khi xuất.")
        if count > _MAX_RESULTS:
            answer['warnings'].append(f'Hiển thị {_MAX_RESULTS} kết quả khớp nhất trong {count} bản trên.')
    if answer['skipped']:
        answer['warnings'].append(f"Có {answer['skipped']} bản chưa đối chiếu được do thiếu dữ liệu, "
                                  "tệp đã thay đổi hoặc chưa kịp đọc.")
    if backfill.deferred:
        answer['warnings'].append('Một số video cũ sẽ được đọc tiếp trong lần đối chiếu sau.')
    engine._tell(progress, 100, 'Đã đối chiếu các bản xem trước và video từng xuất.')
    engine._cancel(cancel)
    return answer
