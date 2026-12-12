"""Test the category review; offline and deterministic even without the model."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import numpy as np

import engine
import vision_local as vision


class VisionTests(unittest.TestCase):
    def test_expected_product(self):
        for title, expected in [
                ('Galaxy Z Fold hydrogel film', 'film'),
                ('Miếng dán cho điện thoại', 'film'),
                ('Ốp lưng điện thoại', 'case'),
                ('iPhone 14 Case', 'case'),
                ('Tai nghe cho điện thoại', 'audio'),
                ('Giày thể thao', 'shoes'), ('Dây sạc điện thoại', 'cable'),
                ('Smartphone', 'phone'), ('Mobile phone stand', ''),
                ('Generic holder for iPhone', ''), ('Dây strap cho smartwatch', ''),
                ('Tumbler', 'bottle'), ('Tsinelas', 'shoes'), ('', '')]:
            with self.subTest(title=title):
                self.assertEqual(vision._expected(title), expected)

    def test_conservative_votes(self):
        votes = Counter(phone=6, tablet=1)
        for key in ('film', 'case', 'bag', '', 'tablet'):
            result = vision._summary(key, votes, 8)
            self.assertEqual(result['status'], 'uncertain')
            self.assertEqual(result['labels'], ['điện thoại'])
            self.assertTrue(result['warnings'])
            json.dumps(result, allow_nan=False)
        self.assertIn('miếng dán', vision._summary('film', votes, 8)['warnings'][0])
        self.assertEqual(vision._summary('phone', votes, 8)['status'], 'consistent')
        self.assertEqual(vision._summary('phone', Counter(phone=1), 1)['labels'], [])
        self.assertEqual(vision._summary('phone', Counter(phone=2), 8)['status'], 'uncertain')
        self.assertEqual(vision._summary('', Counter(), 0)['status'], 'uncertain')

    def test_preprocessing_static_prompt_set_and_abstention(self):
        class FakeSession:
            def run(self, output_names, inputs):
                self.inputs = inputs
                scores = np.zeros((5, len(vision._PROMPTS)), dtype=np.float32)
                background = next(i for i, p in enumerate(vision._PROMPTS) if p[0] == 'background')
                scores[:, 0] = [20., 14., 19., 20., 20.]
                scores[:, background] = [18., 12., 18.9, 21., np.nan]
                return [scores]
        model = FakeSession()
        frames = np.zeros((5, 224, 224, 3), dtype=np.uint8)
        self.assertEqual(vision._predict(model, frames, None), Counter(phone=1))
        self.assertEqual(model.inputs['pixel_values'].shape, (5, 3, 224, 224))
        self.assertAlmostEqual(float(model.inputs['pixel_values'][0, 0, 0, 0]), -.48145466 / .26862954, places=5)
        self.assertEqual({p[0] for p in vision._PROMPTS}, set(vision._GROUPS) | {'background'})
        for seq, mask in zip(model.inputs['input_ids'], model.inputs['attention_mask']):
            self.assertEqual(seq[0], 49406)
            self.assertEqual(seq[int(mask.sum()) - 1], 49407)

    def test_missing_or_corrupt_model_is_local_and_nonfatal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'models').mkdir()
            model = root / 'models' / vision._FILENAME
            with patch.object(vision, '_runtime', return_value=root), patch('urllib.request.urlopen') as network:
                for corrupt in (False, True):
                    if corrupt:
                        model.write_bytes(b'not a valid model')
                    result = vision.inspect_product(root / 'private.mp4', 'Phone')
                    self.assertEqual(result['status'], 'unavailable')
                    self.assertFalse(result['available'])
                    self.assertNotIn('private.mp4', json.dumps(result))
                network.assert_not_called()

    def test_cancellation_propagates(self):
        cancelled = threading.Event()
        cancelled.set()
        with self.assertRaises(InterruptedError):
            vision.inspect_product('ignored.mp4', cancel=cancelled)
        with patch.object(vision, '_runtime', side_effect=InterruptedError('cancelled')):
            with self.assertRaises(InterruptedError):
                vision.inspect_product('ignored.mp4')

    @unittest.skipUnless((vision._runtime() / 'models' / vision._FILENAME).exists(),
                         'The optional packaged model is not installed')
    def test_real_media_and_inference(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, pattern, seconds in [
                    ('video có dấu', 'testsrc2', 3), ('black', 'color=black', .12)]:
                source = root / (name + '.mp4')
                separator = ':' if '=' in pattern else '='
                engine.run_command(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                    f'{pattern}{separator}size=144x256:rate=12:duration={seconds}',
                    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-y', source])
                before = hashlib.sha256(source.read_bytes()).hexdigest()
                with patch('urllib.request.urlopen') as network:
                    result = vision.inspect_product(source, 'Hydrogel screen protector')
                network.assert_not_called()
                self.assertTrue(result['available'], result)
                self.assertEqual(result['status'], 'uncertain')
                if name == 'black':
                    self.assertEqual(result['samples'], 0)
                    self.assertEqual(result['labels'], [])
                else:
                    self.assertGreater(result['samples'], 0)
                    self.assertLessEqual(result['samples'], 8)
                self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
