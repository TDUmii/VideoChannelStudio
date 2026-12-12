"""Create a small, exact-file update for an existing complete portable folder."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile
from version import VERSION

root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('--from-version', required=True)
args = parser.parse_args()
assert re.fullmatch(r'\d+\.\d+\.\d+', args.from_version), 'Invalid base version.'
old = root / 'release' / args.from_version / 'VideoChannelStudio'
new = root / 'release' / VERSION / 'VideoChannelStudio'
assert (old / 'release_manifest.json').is_file() and (new / 'release_manifest.json').is_file()
old_map = {r['path']: r for r in json.loads((old / 'release_manifest.json').read_text(encoding='utf-8'))['files']}
new_map = {r['path']: r for r in json.loads((new / 'release_manifest.json').read_text(encoding='utf-8'))['files']}
# Windows resolves a DLL name case-insensitively. PyInstaller can change its
# casing between builds when a different dependency supplies the same DLL.
old_fold = {name.casefold(): row for name, row in old_map.items()}
new_fold = {name.casefold(): row for name, row in new_map.items()}
assert len(old_fold) == len(old_map) and len(new_fold) == len(new_map), 'Ambiguous Windows file names.'
assert not old_fold.keys() - new_fold.keys(), 'A safe overlay cannot remove old files; use a full package.'
changed = [r for name, r in new_map.items() if old_fold.get(name.casefold(), {}).get('sha256') != r['sha256']]
assert changed and any(r['path'] == 'VideoChannelStudio.exe' for r in changed)
for row in changed:
    assert hashlib.sha256((new / row['path']).read_bytes()).hexdigest() == row['sha256']
manifest = {'from_version': args.from_version, 'to_version': VERSION,
            'requires_complete_portable_base': True,
            'base_executable_sha256': old_map['VideoChannelStudio.exe']['sha256'], 'changed_files': changed}
guide = (f'VideoChannel Studio {args.from_version} -> {VERSION}\n\n'
         f'Chỉ dùng với bản portable đầy đủ {args.from_version}. Đóng ứng dụng trước khi cập nhật.\n'
         'Sao lưu thư mục app và studio.db nếu cần quay lại bản cũ.\n'
         'Giải nén thư mục VideoChannelStudio trong ZIP này lên đúng thư mục VideoChannelStudio cũ, cho phép thay các tệp trùng tên.\n'
         'Giữ nguyên các tệp khác trong _internal và speech_runtime; ZIP này không chứa toàn bộ mô hình.\n'
         'Hồ sơ và video nằm ngoài gói cập nhật, không bị xóa hoặc thay đổi.\n'
         'Nếu chưa có bản cũ đầy đủ, tải Windows-Portable.zip thay vì ZIP cập nhật này.\n')
target = root / 'release' / f'VideoChannelStudio-{VERSION}-Update-from-{args.from_version}.zip'
with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED, compresslevel=1) as z:
    for row in changed:
        z.write(new / row['path'], 'VideoChannelStudio/' + row['path'])
    z.write(new / 'release_manifest.json', 'VideoChannelStudio/release_manifest.json')
    z.writestr('UPDATE_MANIFEST.json', json.dumps(manifest, ensure_ascii=False, indent=2))
    z.writestr('README_UPDATE.txt', guide)
with zipfile.ZipFile(target) as z:
    assert z.testzip() is None
    for row in changed:
        assert hashlib.sha256(z.read('VideoChannelStudio/' + row['path'])).hexdigest() == row['sha256']
print(json.dumps({'archive': str(target), 'bytes': target.stat().st_size, 'changed_files': len(changed), 'verified': True}))
