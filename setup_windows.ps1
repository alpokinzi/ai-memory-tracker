# One-time setup on Windows: installs Python (and Git) if needed, then the project's packages.
# run_app.bat calls this automatically. To run it by hand, in PowerShell from this folder:
#   powershell -ExecutionPolicy Bypass -File .\setup_windows.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}

# Find a real Python 3.10+ (ignores the Microsoft Store "python" shortcut, which isn't Python)
function Find-Python {
    $candidates = @(
        "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
        "$env:ProgramFiles\Python312\python.exe",
        "$env:ProgramFiles\Python313\python.exe",
        "$env:USERPROFILE\anaconda3\python.exe",
        "$env:USERPROFILE\miniconda3\python.exe",
        "$env:LOCALAPPDATA\anaconda3\python.exe"
    )
    foreach ($c in $candidates) { if (Test-Path $c) { return $c } }
    foreach ($cmd in @("py", "python")) {
        $found = Get-Command $cmd -ErrorAction SilentlyContinue
        if ($found -and $found.Source -notlike "*WindowsApps*") {
            try {
                $exe = & $cmd -c "import sys; print(sys.executable if sys.version_info >= (3, 10) else '')" 2>$null
                if ($LASTEXITCODE -eq 0 -and $exe) { return $exe.Trim() }
            } catch {}
        }
    }
    return $null
}

$python = Find-Python
if (-not $python) {
    Write-Host "Installing Python 3.12..." -ForegroundColor Cyan
    $installed = $false
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        winget install -e --id Python.Python.3.12 --scope user --silent --accept-source-agreements --accept-package-agreements
        $installed = $LASTEXITCODE -eq 0
    }
    if (-not $installed) {
        # Fallback: official installer from python.org, per-user, adds Python to PATH
        $exe = "$env:TEMP\python-3.12.8-amd64.exe"
        Invoke-WebRequest "https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe" -OutFile $exe
        Start-Process $exe -ArgumentList "/quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1" -Wait
    }
    Refresh-Path
    $python = Find-Python
    if (-not $python) { throw "Python install didn't finish. Install it from python.org (tick 'Add to PATH'), then run this again." }
}
Write-Host "Using Python: $python" -ForegroundColor Green

# Git is only needed later for GitHub, so a failure here isn't fatal
if (-not (Get-Command git -ErrorAction SilentlyContinue) -and (Get-Command winget -ErrorAction SilentlyContinue)) {
    Write-Host "Installing Git..." -ForegroundColor Cyan
    winget install -e --id Git.Git --silent --accept-source-agreements --accept-package-agreements
    Refresh-Path
}

# Project virtual environment + packages
if (-not (Test-Path ".venv\Scripts\python.exe")) { & $python -m venv .venv }
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "Package install failed (see the messages above)." }

Write-Host "`nSetup done." -ForegroundColor Green
