"""Real offline CPU speech checks; no network or mocked synthesis."""
import json
from pathlib import Path
import tempfile
import threading
import unittest
import wave
from unittest.mock import patch

import speech

@unittest.skipUnless(speech.speech_status()['tts']['offline_available'] and speech.speech_status()['asr_available'], 'Offline speech resources not installed')
class OfflineSpeechTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='VCS_kiểm_tra_giọng_')
        cls.root = Path(cls.temp.name)
        cls.voice = speech.synthesize_voice('Xin chào. Đây là giọng đọc tiếng Việt được tạo trên máy tính.', cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_actual_packaged_tts_wave_and_reports(self):
        result = self.voice
        with wave.open(result['voice_path']) as stream:
            self.assertEqual((stream.getnchannels(), stream.getframerate(), stream.getsampwidth()), (1, 22050, 2))
            self.assertGreater(stream.getnframes(), 22050)
        self.assertGreater(result['metrics']['audio']['rms_dbfs'], -45)
        self.assertLessEqual(result['metrics']['audio']['peak_amplitude'], 1)
        self.assertEqual(json.loads(Path(result['report_json']).read_text(encoding='utf-8'))['kind'], 'voice')
        self.assertTrue(Path(result['report_html']).is_file())

    def test_real_asr_recognizes_generated_vietnamese_and_preserves_input(self):
        path = self.voice['voice_path']
        before = speech._sha(path)
        result = speech.transcribe_video(path, self.root, {'profile': 'fast'})
        self.assertTrue(result['transcript'].strip())
        self.assertIn('chào', result['transcript'].lower())
        self.assertGreater(len(result['segments']), 0)
        self.assertTrue(result['metrics']['review_required'])
        self.assertEqual(speech._sha(path), before)
        self.assertEqual(result['metrics']['source_sha256_after'], before)
        self.assertIn(' --> ', Path(result['srt_path']).read_text(encoding='utf-8-sig'))

    def test_quiet_speech_is_amplified_without_clipping_or_source_changes(self):
        path = self.root / 'giọng rất nhỏ.wav'
        speech.run_command(['ffmpeg', '-v', 'error', '-i', self.voice['voice_path'],
                            '-af', 'volume=0.01', '-c:a', 'pcm_s16le', '-y', path])
        before = speech._sha(path)
        result = speech.transcribe_video(path, self.root, {'profile': 'fast', 'preprocess': True, 'language': 'vi'})
        pre = result['metrics']['preprocessing']
        self.assertTrue(pre['enabled'])
        self.assertGreater(pre['processed_audio']['rms_dbfs'], pre['raw_audio']['rms_dbfs'] + 15)
        self.assertLessEqual(pre['processed_audio']['peak_amplitude'], .951)
        self.assertLess(abs(pre['processed_audio']['duration_seconds'] - pre['raw_audio']['duration_seconds']), .02)
        self.assertFalse(pre['silence_skipped'])
        self.assertTrue(result['transcript'].strip())
        self.assertTrue(Path(result['raw_audio_path']).is_file())
        self.assertTrue(Path(result['processed_audio_path']).is_file())
        self.assertEqual(speech._sha(path), before)

    def test_requested_accurate_model_is_not_silently_replaced_by_fast(self):
        status = speech.speech_status()
        status['asr']['profiles'] = [dict(p, available=False) if p['id'] == 'accurate' else p for p in status['asr']['profiles']]
        with patch.object(speech, 'speech_status', return_value=status), self.assertRaisesRegex(FileNotFoundError, 'accurate'):
            speech.transcribe_video(self.voice['voice_path'], self.root, {'profile': 'accurate'})

    def test_profile_and_preprocessing_validation(self):
        for options in ({'profile': '../model'}, {'preprocess': 'yes'}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                speech.transcribe_video(self.voice['voice_path'], self.root, options)

    def test_silence_produces_empty_draft(self):
        path = self.root / 'im lặng.wav'
        with wave.open(str(path), 'wb') as stream:
            stream.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
            stream.writeframes(b'\0\0' * 32000)
        result = speech.transcribe_video(path, self.root, {'profile': 'fast'})
        self.assertEqual(result['transcript'], '')
        self.assertEqual(result['segments'], [])
        self.assertTrue(result['metrics']['silence_skipped'])

    def test_noise_without_speech_does_not_produce_a_script_after_gain(self):
        path = self.root / 'chỉ có nhiễu.wav'
        speech.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                            'anoisesrc=color=white:amplitude=0.001:sample_rate=16000:duration=2:seed=42',
                            '-c:a', 'pcm_s16le', '-y', path])
        result = speech.transcribe_video(path, self.root, {'profile': 'fast', 'preprocess': True})
        self.assertEqual(result['transcript'], '')
        self.assertEqual(result['segments'], [])
        self.assertGreater(result['metrics']['audio']['rms_dbfs'], result['metrics']['original_audio']['rms_dbfs'])
        self.assertTrue(result['metrics']['noise_only_skipped'])

    def test_silent_tail_segments_are_discarded_but_quiet_speech_is_kept(self):
        path = self.root / 'quiet speech and silent tail.wav'
        # A quiet voiced tone around -60 dBFS is above the conservative gate.
        # It stands in only for acoustic energy, not speech or word accuracy.
        speech.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                            'sine=frequency=440:sample_rate=16000:duration=1',
                            '-af', 'volume=0.01,apad=whole_dur=2', '-c:a', 'pcm_s16le', '-y', path])
        voice = {'start': 0., 'end': .9, 'text': 'Lời nhỏ cần giữ lại'}
        silence = {'start': 1.2, 'end': 1.9, 'text': 'Lời bịa trong khoảng im lặng'}
        kept, discarded = speech._audible_segments(path, [voice, silence])
        self.assertEqual(kept, [voice])
        self.assertEqual(len(discarded), 1)
        self.assertEqual(discarded[0]['text'], silence['text'])
        self.assertEqual(discarded[0]['raw_peak_amplitude'], 0)

    def test_cancellation_leaves_no_new_workspace(self):
        cancel = threading.Event()
        cancel.set()
        count = len(list(self.root.iterdir()))
        with self.assertRaises(InterruptedError):
            speech.synthesize_voice('Xin chào', self.root, cancel=cancel)
        with self.assertRaises(InterruptedError):
            speech.transcribe_video(self.voice['voice_path'], self.root, cancel=cancel)
        self.assertEqual(len(list(self.root.iterdir())), count)

    def test_invalid_script_and_speed_are_rejected(self):
        for text, options in [('', {}), ('!!!', {}), ('Xin chào', {'speed': float('nan')}), ('Xin chào', {'speed': 4})]:
            with self.subTest(text=text, options=options), self.assertRaises(ValueError):
                speech.synthesize_voice(text, self.root, options)

    def test_unknown_voice_is_rejected(self):
        with self.assertRaises(ValueError):
            speech.synthesize_voice('Xin chào', self.root, {'voice_id': '../outside'})

    def test_cancel_during_output_hash_leaves_no_finished_wave(self):
        cancel = threading.Event()
        original_sha = speech._sha
        def cancel_hash(path, event=None):
            if Path(path).name == 'voice.partial.wav':
                cancel.set()
            return original_sha(path, event)
        target = self.root / 'cancel_hash'
        with patch.object(speech, '_sha', side_effect=cancel_hash), self.assertRaises(InterruptedError):
            speech.synthesize_voice('Xin chào Việt Nam.', target, cancel=cancel)
        self.assertEqual(list(target.rglob('voice.wav')), [])
        self.assertEqual(list(target.rglob('voice.partial.wav')), [])
        self.assertEqual(list(target.rglob('report.json')), [])
        self.assertTrue(Path(self.voice['voice_path']).is_file())

    def test_failed_report_cleans_all_finished_outputs(self):
        source = self.root / 'silence_for_report.wav'
        with wave.open(str(source), 'wb') as stream:
            stream.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
            stream.writeframes(b'\0\0' * 16000)
        def failed_report(folder, result, title):
            (folder / 'report.json').write_text('{}', encoding='utf-8')
            (folder / 'report.html').write_text('partial', encoding='utf-8')
            raise OSError('Simulated report write failure')
        for name, action in [('tts', lambda output: speech.synthesize_voice('Xin chào.', output)),
                             ('asr', lambda output: speech.transcribe_video(source, output))]:
            target = self.root / ('failed_report_' + name)
            with self.subTest(action=name), patch.object(speech, '_report', side_effect=failed_report), self.assertRaises(OSError):
                action(target)
            for filename in ('voice.wav', 'voice.partial.wav', 'transcript.txt', 'transcript.srt', 'report.json', 'report.html', 'source_audio.wav', 'audio.wav'):
                self.assertEqual(list(target.rglob(filename)), [], filename)

    def test_unavailable_runtime_inventory_is_safe(self):
        with patch.dict('os.environ', {'VCS_SPEECH_RUNTIME': str(self.root / 'missing')}):
            status = speech.speech_status()
            self.assertFalse(status['tts']['offline_available'])
            self.assertTrue(status['tts']['online_available'])
            self.assertFalse(status['asr_available'])
            self.assertEqual([v['id'] for v in status['voices']], ['google_tl'])

if __name__ == '__main__':
    unittest.main(verbosity=2)
