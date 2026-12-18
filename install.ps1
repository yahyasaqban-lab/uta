# Uta One-Line Installer for Windows
# Usage (PowerShell):
#   irm https://raw.githubusercontent.com/yahyasaqban-lab/uta/main/install.ps1 | iex

$ErrorActionPreference = 'Stop'

$RepoUrl = if ($env:UTA_REPO_URL) { $env:UTA_REPO_URL } else { 'https://github.com/yahyasaqban-lab/uta.git' }
$UtaHome = if ($env:UTA_HOME) { $env:UTA_HOME } else { Join-Path $HOME '.uta' }
$AppDir  = Join-Path $UtaHome 'app'
$VenvDir = Join-Path $UtaHome 'venv'
$BinDir  = Join-Path $UtaHome 'bin'

Write-Host 'Installing Uta...'

foreach ($tool in 'git') {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        throw "$tool is required. Install it with: winget install Git.Git"
    }
}

# Find Python 3 (the py launcher first, then python)
$Python = $null; $PyArgs = @()
if (Get-Command py -ErrorAction SilentlyContinue) { $Python = 'py'; $PyArgs = @('-3') }
elseif (Get-Command python -ErrorAction SilentlyContinue) { $Python = 'python' }
if (-not $Python) { throw 'Python 3 is required. Install it with: winget install Python.Python.3.13' }

New-Item -ItemType Directory -Force -Path $UtaHome, $BinDir | Out-Null

if (Test-Path (Join-Path $AppDir '.git')) {
    git -C $AppDir pull --ff-only
} else {
    git clone --depth 1 $RepoUrl $AppDir
}
if ($LASTEXITCODE -ne 0) { throw 'git failed' }

# Isolated venv with runtime dependencies
if (-not (Test-Path $VenvDir)) {
    & $Python @PyArgs -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) { throw 'Could not create Python venv' }
}
$VenvPy = Join-Path $VenvDir 'Scripts\python.exe'
& $VenvPy -m pip install --upgrade pip -q
& $VenvPy -m pip install fastapi 'uvicorn[standard]' openai pydantic pyyaml requests -q
if ($LASTEXITCODE -ne 0) { throw 'pip install failed' }

# CLI wrappers
$wrappers = @{
    'uta'     = 'uta.py'
    'uta-api' = 'server\api.py'
    'uta-mcp' = 'mcp_server.py'
}
foreach ($name in $wrappers.Keys) {
    $target = Join-Path $AppDir $wrappers[$name]
    Set-Content -Path (Join-Path $BinDir "$name.cmd") -Encoding ASCII -Value "@echo off`r`n`"$VenvPy`" `"$target`" %*"
}

# Add bin dir to the user PATH
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if (-not ($userPath -split ';' | Where-Object { $_ -eq $BinDir })) {
    $newPath = if ($userPath) { "$userPath;$BinDir" } else { $BinDir }
    [Environment]::SetEnvironmentVariable('Path', $newPath, 'User')
}
$env:Path = "$env:Path;$BinDir"

Write-Host "Uta installed from: $AppDir"
Write-Host 'Open a new terminal and type: uta'
Write-Host 'Desktop app: https://github.com/yahyasaqban-lab/uta/releases/latest'
