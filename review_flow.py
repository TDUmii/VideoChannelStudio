"""Local editorial checks and time-based typography for automatic previews."""
from __future__ import annotations

from pathlib import Path
import re
import textwrap
import wave

import numpy as np

import engine
from product_review import read_product, review_script
from visual_review import analyze_video

GOALS = {'smart': 'Tự chọn theo nội dung', 'preserve': 'Giữ ý lời nguồn',
         'guide': 'Hướng dẫn chọn mua', 'review': 'Kiểm tra thực tế'}
FILTERS = {'mismatch': 'Lời lệch sản phẩm', 'footage': 'Cần xác minh cảnh',
           'reused': 'Trùng cảnh trong thư viện', 'still': 'Có đoạn ít chuyển động',
           'audio': 'Cần sửa âm thanh', 'missing': 'Thiếu sản phẩm',
           'unverified': 'Chưa đủ dữ liệu', 'rewritten': 'Đã viết lời mới'}


def validate_product_options(options):
    if not isinstance(options.get('channel_goal', 'smart'), str) or options.get('channel_goal', 'smart') not in GOALS:
        raise ValueError('Hãy chọn mục đích video hợp lệ.')
    for key, cap in [('product_name', 240), ('product_facts', 1000)]:
        value = options.get(key, '')
        if not isinstance(value, str) or len(value) > cap or '\0' in value:
            raise ValueError(f'Thông tin sản phẩm phải là văn bản tối đa {cap} ký tự.')
    if options.get('product_facts', '').strip() and not options.get('product_name', '').strip():
        raise ValueError('Nhập tên sản phẩm đi cùng các thông tin bạn đã xác minh.')


def inspect_source(source, folder, before, options, cancel, progress):
    product = read_product(source, {**options, 'source_sha256': before})
    visual = analyze_video(source, folder, cancel=cancel,
                           progress=lambda p, m: engine._tell(progress, 2 + p * .035, m))
    engine._tell(progress, 6, 'Đang nhận diện nhóm sản phẩm trên máy...')
    try:
        from vision_local import inspect_product
        vision = inspect_product(source, product_name=product['name'], cancel=cancel)
    except InterruptedError:
        raise
    except (ImportError, OSError, ValueError, RuntimeError) as exc:
        vision = {'available': False, 'status': 'unavailable', 'labels': [],
                  'warnings': ['Chưa phân tích được vật thể. Hãy xem bảng ảnh. ' + str(exc)[:125]]}
    return {'product': product, 'vision': vision, 'source_visual': visual,
            'goal': options.get('channel_goal', 'smart'), 'issues': []}


def plan_script(review, source_text, market, manual=False):
    goal = review['goal']
    rule = 'review' if goal == 'review' else 'guide'
    source = review_script(review['product'], source_text, market, rule)
    review['source_check'] = source
    # The automatic mode may replace unrelated ambient speech only when the
    # linked product was identified. A corrected script always has priority.
    use_suggestion = bool(not manual and source['suggestion'] and
                          (goal in ('guide', 'review') or
                           (goal == 'smart' and (source['relevance'] == 'mismatch' or not source_text.strip()))))
    review['intent'] = rule if use_suggestion else ('manual' if manual else 'preserve')
    return source['suggestion'] if use_suggestion else ''


def finish(review, preview, folder, options, before, market, transcript, mode, warnings, cancel, progress):
    source = review['source_check']
    target = review_script(review['product'], transcript if mode == 'ai' else options.get('_source_text', ''),
                           market, 'review' if review['goal'] == 'review' else 'guide')
    review['output_check'] = target
    visual = analyze_video(preview, folder, cancel=cancel,
                           progress=lambda p, m: engine._tell(progress, 89 + p * .04, 'Đang kiểm tra bản dựng...'))
    review['output_visual'] = visual
    search = {'matches': [], 'checked': 0, 'skipped': 0, 'warnings': []}
    if options.get('_review_db'):
        from review_history import find_matches
        search = find_matches(options['_review_db'], options.get('_review_id', ''), before,
                              review['source_visual']['fingerprint'], visual['fingerprint'],
                              cancel=cancel, progress=lambda p, m: engine._tell(progress, 93 + p * .035, m))
    review['history'] = search
    issues = review['issues']
    messages = []
    if source['relevance'] == 'mismatch' or target['relevance'] == 'mismatch':
        issues.append('mismatch')
        messages.append('Lời đang phát lệch sản phẩm. Sửa lời hoặc kiểm tra lại tên sản phẩm.'
                        if target['relevance'] == 'mismatch' else 'Lời nguồn có dấu hiệu lệch sản phẩm. Đối chiếu lời mới với cảnh thật.')
    if not review['product']['name']:
        issues.append('missing')
        messages.append('Chưa xác định sản phẩm. Có thể bổ sung trong mục Kiểm tra sản phẩm.')
    elif review['vision']['status'] != 'consistent':
        issues.append('footage')
        messages.append('Cần kiểm tra cảnh quay đúng sản phẩm và phân loại đã chọn.')
    if not review['vision'].get('available') or search['skipped'] or (search['warnings'] and not search['matches']) or target['relevance'] == 'unknown':
        issues.append('unverified')
    if search['matches']:
        issues.append('reused')
    if max(review['source_visual']['freeze_seconds'], visual['freeze_seconds']) >= 2:
        issues.append('still')
    if mode != 'ai' and (options.get('use_ai', True) or market == 'ph'):
        issues.append('audio')
        messages.insert(0, 'Bản dựng đang giữ tiếng nguồn. Kiểm tra lời và quyền sử dụng âm thanh.')
    if review['intent'] in ('guide', 'review'):
        issues.append('rewritten')
        messages.append('Đã soạn lời mới theo chủ đề sản phẩm. Đây là gợi ý, chưa xác nhận trải nghiệm thực tế.')
    for group in (search, visual, review['vision'], target):
        messages.extend(group.get('warnings', []))
    warnings[:] = list(dict.fromkeys(messages + warnings))
    labels = dict(FILTERS)
    if 'mismatch' in issues and target['relevance'] == 'match':
        labels['mismatch'] = 'Lời nguồn lệch chủ đề'
    review['summary'] = ' · '.join(labels[x] for x in issues) or 'Chờ nghe và xem lại'
    review['audio_mode'] = mode
    review['review_required'] = bool(issues or mode == 'ai' or market == 'ph')


def report_summary(review):
    return {'Mục đích': GOALS[review['goal']], 'Sản phẩm': review['product']['name'] or 'Chưa xác định',
            'Nhóm hình ảnh ước tính': ', '.join(review['vision']['labels']) or 'Cần xem bảng ảnh',
            'Đối chiếu lời nguồn': review['source_check'].get('reason', ''),
            'Đối chiếu lời phát': review['output_check'].get('reason', ''),
            'Kiểm tra trước khi xuất': review['summary'],
            'Cảnh nên có': ' • '.join(review['source_check']['shot_list']),
            'Số bản đã đối chiếu': review['history']['checked'],
            'Đoạn ít chuyển động dài nhất (giây)': review['output_visual']['freeze_seconds']}


def _chunks(text):
    result = []
    for sentence in re.split(r'(?<=[.!?])\s+|\n+', text.strip()):
        for part in textwrap.wrap(sentence, width=46, break_long_words=True, break_on_hyphens=False):
            result.append(part)
    return result


def _timings(text, wav, duration):
    """Use local pauses near proportional word boundaries. Never realign audio."""
    parts = _chunks(text)
    if not parts:
        return []
    with wave.open(str(wav), 'rb') as f:
        rate, n = f.getframerate(), f.getnchannels()
        samples = np.frombuffer(f.readframes(f.getnframes()), '<i2')
    size = int(rate * .02) * n
    blocks = samples[:len(samples) // size * size].reshape(-1, size)
    pauses = np.array([])
    if len(blocks):
        quiet = np.abs(blocks.astype('i4')).max(axis=1) < 320
        edges = np.flatnonzero(np.diff(np.r_[False, quiet, False].astype('i1')))
        pauses = np.array([(a+b)*.5*duration/len(blocks) for a,b in edges.reshape(-1, 2) if b-a >= 5])
    weights = np.array([max(4, len(x)) + (6 if x.endswith(('.', '?', '!')) else 0) for x in parts])
    ends = weights.cumsum() / weights.sum() * duration
    starts = [0.]
    for i, boundary in enumerate(ends[:-1]):
        nearest = min(pauses, key=lambda p: abs(p-boundary), default=boundary)
        gap = min(.55, (ends[i+1]-boundary)*.35, (boundary-starts[-1])*.35)
        starts.append(float(nearest if abs(nearest-boundary) <= gap else boundary))
    return list(zip(starts, starts[1:]+[duration], parts))


def _stamp(t):
    n = round(t*100)
    return f'{n//360000}:{n//6000%60:02}:{n//100%60:02}.{n%100:02}'


def _safe(text):
    return text.replace('\\', '＼').replace('{', '（').replace('}', '）').replace('\r', ' ').replace('\n', ' ')


def make_captions(folder, text, voice_path, duration, source_duration, market, intent, stream, top=False, category=''):
    """Render subtitles in an explicit band and optional illustrated text-only outro."""
    width, height = int(stream['width']), int(stream['height'])
    rotation = next((s['rotation'] for s in stream.get('side_data_list', []) if 'rotation' in s), 0)
    if abs(int(rotation)) % 180 == 90:
        width, height = height, width
    w, h = 720, round(720*height/width)
    if h < 720:
        w, h = round(720*width/height), 720
    ph = market == 'ph'
    label = {'guide': 'GABAY SA PAGPILI' if ph else 'HƯỚNG DẪN CHỌN MUA',
             'review': 'SURIIN ANG PRODUKTO' if ph else 'KIỂM TRA SẢN PHẨM'}.get(intent, 'FILIPINO' if ph else 'TIẾNG VIỆT')
    accent = '88C7FF' if intent == 'review' else 'D3F0A2'
    styles = [('Heading',32,'&H00' + accent), ('Copy',42,'&H00FFFFFF'), ('Card',51,'&H00FFFFFF')]
    lines = ['[Script Info]', 'ScriptType: v4.00+', f'PlayResX: {w}', f'PlayResY: {h}',
             'WrapStyle: 0', 'ScaledBorderAndShadow: yes', '[V4+ Styles]',
             'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding']
    for name, size, color in styles:
        lines.append(f'Style: {name},Segoe UI,{size},{color},&H000000FF,&H00172935,&H00172935,-1,0,0,0,100,100,0,0,1,0,0,5,20,20,0,1')
    lines += ['[Events]', 'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']
    def add(start, end, style, body, layer=1):
        if end - start > .01:
            lines.append(f'Dialogue: {layer},{_stamp(start)},{_stamp(end)},{style},,0,0,0,,{body}')
    def line(start, end, name, y, value, size):
        tag = r'{\an5\pos(%d,%d)\fs%d\fad(55,55)}' % (w//2, y, size)
        add(start, end, name, tag+value)
    head_y, body_y = ((.916, .062) if top else (.062, .915))
    line(0, source_duration, 'Heading', int(h*head_y), label, min(34,round(h*.046)))
    if duration > source_duration:
        line(source_duration, duration, 'Heading', int(h*.28), label, 34)
    with wave.open(str(voice_path), 'rb') as audio:
        active_duration = min(duration, audio.getnframes()/audio.getframerate())
    for a,b,part in _timings(text, voice_path, active_duration):
        # Balance two lines to avoid a single orphaned word at the bottom.
        words = part.split()
        lines2 = [part]
        if len(part) > 24 and len(words) > 1:
            cut = min(range(1,len(words)), key=lambda i: abs(len(' '.join(words[:i]))-len(' '.join(words[i:]))))
            lines2 = [' '.join(words[:cut]), ' '.join(words[cut:])]
        content = r'\N'.join(_safe(x) for x in lines2)
        size = min(43, int(h*(.048 if top else .062)), round(w/15),
                   max(16, int(w*1.58/max(map(len, lines2)))))
        if max(map(len,lines2)) > 32:
            content = r'\N'.join(_safe(x) for x in textwrap.wrap(part, width=24))
        if a < source_duration:
            line(a, min(b,source_duration), 'Copy', int(h*body_y), content, size)
        if b > source_duration:
            line(max(a,source_duration), b, 'Card', int(h*.48), content, min(50,round(w/15)))
    if duration - active_duration >= 1 and source_duration > active_duration:
        tips = ['Suriin ang mga detalye.' if ph else 'Kiểm tra lại thông tin.']
        if category == 'hydrogel' and intent in ('review','guide'):
            if intent == 'review':
                tips = ['01   May bula ba?', '02   Pantay ba ang gilid?'] if ph else ['01   Có bọt khí không?', '02   Mép dán có đều không?']
            else:
                tips = ['01   Modelo ng phone', '02   Screen o bisagra?'] if ph else ['01   Mẫu điện thoại', '02   Màn hình hay bản lề?']
        if source_duration - active_duration < 3:
            tips = tips[:1]
        gap = (source_duration-active_duration)/len(tips)
        for i, reminder in enumerate(tips):
            line(active_duration+i*gap, active_duration+(i+1)*gap, 'Copy', int(h*body_y),
                 reminder, min(40, int(h*.048)))
    # A visible reading timeline in the text band, driven by the narration clock.
    y = int(h*(.117 if top else .982))
    for start,end,yy in ((0,source_duration,y), (source_duration,duration,int(h*.675))):
        if end-start <= .01:
            continue
        length = round(w*.78)
        x = (w-length)//2
        tag = r'{\an7\pos(%d,%d)\p1\1c&HD3F0A2&\fscx1\t(0,%d,\fscx100)}' % (x,yy,round((end-start)*1000))
        add(start,end,'Heading',tag.replace('D3F0A2', accent)+f'm 0 0 l {length} 0 {length} 5 0 5',0)
    path = Path(folder)/'loi_doc.ass'
    path.write_text('\n'.join(lines)+'\n',encoding='utf-8-sig')
    return str(path)
