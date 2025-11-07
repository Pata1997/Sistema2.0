<#
setup_env.ps1

Purpose:
  - Try to ensure Python 3.11 is available (via existing launcher or winget),
    create a venv named .venv311, activate it, upgrade pip/tooling and
    install binary numpy/pandas before installing everything from
    requirements.txt. Logs are written to setup_env.log.

Usage (PowerShell):
  - Open PowerShell as a normal user (no admin required except if installing
    Python via winget may prompt). From the project root run:
      .\setup_env.ps1

Notes:
  - The script is idempotent and will not overwrite an existing `.venv311`
    unless you delete it first.
  - If Python 3.11 cannot be installed automatically, the script will exit
    with instructions so you can install it manually.
#>

$LogFile = Join-Path -Path (Get-Location) -ChildPath 'setup_env.log'
function Write-Log {
    param([string]$Message)
    $timestamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
    $line = "[$timestamp] $Message"
    $line | Tee-Object -FilePath $LogFile -Append
}

Write-Log "Starting setup_env.ps1"

# Helper: run a command and return success boolean
function Run-Command($cmd, [switch]$IgnoreErrors) {
    try {
        Write-Log "Running: $cmd"
        Invoke-Expression $cmd 2>&1 | Tee-Object -FilePath $LogFile -Append
        return $true
    } catch {
        Write-Log "Command failed: $cmd`n$_"
        if (-not $IgnoreErrors) { return $false }
        return $true
    }
}

# 1) Check for python launcher and python 3.11 availability
$hasPy311 = $false
try {
    $py311Out = & py -3.11 -V 2>$null
    if ($LASTEXITCODE -eq 0) { $hasPy311 = $true; Write-Log "Found py -3.11: $py311Out" }
} catch {
    Write-Log "py -3.11 not available via launcher"
}

# 2) Check winget availability to install python if needed
$hasWinget = (Get-Command winget -ErrorAction SilentlyContinue) -ne $null
if (-not $hasPy311 -and $hasWinget) {
    Write-Log "py -3.11 not found; winget detected. Attempting to install Python 3.11 via winget..."
    # Attempt silent install via winget
    $wingetCmd = 'winget install --id Python.Python.3.11 -e --source winget --accept-package-agreements --accept-source-agreements'
    if (-not (Run-Command $wingetCmd -IgnoreErrors)) {
        Write-Log "winget install returned an error. Please install Python 3.11 manually from https://www.python.org/downloads/windows/"
    } else {
        Start-Sleep -Seconds 3
        try { & py -3.11 -V 2>$null; if ($LASTEXITCODE -eq 0) { $hasPy311 = $true; Write-Log 'py -3.11 available after winget install' } }
        catch { Write-Log 'py -3.11 still not available after winget' }
    }
} elseif (-not $hasPy311 -and -not $hasWinget) {
    Write-Log "py -3.11 not found and winget not available. Please install Python 3.11 (https://www.python.org/downloads/windows/) or install Miniconda/Anaconda. Aborting."
    exit 2
}

# 3) Create virtualenv .venv311 using py -3.11 if possible
$venvPath = Join-Path -Path (Get-Location) -ChildPath '.venv311'
if (-Not (Test-Path $venvPath)) {
    if ($hasPy311) {
        Write-Log "Creating venv at $venvPath using py -3.11"
        if (-not (Run-Command 'py -3.11 -m venv .venv311')) { Write-Log 'Failed creating venv with py -3.11'; exit 3 }
    } else {
        # fallback: use current python if it's 3.11
        $pv = (& python -V) 2>&1
        if ($pv -match 'Python 3\.11') {
            Write-Log "Creating venv at $venvPath using current python: $pv"
            if (-not (Run-Command 'python -m venv .venv311')) { Write-Log 'Failed creating venv with current python'; exit 3 }
        } else {
            Write-Log "No suitable python found to create venv. Please install Python 3.11 manually. Aborting."
            exit 4
        }
    }
} else {
    Write-Log "Venv folder $venvPath already exists (skipping creation)."
}

# 4) Activate venv for the rest of the script
Write-Log "Activating venv"
& .\.venv311\Scripts\Activate.ps1
if ($LASTEXITCODE -ne 0) { Write-Log 'Failed to activate venv script; ensure execution policy allows scripts.'; exit 5 }

# 5) Upgrade packaging tools
Write-Log 'Upgrading pip/setuptools/wheel'
if (-not (Run-Command 'python -m pip install --upgrade pip setuptools wheel')) { Write-Log 'Failed upgrading pip/setuptools/wheel (continuing)'; }

# 6) Try installing binary numpy/pandas first to avoid source builds
Write-Log 'Attempting to install binary numpy and pandas to avoid source builds'
try {
    python -m pip install --only-binary=:all: numpy pandas 2>&1 | Tee-Object -FilePath $LogFile -Append
    if ($LASTEXITCODE -ne 0) { Write-Log 'Binary-only install returned non-zero exit code (may be no wheels available)'; }
} catch {
    Write-Log "Binary install failed: $_"
}

# 7) Install remaining requirements
Write-Log 'Installing requirements from requirements.txt'
if (-not (Test-Path 'requirements.txt')) { Write-Log 'requirements.txt not found in current directory'; exit 6 }
python -m pip install -r requirements.txt 2>&1 | Tee-Object -FilePath $LogFile -Append

# 8) Print summary: python/numpy/pandas versions
Write-Log 'Installed package versions (if available)'
try { python -c "import sys; import numpy as np; import pandas as pd; print('PY:' + sys.version.replace('\n',' ')); print('numpy:' + np.__version__); print('pandas:' + pd.__version__)" 2>&1 | Tee-Object -FilePath $LogFile -Append } catch { Write-Log 'Could not import numpy/pandas after installation' }

Write-Log 'setup_env.ps1 finished'
Write-Log "Log saved to: $LogFile"

exit 0
