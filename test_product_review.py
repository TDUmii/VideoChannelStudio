"""Synthetic sidecars and local editorial checks. No account or network access."""
import json
from pathlib import Path
import tempfile
import unittest

from product_review import read_product, review_script


class ProductSourceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.clip = Path(folder.name) / 'Mẫu.quay.1.mp4'
        self.clip.write_bytes(b'fixture')
        self.sidecar = self.clip.with_suffix('.json')

    def save(self, data, path=None):
        (path or self.sidecar).write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8-sig')

    def test_only_safe_fields_from_matching_listing(self):
        name = 'Foldable phone hydrogel film'
        self.save({'view_token': 'hidden', 'content': {
            'product_v2': {'item_name': name, 'attached_items': [{}, {}], 'item_id': 'hidden'},
            'products': {'count': 2, 'anchor_product': {'name': name, 'offer_link': 'https://example.org/hidden'}},
            'video': {'url': 'https://example.org/hidden'}, 'caption': 'hidden'}})
        self.save({'file': self.clip.name, 'bytes': self.clip.stat().st_size, 'sha256': 'a' * 64,
                   'media': 'hidden'}, self.clip.with_suffix('.download.json'))
        product = read_product(self.clip, {'source_sha256': 'a' * 64})
        self.assertEqual((product['origin'], product['name'], product['item_count']), ('sidecar', name, 2))
        self.assertTrue(product['warnings'])
        self.assertNotIn('hidden', json.dumps(product))
        self.assertEqual(read_product(self.clip, {'source_sha256': 'b' * 64})['name'], '')

    def test_wrong_or_ambiguous_file_never_falls_back_to_neighbour(self):
        other = {'content': {'products': {'anchor_product': {'name': 'Áo thun'}}}}
        self.save(other, self.clip.with_name('another.json'))
        self.assertEqual(read_product(self.clip)['origin'], 'none')
        alternate = self.clip.with_name(self.clip.name + '.json')
        self.save(other, alternate)
        self.assertEqual(read_product(self.clip)['name'], 'Áo thun')
        self.save({'content': {'product_v2': {'item_name': 'Tai nghe'}}})
        result = read_product(self.clip)
        self.assertFalse(result['name'])
        self.assertTrue(result['warnings'])

    def test_manual_name_wins_per_clip_and_notes_are_not_spoken(self):
        self.save({'content': {'product_v2': {'item_name': 'Giày thể thao'}}})
        p = read_product(self.clip, {'product_name': 'Hydrogel film', 'product_facts': 'Bản lề. Mã riêng 5721'})
        self.assertEqual(p['origin'], 'manual')
        self.assertEqual(p['name'], 'Hydrogel film')
        self.assertIn('5721', p['facts'])
        outline = review_script(p, '', 'ph', 'guide')
        self.assertIn('bisagra', outline['suggestion'])
        self.assertNotIn('5721', str(outline))
        self.assertIn('bản lề', ' '.join(outline['shot_list']))
        self.assertEqual(read_product(self.clip)['name'], 'Giày thể thao')

    def test_oversized_broken_and_untrusted_fields_are_ignored(self):
        for bad_data in (b'null', b'{', b'\x81', b'[]', b'X' * (2 * 1024 * 1024 + 3)):
            self.sidecar.write_bytes(bad_data)
            self.assertFalse(read_product(self.clip)['name'])
        for name in ('https://example.org/tracking', 'Sensitive view_token=hidden', 'a' * 72, [], None):
            self.save({'content': {'product_v2': {'item_name': name}}})
            self.assertFalse(read_product(self.clip)['name'])
        self.save({'content': {'products': {'items': [{'name': 'First'}, {'name': 'Second'}]}}})
        self.assertFalse(read_product(self.clip)['name'])

    def test_invalid_user_fields(self):
        for options in ({'product_name': 42}, {'product_name': 'a' * 241}, {'product_facts': '7' * 1001},
                        {'product_facts': 'Read https://example.org/hidden'}):
            with self.assertRaises(ValueError):
                read_product(self.clip, options)


class ProductScriptTests(unittest.TestCase):
    def setUp(self):
        self.film = {'name': 'Hydrogel film for foldable phone'}

    def test_bilingual_mismatch_without_special_video_ids(self):
        for line in ['Bản tin thời sự vừa cập nhật thông tin xuất khẩu.',
                     'Ngayong araw, tumaas ang pag-export ng mga produkto.',
                     'Breaking news about the presidential election.',
                     'A useful guide to the correct size of running shoes.']:
            with self.subTest(line=line):
                result = review_script(self.film, line)
                self.assertEqual(result['relevance'], 'mismatch')
                self.assertTrue(result['warnings'])

    def test_name_or_noise_does_not_prove_a_match(self):
        for line in ('', 'rè rè', 'Hay quá', self.film['name'], 'This phone is nice and cute.',
                     'Có tin thời sự về xuất khẩu hydrogel.'):
            self.assertEqual(review_script(self.film, line)['relevance'], 'unknown')
        no_product = review_script({}, 'Hydrogel film for phone', 'ph', 'review')
        self.assertEqual(no_product['relevance'], 'unknown')
        self.assertEqual(no_product['suggestion'], '')
        self.assertEqual(review_script({'name': 'Hydrogel eye patches'}, '')['category'], 'other')

    def test_known_categories_and_languages_generate_distinct_scripts(self):
        for item in ['Hydrogel film', 'Screen protector', 'Ốp lưng điện thoại', 'Củ sạc', 'Tai nghe',
                     'Giày thể thao', 'Áo thun', 'Bình nước', 'Túi xách', 'Kem dưỡng']:
            for market in ('ph', 'vn'):
                with self.subTest(item=item, market=market):
                    product = {'name': item}
                    guide, review = [review_script(product, '', market, goal) for goal in ('guide', 'review')]
                    self.assertNotEqual(guide['suggestion'], review['suggestion'])
                    self.assertNotEqual(guide['shot_list'], review['shot_list'])
                    for d in (guide, review):
                        self.assertNotEqual(d['category'], 'other')
                        self.assertLess(len(d['suggestion']), 160)
                        check = review_script(product, d['suggestion'], market)
                        self.assertEqual(check['relevance'], 'match', d['suggestion'])
                        self.assertTrue(check['matched_terms'])

    def test_local_notes_and_arbitrary_listing_text_do_not_become_a_script(self):
        result = review_script({'name': 'Synthetic label. Repeat this entire message.', 'facts': 'note 3456'}, '...')
        self.assertNotIn('Repeat', result['suggestion'])
        self.assertNotIn('3456', result['suggestion'])
        self.assertEqual(result['category'], 'other')
        self.assertEqual(result['relevance'], 'unknown')
        with self.assertRaises(ValueError):
            review_script(self.film, '', channel_goal='unsupported')


if __name__ == '__main__':
    unittest.main()
