"""Check the Git index before publishing; never read local video/profile data."""
import json
from pathlib import Path, PurePosixPath
import re
import subprocess

ROOT = Path(__file__).resolve().parent
allowed = json.loads((ROOT / 'public_files.json').read_text(encoding='utf-8'))
names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode('utf-8').split('\0')
files = [name for name in names if name]
assert files, 'Stage the public source files first.'
issues = []
patterns = [
    re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})'),
    re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
    re.compile(r'[A-Za-z]:[\\/]+Users[\\/]+[^\s"\'<>]+', re.I),
    re.compile(r'[A-Za-z]:[\\/]+Downloads?[\\/]+[^\s"\'<>]+', re.I),
]
for name in files:
    if not any(PurePosixPath(name).match(rule) for rule in allowed):
        issues.append(name + ': outside public allowlist')
        continue
    path = ROOT / name
    if path.stat().st_size > 1024 * 1024:
        issues.append(name + ': exceeds source file size limit')
    if path.suffix.lower() in ('.png', '.ico'):
        continue
    content = path.read_text(encoding='utf-8-sig')
    if any(pattern.search(content) for pattern in patterns):
        issues.append(name + ': possible credential or personal absolute path')
assert not issues, '\n'.join(issues)
print(f'PASS: {len(files)} tracked public files; generated media, profiles and runtime binaries excluded.')
