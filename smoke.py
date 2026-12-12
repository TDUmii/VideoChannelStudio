"""Packaged-runtime acceptance check, using the application's own Qt event loop."""
import json
from pathlib import Path
import time
import traceback
import hashlib

from PySide6.QtCore import QObject, QTimer, Qt, QItemSelectionModel
from PySide6.QtWidgets import QTableWidgetItem, QLineEdit, QPlainTextEdit, QComboBox, QPushButton, QTabWidget, QTableWidget
from version import VERSION


class AcceptanceCheck(QObject):
    def __init__(self, app, window, controller, target, paths):
        super().__init__(window)
        self.app, self.window, self.controller = app, window, controller
        self.target = Path(target).resolve()
        self.target.parent.mkdir(parents=True, exist_ok=True)
        self.phase = 0
        self.started = time.monotonic()
        self.frame_saved = False
        self.wait_until = 0.
        self.original_ids = []
        self.batch_ids = []
        self.rework_ids = []
        self.dialog = None
        self.voice_output = ''
        self.transcription_completed = False
        self.enhanced_asr_verified = False
        self.production_controls_verified = False
        self.filipino_translation_verified = False
        self.google_voice_verified = False
        self.ph_preview_extended = False
        self.auto_draft_ids = []
        self.auto_export_ids = []
        self.auto_preview_frame = False
        self.auto_exact_export = False
        self.auto_review_gate = False
        self.auto_library_count = 0
        self.auto_other_snapshot = None
        self.mix_path = self.target.parent / 'acceptance_effect.wav'
        import engine
        engine.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                            'sine=frequency=660:duration=1.0', '-y', self.mix_path], timeout=30)
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.tick)
        controller.update_settings({'output_dir': str(self.target.parent / 'packaged_exports')})
        window.video_widget.videoSink().videoFrameChanged.connect(self.video_frame)
        window.auto_video_widget.videoSink().videoFrameChanged.connect(self.auto_frame)
        controller.add_files(paths)
        self.timer.start()

    def video_frame(self, frame):
        if self.frame_saved or not frame.isValid():
            return
        image = frame.toImage()
        if not image.isNull():
            self.frame_saved = image.save(str(self.target.parent / 'packaged_preview_frame.png'))

    def auto_frame(self, frame):
        if self.phase >= 11 and frame.isValid() and not frame.toImage().isNull():
            self.auto_preview_frame = True
            frame.toImage().save(str(self.target.parent / 'packaged_auto_frame.png'))

    def auto_drafts(self):
        return [d for d in self.controller.get_state()['drafts'] if d.get('source_id') in self.original_ids]

    def choose_auto(self, ident):
        row = next(i for i in range(self.window.auto_table.rowCount()) if self.window.auto_table.item(i, 0).data(Qt.UserRole) == ident)
        self.window.auto_table.setCurrentCell(row, 0)
        self.window.auto_table.selectRow(row)

    def finish(self, success, message=''):
        self.timer.stop()
        jobs = list(self.controller.jobs.values())
        result = {'pass': success, 'version': VERSION, 'message': message,
                  'runtime': 'packaged executable' if getattr(__import__('sys'), 'frozen', False) else 'source',
                  'preview_frame_received': self.frame_saved,
                  'batch_job_count': len(self.batch_ids),
                  'batch_completed': bool(self.batch_ids) and all(self.controller.jobs[j]['status'] == 'completed' for j in self.batch_ids),
                  'download_rework_completed': bool(self.rework_ids) and all(self.controller.jobs[j]['status'] == 'completed' for j in self.rework_ids),
                  'transcription_completed': self.transcription_completed,
                  'voice_created': bool(self.voice_output) and Path(self.voice_output).is_file(),
                  'mixed_audio_render_verified': bool(self.rework_ids) and all(self.controller.jobs[j].get('result', {}).get('metrics', {}).get('audio_processing', {}).get('voice_path') for j in self.rework_ids),
                  'icons_ready': not self.app.windowIcon().isNull() and not self.window.rework_button.icon().isNull(),
                  'auto_preview_count': len(self.auto_draft_ids),
                  'auto_preview_frame': self.auto_preview_frame,
                  'auto_export_count': len(self.auto_export_ids),
                  'auto_exact_export': self.auto_exact_export,
                  'auto_review_gate': self.auto_review_gate,
                  'enhanced_asr_verified': self.enhanced_asr_verified,
                  'production_controls_verified': self.production_controls_verified,
                  'filipino_translation_verified': self.filipino_translation_verified,
                  'google_voice_verified': self.google_voice_verified,
                  'ph_preview_extended': self.ph_preview_extended,
                  'speech_runtime': self.controller.get_state()['speech_status'],
                  'export_import_count': len(self.controller.library) - len(self.original_ids),
                  'followup_comparison_count': sum(bool(j.get('parent_job_id')) and j['kind'] == 'comparison' for j in jobs),
                  'jobs': [{'kind': j['kind'], 'status': j['status'], 'message': j.get('message', '')} for j in jobs],
                  'tools': self.controller.get_state()['tool_status'], 'elapsed_seconds': round(time.monotonic() - self.started, 2)}
        self.target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        self.window.player.stop()
        self.app.exit(0 if success else 1)

    def tick(self):
        c, w = self.controller, self.window
        try:
            if time.monotonic() - self.started > 600:
                raise TimeoutError('Acceptance check exceeded ten minutes.')
            failed = [j for j in c.jobs.values() if j['status'] == 'failed']
            if failed:
                raise AssertionError(failed[-1]['message'])
            if c.worker is not None or c.pending:
                return
            if self.phase == 0:
                assert len(c.library) >= 2 and all(not x.get('error') for x in c.library.values())
                self.original_ids = list(c.library)[:2]
                w.nav.setCurrentRow(0)
                w.library_table.selectRow(0)
                w.play_button.click()
                self.wait_until = time.monotonic() + 1.5
                self.phase = 1
            elif self.phase == 1:
                if time.monotonic() < self.wait_until:
                    return
                w.player.pause()
                assert self.frame_saved, 'Qt preview decoder did not deliver a video frame.'
                w.grab().save(str(self.target.parent / 'packaged_library.png'))
                w.analyze_button.click()
                self.phase = 2
            elif self.phase == 2:
                assert w.analysis_result
                w.nav.setCurrentRow(0)
                w.library_table.selectRow(1)
                w.clean_button.click()
                self.phase = 3
            elif self.phase == 3:
                clean = [j for j in c.jobs.values() if j['kind'] == 'clean'][-1]
                assert clean['result']['metrics']['decoded_content_identical']
                w.nav.setCurrentRow(2)
                w.compare_button.click()
                self.phase = 4
            elif self.phase == 4:
                assert w.comparison_result
                w.nav.setCurrentRow(0)
                w.library_table.selectRow(0)
                w._add_selected_segments()
                w.segment_table.setItem(0, 1, QTableWidgetItem('0.2'))
                w.segment_table.setItem(0, 2, QTableWidgetItem('2.2'))
                w.title_input.setText('Kiểm tra bản EXE - tiếng Việt')
                w.resolution_combo.setCurrentIndex(w.resolution_combo.findData('540x960'))
                w.fps_combo.setCurrentIndex(w.fps_combo.findData(25))
                w.render_button.click()
                self.phase = 5
            elif self.phase == 5:
                render = [j for j in c.jobs.values() if j['kind'] == 'render'][-1]
                assert render['status'] == 'completed'
                assert len(c.library) >= 4, 'Exports were not automatically imported.'
                for channel in c.store.all('channels'):
                    c.save_channel({**channel, 'recipe': {'resolution': '540x960', 'fps': 25 if channel['id'] == 'channel-a' else 30,
                                  'speed': 1., 'volume': 1., 'mute': False, 'fit': 'pad'}})
                self.batch_ids = c.render_batch(self.original_ids, ['channel-a', 'channel-b'],
                    {'title_template': '{channel}: {name}', 'trim_start': .2, 'trim_end': .8, 'auto_compare': True})
                assert len(self.batch_ids) == 4, 'Expected two sources times two channel profiles.'
                self.phase = 6
            elif self.phase == 6:
                assert all(c.jobs[j]['status'] == 'completed' for j in self.batch_ids)
                assert len(c.library) >= 8, 'Batch outputs were not imported.'
                comparisons = [j for j in c.jobs.values() if j['kind'] == 'comparison']
                assert len(comparisons) >= 5, 'Automatic output comparisons missing.'
                w.nav.setCurrentRow(0)
                w.library_market.setCurrentIndex(w.library_market.findData('vn'))
                dialog = w._make_rework_dialog([self.original_ids[1]])
                self.dialog = dialog
                dialog.show()
                tabs = dialog.findChild(QTabWidget, 'reworkSteps')
                assert tabs.count() == 3 and all(not tabs.tabIcon(i).isNull() for i in range(3))
                channel = dialog.findChild(QComboBox, 'reworkChannel')
                channel.setCurrentIndex(channel.findData('channel-b'))
                dialog.findChild(QLineEdit, 'reworkTitle').setText('Thiết kế và thao tác trên điện thoại')
                dialog.findChild(QPlainTextEdit, 'reworkCaption').setPlainText('Quan sát ngoại hình, màn hình và thao tác trong clip.')
                tabs.setCurrentIndex(0)
                dialog.grab().save(str(self.target.parent / 'packaged_picture.png'))
                tabs.setCurrentIndex(1)
                asr = dialog.findChild(QPushButton, 'transcribeButton')
                tts = dialog.findChild(QPushButton, 'synthesizeButton')
                assert asr.isEnabled() and tts.isEnabled(), 'Bundled speech runtime unavailable in editor.'
                asr.click()
                self.phase = 7
            elif self.phase == 7:
                asr = [j for j in c.jobs.values() if j['kind'] == 'transcription'][-1]
                assert asr['status'] == 'completed'
                self.transcription_completed = True
                self.dialog.findChild(QPlainTextEdit, 'reworkTranscript').setPlainText('Quan sát thiết kế và thao tác trên điện thoại.')
                self.dialog.findChild(QPushButton, 'synthesizeButton').click()
                self.phase = 8
            elif self.phase == 8:
                voice = [j for j in c.jobs.values() if j['kind'] == 'voice'][-1]
                assert voice['status'] == 'completed'
                self.voice_output = voice['result']['output']
                assert self.dialog.findChild(QLineEdit, 'reworkVoicePath').text() == self.voice_output
                mixes = self.dialog.findChild(QTableWidget, 'reworkMixTable')
                mixes.setRowCount(1)
                for col, value in enumerate([str(self.mix_path), '0.15', '0.2', 'Không', '0.1', '0.2']):
                    mixes.setItem(0, col, QTableWidgetItem(value))
                self.dialog.grab().save(str(self.target.parent / 'packaged_audio.png'))
                self.dialog.findChild(QTabWidget, 'reworkSteps').setCurrentIndex(2)
                self.dialog.grab().save(str(self.target.parent / 'packaged_export.png'))
                self.dialog.findChild(QPushButton, 'reworkSubmit').click()
                self.rework_ids = [j['id'] for j in c.jobs.values() if j.get('workflow') == 'download_rework']
                assert len(self.rework_ids) == 1
                self.phase = 9
            elif self.phase == 9:
                job = c.jobs[self.rework_ids[0]]
                assert job['status'] == 'completed'
                assert job['result']['metrics']['recipe']['layout'] == 'blur_background'
                processing = job['result']['metrics']['audio_processing']
                assert processing['source_audio_gain'] == 0 and processing['voice_path'] == self.voice_output
                assert len(job['result']['metrics']['recipe']['audio_mix']) == 1
                assert Path(job['result']['output']).is_file()
                w.nav.setCurrentRow(4)
                w.grab().save(str(self.target.parent / 'packaged_queue.png'))
                self.auto_library_count = len(c.library)
                w.nav.setCurrentRow(0)
                w.library_market.setCurrentIndex(w.library_market.findData('ph'))
                w.library_duration_policy.setCurrentIndex(w.library_duration_policy.findData('extend'))
                w.library_goal.setCurrentIndex(w.library_goal.findData('preserve'))
                w.library_table.clearSelection()
                for row in range(w.library_table.rowCount()):
                    if w.library_table.item(row, 0).data(Qt.UserRole) in self.original_ids:
                        w.library_table.selectionModel().select(w.library_table.model().index(row, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
                w.auto_prepare_button.click()
                assert w.nav.currentRow() == 6
                assert len([j for j in c.jobs.values() if j['kind'] == 'auto_preview']) == 2
                assert not [j for j in c.jobs.values() if j['kind'] == 'auto_export']
                self.phase = 10
            elif self.phase == 10:
                drafts = self.auto_drafts()
                assert len(drafts) == 2 and all(d['status'] == 'ready' for d in drafts)
                for draft in drafts:
                    metrics = draft['asr_metrics']
                    processing = metrics['preprocessing']
                    assert metrics['profile'] == 'accurate' and processing['enabled']
                    assert Path(processing['raw_path']).is_file() and Path(processing['processed_path']).is_file()
                    assert processing['processed_audio']['rms_dbfs'] > processing['raw_audio']['rms_dbfs'] + 6
                    assert processing['processed_audio']['peak_amplitude'] < 1
                assert next(d for d in drafts if d['source_id'] == self.original_ids[1])['narration_mode'] == 'ai'
                assert all(d['market'] == 'ph' and d['target_language'] == 'tl' and d['source_transcript'] and d['transcript'] != d['source_transcript'] for d in drafts)
                assert all(d['tts_provider'] == 'google_translate_tts' and d['translation_review_required'] for d in drafts)
                self.filipino_translation_verified = True
                self.google_voice_verified = True
                self.ph_preview_extended = any(d.get('extension_seconds', 0) > 0 for d in drafts)
                self.enhanced_asr_verified = True
                assert w.library_asr_profile.currentData() == 'accurate' and w.library_preprocess.isChecked()
                assert hasattr(w, 'auto_retry_button') and hasattr(w, 'auto_cancel_button') and hasattr(w, 'auto_reprocess_button')
                self.production_controls_verified = True
                self.auto_draft_ids = [d['id'] for d in drafts]
                assert len(c.library) == self.auto_library_count, 'Unapproved previews were imported as final exports.'
                assert all(c.store.directory in Path(d['preview_path']).parents for d in drafts)
                self.auto_other_snapshot = {key: drafts[1].get(key) for key in ('id', 'transcript', 'preview_path', 'revision')}
                self.choose_auto(drafts[0]['id'])
                w.auto_transcript.setPlainText('Panoorin ang disenyo at paggamit ng telepono.')
                assert not w.auto_export_button.isEnabled(), 'Changed text must block exporting the old preview.'
                w.auto_regenerate_button.click()
                self.phase = 11
            elif self.phase == 11:
                drafts = self.auto_drafts()
                first = next(d for d in drafts if d['id'] == self.auto_draft_ids[0])
                assert first['status'] == 'ready' and first['narration_mode'] == 'ai'
                other = next(d for d in drafts if d['id'] == self.auto_other_snapshot['id'])
                assert all(other.get(key) == value for key, value in self.auto_other_snapshot.items()), 'Regeneration changed another video.'
                self.choose_auto(first['id'])
                assert not w.auto_export_all_button.isEnabled(), 'AI preview must require content review.'
                before = len(c.jobs)
                w._export_auto(True)
                assert len(c.jobs) == before, 'Unreviewed previews were exported.'
                self.auto_review_gate = True
                self.auto_preview_frame = False
                w.auto_play_button.click()
                self.wait_until = time.monotonic() + 1.
                self.phase = 12
            elif self.phase == 12:
                if time.monotonic() < self.wait_until:
                    return
                w.auto_player.pause()
                assert self.auto_preview_frame, 'Automatic preview did not deliver a decoded frame.'
                for ident in self.auto_draft_ids:
                    self.choose_auto(ident)
                    w.auto_review.setChecked(True)
                self.choose_auto(self.auto_draft_ids[0])
                w.auto_play_button.click()
                self.wait_until = time.monotonic() + .5
                self.phase = 13
            elif self.phase == 13:
                if time.monotonic() < self.wait_until:
                    return
                w.auto_player.pause()
                w.grab().save(str(self.target.parent / 'packaged_auto_desktop.png'))
                w.resize(1050, 700)
                w.grab().save(str(self.target.parent / 'packaged_auto_minimum.png'))
                w.resize(1280, 840)
                w.auto_table.selectAll()
                assert w.auto_export_all_button.isEnabled()
                w.auto_export_all_button.click()
                self.auto_export_ids = [j['id'] for j in c.jobs.values() if j['kind'] == 'auto_export']
                assert len(self.auto_export_ids) == 2
                self.phase = 14
            elif self.phase == 14:
                assert all(c.jobs[j]['status'] == 'completed' for j in self.auto_export_ids)
                drafts = self.auto_drafts()
                assert all(d['status'] == 'exported' for d in drafts)
                for draft in drafts:
                    assert Path(draft['output']).is_file()
                    assert hashlib.sha256(Path(draft['preview_path']).read_bytes()).digest() == hashlib.sha256(Path(draft['output']).read_bytes()).digest()
                self.auto_exact_export = True
                assert len(c.library) >= self.auto_library_count + 2
                self.finish(True)
        except Exception:
            self.finish(False, traceback.format_exc())
