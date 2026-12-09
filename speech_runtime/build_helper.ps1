$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    $vendor = Join-Path $PSScriptRoot 'vendor'
    $espeakData = Join-Path $vendor 'piper_tts\espeak-ng-data'
    python -m PyInstaller --noconfirm --clean --onedir --console --name PiperVoice --distpath speech_runtime --workpath speech_runtime\.build --specpath speech_runtime\.build --paths $vendor --add-data "$espeakData;piper_tts/espeak-ng-data" --hidden-import piper_tts.espeakbridge --exclude-module torch --exclude-module PySide6 --exclude-module scipy --exclude-module matplotlib --exclude-module pandas --exclude-module onnx --exclude-module transformers --exclude-module huggingface_hub speech_runtime\piper_voice_helper.py
    if ($LASTEXITCODE -ne 0) { throw 'Piper helper build failed' }
    $from = (Join-Path $PSScriptRoot 'PiperVoice')
    $target = (Join-Path $PSScriptRoot 'piper')
    if (-not ([IO.Path]::GetFullPath($target).StartsWith([IO.Path]::GetFullPath($PSScriptRoot) + [IO.Path]::DirectorySeparatorChar))) { throw 'Unsafe destination' }
    if (Test-Path -LiteralPath $target) { Remove-Item -LiteralPath $target -Recurse -Force }
    Move-Item -LiteralPath $from -Destination $target
} finally { Pop-Location }
