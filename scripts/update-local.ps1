# SoundPilot local updater — safe fast-forward only.
# Run from VS Code's "SoundPilot: Check for updates" task.
$ErrorActionPreference = "Stop"
try {
    Set-Location (Resolve-Path (Join-Path $PSScriptRoot ".."))
    & git rev-parse --is-inside-work-tree *> $null
    if ($LASTEXITCODE -ne 0) { throw "Not inside a Git repository." }

    $branch = (& git branch --show-current).Trim()
    if (-not $branch) { throw "Detached HEAD: automatic update skipped." }

    # Development branches require an explicit reviewed pull. Never automatically
    # install unmerged development work; approved main retains the existing flow.
    if ($branch -ne "main") {
        Write-Host "SoundPilot: Automatic updates only apply to main. Development branch '$branch' requires a reviewed manual pull." -ForegroundColor Yellow
        exit 0
    }

    $modified = @(& git status --porcelain --untracked-files=no)
    if ($LASTEXITCODE -ne 0) { throw "Could not check local changes." }
    if ($modified.Count -gt 0) {
        Write-Host "SoundPilot: You have local code changes. Skipping update to protect them." -ForegroundColor Yellow
        exit 0
    }

    # Never swap source files underneath the currently running local hearing service.
    # Also refuse updates for custom-port SoundPilot processes. If process inspection
    # fails, ErrorAction Stop exits without fetching or changing source files.
    $soundPilotProcesses = @(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object {
        $_.Name -match '^(python|pythonw|py)(\.exe)?$' -and
        $_.CommandLine -match '(?i)(-m\s+hearing\.service|launcher\.py|desktop\.py)'
    })
    if ($soundPilotProcesses.Count -gt 0) {
        Write-Host "SoundPilot: A backend/launcher is running (possibly on a custom port). Stop it before updating." -ForegroundColor Yellow
        exit 0
    }

    $listening = Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue
    if ($listening) {
        Write-Host "SoundPilot: Backend is running on port 8765. Stop it before updating." -ForegroundColor Yellow
        exit 0
    }

    $upstream = (& git rev-parse --abbrev-ref --symbolic-full-name '@{upstream}' 2>$null)
    if ($LASTEXITCODE -ne 0 -or -not $upstream) {
        Write-Host "SoundPilot: No upstream set for '$branch'. Skipping update." -ForegroundColor Yellow
        exit 0
    }
    $upstream = ($upstream | Select-Object -First 1).Trim()
    if (-not $upstream.StartsWith("origin/")) {
        Write-Host "SoundPilot: Upstream is '$upstream', not origin. Skipping update." -ForegroundColor Yellow
        exit 0
    }

    Write-Host "SoundPilot: Checking GitHub for updates to $branch ($upstream) ..."
    & git fetch origin
    if ($LASTEXITCODE -ne 0) { throw "GitHub fetch failed. No merge attempted." }

    $behind = [int](& git rev-list --count "HEAD..$upstream")
    if ($LASTEXITCODE -ne 0) { throw "Could not compare with upstream." }
    $ahead = [int](& git rev-list --count "$upstream..HEAD")
    if ($LASTEXITCODE -ne 0) { throw "Could not compare local commits." }

    if ($ahead -gt 0 -and $behind -gt 0) {
        Write-Host "SoundPilot: Local and remote histories diverged. Skipping update; review in Git." -ForegroundColor Yellow
        exit 0
    }
    if ($behind -eq 0) {
        Write-Host "SoundPilot: Already up to date on '$branch'." -ForegroundColor Green
        exit 0
    }

    & git merge --ff-only $upstream
    if ($LASTEXITCODE -ne 0) { throw "Fast-forward not possible. Existing files preserved." }
    Write-Host "SoundPilot: Updated '$branch' safely. Restart Python backend if needed, then refresh Live Server." -ForegroundColor Green
}
catch {
    Write-Host "SoundPilot update stopped: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
