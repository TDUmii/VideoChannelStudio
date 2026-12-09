"""Actual CPU media pipeline plus transactional draft cancellation checks."""
import hashlib
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import autoedit
import engine
import speech


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class AutomaticDraftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='VCS_tự_động_')
        cls.root = Path(cls.temp.name)
        cls.silent = cls.root / 'nguồn_im_lặng.mp4'
        engine.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
            'testsrc2=size=144x256:rate=12:duration=4', '-c:v', 'libx264', '-y', cls.silent], timeout=30)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def check_draft(self, result, source):
        draft = result['draft']
        self.assertEqual(result['kind'], 'auto_preview')
        self.assertEqual(draft['source_sha256'], digest(source))
        self.assertEqual(draft['output_sha256'], digest(result['output']))
        self.assertFalse(draft['approved'])
        self.assertEqual(draft['status'], 'preview_ready')
        self.assertTrue(Path(result['report_html']).is_file())
        self.assertEqual(json.loads(Path(result['report_json']).read_text(encoding='utf-8'))['output'], result['output'])
        stream = engine._video(engine.probe(result['output']))
        self.assertEqual((stream['width'], stream['height'], stream['avg_frame_rate']), (144, 256, '12/1'))
        self.assertAlmostEqual(engine._duration(engine.probe(result['output'])), 4, delta=.1)
        self.assertEqual(draft['recipe']['speed'], 1)
        self.assertTrue(result['metrics']['render']['modifications']['full_source_image_preserved_in_layout'])
        self.assertEqual(len(draft['recipe']['audio_mix']), 1)

    def test_no_speech_keeps_source_and_adds_background(self):
        result = autoedit.prepare_preview(self.silent, self.root / 'silent_drafts')
        self.check_draft(result, self.silent)
        self.assertEqual(result['draft']['narration_mode'], 'original')
        self.assertEqual(result['draft']['voice_path'], '')
        self.assertEqual(result['draft']['transcript'], '')
        self.assertTrue(result['draft']['warnings'])
        self.assertTrue(engine._audio(engine.probe(result['output'])))

    def test_long_shopee_style_name_with_nested_stage_runs_on_windows(self):
        source = self.root / ('7cb84a36' * 8 + '.mp4')
        source.write_bytes(self.silent.read_bytes())
        target = self.root / 'thư_mục_dự_thảo_dài_cho_video_tên_hash'
        result = autoedit.prepare_preview(source, target, {'use_ai': False})
        self.check_draft(result, source)
        self.assertLess(len(str(Path(result['output']).parent)), 260)

    @unittest.skipUnless(speech.speech_status()['tts']['offline_available'] and speech.speech_status()['asr_available'], 'Speech runtime required')
    def test_real_asr_then_ai_voice_is_an_unreviewed_preview(self):
        known = speech.synthesize_voice('Xin chào. Đây là giọng đọc tiếng Việt được tạo trên máy tính.', self.root / 'fixtures')
        source = self.root / 'lời_tiếng_Việt.mp4'
        engine.run_command(['ffmpeg', '-v', 'error', '-i', self.silent, '-i', known['output'],
            '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-af', 'apad', '-t', '4', '-c:a', 'aac', '-y', source])
        before = digest(source)
        result = autoedit.prepare_preview(source, self.root / 'spoken_drafts')
        self.check_draft(result, source)
        self.assertEqual(digest(source), before)
        self.assertEqual(result['draft']['narration_mode'], 'ai', result['draft']['warnings'])
        self.assertTrue(result['draft']['content_review_required'])
        self.assertEqual(result['draft']['script_origin'], 'asr')
        self.assertIn('chào', result['draft']['transcript'].lower())
        # The 4-second AAC fixture includes a silent padded tail. Whisper may
        # hallucinate an outro there; it must not become invented narration.
        self.assertNotIn('subscribe', result['draft']['transcript'].casefold())
        self.assertNotIn('ghiền mì', result['draft']['transcript'].casefold())
        self.assertEqual(result['draft']['recipe']['source_audio_gain'], 0)

    @unittest.skipUnless(speech.speech_status()['tts']['offline_available'], 'Speech runtime required')
    def test_two_corrected_scripts_remain_separate(self):
        first = autoedit.prepare_preview(self.silent, self.root / 'separate', {'transcript_override': 'Xin chào Việt Nam.'})
        second = autoedit.prepare_preview(self.silent, self.root / 'separate', {'transcript_override': 'Đây là video thứ hai.'})
        self.assertEqual(first['draft']['transcript'], 'Xin chào Việt Nam.')
        self.assertEqual(second['draft']['transcript'], 'Đây là video thứ hai.')
        self.assertNotEqual(first['output'], second['output'])
        self.assertNotEqual(first['draft']['voice_path'], second['draft']['voice_path'])
        self.assertTrue(all(r['draft']['narration_mode'] == 'ai' and r['draft']['content_review_required'] for r in (first, second)))

    def test_unclear_and_unsupported_scripts_are_not_spoken(self):
        quiet = {'metrics': {'audio': {'rms_dbfs': -50}}, 'segments': [{'start': 0, 'end': 4}]}
        self.assertTrue(autoedit._script_warning('Xin chào Việt Nam.', quiet))
        enhanced = {'metrics': {'original_audio': {'rms_dbfs': -40}, 'audio': {'rms_dbfs': -24}}, 'segments': [{'start': 0, 'end': 4}]}
        self.assertEqual(autoedit._script_warning('Xin chào Việt Nam.', enhanced), '')
        self.assertTrue(autoedit._script_warning('你好，这是一个视频。'))
        self.assertTrue(autoedit._script_warning('xin chào ' * 30))
        self.assertEqual(autoedit._script_warning('Xin chào Việt Nam.'), '')

    def test_bad_input_and_cancel_before_work_do_not_create_drafts(self):
        target = self.root / 'invalid_drafts'
        for source, opts in [(self.root / 'missing.mp4', {}), (self.silent, {'background_gain': float('nan')}),
                             (self.silent, {'use_ai': 'true'}), (self.silent, {'transcript_override': 'a' * 5001})]:
            with self.assertRaises((FileNotFoundError, ValueError)):
                autoedit.prepare_preview(source, target, opts)
        cancel = threading.Event(); cancel.set()
        with self.assertRaises(InterruptedError):
            autoedit.prepare_preview(self.silent, target, cancel=cancel)
        self.assertFalse(target.exists())

    def test_cancel_or_report_failure_rolls_back_whole_unique_draft(self):
        before = digest(self.silent)
        cancel = threading.Event()
        target = self.root / 'cancelled_drafts'
        def progress(percent, message):
            if percent >= 97:
                cancel.set()
        with self.assertRaises(InterruptedError):
            autoedit.prepare_preview(self.silent, target, {'use_ai': False}, progress, cancel)
        self.assertEqual(list(target.iterdir()), [])
        actual_report = engine._report
        def report_fault(folder, result, title):
            if result['kind'] == 'auto_preview':
                (folder / 'report.json').write_text('partial', encoding='utf-8')
                raise OSError('Draft report fault fixture')
            return actual_report(folder, result, title)
        target = self.root / 'failed_drafts'
        with patch.object(engine, '_report', side_effect=report_fault), self.assertRaises(OSError):
            autoedit.prepare_preview(self.silent, target, {'use_ai': False})
        self.assertEqual(list(target.iterdir()), [])
        self.assertEqual(digest(self.silent), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
