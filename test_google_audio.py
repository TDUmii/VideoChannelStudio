"""Bounded Google text-service failures and real local audio commit checks.

Set VCS_GOOGLE_LIVE_TEST=1 to additionally run the synthetic Filipino network
check. No user video, recording, account, cookie or credential is used.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from email.message import Message
from unittest.mock import patch
import urllib.error

import engine
import google_audio as google


class Response:
    def __init__(self, data, mime='application/json', on_read=None):
        self.payload = io.BytesIO(data)
        self.headers = Message()
        self.headers['Content-Type'] = mime
        self.on_read = on_read

    def read(self, size):
        data = self.payload.read(size)
        if self.on_read:
            self.on_read()
        return data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.payload.close()


class GoogleTextTests(unittest.TestCase):
    def test_reject_bad_text_or_language_without_network(self):
        with patch.object(google, '_request') as request:
            for text in ('', '!!!', 'a' * 5001, 'a\x00b', '\ud800', 123):
                with self.assertRaises(ValueError):
                    google.translate_text(text)
            with self.assertRaises(ValueError):
                google.translate_text('Kumusta', target='unknown')
            request.assert_not_called()

    def test_chunking_keeps_all_symbols_and_stays_bounded(self):
        text = ('Telepono 1299. Kumusta! Filipino at Tagalog.\n' * 120).strip()
        pieces = google._chunks(text, 180)
        self.assertGreater(len(pieces), 1)
        self.assertTrue(all(0 < len(p) <= 180 for p in pieces))
        self.assertEqual(''.join(text.split()), ''.join(''.join(p.split()) for p in pieces))
        self.assertEqual([180, 180, 40], [len(p) for p in google._chunks('a' * 400, 180)])

    def test_translation_retains_original_and_detected_language(self):
        payload = json.dumps([[['Ang presyo ay 1299 pesos.', 'Giá là 1299 peso.']], None, 'vi']).encode()
        with patch.object(google, '_request', return_value=(payload, 'application/json', 1)):
            result = google.translate_text('Giá là 1299 peso.', source='auto')
        self.assertEqual(result['source_text'], 'Giá là 1299 peso.')
        self.assertEqual(result['text'], 'Ang presyo ay 1299 pesos.')
        self.assertEqual(result['source_language'], 'vi')
        self.assertEqual(result['target_language'], 'tl')
        self.assertFalse(result['metrics']['numbers_changed'])
        self.assertTrue(result['metrics']['review_required'])
        self.assertEqual(result['metrics']['transmitted_content'], 'text only')

    def test_changed_numbers_are_flagged_not_silently_fixed(self):
        payload = json.dumps([[['Presyo 1300.', 'Giá 1299.']], None, 'vi']).encode()
        with patch.object(google, '_request', return_value=(payload, 'application/json', 1)):
            result = google.translate_text('Giá 1299.', source='vi')
        self.assertTrue(result['metrics']['numbers_changed'])
        self.assertIn('1300', result['text'])
        self.assertTrue(any('Số' in warning for warning in result['warnings']))

    def test_same_language_never_sends_text(self):
        with patch.object(google, '_request') as request:
            result = google.translate_text('Kumusta po.', source='tl', target='fil')
        request.assert_not_called()
        self.assertEqual(result['text'], 'Kumusta po.')
        self.assertFalse(result['metrics']['network_used'])

    def test_malformed_translation_does_not_become_script(self):
        with patch.object(google, '_request', return_value=(b'<html>blocked</html>', 'text/html', 1)):
            with self.assertRaises(google.GoogleAudioError):
                google.translate_text('Văn bản thử nghiệm.')
        partial = json.dumps([[['Only one part.'], None], None, 'en']).encode()
        with patch.object(google, '_request', return_value=(partial, 'application/json', 1)):
            with self.assertRaises(google.GoogleAudioError):
                google.translate_text('First part. Second part.')

    def test_http_access_block_is_not_retried_or_bypassed(self):
        error = urllib.error.HTTPError(google.VOICE_URL, 403, 'Forbidden', {}, io.BytesIO(b'blocked'))
        with patch.object(google.urllib.request, 'urlopen', side_effect=error) as request:
            with self.assertRaises(google.GoogleAudioError):
                google._request(google.VOICE_URL, {'q': 'Kumusta'}, accept='audio/mpeg', max_bytes=1000)
        self.assertEqual(request.call_count, 1)

    def test_short_rate_limit_has_only_one_retry(self):
        error = urllib.error.HTTPError(google.TRANSLATION_URL, 429, 'Busy', {'Retry-After': '1'}, io.BytesIO())
        with patch.object(google.urllib.request, 'urlopen', side_effect=[error, Response(b'[]')]) as request, patch.object(google, '_wait') as wait:
            data, mime, attempts = google._request(google.TRANSLATION_URL, {'q': 'Kumusta'}, accept='application/json', max_bytes=1000)
        self.assertEqual((data, mime, attempts), (b'[]', 'application/json', 2))
        self.assertEqual(request.call_count, 2)
        wait.assert_called_once()

    def test_long_retry_after_stops_without_early_retry(self):
        error = urllib.error.HTTPError(google.TRANSLATION_URL, 429, 'Busy', {'Retry-After': '60'}, io.BytesIO())
        with patch.object(google.urllib.request, 'urlopen', side_effect=error) as request, patch.object(google, '_wait') as wait:
            with self.assertRaises(google.GoogleAudioError):
                google._request(google.TRANSLATION_URL, {'q': 'Kumusta'}, accept='application/json', max_bytes=1000)
        self.assertEqual(request.call_count, 1)
        wait.assert_not_called()

    def test_cancel_during_network_read_stays_cancelled(self):
        event = threading.Event()
        with patch.object(google.urllib.request, 'urlopen', return_value=Response(b'abc', on_read=event.set)) as request:
            with self.assertRaises(InterruptedError):
                google._request(google.TRANSLATION_URL, {'q': 'Kumusta'}, accept='application/json', max_bytes=1000, cancel=event)
        self.assertEqual(request.call_count, 1)


class GoogleVoiceCommitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='vcs-google-tests-')
        cls.root = Path(cls.temporary.name)
        mp3 = cls.root / 'synthetic.mp3'
        engine.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                            'sine=frequency=700:duration=0.4', '-c:a', 'libmp3lame', '-y', mp3], timeout=30)
        cls.payload = mp3.read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def test_real_decode_hash_report_and_online_label(self):
        with patch.object(google, '_request', return_value=(self.payload, 'audio/mpeg', 1)):
            result = google.synthesize_google('Kumusta. Ito ay isang pagsubok.', self.root / 'success')
        output = Path(result['output'])
        self.assertTrue(output.is_file())
        self.assertEqual(hashlib.sha256(output.read_bytes()).hexdigest(), result['metrics']['output_sha256'])
        self.assertEqual(result['metrics']['language'], 'tl')
        self.assertEqual(result['metrics']['audio']['pcm_bits'], 16)
        self.assertEqual(result['metrics']['audio']['sample_rate'], 22050)
        self.assertGreater(result['metrics']['audio']['rms_dbfs'], -60)
        self.assertIn('chỉ văn bản được gửi tới Google', Path(result['report_html']).read_text(encoding='utf-8'))
        self.assertTrue(result['metrics']['review_required'])
        self.assertFalse(list(output.parent.glob('*.partial.*')))

    def test_bad_audio_and_report_failure_leave_no_final_files(self):
        bad = self.root / 'bad'
        with patch.object(google, '_request', return_value=(b'<html>blocked</html>', 'text/html', 1)):
            with self.assertRaises(google.GoogleAudioError):
                google.synthesize_google('Kumusta.', bad)
        self.assertEqual(list(bad.iterdir()), [])
        failed = self.root / 'failed'
        def broken_report(folder, result, title):
            (folder / 'report.json').write_text('partial', encoding='utf-8')
            raise OSError('synthetic report failure')
        with patch.object(google, '_request', return_value=(self.payload, 'audio/mpeg', 1)), patch.object(google, '_report', side_effect=broken_report):
            with self.assertRaises(OSError):
                google.synthesize_google('Kumusta.', failed)
        self.assertEqual(list(failed.iterdir()), [])

    def test_cancel_after_report_rolls_back_finished_artifacts(self):
        event = threading.Event()
        original = google._report
        def cancelled_report(*args):
            result = original(*args)
            event.set()
            return result
        target = self.root / 'cancelled'
        with patch.object(google, '_request', return_value=(self.payload, 'audio/mpeg', 1)), patch.object(google, '_report', side_effect=cancelled_report):
            with self.assertRaises(InterruptedError):
                google.synthesize_google('Kumusta.', target, cancel=event)
        self.assertEqual(list(target.iterdir()), [])

    @unittest.skipUnless(os.environ.get('VCS_GOOGLE_LIVE_TEST') == '1', 'Set VCS_GOOGLE_LIVE_TEST=1 for the text-only live service check')
    def test_live_google_translation_and_filipino_voice(self):
        translated = google.translate_text('Xin chào. Đây là video giới thiệu điện thoại. Giá là 1299 peso.', source='vi')
        self.assertEqual(translated['target_language'], 'tl')
        self.assertIn('1299', translated['text'])
        self.assertFalse(translated['metrics']['numbers_changed'])
        self.assertTrue(translated['metrics']['review_required'])
        result = google.synthesize_google(translated['text'], self.root / 'live')
        self.assertGreater(result['metrics']['audio']['duration_seconds'], 1)
        self.assertLess(result['metrics']['audio']['peak_amplitude'], 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
