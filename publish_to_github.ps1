# Puts this project on GitHub (public repo "ai-memory-tracker") so Streamlit Community Cloud can host it.
# Installs Git and the GitHub CLI if needed, signs you in through your browser, then pushes.
# Run by double-clicking publish_to_github.bat.
$ErrorActionPreference = "Continue"   # native tools write to stderr; failures are checked via $LASTEXITCODE
Set-Location $PSScriptRoot
Start-Transcript -Path "$PSScriptRoot\publish_log.txt" -Force | Out-Null   # full log, in case something fails
$Repo = "ai-memory-tracker"

function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}
function Find-Exe($name, $fallback) {
    $c = Get-Command $name -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    if (Test-Path $fallback) { return $fallback }
    return $null
}

# 1. Tools
$git = Find-Exe git "$env:ProgramFiles\Git\cmd\git.exe"
if (-not $git) {
    Write-Host "Installing Git..." -ForegroundColor Cyan
    winget install -e --id Git.Git --silent --accept-source-agreements --accept-package-agreements
    Refresh-Path; $git = Find-Exe git "$env:ProgramFiles\Git\cmd\git.exe"
}
$gh = Find-Exe gh "$env:ProgramFiles\GitHub CLI\gh.exe"
if (-not $gh) {
    Write-Host "Installing GitHub CLI..." -ForegroundColor Cyan
    winget install -e --id GitHub.cli --silent --accept-source-agreements --accept-package-agreements
    Refresh-Path; $gh = Find-Exe gh "$env:ProgramFiles\GitHub CLI\gh.exe"
}
if (-not $git -or -not $gh) { throw "Couldn't install Git or the GitHub CLI. Install them from git-scm.com and cli.github.com, then run this again." }

# 2. Sign in to GitHub (opens your browser; enter the code shown below)
& $gh auth status 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "`nSigning in to GitHub. A browser tab will open: enter the one-time code shown below." -ForegroundColor Yellow
    & $gh auth login --hostname github.com --git-protocol https --web --skip-ssh-key
    if ($LASTEXITCODE -ne 0) { throw "GitHub sign-in didn't finish." }
}
& $gh auth setup-git
$login = (& $gh api user --jq .login).Trim()
$id = (& $gh api user --jq .id).Trim()
Write-Host "Signed in as $login" -ForegroundColor Green

# 3. The daily-refresh job is added on github.com afterwards (pushing workflow files needs an extra
#    GitHub permission), so keep it out of this upload.
if (Test-Path ".github") { Remove-Item ".github" -Recurse -Force }
# A previous attempt that never reached GitHub: start the local history again
if (Test-Path ".git") {
    & $git rev-parse --verify --quiet origin/main 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) { Remove-Item ".git" -Recurse -Force }
}

# 4. Commit
if (-not (Test-Path ".git")) { & $git init -b main | Out-Null }
& $git config user.name $login
& $git config user.email "$id+$login@users.noreply.github.com"   # GitHub's private no-reply address
& $git add -A
& $git diff --cached --quiet
if ($LASTEXITCODE -ne 0) { & $git commit -m "AI Memory Tracker: dashboard, RAM price scraper and price-drop signals" | Out-Null }

# 5. Create the repo (first time) or push updates
& $gh repo view "$login/$Repo" 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    & $gh repo create $Repo --public --source . --remote origin --push `
        --description "Is AI creating a structural memory bottleneck? A Python/Streamlit dashboard tracking DRAM, HBM, RAM prices and the companies behind them."
} else {
    & $git remote get-url origin 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) { & $git remote add origin "https://github.com/$login/$Repo.git" }
    & $git push -u origin main
}
if ($LASTEXITCODE -ne 0) { throw "Push failed (see the messages above)." }

Write-Host "`nDone: https://github.com/$login/$Repo" -ForegroundColor Green
Write-Host "Opening Streamlit Community Cloud to deploy it (sign in with GitHub, then click Deploy)." -ForegroundColor Green
Start-Process "https://github.com/$login/$Repo"
Start-Process "https://share.streamlit.io/deploy?repository=$login/$Repo&branch=main&mainModule=app.py"
Stop-Transcript | Out-Null
