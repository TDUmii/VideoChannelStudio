"""Export authored application icon for the portable EXE and desktop shortcut."""
from pathlib import Path
from PIL import Image
from icons import icon_image

root=Path(__file__).resolve().parent/'assets'
root.mkdir(exist_ok=True)
path=root/'app.png'
assert icon_image('logo',size=256).save(str(path))
Image.open(path).save(root/'app.ico',sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
print('Exported app.png and multi-size app.ico')
