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
# package itself.
set -euo pipefail

REPO_URL="git+https://github.com/anoopkrgit/study-notes-runner.git"

log() { echo "==> $*"; }
err() { echo "ERROR: $*" >&2; }

OS="$(uname -s)"

pkg_install() {
    # pkg_install <apt-get-pkg> <dnf-pkg> <brew-pkg>
    if command -v apt-get >/dev/null 2>&1; then
        sudo apt-get update && sudo apt-get install -y "$1"
    elif command -v dnf >/dev/null 2>&1; then
        sudo dnf install -y "$2"
    elif command -v pacman >/dev/null 2>&1; then
        sudo pacman -Sy --noconfirm "$1"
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

if command -v pipx >/dev/null 2>&1; then
    log "Installing with pipx (recommended -- isolated from other Python projects)..."
    pipx install --python "$PYTHON_BIN" "$REPO_URL"
else
    log "pipx not found; installing with pip --user instead."
    log "(Recommended: 'python3 -m pip install --user pipx && pipx ensurepath', then re-run this script.)"
    "$PYTHON_BIN" -m pip install --user "$REPO_URL"
fi

log "Done. Verify with: study-notes-runner --dry-run"
