# One-click GitHub uploader for the Standard and Pro editions.
# ASCII-only on purpose: Windows PowerShell 5.1 may mis-decode non-ASCII scripts.
# Run by double-clicking "upload_github.bat", or:
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\upload_github.ps1

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $MyInvocation.MyCommand.Definition
Set-Location $root
Write-Host "==> Project root: $root"

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "ERROR: git was not found in PATH. Install Git for Windows first." -ForegroundColor Red
    exit 1
}

function Push-WithRetry {
    param([string]$Label, [string]$Branch)
    for ($i = 1; $i -le 3; $i++) {
        Write-Host ("{0}: push attempt {1}/3 ..." -f $Label, $i)
        # Show git output on the console but keep it out of the function's
        # return stream so only the boolean is assigned by the caller.
        git push -u origin $Branch 2>&1 | Out-Host
        if ($LASTEXITCODE -eq 0) { return $true }
        Start-Sleep -Seconds 5
    }
    return $false
}

# Make sure a repo has a committer identity. The Pro repo is a fresh init and
# does not inherit the Standard repo's local config, so we reuse it here.
function Ensure-GitIdentity {
    param([string]$RepoDir, [string]$FallbackDir)
    $name = git -C $RepoDir config user.name 2>$null
    $email = git -C $RepoDir config user.email 2>$null
    # A fresh sibling repo cannot see the Standard repo's local config, so
    # fall back to it before checking global config.
    if (-not $name -and $FallbackDir) { $name = git -C $FallbackDir config user.name 2>$null }
    if (-not $email -and $FallbackDir) { $email = git -C $FallbackDir config user.email 2>$null }
    if (-not $name) { $name = git config --global user.name 2>$null }
    if (-not $email) { $email = git config --global user.email 2>$null }
    if (-not $name) { $name = "html-web-bit" }
    if (-not $email) { $email = "html-web-bit@users.noreply.github.com" }
    git -C $RepoDir config user.name $name
    git -C $RepoDir config user.email $email
    Write-Host ("Git identity [{0}]: {1} <{2}>" -f $RepoDir, $name, $email)
}

function Sync-ProFiles {
    param([string]$SrcRoot, [string]$Dst)

    # Keep the existing .git so repeated runs do not create unrelated history.
    if (Test-Path $Dst) {
        Get-ChildItem $Dst -Force | Where-Object { $_.Name -ne '.git' } |
            Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
    } else {
        New-Item -ItemType Directory -Path $Dst | Out-Null
    }

    $copyFiles = @(
        'exe_packer_pro.py',
        'exe_packer.py',
        'packer_core.py',
        'run_pro.bat',
        'requirements.txt',
        'gitignore_pro.txt'
    )
    foreach ($f in $copyFiles) {
        $src = Join-Path $SrcRoot $f
        if (Test-Path $src) {
            Copy-Item $src $Dst -Force
        } else {
            Write-Host "skip missing file: $f"
        }
    }

    # All markdown docs (Chinese filenames are matched by wildcard).
    Get-ChildItem -Path $SrcRoot -File -Filter *.md | ForEach-Object {
        Copy-Item $_.FullName $Dst -Force
    }

    foreach ($d in @('tools', 'assets')) {
        $src = Join-Path $SrcRoot $d
        if (Test-Path $src) {
            Copy-Item $src $Dst -Recurse -Force
        }
    }

    # Tests: only text sources; screenshots and temp diagnostics are excluded.
    $testDst = Join-Path $Dst "tests"
    New-Item -ItemType Directory -Path $testDst -Force | Out-Null
    $testSrc = Join-Path $SrcRoot "tests"
    if (Test-Path $testSrc) {
        # Exclude temporary diagnostics (_*.py) and any non-source files.
        Get-ChildItem $testSrc -File | Where-Object {
            $_.Extension -in '.py', '.ps1' -and $_.Name -notlike '_*'
        } | ForEach-Object {
            Copy-Item $_.FullName $testDst -Force
        }
    }

    Move-Item (Join-Path $Dst "gitignore_pro.txt") (Join-Path $Dst ".gitignore") -Force
}

# Merge the remote branch when rebase conflicts (e.g. unrelated histories).
# -X ours resolves every conflict in favor of the latest local files while
# still keeping the remote history and producing a fast-forwardable merge.
function Merge-RemoteOrAbort {
    param([string]$RemoteBranch)
    git rebase $RemoteBranch 2>&1 | Out-Host
    if ($LASTEXITCODE -eq 0) { return $true }

    Write-Host "Rebase conflict; aborting and trying merge -X ours..." -ForegroundColor Yellow
    git rebase --abort 2>&1 | Out-Host
    git merge $RemoteBranch --allow-unrelated-histories -X ours -m "Merge remote history; keep latest local files" 2>&1 | Out-Host
    if ($LASTEXITCODE -eq 0) { return $true }

    Write-Host "Merge also failed; aborting. No push will be attempted." -ForegroundColor Red
    git merge --abort 2>&1 | Out-Host
    return $false
}

# ---------------------------------------------------------------------------
# 1) Standard edition -> html-web-bit/python-exe-packer
# ---------------------------------------------------------------------------
Write-Host ""
Write-Host "=== [1/2] Standard edition: python-exe-packer ===" -ForegroundColor Cyan

if (-not (Test-Path ".git")) {
    Write-Host "No .git found, initializing..."
    git init
}
Ensure-GitIdentity $root

$origin = git remote get-url origin 2>$null
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($origin)) {
    git remote remove origin 2>$null
    git remote add origin https://github.com/html-web-bit/python-exe-packer.git
} else {
    Write-Host "origin = $origin"
}

# Fetch first so we can detect remote history. We do NOT overwrite the local
# .gitignore with the remote one: the local copy may contain newer rules
# (e.g. test result logs). Only restore it from the remote when it is missing.
git fetch origin
if ($LASTEXITCODE -eq 0) {
    git rev-parse --verify origin/main 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0 -and -not (Test-Path ".gitignore")) {
        git checkout origin/main -- .gitignore 2>$null
    }
}

if (Test-Path ".gitignore") {
    $existing = Get-Content ".gitignore" -Raw -ErrorAction SilentlyContinue
    if ($existing -notmatch 'exe_packer_pro\.py') {
        $proBlock = @"

# Pro edition lives in a separate repository (python-exe-packer-pro)
exe_packer_pro.py
run_pro.bat
requirements.txt
gitignore_pro.txt
_pro_publish/
"@
        Add-Content -Path ".gitignore" -Value $proBlock -Encoding Ascii
    }
    if ($existing -notmatch 'unit_test_result\.txt') {
        $logBlock = @"

# Test run logs generated by run_*_tests.bat
unit_test_result.txt
integration_test_result.txt
"@
        Add-Content -Path ".gitignore" -Value $logBlock -Encoding Ascii
    }
}

git add -A
$staged = git status --porcelain
if ($staged) {
    git commit -m "feat: UAC admin run, stop button, multi-select scripts, one shared icon, foreground console, bilingual UI, dark mode, icon conversion fix"
} else {
    Write-Host "No changes to commit (standard)."
}

git branch -M main

$standardReady = $true
git fetch origin
if ($LASTEXITCODE -eq 0) {
    git rev-parse --verify origin/main 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) {
        $standardReady = Merge-RemoteOrAbort "origin/main"
    }
}

$standardOk = $false
if ($standardReady) {
    $standardOk = Push-WithRetry "Standard" "main"
}
if (-not $standardOk) {
    Write-Host "WARN: standard push failed (network/auth/conflict). Local commit is saved; re-run this script later." -ForegroundColor Yellow
}

# ---------------------------------------------------------------------------
# 2) Pro edition -> html-web-bit/python-exe-packer-pro (separate repo)
# ---------------------------------------------------------------------------
Write-Host ""
Write-Host "=== [2/2] Pro edition: python-exe-packer-pro ===" -ForegroundColor Cyan

$pro = Join-Path $root "_pro_publish"
Sync-ProFiles -SrcRoot $root -Dst $pro

Set-Location $pro
if (-not (Test-Path ".git")) { git init }
Ensure-GitIdentity $pro $root
git branch -M main
git remote remove origin 2>$null
git remote add origin https://github.com/html-web-bit/python-exe-packer-pro.git

$proReady = $true
git fetch origin
if ($LASTEXITCODE -eq 0) {
    git rev-parse --verify origin/main 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) {
        $proReady = Merge-RemoteOrAbort "origin/main"
    }
}

git add -A
$stagedPro = git status --porcelain
if ($stagedPro) {
    git commit -m "feat: Pro edition with 12 advanced features (batch report, retry, name cleanup, per-script dirs, config memory, drag-drop, preflight, version info, dependency analysis, add-data/hidden-import/excludes, UPX, post-build actions)"
} else {
    Write-Host "No changes to commit (pro)."
}

$proOk = $false
if ($proReady) {
    $proOk = Push-WithRetry "Pro" "main"
}
if (-not $proOk) {
    Write-Host "WARN: pro push failed (network/auth/conflict). Local commit is saved in _pro_publish; re-run later." -ForegroundColor Yellow
}

Set-Location $root

Write-Host ""
Write-Host "==== SUMMARY ====" -ForegroundColor Green
Write-Host ("Standard pushed: {0}" -f $standardOk)
Write-Host ("Pro pushed:      {0}" -f $proOk)
Write-Host "If a login window appeared, choose the html-web-bit account."
Write-Host "Repos:"
Write-Host "  https://github.com/html-web-bit/python-exe-packer"
Write-Host "  https://github.com/html-web-bit/python-exe-packer-pro"
