"""Local TinyCLIP hints for reviewing a product video, never a claim about a SKU.

The reviewed ONNX file is installed by runtime_download.py and shipped in the
portable distribution. Inspection never downloads a model or uploads frames.
"""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
import hashlib
import re
import unicodedata

import numpy as np

import engine
from speech import _runtime


_MODEL = 'TinyCLIP ViT-8M/16 · CPU'
_FILENAME = 'tinyclip-int8.onnx'
_SHA256 = '10921310ddef06557ec1598d1260470a0a4db53f70ffe0deb60b946dcad6d27a'
_SIZE = 24_281_512

# Product-specific aliases take priority over the host device or other nouns
# in a title. We intentionally have no visual "film installed" class.
_ACCESSORIES = {
    'film': ('miếng dán bảo vệ', r'hydrogel|screen protector|protective film|tempered glass|mieng dan|kinh cuong luc|dan man hinh|protector film'),
    'case': ('ốp lưng', r'phone case|cellphone case|case for|protective case|phone cover|op lung|op dien thoai|silicone case|op iphone|iphone [0-9 ]*case|flip cover'),
}
_GROUPS = {
    'cable': ('dây sạc hoặc bộ sạc', r'charging cable|power cable|day sac|cap sac|usb cable|charger|cu sac'),
    'audio': ('tai nghe', r'headphones?|earbuds?|earphones?|headset|tai nghe|airpods?'),
    'keyboard': ('bàn phím', r'keyboard|ban phim'),
    'watch': ('đồng hồ đeo tay', r'smartwatch|wristwatch|smart watch|dong ho deo tay|dong ho thong minh'),
    'tablet': ('máy tính bảng', r'tablet|ipad|may tinh bang'),
    'laptop': ('máy tính xách tay', r'laptop|macbook|may tinh xach tay'),
    'phone': ('điện thoại', r'smartphone|cellphone|mobile phone|cell phone|phone|dien thoai|iphone\d*|galaxy z ?fold\d*'),
    'camera': ('máy ảnh', r'digital camera|dslr|mirrorless camera|may anh'),
    'display': ('màn hình TV', r'television|tv|tivi'),
    'bag': ('túi xách hoặc ba lô', r'handbag|shoulder bag|tui xach|balo|ba lo|backpack|tote bag'),
    'shoes': ('giày dép', r'shoes?|sandals?|sneakers?|slippers?|giay dep|giay the thao|dep le|sapatos|tsinelas'),
    'clothing': ('quần áo', r'shirts?|tshirt|jeans|dress|jacket|blouse|hoodie|quan ao|ao thun|ao khoac|ao so mi|vay|dam nu|dam da hoi|dam tre em|dam cong so|pantalon|damit'),
    'jewelry': ('trang sức', r'jewell?ery|necklace|earrings?|day chuyen|trang suc|bong tai'),
    'beauty': ('mỹ phẩm', r'makeup|cosmetics?|serum|cleanser|lipstick|son moi|my pham|kem duong|skincare|sunscreen'),
    'bottle': ('bình nước', r'tumbler|water bottle|binh nuoc|binh giu nhiet'),
    'kitchen': ('dụng cụ bếp', r'kitchen utensil|cooking pot|frying pan|dung cu bep|chao chong dinh|noi nau'),
    'food': ('đồ ăn hoặc đồ uống', r'snacks?|food|drink|juice|do an|do uong|banh keo|thuc pham'),
    'furniture': ('nội thất', r'chair|furniture|sofa|noi that|ghe ngoi'),
    'toy': ('đồ chơi', r'toys?|do choi|laruan'),
    'vehicle': ('xe', r'car|motorcycle|xe may|o to'),
    'pet': ('thú cưng', r'pet|thu cung'),
}
_LABELS = {k: pair[0] for k, pair in {**_ACCESSORIES, **_GROUPS}.items()}

# Token IDs from onnx-community/TinyCLIP-ViT-8M-16-Text-3M-YFCC15M-ONNX,
# revision 9463a9c508a344c837ffefe9d724f3827bf2dc79, tokenizer.json.
# Regenerate a suffix with Tokenizer.from_file(...).encode('a photo of ' +
# prompt).ids[4:-1]. No tokenizers dependency or product text at inference.
_PROMPTS = (
    ('phone', 'a mobile phone', (320, 3451, 1951)),
    ('phone', 'a mobile phone screen', (320, 3451, 1951, 3750)),
    ('phone', 'the back of a phone', (518, 893, 539, 320, 1951)),
    ('phone', 'someone holding a smartphone', (2100, 5050, 320, 11290)),
    ('tablet', 'a tablet computer', (320, 12494, 11639, 652)),
    ('laptop', 'a laptop computer', (320, 10464, 11639, 652)),
    ('keyboard', 'a computer keyboard', (320, 11639, 652, 13017)),
    ('audio', 'earbuds and headphones', (47807, 537, 14906)),
    ('camera', 'a digital camera', (320, 2794, 3934)),
    ('watch', 'a wristwatch', (320, 19243, 1239)),
    ('display', 'a television', (320, 8608)),
    ('cable', 'a power cable and charger', (320, 1807, 7925, 537, 13090)),
    ('bag', 'a handbag', (320, 22654)),
    ('bag', 'a backpack', (320, 14894)),
    ('shoes', 'a pair of shoes', (320, 4038, 539, 4079)),
    ('shoes', 'a pair of sandals', (320, 4038, 539, 20731)),
    ('clothing', 'a piece of clothing', (320, 2754, 539, 7425)),
    ('clothing', 'a shirt', (320, 2523)),
    ('clothing', 'a pair of jeans', (320, 4038, 539, 10157)),
    ('clothing', 'a dress', (320, 2595)),
    ('jewelry', 'jewelry', (6039,)),
    ('jewelry', 'a necklace', (320, 7385)),
    ('beauty', 'a cosmetic bottle', (320, 23918, 5392)),
    ('beauty', 'makeup and beauty products', (5853, 537, 2488, 3964)),
    ('bottle', 'a water bottle', (320, 1573, 5392)),
    ('bottle', 'a travel tumbler', (320, 1949, 48790)),
    ('kitchen', 'a kitchen utensil', (320, 4485, 32089, 8315)),
    ('kitchen', 'a cooking pot', (320, 6283, 5168)),
    ('kitchen', 'a frying pan', (320, 38516, 7437)),
    ('food', 'food and drinks', (1559, 537, 6732)),
    ('food', 'packaged snacks', (29656, 12349)),
    ('furniture', 'a chair or furniture', (320, 4269, 541, 7993)),
    ('toy', 'a toy', (320, 5988)),
    ('vehicle', 'a car', (320, 1615)),
    ('vehicle', 'a motorcycle', (320, 10297)),
    ('pet', 'a pet animal', (320, 3703, 4668)),
    ('background', 'a landscape', (320, 5727)),
    ('background', 'a person talking to the camera', (320, 2533, 2578, 531, 518, 3934)),
    ('background', 'a hand', (320, 2463)),
    ('background', 'a room', (320, 1530)),
    ('background', 'a wall', (320, 2569)),
    ('background', 'a cardboard box', (320, 19845, 2063)),
    ('background', 'a book', (320, 1116)),
    ('background', 'a sheet of paper', (320, 7298, 539, 2802)),
    ('background', 'a blank screen', (320, 15134, 3750)),
    ('background', 'a graphic with text', (320, 4245, 593, 4160)),
    ('background', 'a social media post', (320, 2346, 1895, 1549)),
    ('background', 'a solid color', (320, 6148, 3140)),
    ('background', 'a logo', (320, 5750)),
    ('background', 'a photograph of a face', (320, 8853, 539, 320, 1710)),
    ('background', 'a blank black square', (320, 15134, 1449, 3999)),
    ('background', 'a product on a shelf', (320, 4306, 525, 320, 10955)),
)


def _expected(name):
    text = unicodedata.normalize('NFKD', str(name or '')[:1000].casefold().replace('đ', 'd'))
    text = re.sub('[^a-z0-9]+', ' ', ''.join(ch for ch in text if not unicodedata.combining(ch)))[:1000]
    key = next((k for group in (_ACCESSORIES, _GROUPS) for k, (_, pattern) in group.items()
                if re.search(r'\b(?:' + pattern + r')\b', text)), '')
    # A compatible host named in an accessory title isn't the item for sale.
    if key in ('phone', 'tablet', 'laptop', 'watch') and re.search(
            r'\b(?:for|cho|para sa|cover|case|strap|holder|protector|stand|skin|sticker|replacement|mount|dock|adapter|de dan|mieng dan|phu kien)\b', text):
        return ''
    return key


@lru_cache(maxsize=1)
def _session(path, size, modified):
    # Verify bytes before parsing and cache at most one CPU session. Do not
    # infer with an unexpected model or try to repair it from the network.
    if size != _SIZE:
        raise ValueError('Unexpected model size')
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != _SHA256:
        raise ValueError('Unexpected model digest')
    import onnxruntime as ort
    ort.disable_telemetry_events()
    config = ort.SessionOptions()
    config.intra_op_num_threads = 3
    config.inter_op_num_threads = 1
    return ort.InferenceSession(data, sess_options=config, providers=['CPUExecutionProvider'])


def _sample(path, cancel):
    source = engine._source(path)
    duration = engine._duration(engine.probe(source, cancel))
    # One bounded pass on short media. Seek across long clips rather than
    # decoding several minutes when only eight thumbnails are needed.
    n = min(8, max(1, round(duration * 2)))
    frames = []
    batches = n if duration > 45 else 1
    for index in range(batches):
        engine._cancel(cancel)
        seek = ['-ss', f'{duration * (index + .5) / n:.4f}'] if batches > 1 else []
        fps = f'fps={n / duration:.9f},' if batches == 1 and duration >= .5 else ''
        buf = engine.run_command(['ffmpeg', '-nostdin', '-v', 'error', *seek, '-i', source,
            '-map', '0:v:0', '-an', '-vf', fps + 'scale=224:224:force_original_aspect_ratio=increase:flags=bicubic,crop=224:224',
            '-frames:v', str(n if batches == 1 else 1), '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'],
            binary=True, timeout=60, cancel=cancel)
        for frame in np.frombuffer(buf, np.uint8).reshape(-1, 224, 224, 3):
            # Avoid accumulating "agreement" from static cards, white frames
            # or a held tail. Compare small spatial samples, not file hashes.
            small = frame[::8, ::8].astype(np.int16)
            if small.std(axis=(0, 1)).mean() < 5:
                continue
            if not any(np.abs(small - old[::8, ::8]).mean() < 3 for old in frames):
                frames.append(frame)
    return frames


def _predict(session, frames, cancel):
    prompts = [(49406, 320, 1125, 539, *suffix, 49407) for _, _, suffix in _PROMPTS]
    tokens = np.ones((len(prompts), max(map(len, prompts))), dtype=np.int64)
    mask = np.zeros_like(tokens)
    for index, seq in enumerate(prompts):
        tokens[index, :len(seq)] = seq
        mask[index, :len(seq)] = 1
    # Official TinyCLIP image processor in RGB, NCHW order.
    pixels = np.asarray(frames, dtype=np.float32) / 255
    pixels -= np.asarray([.48145466, .4578275, .40821073], dtype=np.float32)
    pixels /= np.asarray([.26862954, .26130258, .27577711], dtype=np.float32)
    engine._cancel(cancel)
    scores, = session.run(['logits_per_image'], {
        'input_ids': tokens, 'attention_mask': mask, 'pixel_values': pixels.transpose(0, 3, 1, 2)})
    engine._cancel(cancel)
    votes = Counter()
    for row in scores:
        top = int(np.argmax(row))
        group = _PROMPTS[top][0]
        if group == 'background' or not np.isfinite(row).all():
            continue
        # Fixed prompt contrast is a local heuristic, not a calibrated
        # probability. Abstain on weak or near-tied evidence across groups.
        other = max(row[i] for i, item in enumerate(_PROMPTS) if item[0] != group)
        if row[top] >= 16 and row[top] - other >= .25:
            votes[group] += 1
    return votes


def _summary(expected, votes, samples):
    groups = [key for key, count in votes.most_common() if count >= 2][:3]
    labels = [_LABELS[k] for k in groups]
    consistent = bool(expected and expected in groups and votes[expected] * 2 >= samples)
    warnings = []
    if expected in _ACCESSORIES:
        prefix = 'Phát hiện hình điện thoại. ' if 'phone' in groups else ''
        warnings.append(prefix + 'Chưa xác minh được ' + _LABELS[expected] +
                        '. Hãy kiểm tra cảnh cận sản phẩm và vị trí sử dụng.')
    elif not labels:
        warnings.append('Chưa nhận rõ nhóm sản phẩm qua các khung hình. Kiểm tra lại cảnh quay.')
    elif expected and not consistent:
        warnings.append('Hình gợi ý ' + ', '.join(labels) + '. Kiểm tra xem video đã cho thấy ' +
                        _LABELS[expected] + ' chưa.')
    elif not expected:
        warnings.append('Chưa đối chiếu được tên sản phẩm với các nhóm hình ảnh hiện có.')
    return {'available': True, 'status': 'consistent' if consistent else 'uncertain',
            'model': _MODEL, 'labels': labels, 'warnings': warnings, 'samples': samples,
            'expected': _LABELS.get(expected, ''), 'votes': {_LABELS[k]: votes[k] for k in groups},
            'scope': 'Gợi ý nhóm vật thể từ ảnh lấy mẫu. Cần tự kiểm tra đúng mẫu mã, phụ kiện và công dụng.'}


def inspect_product(path, product_name='', cancel=None):
    """Return JSON-safe, conservative visual hints; cancellation always propagates."""
    engine._cancel(cancel)
    expected = _expected(product_name)
    try:
        model = _runtime() / 'models' / _FILENAME
        stat = model.stat()
        session = _session(model, stat.st_size, stat.st_mtime_ns)
        engine._cancel(cancel)
        frames = _sample(path, cancel)
        votes = _predict(session, frames, cancel) if frames else Counter()
        engine._cancel(cancel)
        return _summary(expected, votes, len(frames))
    except InterruptedError:
        raise
    except Exception as exc:
        # Runtime and model are optional. Some ORT native error types do not
        # inherit RuntimeError. Avoid disclosing private paths in UI logs.
        engine._cancel(cancel)
        return {'available': False, 'status': 'unavailable', 'model': _MODEL, 'labels': [],
                'samples': 0, 'expected': _LABELS.get(expected, ''), 'error_type': type(exc).__name__,
                'warnings': ['Chưa phân tích được nhóm vật thể. Kiểm tra hình thủ công và bộ TinyCLIP cục bộ.']}
