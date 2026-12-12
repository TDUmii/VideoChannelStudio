"""Download pinned, public speech resources directly over HTTPS; never upload media."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import urllib.request
import zipfile
import shutil
import importlib.metadata

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / 'speech_runtime'
SOURCES = [
    ('models/tinyclip-int8.onnx', 'https://huggingface.co/onnx-community/TinyCLIP-ViT-8M-16-Text-3M-YFCC15M-ONNX/resolve/9463a9c508a344c837ffefe9d724f3827bf2dc79/onnx/model_quantized.onnx', '10921310ddef06557ec1598d1260470a0a4db53f70ffe0deb60b946dcad6d27a'),
    ('licenses/TINYCLIP_MIT.txt', 'https://raw.githubusercontent.com/microsoft/Cream/main/LICENSE', '4ecaa5a5bc48d91c899216ba3ab8d9fccbb543e106b75f5792e455631d599ae5'),
    ('models/ggml-large-v3-turbo-q5_0.bin', 'https://huggingface.co/ggerganov/whisper.cpp/resolve/fb5ed9369c26eaf08392504d8446da431e0fffb9/ggml-large-v3-turbo-q5_0.bin', '394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2'),
    ('models/ggml-base.bin', 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin', '60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe'),
    ('models/ggml-silero-v5.1.2.bin', 'https://huggingface.co/ggml-org/whisper-vad/resolve/main/ggml-silero-v5.1.2.bin', '29940d98d42b91fbd05ce489f3ecf7c72f0a42f027e4875919a28fb4c04ea2cf'),
    ('voices/vi_VN-vais1000-medium.onnx', 'https://huggingface.co/rhasspy/piper-voices/resolve/main/vi/vi_VN/vais1000/medium/vi_VN-vais1000-medium.onnx', '0567643f67b8329a46b3f0b549befc58e1e7e21ef558677768068d23a41d8471'),
    ('voices/vi_VN-vais1000-medium.onnx.json', 'https://huggingface.co/rhasspy/piper-voices/resolve/main/vi/vi_VN/vais1000/medium/vi_VN-vais1000-medium.onnx.json', None),
    ('licenses/vais1000_MODEL_CARD.txt', 'https://huggingface.co/rhasspy/piper-voices/raw/main/vi/vi_VN/vais1000/medium/MODEL_CARD', None),
    ('licenses/PIPER_GPL3.txt', 'https://raw.githubusercontent.com/OHF-Voice/piper1-gpl/v1.9.0/COPYING', None),
    ('licenses/SILERO_MIT.txt', 'https://raw.githubusercontent.com/snakers4/silero-vad/master/LICENSE', None),
    ('licenses/WHISPER_MIT.txt', 'https://raw.githubusercontent.com/openai/whisper/main/LICENSE', None),
    ('licenses/piper-source-v1.9.0.zip', 'https://codeload.github.com/OHF-Voice/piper1-gpl/zip/refs/tags/v1.9.0', None),
    ('licenses/espeak-ng-source-724808c.zip', 'https://codeload.github.com/espeak-ng/espeak-ng/zip/724808c5a83f9ef95fdd0db886ba7ba537ff224a', None),
    ('licenses/ESPEAK_GPL3.txt', 'https://raw.githubusercontent.com/espeak-ng/espeak-ng/724808c5a83f9ef95fdd0db886ba7ba537ff224a/COPYING', None),
    ('licenses/VOICE_CC_BY_4.txt', 'https://creativecommons.org/licenses/by/4.0/legalcode.txt', None),
]

def download(item):
    relative, url, expected = item
    path = RUNTIME / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or (expected and hashlib.sha256(path.read_bytes()).hexdigest() != expected):
        temp = path.with_suffix(path.suffix + '.partial')
        request = urllib.request.Request(url, headers={'User-Agent': 'VideoChannelStudio-Speech-Setup/1.5'})
        try:
            with urllib.request.urlopen(request, timeout=90) as response, temp.open('wb') as output:
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
            digest = hashlib.sha256(temp.read_bytes()).hexdigest()
            if expected and digest != expected:
                raise RuntimeError('Downloaded SHA256 differs: ' + relative)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    print(relative + ': ' + str(path.stat().st_size) + ' bytes', flush=True)
    return {'path': relative, 'url': url, 'sha256': digest, 'bytes': path.stat().st_size}

def main():
    package = json.load(urllib.request.urlopen('https://pypi.org/pypi/piper-tts/1.9.0/json'))
    wheel = next(x for x in package['urls'] if x['filename'].endswith('win_amd64.whl'))
    sources = SOURCES + [('downloads/' + wheel['filename'], wheel['url'], wheel['digests']['sha256'])]
    with ThreadPoolExecutor(max_workers=4) as pool:
        manifest = list(pool.map(download, sources))
    vendor = RUNTIME / 'vendor'
    vendor.mkdir(exist_ok=True)
    wheel_path = RUNTIME / 'downloads' / wheel['filename']
    with zipfile.ZipFile(wheel_path) as archive:
        for member in archive.infolist():
            target = (vendor / member.filename).resolve()
            if not target.is_relative_to(vendor.resolve()):
                raise RuntimeError('Unsafe archive path')
        archive.extractall(vendor)
    (RUNTIME / 'source_manifest.json').write_text(json.dumps({'piper_version': '1.9.0', 'asr': 'FFmpeg whisper.cpp filter + OpenAI large-v3-turbo Q5_0 (accurate) / base multilingual (fast)', 'resources': manifest}, indent=2), encoding='utf-8')
    # Retain dependency licenses from the exact interpreter used to package helper.
    for package in ('onnxruntime', 'numpy', 'psutil', 'charset-normalizer', 'pyinstaller', 'PyYAML', 'pywin32'):
        distribution = importlib.metadata.distribution(package)
        for item in distribution.files or []:
            if any(term in item.name.upper() for term in ('LICENSE', 'COPYING', 'THIRDPARTY', 'THIRD_PARTY')):
                source = distribution.locate_file(item)
                if source.is_file():
                    target = RUNTIME / 'licenses' / 'dependencies' / package / str(item).replace('..', '_')
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, target)
    python_license = Path(__import__('sys').base_prefix) / 'LICENSE.txt'
    if python_license.is_file():
        shutil.copyfile(python_license, RUNTIME / 'licenses' / 'PYTHON_LICENSE.txt')
    print('Speech downloads verified.', flush=True)

if __name__ == '__main__':
    main()
