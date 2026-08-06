# install.ps1 -- personal-install script for study-notes-runner on NATIVE
# Windows (the PowerShell mirror of install.sh; use install.sh under
# WSL/Linux/macOS instead).
#
# Same contract as install.sh: git and Python 3.10+ have to exist BEFORE
# `pip install` runs -- pip needs git to resolve study-notes-automation's
# git+https dependency, and cli.py/core.py use 3.10-only type hints that
# fail to import on anything older. So this installs both first (via winget,
# no admin/sudo needed), then installs the package itself.
#
# Run it with:
#   powershell -ExecutionPolicy Bypass -File .\install.ps1
# or one-shot from the web:
#   iwr -useb https://raw.githubusercontent.com/anoopkrgit/study-notes-runner/main/install.ps1 | iex

$ErrorActionPreference = 'Stop'

$RepoUrl = 'git+https://github.com/anoopkrgit/study-notes-runner.git'

function Log($msg) { Write-Host "==> $msg" }
function Err($msg) { Write-Host "ERROR: $msg" -ForegroundColor Red }

function Test-Cmd($name) {
    return [bool](Get-Command $name -ErrorAction SilentlyContinue)
}

function Install-WithWinget($id) {
    if (-not (Test-Cmd 'winget')) { return $false }
    # Pipe to Out-Host so winget's progress shows on screen but does NOT get
    # captured into this function's return value (in PowerShell an external
    # command's stdout joins the pipeline; without this the function would
    # return that text array instead of the boolean below).
    winget install -e --id $id --accept-source-agreements --accept-package-agreements | Out-Host
    return ($LASTEXITCODE -eq 0)
}

# Returns the full path to a Python 3.10+ executable (sys.executable), or $null.
# Returning the real exe path -- not "py -3.12" -- keeps it directly usable as
# both `pipx --python <path>` and `& <path> -m pip ...` with no arg parsing.
function Find-Python {
    # The py launcher is the most reliable way to pick a specific version.
    if (Test-Cmd 'py') {
        foreach ($v in @('3.13', '3.12', '3.11', '3.10')) {
            & py "-$v" -c 'import sys' 2>$null
            if ($LASTEXITCODE -eq 0) {
                $exe = (& py "-$v" -c 'import sys; print(sys.executable)').Trim()
                if ($exe) { return $exe }
            }
        }
    }
    foreach ($name in @('python', 'python3')) {
        if (Test-Cmd $name) {
            & $name -c 'import sys; sys.exit(0 if sys.version_info[:2] >= (3, 10) else 1)' 2>$null
            if ($LASTEXITCODE -eq 0) {
                $exe = (& $name -c 'import sys; print(sys.executable)').Trim()
                if ($exe) { return $exe }
            }
        }
    }
    return $null
}

function Ensure-Git {
    if (Test-Cmd 'git') { Log "git found: $((Get-Command git).Source)"; return $true }
    Log 'git not found; attempting install via winget...'
    if (Install-WithWinget 'Git.Git') {
        # winget updates the *machine* PATH, but not this already-running
        # process -- so git may not be callable until a new terminal opens.
        if (Test-Cmd 'git') { Log 'git installed.'; return $true }
        Err 'git was installed but is not on PATH in this session. Open a NEW terminal and re-run this script.'
        return $false
    }
    Err 'Could not install git automatically. Install it manually, then re-run this script:'
    Err '  winget install -e --id Git.Git'
    Err '  (or download from https://git-scm.com/download/win)'
    return $false
}

function Ensure-Python {
    $py = Find-Python
    if ($py) { Log "Python found: $py"; return $py }
    Log 'No Python 3.10+ found; attempting install via winget...'
    if (Install-WithWinget 'Python.Python.3.12') {
        $py = Find-Python
        if ($py) { Log "Python installed: $py"; return $py }
        Err 'Python was installed but is not on PATH in this session. Open a NEW terminal and re-run this script.'
        return $null
    }
    Err 'Could not install Python 3.10+ automatically. Install it manually, then re-run this script:'
    Err '  winget install -e --id Python.Python.3.12'
    Err '  (or download from https://www.python.org/downloads/windows/)'
    return $null
}

if (-not (Ensure-Git)) { exit 1 }

$PythonBin = Ensure-Python
if (-not $PythonBin) { exit 1 }

if (Test-Cmd 'pipx') {
    Log 'Installing with pipx (recommended -- isolated from other Python projects)...'
    pipx install --python "$PythonBin" $RepoUrl
} else {
    Log 'pipx not found; installing with pip --user instead.'
    Log "(Recommended: '& `"$PythonBin`" -m pip install --user pipx; pipx ensurepath', then re-run this script.)"
    & "$PythonBin" -m pip install --user $RepoUrl
}

Log 'Done. Verify with: study-notes-runner --dry-run'
Log 'You also need LibreOffice (soffice) and Poppler (pdftoppm) on PATH for diagram/PDF steps -- see study-notes-automation setup-guide.md.'
