"""Native auto-edit UI contract, using explicitly labelled synthetic media."""
import json
from pathlib import Path
import time
import tempfile

from PySide6.QtCore import QObject, Signal, Qt, QItemSelectionModel
from PySide6.QtWidgets import QApplication

import engine
from ui import MainWindow

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'tests_output' / 'v1_6_ui'
OUT.mkdir(parents=True, exist_ok=True)
SOURCE = OUT / 'synthetic_source.mp4'
PREVIEW = OUT / 'synthetic_preview.mp4'
if not SOURCE.exists():
    engine.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
        'testsrc2=size=180x320:rate=12:duration=2', '-f', 'lavfi', '-i',
        'sine=frequency=440:duration=2', '-c:v', 'libx264', '-c:a', 'aac', '-y', SOURCE])
if not PREVIEW.exists():
    engine.run_command(['ffmpeg', '-v', 'error', '-i', SOURCE, '-vf',
        'eq=saturation=0.7', '-c:v', 'libx264', '-c:a', 'copy', '-y', PREVIEW])


class Fake(QObject):
    library_changed = Signal(list)
    job_changed = Signal(dict)
    history_changed = Signal(list)
    channels_changed = Signal(list)
    analysis_ready = Signal(dict)
    comparison_ready = Signal(dict)
    notice = Signal(str, str)
    settings_changed = Signal(dict)
    transcription_ready = Signal(dict)
    voice_ready = Signal(dict)
    drafts_changed = Signal(list)

    def __init__(self):
        super().__init__()
        self.calls = []

    def get_state(self):
        return {'version': '1.6.0', 'library': [
            {'id': str(i), 'path': str(SOURCE), 'name': f'Video tổng hợp kiểm thử {i}.mp4',
             'duration': 2, 'width': 180, 'height': 320, 'fps': 12, 'size': SOURCE.stat().st_size,
             'video_codec': 'h264', 'audio_codec': 'aac'} for i in (1, 2)],
            'channels': [{'id': 'channel-a', 'name': 'Kênh kiểm thử', 'recipe': {}, 'points': 0, 'point_limit': 15}],
            'jobs': [], 'history': [], 'drafts': [], 'point_events': [], 'settings': {'output_dir': str(OUT)},
            'tool_status': {name: {'available': True} for name in ('ffmpeg', 'ffprobe')},
            'speech_status': {'asr_available': True, 'tts_available': True, 'voices': []}}

    def prepare_auto(self, ids, options=None):
        self.calls.append(('prepare', ids, options))
        return ['job-' + ident for ident in ids]

    def regenerate_auto(self, ident, text):
        self.calls.append(('regenerate', ident, text))
        return 'regenerated-job'

    def export_auto(self, ids, channel_id, options=None):
        self.calls.append(('export', ids, channel_id, options))
        return ['export-' + ident for ident in ids]

    def reprocess_auto(self, ids, options):
        self.calls.append(('reprocess', ids, options))
        return ['reprocess-' + ident for ident in ids]

    def retry_auto(self, ids):
        self.calls.append(('retry', ids))
        return ['retry-' + ident for ident in ids]

    def cancel_auto(self, ids):
        self.calls.append(('cancel', ids))
        return ids

    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        return lambda *args: self.calls.append((name, args))


qt = QApplication.instance() or QApplication([])
qt.setStyle('Fusion')
c = Fake()
w = MainWindow(c)
w.show()


def pump(seconds=.15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        qt.processEvents()
        time.sleep(.01)


def choose(row):
    w.auto_table.setCurrentCell(row, 0)
    w.auto_table.selectRow(row)
    pump()


w.library_table.selectAll()
assert w.library_market.currentData() == w.auto_market.currentData() == 'ph'
assert w.library_language.currentData() == w.auto_language.currentData() == 'auto'
w.library_market.setCurrentIndex(w.library_market.findData('vn'))
assert w.auto_market.currentData() == 'vn' and w.auto_language.currentData() == 'vi'
assert w.auto_duration_policy.currentData() == w.library_duration_policy.currentData() == 'keep'
w.auto_market.setCurrentIndex(w.auto_market.findData('ph'))
assert w.library_market.currentData() == 'ph' and w.library_language.currentData() == 'auto'
assert w.auto_duration_policy.currentData() == w.library_duration_policy.currentData() == 'extend'
assert w.library_asr_profile.currentData() == w.auto_asr_profile.currentData() == 'accurate'
assert w.library_preprocess.isChecked() and w.auto_preprocess.isChecked()
w.library_asr_profile.setCurrentIndex(w.library_asr_profile.findData('fast'))
assert w.auto_asr_profile.currentData() == 'fast'
w.auto_asr_profile.setCurrentIndex(w.auto_asr_profile.findData('accurate'))
assert w.library_asr_profile.currentData() == 'accurate'
w.auto_preprocess.setChecked(False)
assert not w.library_preprocess.isChecked()
w.library_preprocess.setChecked(True)
w.auto_prepare_button.click()
assert c.calls[-1] == ('prepare', ['1', '2'], {'asr_profile': 'accurate', 'preprocess': True, 'language': 'auto', 'market': 'ph', 'duration_policy': 'extend'})
assert w.nav.currentRow() == 6
assert not w.auto_export_button.isEnabled()
drafts = [
    {'id': 'draft-1', 'name': 'Video 1 - giọng AI (kiểm thử)', 'source': str(SOURCE),
     'source_id': '1', 'preview_path': str(PREVIEW), 'transcript': 'Lời đọc riêng của video thứ nhất.',
     'narration_mode': 'ai', 'warnings': ['Bản nhận lời tự động cần nghe và kiểm tra với video nguồn.'],
     'content_review_required': True, 'status': 'ready', 'revision': 1},
    {'id': 'draft-2', 'name': 'Video 2 - giọng AI (kiểm thử)', 'source': str(SOURCE),
     'source_id': '2', 'preview_path': str(PREVIEW), 'transcript': 'Nội dung khác của video thứ hai.',
     'narration_mode': 'ai', 'warnings': [], 'content_review_required': True, 'status': 'ready', 'revision': 1},
    {'id': 'draft-3', 'name': 'Video 3 - giữ tiếng nguồn (kiểm thử)', 'source': str(SOURCE),
     'source_id': '3', 'preview_path': str(PREVIEW), 'transcript': '', 'narration_mode': 'original',
     'warnings': ['Âm thanh nhỏ hoặc không nhận rõ lời; giữ tiếng nguồn để tránh tự thêm lời sai.'],
     'content_review_required': False, 'status': 'ready', 'revision': 1}]
c.drafts_changed.emit(drafts)
pump()
assert w.auto_transcript.toPlainText() == drafts[0]['transcript']
assert Path(w.auto_player.source().toLocalFile()) == PREVIEW
assert not w.auto_export_button.isEnabled() and not w.auto_export_all_button.isEnabled()
processed = OUT / 'synthetic_processed.wav'
if not processed.exists():
    engine.run_command(['ffmpeg', '-v', 'error', '-i', SOURCE, '-vn', '-ar', '16000', '-ac', '1', '-y', processed])
drafts[0]['asr_metrics'] = {'profile': 'accurate', 'model_name': 'Synthetic model, UI fixture only', 'preprocessing': {'enabled': True,
    'raw_audio': {'rms_dbfs': -35.8}, 'processed_audio': {'rms_dbfs': -20.0}, 'processed_path': str(processed)}}
c.drafts_changed.emit(drafts)
assert '-35.8' in w.auto_asr_info.text() and '-20' in w.auto_asr_info.text()
assert w.auto_processed_button.isEnabled()
w.auto_processed_button.click()
assert c.calls[-1] == ('open_path', (str(processed),))
received_frame = []
w.auto_video_widget.videoSink().videoFrameChanged.connect(lambda f: received_frame.append(f.isValid()))
w.auto_play_button.click()
pump(.5)
w.auto_player.pause()
assert any(received_frame), 'Native preview player did not decode the synthetic preview.'
w.auto_original_button.click()
assert Path(w.auto_player.source().toLocalFile()) == SOURCE
w.auto_result_button.click()
assert Path(w.auto_player.source().toLocalFile()) == PREVIEW
w.auto_review.setChecked(True)
assert w.auto_export_button.isEnabled() and not w.auto_export_all_button.isEnabled()
w.auto_transcript.setPlainText('Lời đã sửa của video thứ nhất.')
assert not w.auto_review.isChecked() and not w.auto_review.isEnabled()
assert not w.auto_export_button.isEnabled()
before = len(c.calls)
w._export_auto(False)
assert len(c.calls) == before, 'Dirty script must block even direct export callback.'
w.auto_regenerate_button.click()
assert c.calls[-1] == ('regenerate', 'draft-1', 'Lời đã sửa của video thứ nhất.')
w.auto_transcript.setPlainText('Tôi đang tiếp tục sửa trong lúc dựng.')
drafts[0] = {**drafts[0], 'transcript': 'Lời đã sửa của video thứ nhất.', 'revision': 2}
c.drafts_changed.emit(drafts)
pump()
assert not w.auto_review.isChecked()
assert w.auto_transcript.toPlainText() == 'Tôi đang tiếp tục sửa trong lúc dựng.'
assert not w.auto_export_button.isEnabled()
w.auto_transcript.setPlainText(drafts[0]['transcript'])
w.auto_review.setChecked(True)
choose(1)
assert w.auto_transcript.toPlainText() == drafts[1]['transcript']
assert not w.auto_review.isChecked()
w.auto_review.setChecked(True)
assert w.auto_export_all_button.isEnabled()
w.auto_table.selectAll()
c.drafts_changed.emit(drafts)
assert set(w._ids(w.auto_table)) == {'draft-1', 'draft-2', 'draft-3'}, 'Draft refresh lost multi-selection.'
before = len(c.calls)
w.auto_export_all_button.click()
assert len(c.calls) == before + 1
assert c.calls[-1] == ('export', ['draft-1', 'draft-2', 'draft-3'], 'channel-a', {'reviewed_ids': ['draft-1', 'draft-2']})
drafts[0] = {**drafts[0], 'status': 'exported'}
c.drafts_changed.emit(drafts)
choose(0)
assert w.auto_export_button.isEnabled(), 'Explicit selection should allow re-export.'
w.auto_export_all_button.click()
assert c.calls[-1] == ('export', ['draft-2', 'draft-3'], 'channel-a', {'reviewed_ids': ['draft-2']}), 'All-ready must skip already exported videos.'
drafts[0] = {**drafts[0], 'status': 'ready'}
c.drafts_changed.emit(drafts)
choose(2)
assert 'giữ tiếng nguồn' in w.auto_warning.text().lower()
assert w.auto_export_button.isEnabled()
w.auto_export_button.click()
assert c.calls[-1] == ('export', ['draft-3'], 'channel-a', {'reviewed_ids': []})
choose(0)
w.auto_play_button.click()
pump(.3)
w.auto_player.pause()
assert w.auto_enlarge_button.isEnabled()
w.auto_enlarge_button.click()
assert c.calls[-1][0] == 'open_path' and Path(c.calls[-1][1][0]) == PREVIEW
w.resize(1280, 840)
pump()
w.grab().save(str(OUT / 'auto_desktop.png'))
w.resize(1050, 700)
pump()
w.grab().save(str(OUT / 'auto_minimum.png'))
assert w.auto_export_button.isVisible() and w.auto_regenerate_button.isVisible()
assert w.auto_export_button.geometry().bottom() < w.height()
choose(2)
w.auto_play_button.click()
pump(.3)
w.auto_player.pause()
pump()
w.grab().save(str(OUT / 'auto_fallback_minimum.png'))
w.nav.setCurrentRow(0)
pump()
w.grab().save(str(OUT / 'library_minimum.png'))
w.nav.setCurrentRow(6)
choose(2)
assert w.auto_discard_button.isEnabled()
w.auto_discard_button.click()
assert c.calls[-1] == ('discard_auto', (['draft-3'],))

# Filters scope every bulk action to rows the user can see.
w.auto_search.setText('Video 3')
assert w._auto_visible_ids() == ['draft-3']
assert w.auto_export_all_button.isEnabled()
w.auto_export_all_button.click()
assert c.calls[-1] == ('export', ['draft-3'], 'channel-a', {'reviewed_ids': []})
w.auto_select_unexported_button.click()
assert w._auto_selected_ids() == ['draft-3']
w.auto_search.clear()
choose(0)
w.auto_transcript.setPlainText('Lời đang sửa, chưa dựng lại.')
assert not w.auto_reprocess_button.isEnabled()
w.auto_transcript.setPlainText(drafts[0]['transcript'])
w.auto_reprocess_button.click()
assert c.calls[-1] == ('reprocess', ['draft-1'], {'asr_profile': 'accurate', 'preprocess': True, 'language': 'auto', 'market': 'ph', 'duration_policy': 'extend'})
old = list(drafts)
drafts.extend([
    {'id': 'draft-error', 'name': 'Lỗi nguồn kiểm thử', 'source': str(SOURCE), 'status': 'failed', 'transcript': '', 'warnings': ['Synthetic error']},
    {'id': 'draft-wait', 'name': 'Đang chờ kiểm thử', 'source': str(SOURCE), 'status': 'queued', 'transcript': '', 'warnings': []}])
c.drafts_changed.emit(drafts)
w.auto_status_filter.setCurrentIndex(w.auto_status_filter.findData('failed'))
assert w._auto_visible_ids() == ['draft-error']
w.auto_retry_button.click()
assert c.calls[-1] == ('retry', ['draft-error'])
w.auto_status_filter.setCurrentIndex(w.auto_status_filter.findData('active'))
assert w._auto_visible_ids() == ['draft-wait']
w.auto_cancel_button.click()
assert c.calls[-1] == ('cancel', ['draft-wait'])
assert not w.auto_export_all_button.isEnabled()
w.auto_status_filter.setCurrentIndex(0)
many = [{'id': f'error-{i}', 'name': f'Lỗi thử {i}', 'source': str(SOURCE), 'status': 'failed', 'warnings': [], 'transcript': ''} for i in range(105)]
c.drafts_changed.emit(many)
w.auto_table.clearSelection()
w.auto_retry_button.click()
assert c.calls[-1] == ('retry', [f'error-{i}' for i in range(100)])
assert '5 bản lỗi chưa xếp' in w.notice.text()
w.auto_reprocess_button.click()
assert c.calls[-1] == ('reprocess', [f'error-{i}' for i in range(100)], {'asr_profile': 'accurate', 'preprocess': True, 'language': 'auto', 'market': 'ph', 'duration_policy': 'extend'})
assert '5 bản chưa xếp' in w.notice.text()
many_ready = [{'id': f'ready-{i}', 'name': f'Bản sẵn sàng {i}', 'source': str(SOURCE), 'preview_path': str(PREVIEW), 'status': 'ready', 'warnings': [], 'transcript': '',
    'narration_mode': 'ai' if i >= 100 else 'original', 'content_review_required': i >= 100, 'revision': 1} for i in range(105)]
c.drafts_changed.emit(many_ready)
w.auto_table.clearSelection()
assert w.auto_export_all_button.isEnabled(), 'Unreviewed AI outside the first 100 must not block this batch.'
w.auto_export_all_button.click()
assert c.calls[-1] == ('export', [f'ready-{i}' for i in range(100)], 'channel-a', {'reviewed_ids': []})
assert '5 bản chưa xếp' in w.notice.text()
many_ready[0] = {**many_ready[0], 'narration_mode': 'ai', 'content_review_required': True}
c.drafts_changed.emit(many_ready)
assert not w.auto_export_all_button.isEnabled(), 'Do not skip an unreviewed AI inside the first 100.'
before = len(c.calls)
w._export_auto(True)
assert len(c.calls) == before
c.drafts_changed.emit(drafts)
w.auto_status_filter.setCurrentIndex(0)
w.auto_search.setText('does not exist')
assert w._auto_visible_ids() == [] and not w.auto_export_button.isEnabled()
w.auto_search.clear()
c.drafts_changed.emit(old)
choose(0)
w.auto_next_button.click()
assert w._auto_current_id == 'draft-2'
w.auto_previous_button.click()
assert w._auto_current_id == 'draft-1'
assert 'Cần kiểm tra' in w.auto_summary.text()
w.auto_play_button.click();pump(.3);w.auto_player.pause()
w.resize(1280, 840);pump();w.grab().save(str(OUT / 'production_desktop.png'))
w.resize(1050, 700);pump();w.grab().save(str(OUT / 'production_minimum.png'))
w.auto_settings_button.menu().popup(w.auto_settings_button.mapToGlobal(w.auto_settings_button.rect().bottomLeft()))
pump();w.auto_settings_button.menu().grab().save(str(OUT / 'recognition_settings_minimum.png'));w.auto_settings_button.menu().hide()
ph = {**drafts[0], 'id': 'philippines', 'market': 'ph', 'source_transcript': 'Điện thoại mẫu có màn hình lớn. Giá mẫu 123.',
      'transcript': 'Malaki ang screen ng halimbawang telepono. Halimbawang presyo: 123.',
      'target_language': 'tl', 'source_language': 'vi', 'tts_provider': 'google_translate_tts',
      'translation_provider': 'google_translate', 'translation_review_required': True}
fallback = {**drafts[2], 'id': 'ph-fallback', 'market': 'ph', 'source_transcript': 'Lời nguồn chưa rõ.',
            'target_language': 'tl', 'translation_review_required': True}
c.drafts_changed.emit([ph, fallback, drafts[1]])
choose(0)
assert w.auto_script_title.text() == 'Bản dịch Filipino / Tagalog'
assert w.auto_source_transcript.isReadOnly() and w.auto_source_transcript.toPlainText() == ph['source_transcript']
assert w.auto_transcript.toPlainText() == ph['transcript']
assert 'bản dịch' in w.auto_review.text() and not w.auto_export_button.isEnabled()
w.auto_source_toggle.setChecked(True)
assert w.auto_source_transcript.isVisible()
w.auto_transcript.appendPlainText('Sinuri ko ang pangalang produkto.')
w.auto_regenerate_button.click()
assert c.calls[-1] == ('regenerate', ph['id'], w.auto_transcript.toPlainText().strip())
assert w.auto_source_transcript.toPlainText() == ph['source_transcript']
choose(1)
assert 'Chưa có giọng Filipino' in w.auto_warning.text() and not w.auto_export_button.isEnabled()
w.auto_review.setChecked(True)
assert w.auto_export_button.isEnabled()
fallback = {**fallback, 'source_transcript': 'Nguồn đã cập nhật, cần đối chiếu lại.'}
c.drafts_changed.emit([ph, fallback, drafts[1]])
choose(1)
assert not w.auto_review.isChecked() and not w.auto_export_button.isEnabled()
choose(2)
assert w.auto_script_title.text() == 'Lời đọc của video' and not w.auto_source_toggle.isVisible()
choose(0)
w.auto_source_toggle.setChecked(False)
w.auto_play_button.click();pump(.3);w.auto_player.pause()
w.resize(1280,840);pump();w.grab().save(str(OUT/'philippines_desktop.png'))
w.resize(1050,700);pump();w.grab().save(str(OUT/'philippines_minimum.png'))
w.auto_source_toggle.setChecked(True);pump();w.grab().save(str(OUT/'philippines_source_expanded.png'))
with tempfile.TemporaryDirectory(prefix='vcs-auto-ui-history-') as temp:
    exported = Path(temp) / 'auto_export.mp4'
    exported.write_bytes(b'UI history fixture, not playable media')
    w._history_changed([{'id': 'automatic-history', 'kind': 'auto_export', 'output': str(exported), 'status': 'exported'}])
    assert w.import_output_button.isEnabled()
    w._import_history_output()
    assert c.calls[-1] == ('import_history_output', ('automatic-history',))
w.close()
result = {'pass': True, 'fixture': 'Synthetic labelled video and controller; no ASR/TTS claim',
    'one_click_multiple_sources': True, 'native_preview_decoded': True, 'source_result_toggle': True,
    'independent_transcripts': True, 'per_revision_review': True, 'dirty_script_blocks_export': True,
    'multi_selection_preserved': True, 'reviewed_batch_export': True, 'fallback_audio_explained': True,
    'all_ready_skips_exported': True, 'external_preview_path': True, 'discard_records_action': True,
    'recognition_profiles_and_preprocess_options': True, 'processed_reference_audio': True,
    'filtered_bulk_scope': True, 'bulk_retry_cancel_reprocess': True, 'review_navigation': True,
    'philippines_default_and_source_language': True, 'filipino_source_translation_pair': True,
    'filipino_target_edit_regeneration': True, 'ph_fallback_requires_review': True, 'old_vietnamese_rows_preserved': True,
    'minimum_size': '1050x700'}
(OUT / 'ui_verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(result, ensure_ascii=True))
