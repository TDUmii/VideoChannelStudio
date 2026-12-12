"""Offline integration checks for review, real renders, queue and byte-copy export.

Only speech services are fixtures. The media, product JSON, visual sampling,
channel routing, worker, SQLite records and export path all use the real code.
"""
from pathlib import Path
import json
import tempfile
import time
import unittest
from unittest.mock import patch
import wave

import numpy as np
from PySide6.QtCore import QCoreApplication

from app import Controller
import autoedit
import engine
from store import Store


_NEWS = 'Bản tin thời sự hôm nay nói về xuất khẩu và cấp quyền sử dụng thương hiệu.'
_PRODUCT = 'Hydrogel Film for Galaxy Fold'
_PRIVATE = 'synthetic-tracking-not-for-review'
_QT = QCoreApplication.instance() or QCoreApplication([])


def _speech(seconds):
    def synthesize(text, folder, options, **kwargs):
        engine._cancel(kwargs.get('cancel'))
        assert options['voice_id'] == 'google_tl'
        assert _PRIVATE not in text and _NEWS not in text
        rate = 22050
        t = np.arange(round(rate * seconds)) / rate
        # A distinct final tone detects accidental loss of the end of narration.
        pcm = np.sin(2 * np.pi * np.where(t > seconds - .65, 1320., 710.) * t)
        path = Path(folder) / 'fixture.wav'
        with wave.open(str(path), 'wb') as stream:
            stream.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
            stream.writeframes((pcm * 7500).astype('<i2').tobytes())
        return {'output': str(path), 'metrics': {'audio': {'duration_seconds': seconds}}}
    return synthesize


def _frames(path):
    raw = engine.run_command(['ffmpeg', '-v', 'error', '-i', path, '-an', '-vf', 'fps=12,scale=144:256',
                              '-pix_fmt', 'gray', '-f', 'rawvideo', '-'], binary=True, timeout=30)
    return np.frombuffer(raw, np.uint8).reshape(-1, 256, 144).astype('i2')


class ReviewFlowTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='vcs_review_')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.video = self.root / 'Điện thoại.mp4'
        engine.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=s=216x384:r=24:d=3',
                            '-f', 'lavfi', '-i', 'sine=f=410:r=44100:d=3', '-c:v', 'libx264', '-preset', 'ultrafast',
                            '-c:a', 'aac', '-pix_fmt', 'yuv420p', '-n', self.video], timeout=30)
        self.digest = engine._sha(self.video)
        self.video.with_suffix('.json').write_text(json.dumps({
            'content': {'product_v2': {'item_name': _PRODUCT, 'attached_items': [{}, {}]},
                        'view_token': _PRIVATE}}), encoding='utf-8')
        self.voice_seconds = 2.7
        self.asr = self.enterContext(patch('speech.transcribe_video', return_value={
            'transcript': _NEWS, 'segments': [{'start': 0., 'end': 2.9, 'text': _NEWS}],
            'metrics': {'audio': {'rms_dbfs': -19}, 'preprocessing': {'enabled': True}}}))
        self.tts = self.enterContext(patch('speech.synthesize_voice', side_effect=lambda *a, **kw:
                                           _speech(self.voice_seconds)(*a, **kw)))
        self.translate = self.enterContext(patch('google_audio.translate_text',
                                                 side_effect=AssertionError('Must not translate unrelated news')))

    def tearDown(self):
        self.translate.assert_not_called()
        self.assertEqual(self.digest, engine._sha(self.video))

    def test_smart_product_cards_use_real_video_and_full_audio(self):
        self.voice_seconds = 6.72
        result = autoedit.prepare_preview(self.video, self.root / 'previews',
                                          {'market': 'ph', 'duration_policy': 'cards', 'background_gain': 0.})
        d = result['draft']
        review = d['review']
        self.assertEqual(d['source_transcript'], _NEWS)
        self.assertEqual(review['product']['origin'], 'sidecar')
        self.assertEqual(review['product']['item_count'], 2)
        self.assertEqual(review['source_check']['relevance'], 'mismatch')
        self.assertEqual(review['source_check']['category'], 'hydrogel')
        self.assertEqual(review['output_check']['relevance'], 'match')
        self.assertTrue({'rewritten', 'mismatch', 'footage'}.issubset(review['issues']), review['issues'])
        self.assertEqual(review['intent'], 'guide')
        self.assertTrue(d['content_review_required'])
        self.assertEqual(d['script_origin'], 'product_guide')
        self.assertEqual(d['transcript'], self.tts.call_args.args[0])
        self.assertIn('hydrogel', d['transcript'].casefold())
        self.assertNotIn(_PRIVATE, Path(result['report_json']).read_text(encoding='utf-8'))
        self.assertNotIn(_NEWS, d['transcript'])
        for stage in ('source_visual', 'output_visual'):
            self.assertTrue(Path(review[stage]['contact_sheet']).is_file())
            self.assertTrue(review[stage]['fingerprint'])
        self.assertEqual(d['extension_seconds'], 0.)
        self.assertGreater(d['card_seconds'], 2.)
        self.assertEqual(d['recipe']['layout'], 'caption_frame')
        self.assertTrue(Path(d['recipe']['subtitles_path']).is_file())
        self.assertEqual(d['narration_mode'], 'ai')
        video = result['output']
        probe = engine.probe(video)
        self.assertAlmostEqual(float(engine._audio(probe)['duration']), d['output_duration'], delta=.1)
        self.assertAlmostEqual(float(engine._video(probe)['duration']), d['output_duration'], delta=.1)
        frames = _frames(video)
        # The outro has actual text around the center, a changing timeline,
        # and a different visual field from the moving last source image.
        last_source = frames[34]
        self.assertGreater(np.abs(last_source - frames[-3]).mean(), 20)
        self.assertGreater(np.max(frames[-4, 95:160]), 140)
        self.assertGreater(np.abs(frames[-5] - frames[40]).sum(), 2000)
        audio = engine.run_command(['ffmpeg', '-v', 'error', '-i', video, '-vn', '-ac', '1',
                                    '-ar', '16000', '-f', 'f32le', '-'], binary=True, timeout=30)
        tail = np.frombuffer(audio, '<f4')[-6400:-1600]
        self.assertGreater(np.sqrt(np.mean(tail ** 2)), .04)
        freq = np.argmax(np.abs(np.fft.rfft(tail))) * 16000 / len(tail)
        self.assertAlmostEqual(freq, 1320, delta=12)

    def test_keep_never_truncates_manual_text_or_reports_unheard_script_as_playing(self):
        self.voice_seconds = 6.72
        edited = 'Tingnan ang modelo ng phone. Para sa bisagra ba ang hydrogel film?'
        result = autoedit.prepare_preview(self.video, self.root / 'manual', {
            'market': 'ph', 'channel_goal': 'guide', 'transcript_override': edited,
            'source_transcript_override': _NEWS, 'background_gain': 0.})
        draft = result['draft']
        self.tts.assert_called_once()
        self.asr.assert_not_called()
        self.assertEqual(draft['duration_policy'], 'keep')
        self.assertEqual(draft['script_origin'], 'manual')
        self.assertEqual(draft['transcript'], edited)
        self.assertEqual(draft['extension_seconds'] + draft['card_seconds'], 0.)
        self.assertEqual(draft['narration_mode'], 'original')
        self.assertEqual(draft['review']['output_check']['relevance'], 'mismatch')
        self.assertTrue({'mismatch', 'audio'}.issubset(draft['review']['issues']))
        self.assertTrue(draft['content_review_required'])
        self.assertAlmostEqual(engine._duration(engine.probe(result['output'])), 3., delta=.1)
        pcm = engine.run_command(['ffmpeg', '-v', 'error', '-i', result['output'], '-vn', '-ac', '1',
                                  '-ar', '16000', '-f', 'f32le', '-'], binary=True, timeout=30)
        audio = np.frombuffer(pcm, '<f4')
        peak = np.argmax(np.abs(np.fft.rfft(audio))) * 16000 / len(audio)
        self.assertAlmostEqual(peak, 410, delta=5)

    def _settle(self, controller, jobs=()):
        until = time.monotonic() + 90
        while time.monotonic() < until:
            _QT.processEvents()
            if controller.worker is None and not controller.pending:
                break
            time.sleep(.01)
        else:
            self.fail('Worker did not settle')
        for job in jobs:
            self.assertEqual(controller.jobs[job]['status'], 'completed', controller.jobs[job].get('message'))

    def test_pair_atomic_review_manual_edit_and_history_after_discard(self):
        c = Controller(Store(self.root / 'profile'))
        self.addCleanup(c.shutdown)
        out = self.root / 'exports'
        c.update_settings({'output_dir': str(out), 'auto_import_outputs': False, 'auto_compare_outputs': False})
        c.add_files([str(self.video)])
        self._settle(c)
        ids = list(c.library)
        channels = ['channel-a', 'channel-b']
        before = len(c.jobs)
        for targets in ([], ['channel-a'], ['channel-a', 'channel-a'], ['channel-a', 'missing']):
            self.assertEqual(c.prepare_pair(ids, targets), [])
        self.assertEqual(c.prepare_pair(ids + ['missing'], channels), [])
        self.assertEqual(c.prepare_pair(ids, channels, {'product_facts': 'no product name'}), [])
        self.assertEqual(c.prepare_pair(ids, channels, {'transcript_override': 'shared text'}), [])
        self.assertEqual(len(c.jobs), before)
        self.assertFalse(c.drafts)
        jobs = c.prepare_pair(ids + ids, channels, {'market': 'ph', 'background_gain': 0.})
        self.assertEqual(len(jobs), 2)
        self._settle(c, jobs)
        drafts = [c.drafts[c.jobs[j]['draft_id']] for j in jobs]
        dids = [d['id'] for d in drafts]
        self.assertEqual([d['target_channel_id'] for d in drafts], channels)
        self.assertEqual([d['review']['intent'] for d in drafts], ['guide', 'review'])
        self.assertEqual([d['duration_policy'] for d in drafts], ['keep', 'keep'])
        self.assertNotEqual(drafts[0]['transcript'], drafts[1]['transcript'])
        self.assertIn('reused', drafts[1]['review']['issues'])
        self.assertEqual(drafts[1]['review']['history']['matches'][0]['channel'], 'Kênh A')
        self.assertFalse(list(out.rglob('*.mp4')))
        corrected = 'Tingnan ang modelo bago bumili ng hydrogel film para sa phone.'
        revised = c.regenerate_auto(dids[0], corrected)
        self.assertTrue(revised)
        self._settle(c, [revised])
        first = c.drafts[dids[0]]
        self.assertEqual(first['script_origin'], 'manual')
        self.assertEqual(first['transcript'], corrected)
        self.assertEqual(first['source_transcript'], _NEWS)
        self.assertEqual(first['review']['output_check']['relevance'], 'match')
        self.assertEqual(first['target_channel_id'], channels[0])
        self.assertEqual(first['review']['history']['checked'], 1)
        self.assertEqual(first['review']['history']['matches'][0]['channel'], 'Kênh B')
        before = len(c.jobs)
        self.assertEqual(c.export_auto(dids, 'channel-a', {'reviewed_ids': dids}), [])
        self.assertEqual(c.export_auto(dids, '', {'planned_channels': True, 'reviewed_ids': dids[:1]}), [])
        self.assertEqual(len(c.jobs), before)
        self.assertTrue(all(c.drafts[x]['status'] == 'ready' for x in dids))
        exports = c.export_auto(dids, '', {'planned_channels': True, 'reviewed_ids': dids})
        self.assertEqual(len(exports), 2)
        self._settle(c, exports)
        for i, job in enumerate(exports):
            record = c.store.get('history', job)
            d = c.drafts[dids[i]]
            self.assertEqual(record['channel_id'], channels[i])
            self.assertEqual(record['result']['metrics']['channel_id'], channels[i])
            self.assertEqual(record['result']['metrics']['review'], d['review'])
            self.assertEqual(engine._sha(record['output']), d['preview_sha256'])
            self.assertEqual(Path(record['output']).read_bytes(), Path(d['preview_path']).read_bytes())
            c.update_history(job, ('posted', 'restricted')[i], 'Tracking status')
        c.discard_auto(dids)
        self.assertFalse(c.drafts)
        fresh = c.prepare_auto(ids, {'market': 'ph'})
        self.assertEqual(len(fresh), 1)
        self._settle(c, fresh)
        history = next(iter(c.drafts.values()))['review']['history']
        self.assertEqual(history['checked'], 2)
        self.assertEqual({m['channel'] for m in history['matches']}, {'Kênh A', 'Kênh B'})
        self.assertEqual({m['kind'] for m in history['matches']}, {'export'})


if __name__ == '__main__':
    unittest.main(verbosity=2)
