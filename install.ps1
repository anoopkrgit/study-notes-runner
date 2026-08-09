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

# NOT 'Stop': this script deliberately probes commands that are expected to
# fail (e.g. `py -3.13` when only 3.12 is installed writes "No suitable Python
# runtime found" to stderr). Under 'Stop', PowerShell turns that native stderr
# into a *terminating* error and aborts the whole script. We check exit codes /
# return values explicitly instead, so 'Continue' is correct here.
$ErrorActionPreference = 'Continue'

$RepoUrl = 'git+https://github.com/anoopkrgit/study-notes-runner.git'

function Log($msg) { Write-Host "==> $msg" }
function Err($msg) { Write-Host "ERROR: $msg" -ForegroundColor Red }

function Test-Cmd($name) {
    return [bool](Get-Command $name -ErrorAction SilentlyContinue)
}

# Append a directory to the persistent *user* PATH (and this session's PATH) if
# it isn't already there. Used because winget-installed tools like soffice and
# pdftoppm often aren't registered on PATH, and pip --user drops console
# scripts in a dir that isn't on PATH by default either.
function Add-ToUserPath($dir) {
    if (-not $dir -or -not (Test-Path $dir)) { return }
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (-not $userPath) { $userPath = '' }
    $parts = $userPath -split ';' | Where-Object { $_ -ne '' }
    if ($parts -contains $dir) { return }
    $new = ($userPath.TrimEnd(';') + ';' + $dir).TrimStart(';')
    [Environment]::SetEnvironmentVariable('Path', $new, 'User')
    $env:Path = $env:Path.TrimEnd(';') + ';' + $dir
    Log "Added to PATH: $dir"
}

# Find a tool's install dir on disk (for tools that install but don't register
# on PATH). Returns the containing directory of the first matching exe, or $null.
function Find-ExeDir($globs) {
    foreach ($g in $globs) {
        $hit = Get-ChildItem -Path $g -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($hit) { return $hit.DirectoryName }
    }
    return $null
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

# True if `<exe> -c ...` reports a Python >= 3.10. Any stderr/non-zero from a
# missing runtime is swallowed (2>$null) and reported via $LASTEXITCODE.
function Test-Python310($exe, $prefixArgs) {
    & $exe @prefixArgs -c 'import sys; sys.exit(0 if sys.version_info[:2] >= (3, 10) else 1)' 2>$null
    return ($LASTEXITCODE -eq 0)
}

# Returns the full path to a Python 3.10+ executable (sys.executable), or $null.
# Returning the real exe path -- not "py -3.12" -- keeps it directly usable as
# both `pipx --python <path>` and `& <path> -m pip ...` with no arg parsing.
function Find-Python {
    # The py launcher is the most reliable way to pick a specific version.
    if (Test-Cmd 'py') {
        foreach ($v in @('3.13', '3.12', '3.11', '3.10')) {
            if (Test-Python310 'py' @("-$v")) {
                $exe = (& py "-$v" -c 'import sys; print(sys.executable)' 2>$null | Select-Object -Last 1)
                if ($exe) { return $exe.Trim() }
            }
        }
    }
    foreach ($name in @('python', 'python3')) {
        if (Test-Cmd $name) {
            if (Test-Python310 $name @()) {
                $exe = (& $name -c 'import sys; print(sys.executable)' 2>$null | Select-Object -Last 1)
                if ($exe) { return $exe.Trim() }
            }
        }
    }
    return $null
}

# Fallback for right after a winget install, when the new python.exe exists on
# disk but PATH hasn't refreshed in this process. Scans the default install
# roots directly. winget's Python.Python.3.x installs per-user under
# %LOCALAPPDATA%\Programs\Python by default.
function Find-PythonInStandardPaths {
    $roots = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Python'),
        'C:\Program Files\Python',
        'C:\Program Files'
    )
    foreach ($root in $roots) {
        if (-not (Test-Path $root)) { continue }
        $found = Get-ChildItem -Path $root -Filter 'python.exe' -Recurse -Depth 2 -ErrorAction SilentlyContinue
        foreach ($c in $found) {
            if (Test-Python310 $c.FullName @()) { return $c.FullName }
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

# Best-effort install of the runtime tools the pipeline shells out to. Unlike
# git/Python these aren't needed for `pip install` itself, so problems here
# only warn. Verification is by PRESENCE, not winget's exit code: winget
# returns non-zero when a package is already installed with no upgrade
# available, which is not a failure. soffice/pdftoppm frequently install
# without landing on PATH, so we locate them on disk and add their dirs.
function Ensure-Tools {
    $tools = @(
        @{ Cmd = 'claude';   Id = 'Anthropic.ClaudeCode';               Label = 'Claude Code CLI'; Globs = @() },
        @{ Cmd = 'pdftoppm'; Id = 'oschwartz10612.Poppler';            Label = 'Poppler';
           Globs = @("$env:LOCALAPPDATA\Microsoft\WinGet\Packages\oschwartz10612.Poppler_*\poppler-*\Library\bin\pdftoppm.exe") },
        @{ Cmd = 'soffice';  Id = 'TheDocumentFoundation.LibreOffice'; Label = 'LibreOffice';
           Globs = @('C:\Program Files\LibreOffice\program\soffice.exe',
                     'C:\Program Files (x86)\LibreOffice\program\soffice.exe') },
        @{ Cmd = 'node';     Id = 'OpenJS.NodeJS.LTS';                  Label = 'Node.js';
           Globs = @('C:\Program Files\nodejs\node.exe') }
    )
    foreach ($t in $tools) {
        if (Test-Cmd $t.Cmd) { Log "$($t.Label) found: $((Get-Command $t.Cmd).Source)"; continue }
        Log "$($t.Label) not found; attempting install via winget..."
        Install-WithWinget $t.Id | Out-Null   # ignore exit code; verify by presence below
        if (Test-Cmd $t.Cmd) { Log "$($t.Label) installed."; continue }
        # Installed (or already present) but not on PATH: locate it and add its dir.
        $dir = Find-ExeDir $t.Globs
        if ($dir) {
            Add-ToUserPath $dir
            Log "$($t.Label) ready."
        } else {
            Err "Could not locate $($t.Label) after install. Install it manually before a real run."
        }
    }
}

function Ensure-Python {
    $py = Find-Python
    if ($py) { Log "Python found: $py"; return $py }
    Log 'No Python 3.10+ found; attempting install via winget...'
    if (Install-WithWinget 'Python.Python.3.12') {
        # PATH isn't refreshed in this process, so also probe the standard
        # install locations directly -- lets this same run continue without a
        # terminal restart.
        $py = Find-Python
        if (-not $py) { $py = Find-PythonInStandardPaths }
        if ($py) { Log "Python installed: $py"; return $py }
        Err 'Python was installed but could not be located in this session. Open a NEW terminal and re-run this script.'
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

Ensure-Tools

# The generator builds the actual .docx with the Node 'docx' package (global).
# Resolve npm even if Node was just installed and isn't on PATH in this session.
$npmPath = $null
$npmCmd = Get-Command npm -ErrorAction SilentlyContinue
if ($npmCmd) { $npmPath = $npmCmd.Source }
elseif (Test-Path 'C:\Program Files\nodejs\npm.cmd') { $npmPath = 'C:\Program Files\nodejs\npm.cmd' }
if ($npmPath) {
    Log "Ensuring the Node 'docx' package (global)..."
    & $npmPath install -g docx | Out-Host
} else {
    Err "npm not found; open a NEW terminal after this finishes and run: npm install -g docx"
}

if (Test-Cmd 'pipx') {
    Log 'Installing with pipx (recommended -- isolated from other Python projects)...'
    pipx install --python "$PythonBin" $RepoUrl
    $installExit = $LASTEXITCODE
    if ($installExit -eq 0) { pipx ensurepath | Out-Host }
} else {
    Log 'pipx not found; bootstrapping it so the install stays isolated...'
    # Invoke pipx as a module (python -m pipx), not the `pipx` command: it was
    # just installed into the user Scripts dir, which isn't on this session's
    # PATH yet.
    & "$PythonBin" -m pip install --user pipx | Out-Host
    $installExit = $LASTEXITCODE
    if ($installExit -eq 0) {
        & "$PythonBin" -m pipx install --python "$PythonBin" $RepoUrl | Out-Host
        $installExit = $LASTEXITCODE
    }
    if ($installExit -eq 0) {
        & "$PythonBin" -m pipx ensurepath | Out-Host
        # pipx installs console scripts into its bin dir (~\.local\bin by default
        # on Windows); add it so the command is callable in this session too.
        $pipxBin = (& "$PythonBin" -m pipx environment --value PIPX_BIN_DIR 2>$null | Select-Object -Last 1)
        if (-not $pipxBin) { $pipxBin = (Join-Path $env:USERPROFILE '.local\bin') }
        Add-ToUserPath $pipxBin.Trim()
    } else {
        Err 'Could not bootstrap pipx; falling back to a plain pip --user install.'
        & "$PythonBin" -m pip install --user $RepoUrl
        $installExit = $LASTEXITCODE
        if ($installExit -eq 0) {
            # pip --user drops study-notes-runner.exe in the user Scripts dir,
            # which isn't on PATH by default -- add it so the command is callable.
            $scripts = (& "$PythonBin" -c "import sysconfig; print(sysconfig.get_path('scripts','nt_user'))" 2>$null | Select-Object -Last 1)
            if ($scripts) { Add-ToUserPath $scripts.Trim() }
        }
    }
}

if ($installExit -ne 0) {
    Err '============================================================'
    Err "INSTALL FAILED (exit $installExit): the package did not install."
    Err 'Setup did NOT complete -- see the output above for the cause.'
    Err '============================================================'
    exit 1
}

# FAIL-LOUD verify: pip can exit 0 yet leave a broken 'UNKNOWN 0.0.0' build with
# NO console script, so exit code alone is not trusted. Locate the command and
# actually run it (--help exits 0 without needing claude/auth). Never print a
# success line unless study-notes-runner really exists and runs.
function Find-SnrExe {
    $c = Get-Command study-notes-runner -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    $dirs = @(
        (& "$PythonBin" -m pipx environment --value PIPX_BIN_DIR 2>$null | Select-Object -Last 1),
        (& "$PythonBin" -c "import sysconfig; print(sysconfig.get_path('scripts','nt_user'))" 2>$null | Select-Object -Last 1),
        (Join-Path $env:USERPROFILE '.local\bin')
    )
    foreach ($d in $dirs) {
        if ($d) {
            $p = Join-Path ($d.ToString().Trim()) 'study-notes-runner.exe'
            if (Test-Path $p) { return $p }
        }
    }
    return $null
}

$snr = Find-SnrExe
if (-not $snr) {
    Err '============================================================'
    Err "INSTALL FAILED: 'study-notes-runner' was not created (a broken build)."
    Err 'Setup did NOT complete -- see the output above for the cause.'
    Err '============================================================'
    exit 1
}
& $snr --help *> $null
if ($LASTEXITCODE -ne 0) {
    Err '============================================================'
    Err "INSTALL FAILED: study-notes-runner is at $snr but does not run."
    Err 'Setup did NOT complete -- see the output above for the cause.'
    Err '============================================================'
    exit 1
}

Log "SUCCESS: study-notes-runner installed and verified: $snr"
Log 'Open a NEW terminal (so the updated PATH takes effect), then:'
Log '  claude login                 # if not already authenticated'
Log '  study-notes-runner --dry-run # verify, then run for real with --target-dir'
