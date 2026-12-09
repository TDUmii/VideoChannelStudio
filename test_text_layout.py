"""Verify real FFmpeg glyph bounds rather than relying only on font estimates."""
from pathlib import Path
import tempfile
from PIL import Image
import engine

with tempfile.TemporaryDirectory(prefix='vcs-text-') as folder:
    root = Path(folder)
    source = root / 'source.mp4'
    engine.run_command(['ffmpeg', '-hide_banner', '-v', 'error', '-f', 'lavfi', '-i',
                        'color=c=red:size=160x284:rate=25:duration=0.2', '-c:v', 'libx264',
                        '-pix_fmt', 'yuv420p', '-y', source], timeout=30)
    for count in (30, 300):
        result = engine.render_video([{'path': source}], root, {
            'layout': 'caption_frame', 'title': 'W' * count,
            'caption': 'Tiếng Việt có dấu: Ắ Ễ Ộ Ự', 'resolution': '540x960', 'mute': True})
        image_path = root / f'wide-{count}.png'
        engine.run_command(['ffmpeg', '-v', 'error', '-i', result['output'], '-frames:v', '1',
                            '-y', image_path], timeout=30)
        image = Image.open(image_path).convert('RGB')
        ink = [(x, y) for y in range(114) for x in range(540)
               if min(image.getpixel((x, y))) > 200]
        assert ink, 'Rendered title is missing'
        bounds = min(x for x, y in ink), min(y for x, y in ink), max(x for x, y in ink), max(y for x, y in ink)
        assert bounds[0] >= 20 and bounds[2] < 520, bounds
        assert bounds[1] >= 4 and bounds[3] < 110, bounds
        print(f'PASS: {count} wide glyphs rendered inside 540x114 band, bounds={bounds}')
