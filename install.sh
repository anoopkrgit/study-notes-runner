#!/usr/bin/env bash
# install.sh -- personal-install script for study-notes-runner (WSL/Linux/macOS
# only; see README.md's Requirements section for why).
#
# git and Python 3.10+ have to exist BEFORE `pip install` runs -- pip needs
# git to resolve study-notes-automation's git+https dependency, and cli.py/
# core.py use 3.10-only type hints that fail to import on anything older.
# Fixing either after the fact, inside the already-installed package, isn't
# possible (see src/study_notes_runner/_preflight.py's docstring for why the
# Python case specifically can only be detected-and-guided post-install,
# not repaired). So this script auto-installs both first, then installs the
# package itself and the mandatory claude CLI.
#
# FAIL-LOUD CONTRACT: this script never prints a success line unless the
# `study-notes-runner` command actually exists AND runs. Any step that cannot
# complete the setup exits non-zero with a visible ERROR banner -- it must not
# "say Done" over a broken install (past runs did exactly that when pip
# silently produced an 'UNKNOWN 0.0.0' build with no console script).
set -euo pipefail

REPO_URL="git+https://github.com/anoopkrgit/study-notes-runner.git"

log() { echo "==> $*"; }
err() { echo "ERROR: $*" >&2; }
note() { echo "NOTE: $*"; }

# Loud failure banner for ANY unguarded error (set -e). STAGE is updated as the
# script progresses so the message says what was happening when it broke.
STAGE="starting up"
on_error() {
    local ec=$?
    err "============================================================"
    err "INSTALL FAILED while ${STAGE} (exit ${ec})."
    err "Setup did NOT complete -- see the error output above for the cause."
    err "============================================================"
    exit "$ec"
}
trap on_error ERR

OS="$(uname -s)"

pkg_install() {
    # pkg_install <apt-get-pkg> <dnf-pkg> <brew-pkg> [pacman-pkg]
    # pacman-pkg defaults to the apt name; pass it explicitly when Arch names
    # the package differently (e.g. pipx -> python-pipx).
    local pac="${4:-$1}"
    if command -v apt-get >/dev/null 2>&1; then
        sudo apt-get update && sudo apt-get install -y "$1"
    elif command -v dnf >/dev/null 2>&1; then
        sudo dnf install -y "$2"
    elif command -v pacman >/dev/null 2>&1; then
        sudo pacman -Sy --noconfirm "$pac"
    elif command -v brew >/dev/null 2>&1; then
        brew install "$3"
    else
        return 1
    fi
}

ensure_git() {
    if command -v git >/dev/null 2>&1; then
        log "git found: $(command -v git)"
        return 0
    fi
    log "git not found; attempting install..."
    if pkg_install git git git; then
        command -v git >/dev/null 2>&1 && { log "git installed."; return 0; }
    fi
    err "Could not install git automatically. Install it manually, then re-run this script:"
    err "  sudo apt-get install -y git   (Debian/Ubuntu)"
    err "  sudo dnf install -y git       (Fedora)"
    err "  brew install git              (macOS)"
    return 1
}

ensure_python() {
    for candidate in python3.13 python3.12 python3.11 python3.10; do
        if command -v "$candidate" >/dev/null 2>&1; then
            PYTHON_BIN="$candidate"
            log "Python found: $(command -v "$candidate") ($("$candidate" --version))"
            return 0
        fi
    done
    log "No Python 3.10+ found; attempting install..."
    if pkg_install python3.10 python3.10 python@3.10; then
        for candidate in python3.10 python3; do
            if command -v "$candidate" >/dev/null 2>&1 && \
               "$candidate" -c 'import sys; sys.exit(0 if sys.version_info[:2] >= (3, 10) else 1)'; then
                PYTHON_BIN="$candidate"
                log "Python installed: $(command -v "$candidate")"
                return 0
            fi
        done
    fi
    err "Could not install Python 3.10+ automatically. Install it manually, then re-run this script:"
    err "  sudo apt-get install -y python3.10   (Debian/Ubuntu -- add the deadsnakes PPA first on older releases)"
    err "  sudo dnf install -y python3.10       (Fedora)"
    err "  brew install python@3.10             (macOS)"
    return 1
}

if [ "$OS" = "Darwin" ]; then
    : # supported
elif [ "$OS" = "Linux" ]; then
    : # supported (includes WSL)
else
    err "Unsupported OS: $OS. study-notes-runner requires WSL, Linux, or macOS."
    exit 1
fi

ensure_git || exit 1
ensure_python || exit 1

warn_if_not_on_path() {
    # A freshly-installed console script may live in a bin dir that isn't on the
    # CURRENT shell's PATH (pipx ensurepath / pip --user only edit the rc file,
    # which takes effect in NEW shells). This is a normal last step of a fresh
    # install, NOT a failure -- the package is installed and the rc file is
    # already updated; the current shell just needs to pick that up. So this is
    # printed as a NOTE (stdout), never an ERROR.
    local dir="$1"
    case ":${PATH}:" in
        *":${dir}:"*) return 0 ;;
    esac
    note "'${dir}' isn't on THIS shell's PATH yet -- that's the normal last step"
    note "of a fresh install, not an error. To refresh PATH before running"
    note "'study-notes-runner', do either one:"
    note "  * open a new terminal window, or"
    note "  * just run:  bash"
}

# Print the path to the installed study-notes-runner executable, or return 1.
# Checks PATH first, then the bin dirs pipx / pip --user drop scripts into.
find_snr_exe() {
    hash -r 2>/dev/null || true
    local c d
    c="$(command -v study-notes-runner 2>/dev/null || true)"
    if [ -n "$c" ]; then printf '%s\n' "$c"; return 0; fi
    for d in "${PIPX_BIN_DIR:-}" "$HOME/.local/bin" \
             "$("$PYTHON_BIN" -c 'import site,os;print(os.path.join(site.getuserbase(),"bin"))' 2>/dev/null || true)"; do
        if [ -n "$d" ] && [ -x "$d/study-notes-runner" ]; then
            printf '%s\n' "$d/study-notes-runner"; return 0
        fi
    done
    return 1
}

# The real success test: the command EXISTS and RUNS. `--help` exercises the
# whole import chain (click, rich, study-notes-automation) and exits 0 without
# needing claude/auth -- so it catches both a missing console script (the
# UNKNOWN-0.0.0 build) and unimportable dependencies. Exit code from pip alone
# is NOT trusted, because that is exactly what said "Done" over a broken build.
SNR_EXE=""
verify_runs() {
    local exe
    exe="$(find_snr_exe)" || return 1
    "$exe" --help >/dev/null 2>&1 || return 1
    SNR_EXE="$exe"
    return 0
}

# pip --user install with escalating retries for the failure modes seen on
# corporate/Ubuntu machines, RE-VERIFYING after each attempt:
#   * Ubuntu's patched pip leaks old system setuptools (e.g. 59.x) into the
#     isolated build env, ignoring pyproject's 'requires = setuptools>=68' and
#     producing an 'UNKNOWN 0.0.0' wheel with NO console script. Fixed by
#     upgrading setuptools/wheel --user and building with --no-build-isolation.
#   * PEP 668 ('externally-managed-environment') blocks --user on newer distros
#     -> retry with --break-system-packages.
#   * A private index (e.g. Artifactory) may not mirror every dependency
#     -> add public PyPI as an extra index.
pip_user_install() {
    local pip=("$PYTHON_BIN" -m pip install --user)
    local hard=(--no-build-isolation --extra-index-url https://pypi.org/simple)

    # Make a modern build backend available for the --no-build-isolation retries.
    "${pip[@]}" --upgrade setuptools wheel >/dev/null 2>&1 \
        || "${pip[@]}" --break-system-packages --upgrade setuptools wheel >/dev/null 2>&1 \
        || true

    "${pip[@]}" "$REPO_URL" && verify_runs && return 0
    err "First pip attempt produced no working command; retrying with a modern build + public PyPI..."
    "${pip[@]}" "${hard[@]}" "$REPO_URL" && verify_runs && return 0
    err "Retrying through PEP 668 (--break-system-packages)..."
    "${pip[@]}" --break-system-packages "${hard[@]}" "$REPO_URL" && verify_runs && return 0
    return 1
}

# ensure_pipx: get a usable pipx, preferring the DISTRO package (apt/dnf/pacman/
# brew) -- it pulls in the venv/pip pieces a fresh machine lacks and sidesteps
# PEP 668, unlike 'pip install --user pipx'. Sets PIPX_CMD on success.
PIPX_CMD=""
ensure_pipx() {
    if command -v pipx >/dev/null 2>&1; then PIPX_CMD="pipx"; return 0; fi
    log "pipx not found; trying to install it (distro package preferred)..."
    if pkg_install pipx pipx pipx python-pipx; then
        if command -v pipx >/dev/null 2>&1; then PIPX_CMD="pipx"; return 0; fi
        if "$PYTHON_BIN" -m pipx --version >/dev/null 2>&1; then PIPX_CMD="$PYTHON_BIN -m pipx"; return 0; fi
    fi
    # Fallback: bootstrap via pip (for hosts without a distro pipx). On apt, make
    # sure the pip + venv modules exist first -- stock Ubuntu omits both.
    if command -v apt-get >/dev/null 2>&1; then
        "$PYTHON_BIN" -m pip --version >/dev/null 2>&1 || sudo apt-get install -y python3-pip  || true
        "$PYTHON_BIN" -m venv --help   >/dev/null 2>&1 || sudo apt-get install -y python3-venv || true
    fi
    if "$PYTHON_BIN" -m pip install --user pipx >/dev/null 2>&1 \
       || "$PYTHON_BIN" -m pip install --user --break-system-packages pipx >/dev/null 2>&1; then
        "$PYTHON_BIN" -m pipx --version >/dev/null 2>&1 && { PIPX_CMD="$PYTHON_BIN -m pipx"; return 0; }
    fi
    return 1
}

# ensure_claude: the claude CLI is MANDATORY -- study-notes-runner exits at
# startup without it, and the app cannot self-install it on Linux/macOS (its
# only package-manager entry is winget). Returns 1 if it still isn't runnable,
# which the caller treats as a fatal, setup-incomplete error.
ensure_claude() {
    if command -v claude >/dev/null 2>&1 && claude --version >/dev/null 2>&1; then
        log "claude CLI found: $(command -v claude)"
        return 0
    fi
    log "claude CLI not found; installing it (required to run study-notes-runner)..."
    if curl -fsSL https://claude.ai/install.sh | bash; then
        hash -r 2>/dev/null || true
        command -v claude >/dev/null 2>&1 && { log "claude CLI installed."; return 0; }
        [ -x "$HOME/.local/bin/claude" ] && { warn_if_not_on_path "$HOME/.local/bin"; return 0; }
    fi
    if command -v npm >/dev/null 2>&1 && npm install -g @anthropic-ai/claude-code; then
        hash -r 2>/dev/null || true
        command -v claude >/dev/null 2>&1 && { log "claude CLI installed via npm."; return 0; }
    fi
    return 1
}

# --- install the package ------------------------------------------------------
STAGE="installing study-notes-runner"
install_ok=false

# Path A: pipx (isolated build with its own modern backend -- sidesteps the
# system-setuptools UNKNOWN-0.0.0 trap entirely).
if ensure_pipx; then
    log "Installing with pipx ($PIPX_CMD)..."
    if $PIPX_CMD install --python "$PYTHON_BIN" "$REPO_URL"; then
        $PIPX_CMD ensurepath >/dev/null 2>&1 || true
        PIPX_BIN_DIR="$($PIPX_CMD environment --value PIPX_BIN_DIR 2>/dev/null || true)"
        if verify_runs; then install_ok=true; fi
    fi
fi

# Path B: pip --user with escalating retries.
if [ "$install_ok" != true ]; then
    log "Falling back to pip --user..."
    if pip_user_install; then install_ok=true; fi
fi

if [ "$install_ok" != true ]; then
    err "============================================================"
    err "INSTALL FAILED: could not produce a working 'study-notes-runner'."
    err "Every install path was tried; see the pip/pipx output above."
    err "============================================================"
    exit 1
fi
log "study-notes-runner installed and verified to run: $SNR_EXE"

# --- install the mandatory claude CLI -----------------------------------------
STAGE="installing the claude CLI"
if ! ensure_claude; then
    err "============================================================"
    err "SETUP INCOMPLETE: the claude CLI is required but could not be installed."
    err "study-notes-runner will not run without it. Install it manually:"
    err "  curl -fsSL https://claude.ai/install.sh | bash"
    err "  (or, with Node.js: npm install -g @anthropic-ai/claude-code)"
    err "then re-run this script."
    err "============================================================"
    exit 1
fi

# --- install the Stage-2 generation tools -------------------------------------
# Provision Poppler/LibreOffice/Node>=18/docx/python-shim by DELEGATING to the
# runner itself (`--provision` runs setup_check.ensure_external_tools) -- the
# exact same code a real run uses -- so there is no parallel bash reimplementation
# to drift out of sync. Best-effort (`|| true`): a single tool failing can't abort
# an otherwise-good install; the runner re-checks on first run and
# `study-notes-runner --dry-run` reports any gaps.
STAGE="installing Stage-2 generation tools"
"$SNR_EXE" --provision || true

STAGE="finishing up"
case ":${PATH}:" in
    *":$(dirname "$SNR_EXE"):"*)
        log "SUCCESS: setup complete. Verify with: study-notes-runner --dry-run" ;;
    *)
        log "SUCCESS: setup complete."
        note "One last step to refresh PATH -- open a new terminal, or just run: bash"
        note "Then verify with: study-notes-runner --dry-run"
        note "(or run it right now, without refreshing PATH: $SNR_EXE --dry-run)" ;;
esac
