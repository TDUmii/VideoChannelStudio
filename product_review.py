"""Local, conservative product notes and bilingual draft checks.

Only an explicitly typed name or an exact video sidecar can identify the item.
A textual match says nothing about what the frames show. Narration is drawn from
fixed, question-led lines, never from a listing, a URL or a user's private notes.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import unicodedata


_MAX_SIDECAR = 2 * 1024 * 1024
_PRIVATE = re.compile(
    r'(?:\w+://|www\.|\S+@\S+|\b[\w-]+\.(?:com|net|org|ph|vn|io|shop|co|ly)\b|'
    r'\b(?:\w*token|[a-z_]*tracking\w*|signature|auth|password|api_key)\s*[:=]|'
    r'\b[a-f0-9]{32,}\b|[\w-]{42,})', re.I,
)


def _plain(value, limit):
    if not isinstance(value, str) or len(value) > 4096:
        return ''
    cleaned = ''.join(c if c.isprintable() else ' ' for c in value)
    cleaned = ' '.join(cleaned.split())
    return '' if _PRIVATE.search(cleaned) else cleaned[:limit].strip()


def _norm(text):
    text = unicodedata.normalize('NFKD', text.casefold().replace('đ', 'd'))
    text = ''.join(c for c in text if not unicodedata.combining(c))
    return ' '.join(re.findall(r'[^\W_]+', text))


def _has(normalized, terms):
    return any(f' {term} ' in f' {normalized} ' for term in terms.split('|'))


def _object(value):
    return value if isinstance(value, dict) else {}


def _json(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError('Not a regular sidecar')
    with path.open('rb') as stream:
        data = stream.read(_MAX_SIDECAR + 1)
    if len(data) > _MAX_SIDECAR:
        raise ValueError('Sidecar too large')
    return _object(json.loads(data.decode('utf-8-sig')))


def _listing(obj):
    content = _object(obj.get('content'))
    detail = _object(content.get('product_v2'))
    products = _object(content.get('products'))
    anchor = _object(products.get('anchor_product'))
    names = [_plain(detail.get('item_name'), 240), _plain(anchor.get('name'), 240)]
    names = [name for name in names if name]
    count = products.get('count')
    count = count if type(count) is int and 0 < count <= 10000 else 0
    rows = [r for r in (detail.get('attached_items'), products.get('items'),
                        products.get('enhanced_item_list')) if isinstance(r, list)]
    count = max([count] + [len(r) for r in rows])
    if count == 1 and not names:
        for group in rows:
            if group:
                row = _object(group[0])
                name = _plain(row.get('name') or row.get('item_name'), 240)
                if name:
                    names.append(name)
    if len({n.casefold() for n in names}) > 1:
        raise ValueError('Conflicting names')
    return (names[0] if names else ''), max(count, int(bool(names)))


def read_product(path, options=None):
    """Return only product notes. Never search the directory for a loose match."""
    options = dict(options or {})
    for key, limit in (('product_name', 240), ('product_facts', 1000)):
        value = options.get(key, '')
        if not isinstance(value, str) or len(value) > limit or '\0' in value:
            raise ValueError('Tên sản phẩm tối đa 240 ký tự, ghi chú tối đa 1.000 ký tự.')
        if value.strip() and not _plain(value, limit):
            raise ValueError('Chỉ nhập thông tin sản phẩm dạng chữ. Bỏ đường dẫn, mã theo dõi hoặc thông tin riêng tư.')
    name = _plain(options.get('product_name'), 240)
    facts = _plain(options.get('product_facts'), 1000)
    result = {'name': name, 'facts': facts, 'origin': 'manual' if name else 'none',
              'item_count': 1 if name else 0, 'warnings': []}
    if name:
        return result
    source = Path(path)
    try:
        candidates = [p for p in (source.with_suffix('.json'), source.with_name(source.name + '.json')) if p.exists()]
        if not candidates:
            return result
        manifest = source.with_suffix('.download.json')
        if manifest.exists():
            record = _json(manifest)
            expected_name = record.get('file')
            expected_size = record.get('bytes')
            expected_sha = record.get('sha256')
            actual_sha = options.get('source_sha256')
            if (isinstance(expected_name, str) and expected_name
                    and re.split(r'[\\/]', expected_name)[-1].casefold() != source.name.casefold()):
                raise ValueError('Different file')
            if type(expected_size) is int and expected_size != source.stat().st_size:
                raise ValueError('Different size')
            if expected_sha and actual_sha and str(expected_sha).casefold() != str(actual_sha).casefold():
                raise ValueError('Different digest')
        listings = [_listing(_json(p)) for p in candidates]
        if len({n.casefold() for n, _ in listings if n}) > 1:
            raise ValueError('Conflicting sidecars')
        name = next((n for n, _ in listings if n), '')
        count = max(c for _, c in listings)
        result.update(name=name, origin='sidecar' if name else 'none', item_count=count)
        if count > 1:
            result['warnings'].append(f'Bài đăng gắn {count} sản phẩm. Kiểm tra từng món với hình ảnh, app chỉ đối chiếu tên chính.')
        if not name and count:
            result['warnings'].append('Tệp đi kèm thiếu tên sản phẩm chính rõ ràng. Hãy nhập tên đúng với cảnh quay.')
    except (OSError, ValueError, RecursionError):
        result['warnings'].append('Tệp JSON đi kèm không đọc được hoặc không khớp video. Hãy nhập tên sản phẩm để đối chiếu.')
    return result


# Category vocabulary is matched as whole phrases after folding accents. Keep
# accessories before the base devices they mention. Do not infer a model number.
_PROFILES = {
    'hydrogel': (
        'hydrogel|hydro gel',
        ('Bibili ka ng hydrogel film? Tingnan ang modelo ng phone. Para ba ito sa screen o sa bisagra?',
         'Mua miếng dán hydrogel? Kiểm tra mẫu điện thoại trước. Miếng này dán màn hình hay bản lề?'),
        ('May bula ba ang hydrogel film? Suriin ang mga gilid. May bahagi bang umaangat?',
         'Mép miếng dán hydrogel thế nào? Cùng xem gần có chỗ bong mép hay bọt khí không.'),
        'Quay bao bì, mã máy và vùng cần dán. Che số sê-ri và IMEI.',
        'Quay sát mép miếng dán dưới hai góc sáng sau khi dùng thật.'),
    'protector': (
        'screen protector|screen film|tempered glass|kinh cuong luc|mieng dan man hinh|dan man hinh|screen guard',
        ('Bago bumili ng screen protector, tingnan ang modelo ng phone at ang hugis ng screen.',
         'Chọn miếng dán màn hình, kiểm tra đúng mẫu máy và hình dạng màn hình trước khi mua.'),
        ('Pantay ba ang kapit ng screen protector? Tingnan ang mga sulok at gilid.',
         'Miếng dán màn hình có bám đều không? Cùng kiểm tra các góc và mép.'),
        'Quay mã mẫu máy và hình dạng miếng dán còn nguyên trên bao bì.',
        'Quay cận cảnh từng mép và góc miếng dán đã dùng thật.'),
    'case': (
        'phone case|phone cover|case ng phone|case ng cellphone|cellphone case|op lung|op dien thoai|op may|silicone case',
        ('Pipili ng phone case? I-check ang modelo at ang puwesto ng camera at mga button.',
         'Chọn ốp lưng, hãy đối chiếu mẫu máy và vị trí camera, nút bấm.'),
        ('Sakto ba ang phone case? Subukan natin ang mga button at tingnan ang paligid ng camera.',
         'Ốp lưng có vừa không? Cùng thử nút bấm và xem viền quanh camera.'),
        'Quay tên đời máy cùng lỗ camera và vị trí nút trên ốp.',
        'Lắp đúng ốp lên máy rồi quay cận thao tác bấm phím.'),
    'charger': (
        'charger|charging cable|usb cable|power bank|powerbank|cu sac|sac nhanh|sac du phong|cap sac|day sac|bo sac',
        ('Tugma ba ang pang-charge sa phone mo? Tingnan ang konektor at ang nakasulat na output.',
         'Bộ sạc có hợp với máy không? Kiểm tra đầu cắm và thông số đầu ra trên nhãn.'),
        ('Paano kumabit ang pang-charge? Ipakita ang konektor at tingnan kung lumalabas ang simbolo ng pag-charge.',
         'Đầu cắm sạc có khớp không? Cùng nhìn đầu cắm và kiểm tra biểu tượng sạc trên máy.'),
        'Quay cận đầu nối và thông số in trên sản phẩm.',
        'Quay kết nối thực tế và biểu tượng sạc. Không suy diễn tốc độ từ biểu tượng.'),
    'audio': (
        'headphone|headphones|earphone|earphones|earbuds|earbud|tai nghe|headset|airpods',
        ('Pipili ng earphones? I-check ang uri ng koneksyon at ang hugis bago umorder.',
         'Chọn tai nghe, kiểm tra kiểu kết nối và hình dáng trước khi đặt.'),
        ('Kumusta ang suot ng earphones? Tingnan natin ang hugis at subukan ang koneksyon.',
         'Đeo tai nghe có vừa không? Cùng xem hình dáng và thử kết nối.'),
        'Cho thấy hình dáng, kiểu kết nối và phụ kiện thật.',
        'Quay thao tác đeo và kết nối, mô tả cảm nhận của chính bạn.'),
    'footwear': (
        'shoes|shoe|sneakers|giay the thao|giay chay|giay nam|giay nu|giay dep|sapatos',
        ('Paano pipili ng sukat ng sapatos? Sukatin ang paa at itapat sa size chart ng tindahan.',
         'Chọn cỡ giày thế nào? Đo chiều dài bàn chân và đối chiếu bảng cỡ của cửa hàng.'),
        ('Sakto ba ang sukat ng sapatos? Tingnan ang puwang sa unahan habang naglalakad.',
         'Cỡ giày có vừa không? Kiểm tra khoảng trống phía trước khi đi thử.'),
        'Đặt bảng cỡ bên cạnh số đo thật và nhãn size.',
        'Quay mũi và gót khi mang thử, nêu rõ cỡ đã thử.'),
    'clothing': (
        'shirt|dress|jacket|pants|blouse|hoodie|quan ao|ao thun|ao khoac|chan vay|dam nu|quan jean|dam maxi|kasuotan|damit',
        ('Pipili ng damit? Itapat ang sukat ng paborito mong damit sa size chart ng tindahan.',
         'Chọn quần áo, hãy so số đo của bộ đồ vừa người với bảng cỡ của cửa hàng.'),
        ('Kumusta ang sukat ng damit? Tingnan ang tahi at ang bagsak ng tela habang gumagalaw.',
         'Quần áo có vừa không? Cùng xem đường may và độ rủ của vải khi cử động.'),
        'Quay số đo thực tế cùng nhãn và bảng cỡ.',
        'Quay cận đường may và cách vải chuyển động khi mặc.'),
    'bottle': (
        'water bottle|tumbler|vacuum flask|binh nuoc|binh giu nhiet|ly giu nhiet|bote ng tubig',
        ('Pipili ng tumbler? Tingnan ang kapasidad sa label at ang sukat ng takip.',
         'Chọn bình nước, hãy xem dung tích trên nhãn và kích thước nắp.'),
        ('Paano buksan ang takip ng tumbler? Tingnan natin ang loob at ang gilid nito.',
         'Nắp bình nước mở thế nào? Cùng xem mặt trong và mép nắp.'),
        'Quay nhãn dung tích và kích thước nắp.',
        'Quay thao tác mở, đóng nắp và cận cảnh miệng bình.'),
    'skincare': (
        'serum|kem duong|kem chong nang|face cream|moisturizer|sunscreen|skin care|skincare|face mask|mat na duong da',
        ('Pipili ng skincare? Tingnan ang listahan ng sangkap at ang dami sa label bago umorder.',
         'Chọn sản phẩm dưỡng da, hãy xem bảng thành phần và dung tích in trên nhãn.'),
        ('Ano ang laman ng kahon ng skincare? Ipakita natin ang selyo at ang label sa mismong lalagyan.',
         'Trong hộp sản phẩm dưỡng da có gì? Cùng xem phần niêm phong và nhãn trên từng món.'),
        'Quay rõ thành phần và lượng sản phẩm ghi trên nhãn.',
        'Quay niêm phong và nhãn gốc, tránh suy diễn công dụng.'),
    'bag': (
        'handbag|shoulder bag|sling bag|backpack|tote bag|tui xach|tui deo|ba lo|balo',
        ('Pipili ng bag? Tingnan ang sukat at bilang ng mga bulsa bago umorder.',
         'Chọn túi xách, hãy xem kích thước và số ngăn trước khi đặt.'),
        ('Ano ang kasya sa bag? Subukan natin sa mismong mga gamit na dala araw-araw.',
         'Túi xách đựng vừa những gì? Cùng thử với các món đồ dùng hằng ngày.'),
        'Quay nhãn, số đo và các ngăn chứa thật.',
        'Đặt từng đồ dùng thật vào túi và quay kết quả.'),
    'other': (
        '',
        ('Bago umorder, tingnan ang pangalan sa pakete. Tugma ba ito sa napiling variant?',
         'Trước khi đặt, xem tên trên bao bì có khớp với phân loại đã chọn không.'),
        ('Ano ang nasa loob ng pakete? Tingnan natin ang bawat piraso at ang label.',
         'Bên trong gói hàng có gì? Cùng xem từng món và thông tin trên nhãn.'),
        'Quay cận tên trên nhãn và phân loại tương ứng.',
        'Mở gói thật và quay rõ từng món bên trong.'),
}

# Additional words are useful for recognizing narration, but too ambiguous to
# infer the type of item from a long marketplace title on their own.
_RELATED = {
    'hydrogel': 'mieng dan|dan man hinh|screen protector|protector ng screen|film sa screen|film sa bisagra',
    'charger': 'pang charge|charging port|pag charge|dau cam sac',
    'case': 'case ng cellphone|case ng telepono',
    'bag': 'bag',
    'skincare': 'san pham duong da',
    'footwear': 'giay',
}
_NEWS = ('trademark licensing|cap quyen su dung thuong hieu|du an bat dong san|xuat khau|'
         'exports|pag export|paglilisensya ng tatak|breaking news|tin thoi su|'
         'balitang pampulitika|gross domestic product|tong thong|halalan|presidential election')
_GENERIC = set('the with from that this and for new sale best high quality genuine premium original authentic '
               'black white size large small your shop only stock free shipping official shopee phone samsung '
               'galaxy iphone model compatible good price mga para kaya bago tama ang ng sa may natin itong '
               'san pham hang chinh chat luong mau dien thoai giam gia'.split())


def _keywords(text):
    return {w for w in text.split() if len(w) >= 4 and w not in _GENERIC and not w.isdigit()}


def review_script(product, text, market='ph', channel_goal='preserve'):
    """Compare a single source or target script to the chosen item, offline."""
    if market not in ('ph', 'vn') or channel_goal not in ('guide', 'review', 'preserve', 'smart'):
        raise ValueError('Thị trường hoặc mục tiêu nội dung không hợp lệ.')
    warnings = list(product.get('warnings') or [])
    name = _norm(str(product.get('name') or ''))
    facts = _norm(str(product.get('facts') or ''))
    speech = _norm(str(text or ''))
    category = next((key for key, profile in _PROFILES.items() if key != 'other' and _has(name, profile[0])), 'other')
    if category == 'hydrogel' and _has(name, 'mask|patches|serum|eye patch|mat na|duong da|gel pad'):
        category = 'skincare' if _has(name, _PROFILES['skincare'][0]) else 'other'
    vocab, guide, review, guide_shot, review_shot = _PROFILES[category]
    terms = [t for t in (vocab + '|' + _RELATED.get(category, '')).split('|') if t and _has(speech, t)]
    # A device name alone is weak evidence for an accessory demonstration.
    shared = sorted(_keywords(name) & _keywords(speech))
    verdict = 'unknown'
    if not name:
        reason = 'Thiếu tên sản phẩm. Nhập tên hoặc đặt JSON bài đăng cùng tên với video.'
    elif not speech:
        reason = 'Chưa có lời để đối chiếu với sản phẩm. Kiểm tra cảnh quay và nhập lời nếu cần.'
    elif speech == name or (len(speech.split()) < 4 and not _has(speech, _NEWS)):
        reason = 'Lời quá ngắn hoặc chỉ đọc tên hàng. Cần thêm cách chọn hoặc sử dụng sản phẩm.'
    elif _has(speech, _NEWS):
        verdict = 'unknown' if terms else 'mismatch'
        reason = ('Lời có chủ đề tin tức xen lẫn thông tin sản phẩm. Hãy nghe và kiểm tra lại.' if terms else
                  'Lời có dấu hiệu là bản tin, chưa thấy nội dung về sản phẩm. Kiểm tra tiếng phát trong nền.')
    elif terms or (category == 'other' and len(shared) >= 2):
        verdict = 'match'
        reason = 'Lời có từ liên quan đến sản phẩm. Cần kiểm tra đúng mẫu và cảnh minh họa thực tế.'
    elif category != 'other' and len(speech.split()) >= 8 and any(
            key not in (category, 'other') and _has(speech, p[0]) for key, p in _PROFILES.items()):
        verdict = 'mismatch'
        reason = 'Lời nhắc nhóm sản phẩm khác. Đối chiếu sản phẩm chính với lời nói và hình ảnh.'
    else:
        reason = 'Chưa đủ từ khóa để đối chiếu. Kiểm tra tên sản phẩm, công dụng và cảnh quay.'
    if verdict != 'match':
        warnings.append(reason)
    hands_on = channel_goal == 'review'
    suggestion = (review if hands_on else guide)[0 if market == 'ph' else 1] if name else ''
    shots = [review_shot if hands_on else guide_shot,
             'Chỉ mô tả kết quả nhìn thấy sau khi dùng thật.' if hands_on else
             'Đối chiếu sản phẩm đang quay với đúng phân loại được gắn.']
    if facts and name:
        # Never interpolate raw notes into the text potentially selected for TTS.
        if category == 'hydrogel' and _has(facts, 'bisagra|hinge|ban le') and not _has(facts, 'screen|man hinh'):
            shots.insert(1, 'Đối chiếu phần bản lề với sơ đồ vị trí dán trên bao bì.')
            if not hands_on:
                suggestion = ('Para ba sa bisagra ang hydrogel film? Tingnan ang modelo ng phone at ang label sa pakete.'
                              if market == 'ph' else 'Miếng dán hydrogel có dùng cho bản lề không? Hãy đối chiếu mẫu máy và nhãn trên bao bì.')
        else:
            shots.insert(1, 'Quay cận chi tiết đã ghi chú và kiểm chứng từng thông số trước khi đọc.')
    return {'relevance': verdict, 'reason': reason, 'category': category, 'warnings': warnings,
            'suggestion': suggestion, 'shot_list': shots, 'matched_terms': (terms or shared)[:6]}
