"""VideoChannel Studio: serial, cancellable local media workspace."""
from __future__ import annotations

import argparse
from collections import deque
from contextlib import contextmanager
import json
import logging
import math
import os
from pathlib import Path
import sys
import string
import threading
import traceback
import uuid

from PySide6.QtCore import QObject, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QFont, QIcon
from PySide6.QtWidgets import QApplication

from store import Store, now
from version import VERSION
VIDEO_EXTENSIONS = {'.mp4', '.mov', '.m4v', '.mkv', '.webm', '.avi', '.mts', '.m2ts'}


def ratio(value):
    try:
        a, _, b = str(value).partition('/')
        return round(float(a) / float(b or 1), 6)
    except (ValueError, ZeroDivisionError):
        return 0.


class Worker(QThread):
    advanced = Signal(str, float, str)
    succeeded = Signal(str, dict)
    failed = Signal(str, str, bool)

    def __init__(self, job, action, parent=None):
        super().__init__(parent)
        self.job = job
        self.action = action
        self.cancel = threading.Event()
        self.outcome = None

    def run(self):
        try:
            result = self.action(lambda p, m: self.advanced.emit(self.job['id'], float(p), str(m)), self.cancel)
            # Engines check cancellation before committing outputs. Once returned,
            # the committed result stays completed even if Cancel arrived just after.
            self.outcome = ('success', result)
            self.succeeded.emit(self.job['id'], result)
        except InterruptedError as exc:
            self.outcome = ('error', str(exc), True)
            self.failed.emit(self.job['id'], str(exc), True)
        except Exception as exc:
            logging.exception('Job %s failed', self.job['id'])
            self.outcome = ('error', str(exc) or type(exc).__name__, False)
            self.failed.emit(self.job['id'], str(exc) or type(exc).__name__, False)


class Controller(QObject):
    library_changed = Signal(list)
    job_changed = Signal(dict)
    history_changed = Signal(list)
    channels_changed = Signal(list)
    analysis_ready = Signal(dict)
    comparison_ready = Signal(dict)
    transcription_ready = Signal(dict)
    voice_ready = Signal(dict)
    translation_ready = Signal(dict)
    drafts_changed = Signal(list)
    notice = Signal(str, str)
    settings_changed = Signal(dict)

    def __init__(self, store=None, parent=None):
        super().__init__(parent)
        self.store = store or Store()
        self.library = {x['id']: x for x in self.store.all('library')}
        self.drafts = {x['id']: x for x in self.store.all('drafts')}
        self.jobs = {x['id']: x for x in self.store.all('jobs')}
        for job in self.jobs.values():
            if job['status'] in ('queued', 'running'):
                job.update(status='cancelled', message='Phiên trước kết thúc trước khi hoàn tất. Có thể tạo lại tác vụ.')
                self.store.put('jobs', job)
                self._finish_import_error(job, 'Lần nhập trước chưa hoàn tất. Thêm lại tệp để thử lại.')
        self.pending = deque()
        self.worker = None
        self.actions = {}
        self._closing = False
        self._saving_shutdown_result = False
        self._draft_batch_depth = 0
        self._asr_cache = {}  # Serial worker reuses only the most recent identical audio analysis.
        self._drafts_dirty = False
        self._apply_tool_paths()
        for draft in self.drafts.values():
            if draft.get('status') in ('queued', 'preparing', 'exporting'):
                draft.update(status='ready' if draft.get('status') == 'exporting' and Path(draft.get('preview_path', '')).is_file() else 'cancelled',
                             message='Phiên trước đã dừng. Dựng lại hoặc xuất lại bản xem trước.')
                self.store.put('drafts', draft)

    def _apply_tool_paths(self):
        settings = self.store.settings()
        for field in ('ffmpeg', 'ffprobe'):
            value = settings.get(field, '')
            if value:
                os.environ['VCS_' + field.upper()] = value
            else:
                os.environ.pop('VCS_' + field.upper(), None)

    def get_state(self):
        try:
            import engine
            tools = engine.tool_status()
        except Exception as exc:
            tools = {'error': str(exc)}
        try:
            from speech import speech_status
            speech = speech_status()
        except Exception as exc:
            speech = {'asr_available': False, 'tts_available': False, 'voices': [], 'error': str(exc)}
        return {'library': list(self.library.values()), 'jobs': list(self.jobs.values()),
                'history': list(reversed(self.store.all('history'))), 'channels': self.store.all('channels'),
                'point_events': list(reversed(self.store.all('point_events'))), 'settings': self.store.settings(),
                'tool_status': tools, 'speech_status': speech, 'drafts': list(self.drafts.values()), 'version': VERSION}

    def _output_dir(self):
        path = Path(self.store.settings()['output_dir']).expanduser()
        path.mkdir(parents=True, exist_ok=True)
        return str(path)

    def _finish_import_error(self, job, message):
        item = self.library.get(job.get('item_id')) if job['kind'] == 'import' else None
        if item:
            item.update(importing=False, error=message)
            self.store.put('library', item)

    def _enqueue(self, kind, label, action, **extra):
        if self._closing:
            return
        job = {'id': uuid.uuid4().hex, 'kind': kind, 'label': label, 'status': 'queued',
               'progress': 0., 'message': 'Đang chờ', 'created_at': now(), **extra}
        self.jobs[job['id']] = job
        self.actions[job['id']] = action
        self.store.put('jobs', job)
        self.pending.append(job['id'])
        self.job_changed.emit(dict(job))
        QTimer.singleShot(0, self._next)
        return job['id']

    def _queue_spec(self, kind, label, spec, **extra):
        spec = json.loads(json.dumps({'version': 1, 'kind': kind, **spec}, ensure_ascii=False, allow_nan=False))
        return self._enqueue(kind, label, lambda p, c: self._execute_spec(spec, p, c), spec=spec, **extra)

    def _execute_spec(self, spec, progress, cancel):
        import engine
        kind = spec['kind']
        if kind == 'import':
            return self._import(dict(spec['item']), progress, cancel)
        if kind == 'analysis':
            return engine.inspect_video(spec['path'], spec['output_dir'], progress, cancel, deep=spec['deep'])
        if kind == 'clean':
            return engine.clean_video(spec['path'], spec['output_dir'], spec['options'], progress, cancel)
        if kind == 'render':
            return engine.render_video(spec['segments'], spec['output_dir'], spec['recipe'], progress, cancel)
        if kind == 'transcription':
            from speech import transcribe_video
            return transcribe_video(spec['path'], spec['output_dir'], options=spec['options'], progress=progress, cancel=cancel)
        if kind == 'voice':
            from speech import synthesize_voice
            return synthesize_voice(spec['text'], spec['output_dir'], options=spec['options'], progress=progress, cancel=cancel)
        if kind == 'translation':
            from google_audio import translate_text
            result = translate_text(spec['text'], source=spec['options'].get('source_language', 'auto'),
                                    target=spec['options'].get('target_language', 'tl'), progress=progress, cancel=cancel)
            return {**result, 'kind': 'translation', 'source': 'Văn bản nguồn do người dùng chọn', 'output': '',
                    'summary': {'Kết quả': 'Bản dịch Filipino cần kiểm tra trước khi tạo giọng', 'Xử lý': 'Google Translate online, chỉ văn bản'}}
        if kind == 'auto_preview':
            from autoedit import prepare_preview
            options = {**spec['options'], '_review_db': str(self.store.directory / 'studio.db'),
                       '_review_id': spec.get('draft_id', ''), '_asr_cache': self._asr_cache}
            return prepare_preview(spec['path'], spec['output_dir'], options=options, progress=progress, cancel=cancel)
        if kind == 'auto_export':
            from draft_export import export_preview
            return export_preview(spec['draft'], spec['output_dir'], progress=progress, cancel=cancel)
        if kind == 'comparison':
            from similarity import compare_videos
            result = compare_videos(spec['a'], spec['b'], spec['output_dir'], options=spec['options'], progress=progress, cancel=cancel)
            if spec.get('context'):
                import html
                result['summary']['Phạm vi đối chiếu'] = spec['context']
                Path(result['report_json']).write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
                report = Path(result['report_html'])
                report.write_text(report.read_text(encoding='utf-8').replace('</main>', '<p>' + html.escape(spec['context']) + '</p></main>'), encoding='utf-8')
            return result
        raise ValueError('Loại tác vụ không được hỗ trợ để thử lại.')

    @Slot()
    def _next(self):
        if self.worker is not None or self._closing:
            return
        while self.pending:
            ident = self.pending.popleft()
            job = self.jobs[ident]
            if job['status'] != 'queued':
                continue
            job.update(status='running', message='Đang xử lý')
            self.store.put('jobs', job)
            self.job_changed.emit(dict(job))
            if job['kind'] == 'auto_preview':
                self._auto_status(job, 'preparing')
            self.worker = Worker(job, self.actions[ident], self)
            self.worker.advanced.connect(self._advanced)
            self.worker.succeeded.connect(self._succeeded)
            self.worker.failed.connect(self._failed)
            self.worker.finished.connect(self._worker_finished)
            self.worker.start()
            break

    @Slot(str, float, str)
    def _advanced(self, ident, value, message):
        if self._closing:
            return
        job = self.jobs[ident]
        job.update(progress=max(0., min(100., value)), message=message)
        self.job_changed.emit(dict(job))

    @Slot(str, dict)
    def _succeeded(self, ident, result):
        if self._closing and not self._saving_shutdown_result:
            return
        job = self.jobs[ident]
        job.update(status='completed', progress=100., message='Hoàn tất', result=result, finished_at=now())
        if job['kind'] in ('auto_preview', 'auto_export'):
            draft = self.drafts.get(job.get('draft_id'))
            key = 'generating_job_id' if job['kind'] == 'auto_preview' else 'export_job_id'
            if draft and draft.get(key) == ident and draft.get('revision') == job.get('draft_revision'):
                if job['kind'] == 'auto_preview':
                    details = result['draft']
                    draft.update({k: details[k] for k in ('source_sha256', 'transcript', 'narration_mode', 'warnings', 'content_review_required', 'recipe',
                                  'asr_metrics', 'script_origin', 'voice_metrics', 'duration', 'voice_path', 'asr_profile', 'preprocess', 'language') if k in details})
                    draft.update({k: details[k] for k in ('market', 'source_transcript', 'source_language', 'target_language',
                                  'tts_provider', 'translation_provider', 'translation_metrics', 'translation_review_required') if k in details})
                    draft.update({k: details[k] for k in ('source_duration', 'output_duration', 'extension_seconds', 'duration_policy', 'original_duration', 'card_seconds', 'review') if k in details})
                    draft.update(status='ready', preview_path=result['output'],
                                 preview_sha256=details.get('output_sha256') or details.get('preview_sha256') or result['metrics']['output_sha256'],
                                 report_html=result.get('report_html', ''), message='Bản xem trước đã sẵn sàng.')
                    draft['content_review_required'] = draft.get('market') == 'ph' or details.get('narration_mode') == 'ai' or bool(details.get('content_review_required'))
                else:
                    draft.update(status='exported', output=result['output'], message='Đã xuất đúng bản xem trước.')
                self._save_draft(draft)
        if job['kind'] == 'import':
            item = result['item']
            if item['id'] in self.library:
                self.library[item['id']] = item
                self.store.put('library', item)
                if not self._closing:
                    self.library_changed.emit(list(self.library.values()))
        else:
            channel = self.store.get('channels', job.get('channel_id', '')) or {}
            record = self.store.put('history', {'id': ident, 'created_at': now(), 'kind': job['kind'],
                'channel_id': channel.get('id', ''), 'channel_name': channel.get('name', ''),
                'workflow': job.get('workflow', ''),
                'source': result.get('source', job.get('source', '')), 'output': result.get('output', ''),
                'status': 'exported' if job['kind'] in ('clean', 'render', 'voice', 'auto_export') else 'checked',
                'report_html': result.get('report_html', ''), 'report_json': result.get('report_json', ''),
                'message': '', 'result': result})
            if not self._closing:
                self.history_changed.emit(list(reversed(self.store.all('history'))))
            if job['kind'] == 'analysis' and not self._closing:
                self.analysis_ready.emit(result)
            if job['kind'] == 'comparison' and not self._closing:
                self.comparison_ready.emit(result)
            if job['kind'] == 'transcription' and not self._closing:
                self.transcription_ready.emit({**result, 'job_id': ident})
            if job['kind'] == 'voice' and not self._closing:
                self.voice_ready.emit({**result, 'job_id': ident})
            if job['kind'] == 'translation' and not self._closing:
                self.translation_ready.emit({**result, 'job_id': ident})
        self.store.put('jobs', job)
        if not self._closing:
            self.job_changed.emit(dict(job))
        if not self._closing and job['kind'] in ('clean', 'render', 'auto_export') and result.get('output'):
            self._follow_export(job, result)

    def _follow_export(self, job, result):
        settings = self.store.settings()
        if settings.get('auto_import_outputs', True):
            self.add_files([result['output']])
        if job.get('auto_compare', settings.get('auto_compare_outputs', False)):
            sources = result.get('source', job.get('source', ''))
            sources = [sources] if isinstance(sources, str) else sources
            if sources:
                context = ('So sánh bản xuất với nguồn đầu tiên; bản dựng có nhiều cảnh nên đây không phải đối chiếu toàn bộ dòng thời gian.'
                           if len(sources) > 1 else 'So sánh bản xuất với tệp nguồn. Nếu bản xuất đã cắt cảnh hoặc đổi tốc độ, các mốc thời gian không tương ứng hoàn toàn. Không dự đoán kết quả nhận diện của Shopee.')
                if job.get('workflow') == 'download_rework':
                    recipe = job['spec']['recipe']
                    edits = [{'caption_frame': 'khung chú thích', 'blur_background': 'ảnh chính đủ khung trên nền mờ', 'plain': 'giữ bố cục'}.get(recipe.get('layout'), 'bố cục theo cấu hình kênh')]
                    if recipe.get('title'):
                        edits.append('tiêu đề do người dùng nhập')
                    if recipe.get('caption'):
                        edits.append('chú thích do người dùng nhập')
                    if recipe.get('audio_path'):
                        edits.append('thay âm thanh')
                    if recipe.get('voice_path'):
                        edits.append('dùng giọng đọc đã tạo hoặc tệp lời đọc')
                    if recipe.get('audio_mix'):
                        edits.append('trộn thêm nhạc hoặc hiệu ứng âm thanh')
                    if recipe.get('subtitles_path'):
                        edits.append('chèn phụ đề')
                    if recipe.get('strip_encoder_sei'):
                        edits.append('yêu cầu bỏ SEI nhãn encoder khi an toàn; xem kết quả thực tế trong báo cáo xuất')
                    context += ' Bản sửa video tải về đã chọn: ' + '; '.join(edits) + '.'
                try:
                    self._compare_paths(sources[0], result['output'], {'full_decode': True},
                                        context=context, parent_job_id=job['id'], channel_id=job.get('channel_id', ''))
                except (ValueError, OSError) as exc:
                    self.notice.emit('warning', 'Đã xuất video nhưng chưa tạo được đối chiếu tự động: ' + str(exc))

    @Slot(str, str, bool)
    def _failed(self, ident, message, cancelled):
        if self._closing and not self._saving_shutdown_result:
            return
        job = self.jobs[ident]
        job.update(status='cancelled' if cancelled else 'failed', message=message, finished_at=now())
        self._auto_status(job, 'cancelled' if cancelled else 'failed', message)
        self.store.put('jobs', job)
        if job['kind'] == 'import' and job.get('item_id') in self.library:
            item = self.library[job['item_id']]
            item['error'] = message
            item['importing'] = False
            self.store.put('library', item)
            if not self._closing:
                self.library_changed.emit(list(self.library.values()))
        if not self._closing:
            self.job_changed.emit(dict(job))
        if not cancelled and not self._closing:
            self.notice.emit('error', message)

    @Slot()
    def _worker_finished(self):
        old = self.worker
        self.worker = None
        if old:
            self.actions.pop(old.job['id'], None)
            old.deleteLater()
        if not self._closing:
            QTimer.singleShot(0, self._next)

    def add_files(self, paths):
        existing = {str(Path(x['path']).resolve()).casefold(): x for x in self.library.values()}
        for raw in paths:
            path = Path(raw).expanduser()
            if not path.is_file() or path.suffix.lower() not in VIDEO_EXTENSIONS:
                self.notice.emit('warning', 'Bỏ qua tệp không phải video được hỗ trợ: ' + str(path))
                continue
            path = path.resolve()
            old = existing.get(str(path).casefold())
            if old and not old.get('error'):
                continue
            item = {'id': old['id'] if old else uuid.uuid4().hex, 'path': str(path), 'name': path.name, 'size': path.stat().st_size,
                    'duration': 0., 'width': 0, 'height': 0, 'fps': 0., 'video_codec': '', 'audio_codec': '', 'importing': True}
            existing[str(path).casefold()] = item
            self.library[item['id']] = item
            self.store.put('library', item)
            self._queue_spec('import', 'Đọc: ' + path.name, {'item': dict(item)}, item_id=item['id'])
        self.library_changed.emit(list(self.library.values()))

    def _import(self, item, progress, cancel):
        import engine
        progress(5, 'Đọc thông tin video')
        info = json.loads(engine.run_command(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', item['path']], cancel=cancel, timeout=60))
        if cancel.is_set():
            raise InterruptedError('Đã hủy nhập video.')
        vs = next((s for s in info['streams'] if s['codec_type'] == 'video' and not s.get('disposition', {}).get('attached_pic')), None)
        if vs is None:
            raise ValueError('Tệp không có luồng video.')
        audio = next((s for s in info['streams'] if s['codec_type'] == 'audio'), {})
        item.update(duration=float(info['format'].get('duration', 0)), width=int(vs.get('width', 0)),
                    height=int(vs.get('height', 0)), fps=ratio(vs.get('avg_frame_rate', '0/1')),
                    video_codec=vs.get('codec_name', ''), audio_codec=audio.get('codec_name', ''), importing=False)
        cache = self.store.directory / 'thumbnails'
        cache.mkdir(exist_ok=True)
        thumb = cache / (item['id'] + '.jpg')
        try:
            engine.run_command(['ffmpeg', '-hide_banner', '-nostdin', '-v', 'error', '-ss', str(min(.3, item['duration'] / 3)),
                '-i', item['path'], '-frames:v', '1', '-vf', 'scale=320:320:force_original_aspect_ratio=decrease', '-y', str(thumb)], cancel=cancel, timeout=60)
            if thumb.is_file():
                item['thumbnail'] = str(thumb)
        except InterruptedError:
            raise
        except Exception:
            logging.warning('Thumbnail unavailable for %s', item['path'], exc_info=True)
        progress(100, 'Đã đọc video')
        return {'item': item}

    def add_folder(self, path):
        folder = Path(path)
        if folder.is_dir():
            # Avoid following directory junctions when recursively importing.
            paths = []
            for root, dirs, names in os.walk(folder, followlinks=False):
                dirs[:] = [d for d in dirs if not (Path(root) / d).is_symlink() and not (getattr((Path(root) / d).lstat(), 'st_file_attributes', 0) & 0x400)]
                paths.extend(str(Path(root) / name) for name in names if Path(name).suffix.lower() in VIDEO_EXTENSIONS)
                if len(paths) > 2000:
                    self.notice.emit('warning', 'Mỗi lần nhập tối đa 2.000 video. Chọn thư mục nhỏ hơn.')
                    return
            self.add_files(paths)

    def remove_files(self, ids):
        for ident in ids:
            for job in list(self.jobs.values()):
                if job.get('item_id') == ident and job['status'] in ('queued', 'running'):
                    self.cancel_job(job['id'])
            if ident in self.library:
                del self.library[ident]
                self.store.remove('library', ident)
        self.library_changed.emit(list(self.library.values()))

    def _items(self, ids):
        items = [dict(self.library[x]) for x in ids if x in self.library]
        if not items:
            self.notice.emit('warning', 'Chọn ít nhất một video trong Thư viện.')
        if any(x.get('importing') for x in items):
            self.notice.emit('warning', 'Chờ đọc thông tin video xong trước khi xử lý.')
            return []
        if any(x.get('error') or not Path(x['path']).is_file() for x in items):
            self.notice.emit('error', 'Một tệp không đọc được hoặc đã di chuyển. Nhập lại tệp trước khi xử lý.')
            return []
        return items

    def analyze(self, ids, deep=True):
        import engine
        output = self._safe_output_dir()
        if not output:
            return
        for item in self._items(ids):
            self._queue_spec('analysis', 'Phân tích: ' + item['name'],
                {'path': item['path'], 'output_dir': output, 'deep': bool(deep)}, source=item['path'])

    def clean(self, ids, options):
        import engine
        output = self._safe_output_dir()
        if not output:
            return
        options = dict(options)
        for item in self._items(ids):
            self._queue_spec('clean', 'Làm sạch: ' + item['name'],
                {'path': item['path'], 'output_dir': output, 'options': options},
                source=item['path'], channel_id=options.get('channel_id', ''), **({'auto_compare': bool(options['auto_compare'])} if 'auto_compare' in options else {}))

    def compare(self, a_id, b_id, options):
        items = self._items([a_id, b_id])
        if len(items) != 2:
            return
        a, b = (it['path'] for it in items)
        return self._compare_paths(a, b, dict(options))

    def _compare_paths(self, a, b, options, context='', **extra):
        if not all(Path(p).is_file() for p in (a, b)):
            raise ValueError('Tệp nguồn hoặc bản xuất để đối chiếu không còn tồn tại.')
        output = self._safe_output_dir()
        if not output:
            return
        return self._queue_spec('comparison', 'Đối chiếu: ' + Path(a).name + ' / ' + Path(b).name,
            {'a': str(a), 'b': str(b), 'output_dir': output, 'options': dict(options), 'context': context}, source=[str(a), str(b)], **extra)

    def render(self, ids, recipe):
        import engine
        recipe = dict(recipe)
        try:
            segments = []
            selected = recipe.get('segments') or [{'id': x, 'start': 0., 'end': None} for x in ids]
            for segment in selected:
                item = self.library[segment['id']]
                if item.get('importing') or item.get('error'):
                    raise ValueError('Chờ đọc đủ video nguồn trước khi dựng.')
                segments.append({'path': item['path'], 'start': float(segment.get('start') or 0),
                                 'end': float(segment['end']) if segment.get('end') is not None else None})
            if not segments:
                raise ValueError('Thêm ít nhất một đoạn nguồn để dựng.')
            output = self._output_dir()
        except (ValueError, KeyError, OSError) as exc:
            self.notice.emit('error', str(exc))
            return
        channel = self.store.get('channels', recipe.get('channel_id', '')) or {}
        if channel:
            channel['recipe'] = {k: v for k, v in recipe.items() if k != 'segments'}
            self.store.put('channels', channel)
            self.channels_changed.emit(self.store.all('channels'))
        return self._queue_spec('render', 'Dựng: ' + (recipe.get('title') or channel.get('name', 'Phiên bản mới')),
            {'segments': segments, 'output_dir': output, 'recipe': recipe},
            source=[x['path'] for x in segments], channel_id=recipe.get('channel_id', ''),
            **({'auto_compare': bool(recipe['auto_compare'])} if 'auto_compare' in recipe else {}))

    def render_batch(self, ids, channel_ids, options=None):
        options = dict(options or {})
        try:
            ids, channel_ids = list(dict.fromkeys(ids)), list(dict.fromkeys(channel_ids))
            if not ids or not channel_ids:
                raise ValueError('Chọn ít nhất một video và một kênh để xuất hàng loạt.')
            if len(ids) * len(channel_ids) > 200:
                raise ValueError('Mỗi lần xuất tối đa 200 tác vụ. Chọn ít video hoặc kênh hơn.')
            if any(ident not in self.library for ident in ids):
                raise ValueError('Một video đã bị bỏ khỏi thư viện. Chọn lại nguồn.')
            items = self._items(ids)
            if len(items) != len(ids):
                return []
            channels = [self.store.get('channels', ident) for ident in channel_ids]
            if any(c is None for c in channels):
                raise ValueError('Một hồ sơ kênh không còn tồn tại. Chọn lại kênh.')
            start = self._finite_number(options.get('trim_start', 0), 'Điểm bắt đầu', 0, 1800)
            raw_end = options.get('trim_end')
            end = None if raw_end in (None, '') else self._finite_number(raw_end, 'Điểm kết thúc', 0, 1800)
            template = str(options.get('title_template', '{name} - {channel}'))
            parsed_template = list(string.Formatter().parse(template))
            if any(field is not None and (field not in ('name', 'channel') or spec or conversion) for _, field, spec, conversion in parsed_template):
                raise ValueError('Mẫu tiêu đề chỉ hỗ trợ {name} và {channel}, không hỗ trợ thuộc tính hay định dạng khác.')
            output = self._safe_output_dir()
            if not output:
                return []
            plans, profiles = [], []
            for channel in channels:
                profile = {k: v for k, v in channel.get('recipe', {}).items() if k in ('resolution', 'fps', 'speed', 'volume', 'mute', 'audio_path', 'subtitles_path', 'fit', 'layout', 'caption', 'strip_encoder_sei', 'audio_mix', 'source_audio_gain', 'voice_path', 'voice_gain', 'voice_fit', 'duck_original', 'quality')}
                self._validate_recipe(profile)
                profiles.append(profile)
                for item in items:
                    duration = self._finite_number(item['duration'], 'Thời lượng nguồn', .04, 86400)
                    stop = duration if end is None else end
                    if stop > duration + .000001 or stop - start < .04:
                        raise ValueError('Thời gian cắt không hợp lệ cho video: ' + item['name'])
                    recipe = {**profile, 'channel_id': channel['id'], 'title': template.format(name=Path(item['name']).stem, channel=channel['name'])}
                    self._validate_recipe(recipe)
                    output_duration = (stop - start) / float(recipe.get('speed', 1))
                    if output_duration > 1800:
                        raise ValueError('Mỗi bản xuất giới hạn 30 phút: ' + item['name'])
                    if any(float(track.get('start', 0)) >= output_duration for track in recipe.get('audio_mix', [])):
                        raise ValueError('Lớp âm thanh phải bắt đầu trước khi bản xuất kết thúc: ' + item['name'])
                    plans.append((item, channel, recipe, [{'path': item['path'], 'start': start, 'end': end}]))
            if len(profiles) > 1 and any(a == b for i, a in enumerate(profiles) for b in profiles[i + 1:]):
                self.notice.emit('info', 'Một số kênh có cấu hình giống nhau. Xuất theo nhiều kênh không tự tạo nội dung khác nhau hoặc bảo đảm tránh trùng lặp.')
            return [self._queue_spec('render', 'Dựng hàng loạt: ' + channel['name'] + ' / ' + item['name'],
                       {'segments': segments, 'output_dir': output, 'recipe': recipe}, source=[item['path']],
                       channel_id=channel['id'], auto_compare=bool(options.get('auto_compare', True)), batch=True)
                    for item, channel, recipe, segments in plans]
        except (ValueError, TypeError, KeyError, OSError) as exc:
            self.notice.emit('error', str(exc))
            return []

    def rework_downloads(self, ids, channel_id, options=None):
        """Edit each selected downloaded source independently; preserve the saved profile."""
        try:
            options = dict(options or {})
            ids = list(dict.fromkeys(ids))
            if not ids or len(ids) > 200:
                raise ValueError('Chọn từ 1 đến 200 video để sửa bản tải.')
            if any(ident not in self.library for ident in ids):
                raise ValueError('Một video đã bị bỏ khỏi thư viện. Chọn lại nguồn.')
            items = self._items(ids)
            if len(items) != len(ids):
                return []
            channel = self.store.get('channels', channel_id)
            if channel is None:
                raise ValueError('Hồ sơ kênh không còn tồn tại. Chọn lại kênh.')
            # Only reusable rendering settings come from the profile; source scenes,
            # old wording, replacement audio and subtitles are explicit in this flow.
            recipe = {k: v for k, v in channel.get('recipe', {}).items() if k in ('fit',)}
            recipe.update({'channel_id': channel_id, 'layout': options.get('layout', 'caption_frame'),
                           'title': str(options.get('title') or '').strip(),
                           'caption': str(options.get('caption') or '').strip(),
                           'resolution': options.get('resolution', 'keep'), 'fps': options.get('fps', 'keep'),
                           'audio_path': str(options.get('audio_path') or '').strip(),
                           'subtitles_path': str(options.get('subtitles_path') or '').strip(),
                           'strip_encoder_sei': options.get('strip_encoder_sei', True), 'mute': False,
                           'speed': options.get('speed', 1.), 'volume': options.get('volume', 1.),
                           'quality': options.get('quality', 'high'), 'audio_mix': options.get('audio_mix', []),
                           'voice_path': str(options.get('voice_path') or '').strip(),
                           'voice_gain': options.get('voice_gain', 1.), 'voice_fit': options.get('voice_fit', 'pad'),
                           'duck_original': options.get('duck_original', True)})
            recipe['source_audio_gain'] = options.get('source_audio_gain', 0. if recipe['voice_path'] and recipe['duck_original'] else 1.)
            if recipe['audio_path']:
                recipe['mute'] = False
            self._validate_recipe(recipe)
            start = self._finite_number(options.get('trim_start', 0), 'Điểm bắt đầu', 0, 1800)
            raw_end = options.get('trim_end')
            end = None if raw_end in (None, '') else self._finite_number(raw_end, 'Điểm kết thúc', 0, 1800)
            plans = []
            for item in items:
                duration = self._finite_number(item['duration'], 'Thời lượng nguồn', .04, 86400)
                stop = duration if end is None else end
                if stop > duration + .000001 or stop - start < .04:
                    raise ValueError('Thời gian cắt không hợp lệ cho video: ' + item['name'])
                output_duration = (stop - start) / float(recipe.get('speed', 1))
                if output_duration > 1800:
                    raise ValueError('Mỗi bản sửa giới hạn 30 phút: ' + item['name'])
                if any(float(track.get('start', 0)) >= output_duration for track in recipe.get('audio_mix', [])):
                    raise ValueError('Lớp âm thanh phải bắt đầu trước khi bản xuất kết thúc: ' + item['name'])
                plans.append((item, [{'path': item['path'], 'start': start, 'end': end}]))
            output = self._safe_output_dir()
            if not output:
                return []
            if recipe['layout'] == 'caption_frame' and not recipe['title'] and not recipe['caption']:
                self.notice.emit('info', 'Bản xuất đổi bố cục nhưng chưa có tiêu đề hoặc chú thích riêng. Đây không phải xác nhận tránh trùng lặp.')
            return [self._queue_spec('render', 'Sửa bản tải: ' + channel['name'] + ' / ' + item['name'],
                       {'segments': segments, 'output_dir': output, 'recipe': recipe}, source=[item['path']],
                       channel_id=channel_id, auto_compare=bool(options.get('auto_compare', True)), workflow='download_rework')
                    for item, segments in plans]
        except (ValueError, TypeError, KeyError, OSError) as exc:
            self.notice.emit('error', str(exc))
            return []

    @staticmethod
    def _finite_number(value, name, minimum, maximum):
        try:
            value = float(value)
        except (TypeError, ValueError):
            raise ValueError(name + ' phải là số.')
        if not math.isfinite(value) or not minimum <= value <= maximum:
            raise ValueError(f'{name} phải nằm trong khoảng {minimum} đến {maximum}.')
        return value

    def _validate_recipe(self, recipe):
        if recipe.get('resolution', 'keep') not in ('keep', '540x960', '720x1280', '1080x1920'):
            raise ValueError('Độ phân giải hồ sơ kênh không được hỗ trợ.')
        if recipe.get('fps', 'keep') not in ('keep', 25, 30, '25', '30'):
            raise ValueError('FPS hồ sơ kênh phải là giữ nguyên, 25 hoặc 30.')
        if recipe.get('fit', 'pad') not in ('pad', 'crop'):
            raise ValueError('Kiểu khớp khung hồ sơ kênh không hợp lệ.')
        if recipe.get('layout', 'plain') not in ('plain', 'caption_frame', 'blur_background'):
            raise ValueError('Bố cục phải là giữ hình, khung chú thích hoặc nền mờ.')
        if recipe.get('quality', 'standard') not in ('standard', 'high'):
            raise ValueError('Chất lượng xuất không hợp lệ.')
        if recipe.get('voice_fit', 'pad') not in ('pad', 'fit'):
            raise ValueError('Cách căn lời đọc phải là giữ tốc độ hoặc khớp thời lượng.')
        if 'duck_original' in recipe and not isinstance(recipe['duck_original'], bool):
            raise ValueError('Tùy chọn giảm tiếng gốc phải là bật hoặc tắt.')
        if 'source_audio_gain' in recipe:
            self._finite_number(recipe['source_audio_gain'], 'Âm lượng gốc', 0, 2)
        self._finite_number(recipe.get('voice_gain', 1), 'Âm lượng lời đọc', 0, 2)
        mix = recipe.get('audio_mix', [])
        if not isinstance(mix, list) or len(mix) > 16:
            raise ValueError('Mỗi bản xuất hỗ trợ tối đa 16 lớp âm thanh.')
        for track in mix:
            if not isinstance(track, dict) or not Path(track.get('path', '')).is_file():
                raise ValueError('Một tệp nhạc hoặc hiệu ứng không tồn tại.')
            for key, low, high, default in [('gain', 0, 2, 1), ('start', 0, 1800, 0), ('fade_in', 0, 10, 0), ('fade_out', 0, 10, 0)]:
                self._finite_number(track.get(key, default), 'Lớp âm thanh: ' + key, low, high)
            if 'loop' in track and not isinstance(track['loop'], bool):
                raise ValueError('Tùy chọn lặp âm thanh phải là bật hoặc tắt.')
        if len(str(recipe.get('caption', ''))) > 500:
            raise ValueError('Chú thích tối đa 500 ký tự.')
        if 'strip_encoder_sei' in recipe and not isinstance(recipe['strip_encoder_sei'], bool):
            raise ValueError('Tùy chọn bỏ SEI nhãn encoder phải là bật hoặc tắt.')
        self._finite_number(recipe.get('speed', 1), 'Tốc độ hồ sơ kênh', .5, 2)
        self._finite_number(recipe.get('volume', 1), 'Âm lượng hồ sơ kênh', 0, 2)
        if len(str(recipe.get('title', ''))) > 300:
            raise ValueError('Tiêu đề sau thay tên video và kênh vượt quá 300 ký tự.')
        for key in ('audio_path', 'subtitles_path', 'voice_path'):
            if recipe.get(key) and not Path(recipe[key]).is_file():
                raise ValueError('Tệp trong hồ sơ kênh không còn tồn tại: ' + str(recipe[key]))

    def import_history_output(self, ident):
        record = self.store.get('history', ident)
        if record and record.get('kind') not in ('clean', 'render', 'auto_export'):
            self.notice.emit('info', 'Chỉ bản xuất video được thêm vào thư viện. Dùng tệp lời đọc hoặc bản chép lời trong bước Âm thanh.')
            return
        output = record.get('output') if record else None
        if not output or not Path(output).is_file():
            self.notice.emit('warning', 'Lịch sử này không có bản xuất hoặc tệp đã được di chuyển.')
            return
        self.add_files([output])

    def transcribe(self, ids, options=None):
        options = dict(options or {})
        items = self._items(ids)
        if not items:
            return []
        output = self._safe_output_dir()
        if not output:
            return []
        return [self._queue_spec('transcription', 'Chép lời: ' + item['name'],
            {'path': item['path'], 'output_dir': output, 'options': options}, source=item['path']) for item in items]

    def synthesize(self, text, options=None):
        text = str(text).strip()
        if not text or len(text) > 5000:
            self.notice.emit('warning', 'Nhập lời đọc từ 1 đến 5.000 ký tự và kiểm tra nội dung trước khi tạo giọng.')
            return None
        output = self._safe_output_dir()
        if not output:
            return None
        return self._queue_spec('voice', 'Tạo giọng AI từ lời đã kiểm tra',
            {'text': text, 'output_dir': output, 'options': dict(options or {})}, source='Lời đọc do người dùng kiểm tra')

    def translate_script(self, text, options=None):
        text = str(text).strip()
        options = dict(options or {})
        if not 1 <= len(text) <= 5000 or options.get('target_language', 'tl') != 'tl' or options.get('source_language', 'auto') not in ('vi', 'en', 'tl', 'auto'):
            self.notice.emit('warning', 'Chọn lời nguồn hợp lệ để dịch sang Filipino, tối đa 5.000 ký tự.')
            return None
        return self._queue_spec('translation', 'Dịch lời sang Filipino bằng Google',
                                {'text': text, 'options': options}, source='Văn bản nguồn do người dùng chọn')

    def _save_draft(self, draft):
        self.drafts[draft['id']] = draft
        self.store.put('drafts', draft)
        self._emit_drafts()

    def _emit_drafts(self):
        if self._closing:
            return
        if self._draft_batch_depth:
            self._drafts_dirty = True
        else:
            self.drafts_changed.emit(list(self.drafts.values()))

    @contextmanager
    def _batch_drafts(self):
        """Queue controls update the draft table once, while persisting each job."""
        self._draft_batch_depth += 1
        try:
            yield
        finally:
            self._draft_batch_depth -= 1
            if not self._draft_batch_depth and self._drafts_dirty:
                self._drafts_dirty = False
                self._emit_drafts()

    def _auto_status(self, job, status, message=''):
        if job.get('kind') not in ('auto_preview', 'auto_export'):
            return
        draft = self.drafts.get(job.get('draft_id'))
        key = 'generating_job_id' if job['kind'] == 'auto_preview' else 'export_job_id'
        if not draft or draft.get(key) != job['id'] or draft.get('revision') != job.get('draft_revision'):
            return
        draft.update(status=status, message=message)
        if message:
            draft['warnings'] = [message]
        self._save_draft(draft)

    def _queue_auto_draft(self, draft, options):
        draft = dict(draft)
        channel_id = options.get('target_channel_id', '')
        channel = self.store.get('channels', channel_id) if channel_id else None
        draft.update(target_channel_id=channel_id, channel_name=channel.get('name', '') if channel else '')
        draft.update(status='queued', revision=draft.get('revision', 0) + 1, options=dict(options), message='Đang chờ dựng xem trước.')
        self.drafts[draft['id']] = draft
        ident = self._queue_spec('auto_preview', 'Tự động dựng: ' + draft['name'],
            {'path': draft['source'], 'output_dir': str(self.store.directory / 'auto_previews'), 'draft_id': draft['id'], 'options': options},
            source=draft['source'], draft_id=draft['id'], draft_revision=draft['revision'], workflow='auto_preview')
        draft['generating_job_id'] = ident
        self._save_draft(draft)
        return ident

    def _auto_options(self, options=None, allow_script=False, default_market='ph'):
        options = dict(options or {})
        allowed = {'use_ai', 'background_gain', 'asr_profile', 'preprocess', 'language', 'market', 'duration_policy',
                   'product_name', 'product_facts', 'channel_goal', 'target_channel_id', 'clip_start', 'clip_end'}
        if allow_script:
            allowed.add('transcript_override')
            allowed.add('source_transcript_override')
        if any(k not in allowed for k in options):
            raise ValueError('Tùy chọn tự động không hợp lệ. Sửa lời riêng trong từng bản xem trước.')
        market = options.get('market', default_market)
        canonical = {'use_ai': True, 'background_gain': .12, 'asr_profile': 'accurate', 'preprocess': True,
                     'market': market, 'language': 'auto' if market == 'ph' else 'vi',
                     'duration_policy': 'keep', **options}
        from review_flow import validate_product_options
        validate_product_options(canonical)
        for key in ('clip_start', 'clip_end'):
            if key in canonical:
                canonical[key] = self._finite_number(canonical[key], 'Vị trí giữ cảnh', 0, 1800)
        if canonical.get('clip_end') and canonical['clip_end'] - canonical.get('clip_start', 0) < .04:
            raise ValueError('Đoạn cần giữ phải dài ít nhất 0,04 giây.')
        target_id = canonical.get('target_channel_id', '')
        if not isinstance(target_id, str) or (target_id and not self.store.get('channels', target_id)):
            raise ValueError('Kênh đích không còn tồn tại. Hãy chọn lại kênh.')
        if not isinstance(canonical['use_ai'], bool) or not isinstance(canonical['preprocess'], bool):
            raise ValueError('Giọng AI và xử lý âm thanh phải là bật hoặc tắt.')
        if market not in ('ph', 'vn') or canonical['duration_policy'] not in ('extend', 'keep', 'cards') or canonical['asr_profile'] not in ('accurate', 'fast') or canonical['language'] not in ('vi', 'en', 'tl', 'auto'):
            raise ValueError('Chọn chế độ nhận lời và ngôn ngữ hợp lệ.')
        canonical['background_gain'] = self._finite_number(canonical['background_gain'], 'Âm lượng nền tự động', 0, .5)
        for key in ('transcript_override', 'source_transcript_override'):
            if key in canonical and (not isinstance(canonical[key], str) or len(canonical[key]) > 5000):
                raise ValueError('Lời đọc riêng tối đa 5.000 ký tự.')
        return canonical

    def _existing_auto_options(self, draft, changes=None):
        old = dict(draft.get('options', {}))
        old_market = old.get('market', draft.get('market', 'vn'))
        old['market'] = old_market
        changes = dict(changes or {})
        new_market = changes.get('market', old_market)
        if new_market != old_market:
            corrected_source = old.pop('transcript_override', None)
            old.pop('source_transcript_override', None)
            old['language'] = 'auto' if new_market == 'ph' else 'vi'
            old['duration_policy'] = 'keep'
            if old_market == 'vn' and new_market == 'ph' and corrected_source:
                old['source_transcript_override'] = corrected_source
                old['language'] = 'vi'
        return self._auto_options({**old, **changes}, allow_script=True, default_market=old_market)

    def _draft_selection(self, ids, eligible=None, max_count=100):
        selected = [d['id'] for d in self.drafts.values() if eligible is None or eligible(d)] if ids is None else list(dict.fromkeys(ids))
        if any(ident not in self.drafts for ident in selected):
            raise ValueError('Một bản đã bị bỏ khỏi danh sách. Chọn lại các bản còn tồn tại.')
        if max_count is not None and len(selected) > max_count:
            raise ValueError('Chọn tối đa 100 bản hợp lệ cho mỗi thao tác.')
        return selected

    def prepare_pair(self, ids, channel_ids, options=None):
        """Build two different editorial drafts per source after an atomic preflight."""
        try:
            ids = list(dict.fromkeys(ids))
            targets = list(channel_ids)
            if len(targets) != 2 or len(set(targets)) != 2 or not all(targets):
                raise ValueError('Chọn hai kênh khác nhau cho hướng dẫn và kiểm tra thực tế.')
            if not 1 <= len(ids) <= 50 or any(x not in self.library for x in ids):
                raise ValueError('Chọn 1–50 video để dựng tối đa 100 bản cho hai kênh.')
            items = self._items(ids)
            if not items or len(items) != len(ids):
                return []
            if not (options or {}).get('use_ai', True):
                raise ValueError('Dựng hai kênh cần bật giọng AI cho hai kịch bản riêng.')
            pairs = [self._auto_options({**(options or {}), 'channel_goal': goal, 'target_channel_id': ch})
                     for goal, ch in zip(('guide', 'review'), targets)]
            with self._batch_drafts():
                return [self._new_draft(item, configured) for item in items for configured in pairs]
        except (ValueError, TypeError, OSError) as exc:
            self.notice.emit('error', str(exc))
            return []

    def _new_draft(self, item, options):
        return self._queue_auto_draft({'id': uuid.uuid4().hex, 'source_id': item['id'],
                    'source': item['path'], 'name': item['name'], 'created_at': now(),
                    'transcript': '', 'market': options['market'], 'narration_mode': 'original', 'warnings': [],
                    'content_review_required': options['market'] == 'ph'}, options)

    def prepare_auto(self, ids, options=None):
        try:
            ids = list(dict.fromkeys(ids))
            if not 1 <= len(ids) <= 100 or any(x not in self.library for x in ids):
                raise ValueError('Chọn từ 1 đến 100 video hợp lệ cho mỗi lượt tự động dựng.')
            items = self._items(ids)
            if not items:
                return []
            options = self._auto_options(options)
            with self._batch_drafts():
                return [self._new_draft(item, options) for item in items]
        except (ValueError, TypeError, OSError) as exc:
            self.notice.emit('error', str(exc))
            return []

    def regenerate_auto(self, draft_id, text):
        try:
            draft = self.drafts.get(draft_id)
            if not draft or not Path(draft['source']).is_file():
                raise ValueError('Không còn bản nguồn. Thêm lại video trước khi dựng.')
            if any(j.get('draft_id') == draft_id and j['kind'] == 'auto_export' and j['status'] in ('queued', 'running') for j in self.jobs.values()):
                raise ValueError('Đang xuất bản này. Chờ xuất xong trước khi sửa lời.')
            text = str(text).strip()
            if len(text) > 5000:
                raise ValueError('Lời đọc tối đa 5.000 ký tự.')
            options = self._existing_auto_options(draft)
            options.update(transcript_override=text, use_ai=True)
            if options['market'] == 'ph':
                options['source_transcript_override'] = draft.get('source_transcript', options.get('source_transcript_override', ''))
                if draft.get('source_language') in ('vi', 'en', 'tl'):
                    options['language'] = draft['source_language']
            options = self._auto_options(options, allow_script=True)
            old = self.jobs.get(draft.get('generating_job_id'))
            if old and old['status'] in ('queued', 'running'):
                self.cancel_job(old['id'])
            return self._queue_auto_draft(draft, options)
        except (ValueError, TypeError, OSError) as exc:
            self.notice.emit('error', str(exc))
            return None

    def reprocess_auto(self, draft_ids, options=None, *, reset_script=False):
        try:
            ids = self._draft_selection(draft_ids)
            changes = dict(options or {})
            self._auto_options(changes)
            plans = []
            for ident in ids:
                draft = self.drafts[ident]
                if not Path(draft['source']).is_file():
                    raise ValueError('Một nguồn đã di chuyển. Thêm lại video trước khi dựng lại.')
                if any(j.get('draft_id') == ident and j['kind'] == 'auto_export' and j['status'] in ('queued', 'running') for j in self.jobs.values()):
                    raise ValueError('Một bản đang xuất. Chờ xuất xong trước khi dựng lại.')
                configured = self._existing_auto_options(draft, changes)
                if reset_script:
                    configured.pop('transcript_override', None)
                    configured.pop('source_transcript_override', None)
                plans.append((dict(draft), configured))
            queued = []
            with self._batch_drafts():
                for draft, configured in plans:
                    old = self.jobs.get(draft.get('generating_job_id'))
                    if old and old['status'] in ('queued', 'running'):
                        self.cancel_job(old['id'])
                    queued.append(self._queue_auto_draft(draft, configured))
            return queued
        except (ValueError, TypeError, OSError) as exc:
            self.notice.emit('error', str(exc))
            return []

    def retry_auto(self, draft_ids=None):
        try:
            ids = self._draft_selection(draft_ids, lambda d: d.get('status') in ('failed', 'cancelled'),
                                        max_count=None if draft_ids is None else 100)
            plans = []
            for ident in ids:
                draft = self.drafts[ident]
                if draft.get('status') not in ('failed', 'cancelled'):
                    continue
                current = [self.jobs.get(draft.get(key)) for key in ('generating_job_id', 'export_job_id')]
                candidates = [j for j in current if j and j.get('draft_revision') == draft.get('revision') and j['status'] in ('failed', 'cancelled')]
                if candidates:
                    plans.append(max(candidates, key=lambda j: j.get('finished_at', j.get('created_at', '')))['id'])
            if draft_ids is None and len(plans) > 100:
                self.notice.emit('info', f'Mỗi lượt thử lại tối đa 100 bản. Còn {len(plans) - 100} bản lỗi hoặc đã hủy để thử lại sau.')
                plans = plans[:100]
            with self._batch_drafts():
                return [new for old in plans if (new := self.retry_job(old))]
        except (ValueError, TypeError, OSError) as exc:
            self.notice.emit('error', str(exc))
            return []

    def cancel_auto(self, draft_ids=None):
        try:
            ids = set(self._draft_selection(draft_ids, lambda d: d.get('status') in ('queued', 'preparing', 'exporting'), max_count=None))
            jobs = [j['id'] for j in self.jobs.values() if j.get('draft_id') in ids and j['kind'] in ('auto_preview', 'auto_export') and j['status'] in ('queued', 'running')]
            with self._batch_drafts():
                for ident in jobs:
                    self.cancel_job(ident)
            return jobs
        except (ValueError, TypeError, OSError) as exc:
            self.notice.emit('error', str(exc))
            return []

    def export_auto(self, draft_ids, channel_id, options=None):
        try:
            ids = list(dict.fromkeys(draft_ids))
            if not 1 <= len(ids) <= 100:
                raise ValueError('Chọn từ 1 đến 100 bản xem trước để xuất.')
            planned_channels = bool((options or {}).get('planned_channels'))
            channel = self.store.get('channels', channel_id) if channel_id else None
            if not planned_channels and not channel:
                raise ValueError('Chọn kênh nhận bản xuất hợp lệ.')
            reviewed = set((options or {}).get('reviewed_ids', []))
            plans = []
            for ident in ids:
                draft = self.drafts.get(ident)
                if not draft or draft.get('status') not in ('ready', 'exported'):
                    raise ValueError('Một bản chưa sẵn sàng. Chờ dựng xong hoặc dựng lại trước khi xuất.')
                if any(j.get('draft_id') == ident and j['kind'] == 'auto_export' and j['status'] in ('queued', 'running') for j in self.jobs.values()):
                    raise ValueError('Bản này đã có tác vụ xuất đang chờ. Chờ hoàn tất trước khi xuất lại.')
                if draft.get('content_review_required', draft.get('narration_mode') == 'ai') and ident not in reviewed:
                    raise ValueError('Đánh dấu đã kiểm tra lời đọc và nội dung cho từng bản có giọng AI.')
                if not all(Path(draft.get(k, '')).is_file() for k in ('source', 'preview_path')):
                    raise ValueError('Nguồn hoặc bản xem trước đã di chuyển. Hãy dựng lại.')
                if not draft.get('source_sha256') or not draft.get('preview_sha256'):
                    raise ValueError('Bản xem trước thiếu kiểm chứng. Hãy dựng lại.')
                if draft.get('target_channel_id') and draft.get('review', {}).get('goal') in ('guide', 'review') and draft.get('narration_mode') != 'ai':
                    raise ValueError('Kênh đã lên kịch bản nhưng còn tiếng nguồn. Bổ sung sản phẩm hoặc sửa lời và tạo giọng riêng trước khi xuất.')
                dest = draft.get('target_channel_id') or channel_id
                if not dest or not self.store.get('channels', dest):
                    raise ValueError('Kênh đích không còn tồn tại. Chọn lại kênh và dựng lại.')
                if not planned_channels and dest != channel_id:
                    raise ValueError('Bản này đã chọn kênh khác. Dùng Xuất theo kênh đã chọn khi dựng.')
                plans.append({**draft, 'content_review_confirmed': ident in reviewed,
                              'export_channel_id': dest, 'export_channel_name': self.store.get('channels', dest)['name']})
            output = self._safe_output_dir()
            if not output:
                return []
            jobs = []
            with self._batch_drafts():
                for draft in plans:
                    ident = self._queue_spec('auto_export', 'Xuất tự động: ' + draft['name'],
                        {'draft': draft, 'output_dir': output}, source=draft['source'],
                        draft_id=draft['id'], draft_revision=draft['revision'], channel_id=draft['export_channel_id'],
                        auto_compare=bool((options or {}).get('auto_compare', False)), workflow='auto_export')
                    current = self.drafts[draft['id']]
                    current.update(status='exporting', export_job_id=ident)
                    self._save_draft(current)
                    jobs.append(ident)
            return jobs
        except (ValueError, TypeError, OSError) as exc:
            self.notice.emit('error', str(exc))
            return []

    def discard_auto(self, draft_ids):
        """Remove list entries; keep generated files and all sources on disk."""
        ids = list(dict.fromkeys(draft_ids))
        if any(j.get('draft_id') in ids and j['kind'] == 'auto_export' and j['status'] in ('queued', 'running') for j in self.jobs.values()):
            self.notice.emit('warning', 'Chờ xuất xong trước khi bỏ bản khỏi danh sách.')
            return
        with self._batch_drafts():
            for ident in ids:
                draft = self.drafts.get(ident)
                if draft:
                    self.cancel_job(draft.get('generating_job_id'))
                    self.drafts.pop(ident, None)
                    self.store.remove('drafts', ident)
            self._emit_drafts()

    def retry_job(self, ident):
        old = self.jobs.get(ident)
        try:
            if not old or old['status'] not in ('failed', 'cancelled'):
                raise ValueError('Chỉ thử lại tác vụ lỗi hoặc đã hủy.')
            if old['kind'] in ('auto_preview', 'auto_export'):
                draft = self.drafts.get(old.get('draft_id'))
                if not draft or draft.get('revision') != old.get('draft_revision'):
                    raise ValueError('Đã có bản dựng mới hơn. Kiểm tra bản hiện tại trước khi thử lại.')
                if old['kind'] == 'auto_preview':
                    if draft.get('generating_job_id') != ident:
                        raise ValueError('Tác vụ này đã được thay bằng lần dựng mới.')
                    return self._queue_auto_draft(draft, self._existing_auto_options(draft))
                if draft.get('export_job_id') != ident:
                    raise ValueError('Tác vụ xuất này đã được thay bằng lần xuất mới.')
                draft.update(status='ready')
                review = [draft['id']] if old['spec']['draft'].get('content_review_confirmed') else []
                jobs = self.export_auto([draft['id']], old['channel_id'], {'reviewed_ids': review})
                return jobs[0] if jobs else None
            spec = json.loads(json.dumps(old.get('spec')))
            if not isinstance(spec, dict) or spec.get('version') != 1 or spec.get('kind') != old['kind']:
                raise ValueError('Tác vụ cũ chưa có cấu hình có thể thử lại. Tạo tác vụ mới từ thư viện.')
            kind = spec['kind']
            required = {'import': ('item',), 'analysis': ('path', 'output_dir', 'deep'),
                        'clean': ('path', 'output_dir', 'options'), 'render': ('segments', 'output_dir', 'recipe'),
                        'comparison': ('a', 'b', 'output_dir', 'options'),
                        'transcription': ('path', 'output_dir', 'options'), 'voice': ('text', 'output_dir', 'options'),
                        'translation': ('text', 'options')}
            if kind not in required or any(key not in spec for key in required[kind]):
                raise ValueError('Cấu hình tác vụ lưu chưa đầy đủ. Tạo tác vụ mới từ thư viện.')
            if kind in ('clean', 'comparison', 'transcription', 'voice', 'translation') and not isinstance(spec['options'], dict):
                raise ValueError('Tùy chọn tác vụ lưu không hợp lệ. Tạo tác vụ mới.')
            if kind == 'analysis' and not isinstance(spec['deep'], bool):
                raise ValueError('Tùy chọn phân tích lưu không hợp lệ. Tạo tác vụ mới.')
            if kind == 'import':
                item = spec['item']
                if not isinstance(item, dict):
                    raise ValueError('Thông tin nhập video lưu không hợp lệ. Thêm lại tệp.')
                if item['id'] not in self.library:
                    raise ValueError('Video đã bị bỏ khỏi thư viện. Thêm lại tệp trước khi thử lại.')
                if any(j['status'] in ('queued', 'running') and j.get('item_id') == item['id'] for j in self.jobs.values()):
                    raise ValueError('Video này đang chờ hoặc đang được nhập.')
                paths = [item['path']]
            elif kind in ('analysis', 'clean', 'transcription'):
                paths = [spec['path']]
            elif kind in ('voice', 'translation'):
                if not isinstance(spec['text'], str) or not 1 <= len(spec['text'].strip()) <= 5000:
                    raise ValueError('Lời đọc lưu không hợp lệ. Nhập lại nội dung.')
                paths = []
            elif kind == 'render':
                if not isinstance(spec['segments'], list) or not isinstance(spec['recipe'], dict):
                    raise ValueError('Cấu hình bản dựng lưu không hợp lệ. Tạo tác vụ mới.')
                paths = [segment['path'] for segment in spec['segments']]
                self._validate_recipe(spec['recipe'])
                if not paths:
                    raise ValueError('Tác vụ dựng không có nguồn.')
            elif kind == 'comparison':
                paths = [spec['a'], spec['b']]
            else:
                raise ValueError('Loại tác vụ không hỗ trợ thử lại.')
            if not all(Path(path).is_file() for path in paths):
                raise ValueError('Một tệp nguồn đã di chuyển hoặc không tồn tại. Thêm lại nguồn và tạo tác vụ mới.')
            if kind == 'import':
                item = {**self.library[item['id']], 'importing': True}
                item.pop('error', None)
                spec['item'] = item
                self.library[item['id']] = item
                self.store.put('library', item)
                self.library_changed.emit(list(self.library.values()))
            elif kind != 'translation':
                Path(spec['output_dir']).mkdir(parents=True, exist_ok=True)
            extra = {key: old[key] for key in ('item_id', 'source', 'channel_id', 'auto_compare', 'batch', 'workflow') if key in old}
            return self._queue_spec(kind, 'Thử lại: ' + old['label'], spec, retry_of=ident, **extra)
        except (ValueError, TypeError, KeyError, OSError) as exc:
            self.notice.emit('error', str(exc))
            return None

    def cancel_job(self, ident):
        job = self.jobs.get(ident)
        if not job:
            return
        if self.worker and self.worker.job['id'] == ident:
            self.worker.cancel.set()
            job['message'] = 'Đang hủy, vui lòng chờ dọn tệp tạm...'
            self.job_changed.emit(dict(job))
        elif job['status'] == 'queued':
            job.update(status='cancelled', message='Đã hủy trước khi bắt đầu')
            self._auto_status(job, 'cancelled', job['message'])
            self._finish_import_error(job, 'Đã hủy đọc thông tin. Thêm lại tệp để thử lại.')
            if job['kind'] == 'import':
                self.library_changed.emit(list(self.library.values()))
            self.actions.pop(ident, None)
            self.store.put('jobs', job)
            self.job_changed.emit(dict(job))

    def open_path(self, path):
        p = Path(path).expanduser() if path else None
        if p is None or not p.exists():
            self.notice.emit('warning', 'Không tìm thấy tệp hoặc thư mục. Có thể tệp đã được di chuyển.')
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(p.resolve()))):
            self.notice.emit('error', 'Windows chưa mở được đường dẫn này.')

    def save_channel(self, channel):
        old = self.store.get('channels', channel.get('id', '')) or {'points': 0, 'point_limit': 15, 'recipe': {}}
        name = str(channel.get('name', '')).strip()
        if not name:
            self.notice.emit('warning', 'Nhập tên kênh.')
            return
        old.update({k: v for k, v in channel.items() if k in ('id', 'recipe')})
        old['name'] = name[:100]
        try:
            old['point_limit'] = max(1, min(1000, int(channel.get('point_limit', old['point_limit']))))
        except (TypeError, ValueError):
            self.notice.emit('warning', 'Ngưỡng điểm phải là số nguyên.')
            return
        self.store.put('channels', old)
        self.channels_changed.emit(self.store.all('channels'))

    def record_points(self, channel_id, amount, note):
        try:
            self.store.record_points(channel_id, amount, str(note)[:2000])
            self.channels_changed.emit(self.store.all('channels'))
            self.notice.emit('info', 'Đã lưu điểm do bạn nhập. Dùng số âm để ghi nhận điểm được hoàn lại.')
        except (ValueError, TypeError) as exc:
            self.notice.emit('error', str(exc))

    def update_history(self, ident, status, note):
        record = self.store.get('history', ident)
        if record:
            record.update(status=str(status)[:100], message=str(note)[:4000])
            self.store.put('history', record)
            self.history_changed.emit(list(reversed(self.store.all('history'))))

    def update_settings(self, settings):
        current = self.store.settings()
        try:
            if self.worker:
                raise ValueError('Chờ tác vụ đang chạy hoàn tất trước khi đổi cài đặt.')
            output = Path(settings.get('output_dir', current['output_dir'])).expanduser()
            output.mkdir(parents=True, exist_ok=True)
            for field in ('ffmpeg', 'ffprobe'):
                path = str(settings.get(field, current.get(field, ''))).strip()
                if path and not Path(path).is_file():
                    raise ValueError('Đường dẫn ' + field + ' không tồn tại.')
                current[field] = path
            current['output_dir'] = str(output.resolve())
            for key, default in (('auto_import_outputs', True), ('auto_compare_outputs', False)):
                current[key] = bool(settings.get(key, current.get(key, default)))
            self.store.put('settings', current)
            self._apply_tool_paths()
            self.settings_changed.emit(current)
            self.notice.emit('info', 'Đã lưu cài đặt.')
        except (OSError, ValueError) as exc:
            self.notice.emit('error', str(exc))

    def shutdown(self):
        if self._closing:
            return
        self._closing = True
        for ident, job in self.jobs.items():
            if job['status'] == 'queued':
                self.cancel_job(ident)
        if self.worker:
            worker = self.worker
            job = self.jobs[worker.job['id']]
            worker.cancel.set()
            # The worker's subprocess loop checks cancellation every 200 ms.
            worker.wait()
            if job['status'] == 'running':
                self._saving_shutdown_result = True
                try:
                    if worker.outcome and worker.outcome[0] == 'success':
                        self._succeeded(job['id'], worker.outcome[1])
                    else:
                        error = worker.outcome[1:] if worker.outcome else ('Đã dừng khi đóng ứng dụng.', True)
                        self._failed(job['id'], *error)
                finally:
                    self._saving_shutdown_result = False
        self.store.close()

    def _safe_output_dir(self):
        try:
            return self._output_dir()
        except OSError as exc:
            self.notice.emit('error', 'Không tạo được thư mục xuất. Chọn thư mục khác trong Cài đặt. ' + str(exc))
            return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data-dir')
    parser.add_argument('--diagnose', metavar='JSON_PATH')
    parser.add_argument('--self-test', metavar='JSON_PATH')
    parser.add_argument('--review-test', metavar='JSON_PATH')
    parser.add_argument('videos', nargs='*')
    args = parser.parse_args()
    if args.review_test:
        import tempfile
        parent = Path(args.review_test).resolve().parent
        parent.mkdir(parents=True, exist_ok=True)
        os.environ['VCS_DATA_DIR'] = tempfile.mkdtemp(prefix='review_profile_', dir=parent)
    elif args.data_dir:
        os.environ['VCS_DATA_DIR'] = args.data_dir
    store = Store()
    logging.basicConfig(filename=str(store.directory / 'studio.log'), level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s', encoding='utf-8')
    if args.diagnose:
        import engine
        import numpy
        import PySide6
        status = {'version': VERSION, 'tools': engine.tool_status(), 'numpy': numpy.__version__, 'qt': PySide6.__version__}
        Path(args.diagnose).write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding='utf-8')
        store.close()
        return
    if os.name == 'nt':
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('VideoChannelStudio.Desktop.1')
    app = QApplication(sys.argv[:1])
    app.setApplicationName('VideoChannel Studio')
    app.setOrganizationName('VideoChannel Studio')
    app.setApplicationVersion(VERSION)
    app.setStyle('Fusion')
    app.setFont(QFont('Segoe UI', 10))
    app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent / 'assets' / 'app.ico')))
    from ui import MainWindow
    controller = Controller(store)
    window = MainWindow(controller)
    window.show()
    app.aboutToQuit.connect(controller.shutdown)
    if args.review_test:
        from review_smoke import ReviewCheck
        window.acceptance_check = ReviewCheck(app, window, controller, args.review_test, args.videos)
    elif args.self_test:
        from smoke import AcceptanceCheck
        window.acceptance_check = AcceptanceCheck(app, window, controller, args.self_test, args.videos)
    elif args.videos:
        QTimer.singleShot(50, lambda: controller.add_files(args.videos))
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
