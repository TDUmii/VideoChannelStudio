"""Package a complete offline folder with hashes; never include user media."""
import hashlib
import json
from pathlib import Path
import zipfile
from version import VERSION

ROOT = Path(__file__).resolve().parent
release = ROOT / 'release' / VERSION / 'VideoChannelStudio'
assert (release / 'VideoChannelStudio.exe').is_file()
manifest = []
for path in sorted(release.rglob('*')):
    if path.is_file() and path.name != 'release_manifest.json':
        h = hashlib.sha256()
        with path.open('rb') as f:
            while part := f.read(1024 * 1024):
                h.update(part)
        manifest.append({'path': path.relative_to(release).as_posix(), 'bytes': path.stat().st_size, 'sha256': h.hexdigest()})
(release / 'release_manifest.json').write_text(json.dumps({'version': VERSION, 'files': manifest}, ensure_ascii=False, indent=2), encoding='utf-8')
target = ROOT / 'release' / f'VideoChannelStudio-{VERSION}-Windows-Portable.zip'
with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED, compresslevel=1) as z:
    for path in sorted(release.rglob('*')):
        if path.is_file():
            z.write(path, 'VideoChannelStudio/' + path.relative_to(release).as_posix())
with zipfile.ZipFile(target) as z:
    assert z.testzip() is None
    for row in manifest:
        assert hashlib.sha256(z.read('VideoChannelStudio/' + row['path'])).hexdigest() == row['sha256']
print(json.dumps({'archive': str(target), 'bytes': target.stat().st_size, 'files': len(manifest), 'verified': True}))
