param(
    [string]$DistDir = "dist"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    throw "No .venv found. Set up the environment first (see docs/PACKAGING.md)."
}

$pyi = Join-Path $root ".venv\Scripts\pyinstaller.exe"
if (-not (Test-Path $pyi)) {
    throw "PyInstaller is not installed. Run: uv pip install --python .venv\Scripts\python.exe pyinstaller"
}

$versionMatch = Select-String -Path (Join-Path $root "pyproject.toml") -Pattern '^version\s*=\s*"([^"]+)"' |
    Select-Object -First 1
if (-not $versionMatch) {
    throw "Could not read the project version from pyproject.toml."
}
$version = $versionMatch.Matches[0].Groups[1].Value

if ([System.IO.Path]::IsPathRooted($DistDir)) {
    $distPath = $DistDir
} else {
    $distPath = Join-Path $root $DistDir
}
if (-not (Test-Path $distPath)) {
    New-Item -ItemType Directory -Path $distPath | Out-Null
}
$finalAppDir = Join-Path $distPath "HeightPipe"
$zipPath = Join-Path $distPath "HeightPipe-windows-x64.zip"
$shaPath = Join-Path $distPath "SHA256SUMS.txt"
foreach ($old in @($finalAppDir, $zipPath, $shaPath)) {
    if (Test-Path $old) {
        Remove-Item -Path $old -Recurse -Force
    }
}

$srcPath = Join-Path $root "src"
$assetsPath = Join-Path $root "src\heightpipe\gui\assets"
$entryPath = Join-Path $root "packaging\entry_gui.py"
$stageRoot = Join-Path $root "build\release-stage"
$stageDist = Join-Path $stageRoot "dist"
if (Test-Path $stageRoot) {
    Remove-Item -Path $stageRoot -Recurse -Force
}
New-Item -ItemType Directory -Path $stageDist -Force | Out-Null

& $pyi `
    --noconfirm `
    --clean `
    --windowed `
    --onedir `
    --name HeightPipe `
    --paths $srcPath `
    --specpath (Join-Path $root "build") `
    --collect-data osgeo `
    --collect-submodules osgeo `
    --collect-data heightpipe `
    --collect-all terrapyconvert `
    --copy-metadata heightpipe `
    --add-data "$assetsPath;heightpipe\gui\assets" `
    --hidden-import PySide6.QtNetwork `
    --hidden-import laspy `
    --hidden-import lazrs `
    --distpath $stageDist `
    $entryPath

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed."
}

$stageApp = Join-Path $stageDist "HeightPipe"
$stageExe = Join-Path $stageApp "HeightPipe.exe"
if (-not (Test-Path $stageExe)) {
    throw "PyInstaller finished without producing $stageExe."
}
$metadataDir = Join-Path $stageApp "_internal\heightpipe-$version.dist-info"
$directUrl = Join-Path $metadataDir "direct_url.json"
if (Test-Path $directUrl) {
    # Editable installs record the local checkout path here; it is not needed at runtime.
    Remove-Item -Path $directUrl -Force
    Write-Host "Removed build-machine direct_url.json from package metadata."
}
Write-Host "Built $stageExe"

Write-Host "Creating $zipPath from the fresh staging build..."
Compress-Archive -Path $stageApp -DestinationPath $zipPath -CompressionLevel Optimal

$checker = Join-Path $root "scripts\check_release_artifact.py"
$checkArgs = @($checker, $zipPath, "--version", $version)
if ($env:CI -eq "true") {
    # Hosted runners are ephemeral and third-party wheels embed the runner profile.
    $checkArgs += @("--skip-builder-identity")
    Write-Host "CI build: skipping builder-specific username/profile checks."
} else {
    $checkArgs += @("--username", $env:USERNAME, "--forbid", $env:USERPROFILE, "--forbid", $root)
}
& $py @checkArgs
if ($LASTEXITCODE -ne 0) {
    Remove-Item -Path $zipPath -Force -ErrorAction SilentlyContinue
    throw "Release archive validation failed; the ZIP was removed."
}

New-Item -ItemType Directory -Path $finalAppDir -Force | Out-Null
Copy-Item -Path (Join-Path $stageApp "*") -Destination $finalAppDir -Recurse -Force

$hash = (Get-FileHash -Path $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
Set-Content -Path $shaPath -Value "$hash  HeightPipe-windows-x64.zip" -Encoding ascii
Remove-Item -Path $stageRoot -Recurse -Force

Write-Host "Packaged $zipPath"
Write-Host "SHA-256: $hash"
Write-Host "Checksum file: $shaPath"
Write-Host "Share the ZIP and SHA256SUMS.txt; users extract the ZIP and double-click HeightPipe.exe."
