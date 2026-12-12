"""Commit the exact reviewed preview, without reencoding or modifying sources."""
from pathlib import Path
import hashlib
import re

from engine import _cancel, _report, _sha, _source, _tell, _workspace


def export_preview(draft, output_dir, progress=None, cancel=None):
    source = _source(draft['source'])
    preview = _source(draft['preview_path'])
    expected = draft['preview_sha256']
    if not expected or _sha(source, cancel) != draft['source_sha256']:
        raise ValueError('Nguồn đã thay đổi sau khi dựng xem trước. Hãy dựng lại rồi kiểm tra nội dung.')
    channel = draft.get('export_channel_name') or 'video'
    goal = draft.get('review', {}).get('goal', '')
    label = {'guide': 'chon-mua', 'review': 'kiem-tra'}.get(goal, 'video')
    stem = re.sub(r'[^\w-]+', '-', channel, flags=re.UNICODE).strip('-')[:24] or 'video'
    folder = _workspace(output_dir, 'auto_export', stem + '_' + source.stem[:20])
    filename = f'{stem}_{label}_{expected[:8]}.mp4'
    partial, output = folder / 'video.partial.mp4', folder / filename
    committed = False
    try:
        digest = hashlib.sha256()
        size = preview.stat().st_size
        copied = 0
        with preview.open('rb') as src, partial.open('xb') as dst:
            while chunk := src.read(1024 * 1024):
                _cancel(cancel)
                dst.write(chunk)
                digest.update(chunk)
                copied += len(chunk)
                _tell(progress, min(90, 90 * copied / max(1, size)), 'Đang lưu đúng bản đã xem trước...')
        if digest.hexdigest() != expected:
            raise ValueError('Tệp xem trước đã thay đổi. Hãy dựng lại và kiểm tra bản mới.')
        if _sha(source, cancel) != draft['source_sha256']:
            raise ValueError('Nguồn thay đổi trong lúc xuất. Bản xuất chưa được lưu.')
        result = {'kind': 'auto_export', 'source': str(source), 'output': str(output),
                  'summary': {'Kênh': channel, 'Kết quả': 'Đã lưu đúng hình và tiếng của bản xem trước',
                              'Bản nguồn': 'Giữ nguyên', 'Mã hóa lại khi xuất': False,
                              'Âm thanh': 'Giọng AI đã kiểm tra' if draft.get('narration_mode') == 'ai' else 'Giữ tiếng nguồn'},
                  'metrics': {'draft_id': draft['id'], 'revision': draft['revision'],
                              'review': draft.get('review', {}), 'channel_id': draft.get('export_channel_id', ''),
                              'source_sha256': draft['source_sha256'], 'preview_sha256': expected,
                              'output_sha256': expected, 'exact_preview_copy': True,
                              'narration_mode': draft.get('narration_mode'),
                              'transcript': draft.get('transcript', ''), 'warnings': draft.get('warnings', []),
                              'market': draft.get('market', 'vn'), 'source_transcript': draft.get('source_transcript', ''),
                              'source_language': draft.get('source_language', ''), 'target_language': draft.get('target_language', ''),
                              'tts_provider': draft.get('tts_provider', ''), 'translation_provider': draft.get('translation_provider', ''),
                              'translation_review_required': bool(draft.get('translation_review_required')),
                              'content_review_confirmed': bool(draft.get('content_review_confirmed'))},
                  'artifacts': [str(output)]}
        result = _report(folder, result, 'Xuất bản dựng tự động đã xem trước')
        _cancel(cancel)
        partial.replace(output)
        committed = True
        return result
    finally:
        partial.unlink(missing_ok=True)
        if not committed:
            for name in ('report.json', 'report.html'):
                (folder / name).unlink(missing_ok=True)
