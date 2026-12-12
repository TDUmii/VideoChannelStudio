param([switch]$SkipZip)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:TEMP = Join-Path $PSScriptRoot '.build-temp'
$env:TMP = $env:TEMP
New-Item -ItemType Directory -Path $env:TEMP -Force | Out-Null
$taskFfmpeg = (Get-Command ffmpeg -ErrorAction Stop).Source
$taskFfprobe = (Get-Command ffprobe -ErrorAction Stop).Source
foreach ($taskName in @('ffmpeg','ffprobe')) {
    $taskSource = Get-Variable -Name ('task' + $taskName) -ValueOnly
    $taskItem = Get-Item -LiteralPath $taskSource
    if ($taskItem.LinkType) { $taskSource = $taskItem.Target }
    Set-Variable -Name ('task' + $taskName) -Value $taskSource
}
$taskAssets = Join-Path $PSScriptRoot 'assets'
$taskVersion = (python -c 'from version import VERSION; print(VERSION)').Trim()
if ($LASTEXITCODE -ne 0) { throw 'Cannot read app version.' }
$taskDist = Join-Path $PSScriptRoot ('release\' + $taskVersion)
python -c "from speech import speech_status; s=speech_status(); assert s['asr_available'] and s['tts']['offline_available'] and any(p['id']=='accurate' and p['available'] for p in s['asr']['profiles']), 'Accurate offline speech runtime is incomplete'"
if ($LASTEXITCODE -ne 0) { throw 'Offline speech runtime preflight failed.' }
python -c "import hashlib, pathlib, onnxruntime; from runtime_download import SOURCES; assert all(hashlib.sha256((pathlib.Path('speech_runtime') / p).read_bytes()).hexdigest()==sha for p,url,sha in SOURCES if 'tinyclip' in p.lower()), 'Vision resource hash mismatch'"
if ($LASTEXITCODE -ne 0) { throw 'TinyCLIP runtime preflight failed.' }
python make_assets.py
if ($LASTEXITCODE -ne 0) { throw 'Control icon generation failed.' }
$taskIconArgs = @()
$taskIcon = Join-Path $taskAssets 'app.ico'
if (Test-Path -LiteralPath $taskIcon) { $taskIconArgs = @('--icon', $taskIcon) }
python -m PyInstaller --noconfirm --windowed --onedir --name VideoChannelStudio --distpath $taskDist --workpath .build --specpath .build --collect-binaries onnxruntime --exclude-module torch --exclude-module transformers --exclude-module matplotlib --exclude-module scipy --exclude-module pandas --exclude-module IPython @taskIconArgs --add-data "$taskAssets;assets" --add-binary "$taskFfmpeg;bin" --add-binary "$taskFfprobe;bin" app.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed.' }
$taskRelease = Join-Path $taskDist 'VideoChannelStudio'
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'HUONG_DAN.html') -Destination $taskRelease
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'THIRD_PARTY_NOTICES.txt') -Destination $taskRelease
$taskLicense = Join-Path (Split-Path (Split-Path $taskFfmpeg -Parent) -Parent) 'LICENSE'
if (Test-Path -LiteralPath $taskLicense) { Copy-Item -LiteralPath $taskLicense -Destination (Join-Path $taskRelease 'FFMPEG_LICENSE.txt') }
$taskBuildInfo = Join-Path (Split-Path (Split-Path $taskFfmpeg -Parent) -Parent) 'README.txt'
if (Test-Path -LiteralPath $taskBuildInfo) { Copy-Item -LiteralPath $taskBuildInfo -Destination (Join-Path $taskRelease 'FFMPEG_BUILD_INFO.txt') }
$taskSpeech = Join-Path $PSScriptRoot 'speech_runtime'
$taskSpeechTarget = Join-Path $taskRelease 'speech_runtime'
if (Test-Path -LiteralPath $taskSpeech) {
    New-Item -ItemType Directory -Path $taskSpeechTarget -Force | Out-Null
    foreach ($taskSubdir in @('piper','models','voices','licenses')) {
        $taskComponent = Join-Path $taskSpeech $taskSubdir
        if (Test-Path -LiteralPath $taskComponent) { Copy-Item -LiteralPath $taskComponent -Destination $taskSpeechTarget -Recurse }
    }
    Get-ChildItem -LiteralPath $taskSpeech -File | ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $taskSpeechTarget }
}
if (-not $SkipZip) { python package_release.py; if ($LASTEXITCODE -ne 0) { throw 'Archive verification failed.' } }
