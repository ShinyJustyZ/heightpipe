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

if ([System.IO.Path]::IsPathRooted($DistDir)) {
    $distPath = $DistDir
} else {
    $distPath = Join-Path $root $DistDir
}
if (-not (Test-Path $distPath)) {
    New-Item -ItemType Directory -Path $distPath | Out-Null
}
$srcPath = Join-Path $root "src"
$assetsPath = Join-Path $root "src\heightpipe\gui\assets"
$entryPath = Join-Path $root "packaging\entry_gui.py"

& $pyi `
    --noconfirm `
    --clean `
    --windowed `
    --onedir `
    --name HeightPipe `
    --paths $srcPath `
    --specpath build `
    --collect-data osgeo `
    --collect-submodules osgeo `
    --collect-data heightpipe `
    --add-data "$assetsPath;heightpipe\gui\assets" `
    --hidden-import PySide6.QtNetwork `
    --hidden-import laspy `
    --hidden-import lazrs `
    --distpath $distPath `
    $entryPath

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed."
}

$exe = Join-Path $distPath "HeightPipe\HeightPipe.exe"
Write-Host "Built $exe"

$zipPath = Join-Path $distPath "HeightPipe-windows-x64.zip"
if (Test-Path $zipPath) {
    Remove-Item -Path $zipPath -Force
}
Write-Host "Creating $zipPath..."
Compress-Archive -Path (Join-Path $distPath "HeightPipe") -DestinationPath $zipPath -Force
Write-Host "Packaged $zipPath"
Write-Host "Share that ZIP; users extract it and double-click HeightPipe.exe."
