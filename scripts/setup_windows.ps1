$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Stop-Setup {
    param([string]$Message)
    Write-Host ""
    Write-Host "[HeightPipe] $Message"
    exit 1
}

function Get-VenvTag {
    param([string]$Python)
    $tag = & $Python -c "import sys; print('cp' + str(sys.version_info.major) + str(sys.version_info.minor))"
    if ($LASTEXITCODE -ne 0) { return $null }
    return ($tag | Select-Object -First 1).Trim()
}

function Get-VenvArch {
    param([string]$Python)
    $machine = & $Python -c "import platform; print(platform.machine().lower())"
    if ($LASTEXITCODE -ne 0) { return $null }
    $value = ($machine | Select-Object -First 1).Trim()
    switch ($value) {
        "amd64" { return "win_amd64" }
        "x86_64" { return "win_amd64" }
        "arm64" { return "win_arm64" }
        "aarch64" { return "win_arm64" }
        default { return "win32" }
    }
}

function Get-GdalWheel {
    param([string]$Python)
    try {
        $pyTag = Get-VenvTag $Python
        $winArch = Get-VenvArch $Python
        if (-not $pyTag -or -not $winArch) { return $null }
        $pattern = '^gdal-[0-9][^-]*-' + [regex]::Escape($pyTag) + '-' + [regex]::Escape($pyTag) + '-' + [regex]::Escape($winArch) + '\.whl$'
        $uri = 'https://api.github.com/repos/cgohlke/geospatial-wheels/releases?per_page=5'
        $headers = @{ "User-Agent" = "HeightPipe-Setup" }
        if ($env:GITHUB_TOKEN) {
            $headers["Authorization"] = "Bearer $env:GITHUB_TOKEN"
        }
        $releases = Invoke-RestMethod -Uri $uri -Headers $headers
        foreach ($release in @($releases)) {
            $asset = $release.assets | Where-Object { $_.name -match $pattern } | Select-Object -First 1
            if ($asset) {
                $dir = Join-Path $env:TEMP "HeightPipeSetup"
                New-Item -ItemType Directory -Force -Path $dir | Out-Null
                $dest = Join-Path $dir $asset.name
                Write-Host "[HeightPipe] Downloading $($asset.name) from cgohlke/geospatial-wheels..."
                Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $dest -UseBasicParsing
                return $dest
            }
        }
    } catch {
        Write-Host "[HeightPipe] Automatic GDAL wheel download failed: $($_.Exception.Message)"
    }
    return $null
}

$venvPython = Join-Path $root ".venv\Scripts\python.exe"
$uv = Get-Command uv -ErrorAction SilentlyContinue

if ($uv) {
    Write-Host "[HeightPipe] Creating the Python environment with uv..."
    & uv venv --python 3.12 --allow-existing
    if ($LASTEXITCODE -ne 0) {
        Stop-Setup "Setup failed while creating the virtual environment."
    }
} else {
    $pythonCmd = $null
    $pythonPrefix = @()
    foreach ($candidate in @("py -3.12", "py -3", "python")) {
        $parts = $candidate.Split(" ")
        $exe = Get-Command $parts[0] -ErrorAction SilentlyContinue
        if (-not $exe) { continue }
        $prefix = @($parts | Select-Object -Skip 1)
        & $parts[0] @prefix -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) {
            $pythonCmd = $parts[0]
            $pythonPrefix = $prefix
            break
        }
    }
    if (-not $pythonCmd) {
        Stop-Setup "Neither 'uv' nor Python 3.11+ was found. Install Python 3.12 from https://www.python.org/downloads/ (tick 'Add python.exe to PATH') or install uv from https://docs.astral.sh/uv/getting-started/installation/, then double-click this file again."
    }
    Write-Host "[HeightPipe] Creating the Python environment with $pythonCmd..."
    & $pythonCmd @pythonPrefix -m venv .venv
    if ($LASTEXITCODE -ne 0) {
        Stop-Setup "Setup failed while creating the virtual environment."
    }
}

if (-not (Test-Path $venvPython)) {
    Stop-Setup "Virtual environment was created but $venvPython was not found."
}

Write-Host "[HeightPipe] Installing HeightPipe with GUI, QET1 and LiDAR support..."
if ($uv) {
    & uv pip install --python $venvPython -e ".[qet1,gui,lidar]"
} else {
    & $venvPython -m pip install -e ".[qet1,gui,lidar]"
}
if ($LASTEXITCODE -ne 0) {
    Stop-Setup "Dependency installation failed. Make sure you have an internet connection and try running this script again."
}

Write-Host "[HeightPipe] Installing GDAL Python bindings..."
if ($uv) {
    & uv pip install --python $venvPython gdal
} else {
    & $venvPython -m pip install gdal
}
if ($LASTEXITCODE -ne 0) {
    Write-Host "[HeightPipe] No installable GDAL wheel was found; trying cgohlke/geospatial-wheels..."
    $wheel = Get-GdalWheel $venvPython
    if (-not $wheel) {
        Stop-Setup "Could not install GDAL automatically. Download a matching wheel from https://github.com/cgohlke/geospatial-wheels/releases, install it into .venv with 'uv pip install --python .venv\Scripts\python.exe <wheel>' or '.venv\Scripts\python.exe -m pip install <wheel>', then run this script again."
    }
    if ($uv) {
        & uv pip install --python $venvPython $wheel
    } else {
        & $venvPython -m pip install $wheel
    }
    if ($LASTEXITCODE -ne 0) {
        Stop-Setup "Installing the downloaded GDAL wheel failed: $wheel"
    }
}

Write-Host "[HeightPipe] Verifying the installation..."
& $venvPython -c "import osgeo, PySide6, zstandard, laspy, numpy, PIL; print('HeightPipe environment OK')"
if ($LASTEXITCODE -ne 0) {
    Stop-Setup "The environment was installed but a required package failed to import."
}

Write-Host ""
Write-Host "[HeightPipe] Setup complete. Double-click 'Start HeightPipe.bat' to open the app."
exit 0
