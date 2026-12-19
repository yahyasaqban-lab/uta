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

# Fresh Windows boxes may default to TLS 1.0/1.1 in .NET — force TLS 1.2+
# so irm/Invoke-WebRequest/Expand-Archive downloads never fail on old stacks.
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 -bor [Net.SecurityProtocolType]::Tls11 -bor [Net.SecurityProtocolType]::Tls
} catch { }

# git is OPTIONAL — we fall back to an HTTPS zip download when it's missing
$HasGit = [bool](Get-Command git -ErrorAction SilentlyContinue)

# Find Python 3 (the py launcher first, then python)
# NOTE: Windows ships a "python.exe" Store stub that fakes success — we must
# verify the interpreter actually RUNS before accepting it.
# Version floor: Uta needs Python 3.9+ (modern fastapi/uvicorn + match syntax).
function Test-PythonWorks {
    param([string]$Exe, [string[]]$PrefixArgs = @())
    try {
        # Prints a sortable integer: major*100 + minor (3.9 -> 309, 3.13 -> 313)
        $out = & $Exe @PrefixArgs -c "import sys; print(sys.version_info[0]*100 + sys.version_info[1])" 2>$null
        if ($LASTEXITCODE -ne 0 -or $out -notmatch '^(\d+)$') { return $false }
        return ([int]$Matches[1] -ge 309)
    } catch { return $false }
}

$Python = $null; $PyArgs = @()
if ((Get-Command py -ErrorAction SilentlyContinue) -and (Test-PythonWorks 'py' @('-3'))) {
    $Python = 'py'; $PyArgs = @('-3')
} elseif ((Get-Command python -ErrorAction SilentlyContinue) -and (Test-PythonWorks 'python')) {
    $Python = 'python'
}

# If Python is missing (or only the fake Store stub is present), auto-install via winget
if (-not $Python) {
    Write-Host 'Python 3 not found — attempting automatic install via winget...'
    $Winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($Winget) {
        & winget install --id Python.Python.3.13 -e --accept-source-agreements --accept-package-agreements --silent
        # Refresh PATH so the freshly-installed python is visible in this session
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
        if ((Get-Command py -ErrorAction SilentlyContinue) -and (Test-PythonWorks 'py' @('-3'))) {
            $Python = 'py'; $PyArgs = @('-3')
        } elseif ((Get-Command python -ErrorAction SilentlyContinue) -and (Test-PythonWorks 'python')) {
            $Python = 'python'
        } else {
            # Probe standard per-user install locations directly (stub may shadow PATH)
            $candidates = @(
                (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'),
                (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'),
                (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe')
            )
            foreach ($c in $candidates) {
                if ((Test-Path $c) -and (Test-PythonWorks $c)) { $Python = $c; break }
            }
        }
    }
    if (-not $Python) {
        throw @"
Python 3.9+ is required but was not found (or an older version is installed),
and automatic install failed.
Install it manually, then re-run this script:
  winget install Python.Python.3.13
or download from: https://www.python.org/downloads/
(If the Microsoft Store keeps opening instead of Python: Settings ->
Apps -> Advanced app settings -> App execution aliases -> turn OFF
python.exe and python3.exe, then re-run.)
"@
    }
    Write-Host "Python installed: $Python $($PyArgs -join ' ')"
}

New-Item -ItemType Directory -Force -Path $UtaHome, $BinDir | Out-Null

if ($HasGit) {
    if (Test-Path (Join-Path $AppDir '.git')) {
        git -C $AppDir pull --ff-only
        if ($LASTEXITCODE -ne 0) { throw 'git pull failed' }
    } else {
        git clone --depth 1 $RepoUrl $AppDir
        if ($LASTEXITCODE -ne 0) { throw 'git clone failed' }
    }
} else {
    Write-Host 'git not found — downloading source archive over HTTPS instead (no git needed)...'
    $Owner = 'yahyasaqban-lab'; $Repo = 'uta'; $Branch = 'main'
    if ($env:UTA_REPO_URL -and $env:UTA_REPO_URL -match 'github\.com/([^/]+)/([^/.]+)') {
        $Owner = $Matches[1]; $Repo = $Matches[2]
    }
    $ZipUrl  = "https://codeload.github.com/$Owner/$Repo/zip/refs/heads/$Branch"
    $ZipPath = Join-Path $env:TEMP "uta-src.zip"
    $TmpDir  = Join-Path $env:TEMP "uta-src-extract"

    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $ZipUrl -OutFile $ZipPath -UseBasicParsing
    } catch {
        throw "Download failed: $_  (check your internet connection, or install git and retry)"
    }

    if (Test-Path $TmpDir) { Remove-Item -Recurse -Force $TmpDir }
    Expand-Archive -Path $ZipPath -DestinationPath $TmpDir -Force
    if (Test-Path $AppDir) { Remove-Item -Recurse -Force $AppDir }
    $Extracted = Get-ChildItem $TmpDir | Select-Object -First 1
    Move-Item $Extracted.FullName $AppDir
    Remove-Item $ZipPath, $TmpDir -Force -ErrorAction SilentlyContinue
    Write-Host 'Source downloaded (HTTPS fallback).'
}

# Isolated venv with runtime dependencies
if (-not (Test-Path $VenvDir)) {
    & $Python @PyArgs -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) { throw 'Could not create Python venv' }
}
$VenvPy = Join-Path $VenvDir 'Scripts\python.exe'

# Fresh venvs on a clean Windows box can hit a stale-pip bootstrap race;
# retry pip once before giving up.
function Invoke-PipWithRetry {
    param([string[]]$PipArgs)
    for ($i = 0; $i -lt 2; $i++) {
        & $VenvPy -m pip @PipArgs -q
        if ($LASTEXITCODE -eq 0) { return $true }
        Start-Sleep -Seconds 2
    }
    return $false
}
if (-not (Invoke-PipWithRetry @('install', '--upgrade', 'pip'))) {
    throw 'pip upgrade failed (try: py -3 -m pip install --upgrade pip, then re-run)'
}
if (-not (Invoke-PipWithRetry @('install', 'fastapi', 'uvicorn[standard]', 'openai', 'pydantic', 'pyyaml', 'requests'))) {
    throw 'pip install failed (check network, then re-run)'
}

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
