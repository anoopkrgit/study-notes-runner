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

# warn_if_not_on_path <dir> -- pipx ensurepath / pip --user edit the shell rc
# but never change the CURRENT shell's PATH, so a freshly-installed console
# script isn't found until the shell is restarted. Detect that and guide the
# user instead of leaving them with a confusing "command not found" after a
# "Done" line.
warn_if_not_on_path() {
    local dir="$1"
    case ":${PATH}:" in
        *":${dir}:"*)
            : # already on PATH -- nothing to do
            ;;
        *)
            err "'${dir}' is not on your PATH for the current shell yet."
            err "Restart your shell (or 'source ~/.bashrc'), then: study-notes-runner --dry-run"
            err "Or run it directly this once: ${dir}/study-notes-runner --dry-run"
            ;;
    esac
}

# pip --user install, used only as a last resort if the pipx bootstrap fails.
install_with_pip_user() {
    "$PYTHON_BIN" -m pip install --user "$REPO_URL"
    local user_bin
    user_bin="$("$PYTHON_BIN" -c 'import site, os; print(os.path.join(site.getuserbase(), "bin"))')"
    warn_if_not_on_path "$user_bin"
}

if command -v pipx >/dev/null 2>&1; then
    log "Installing with pipx (recommended -- isolated from other Python projects)..."
    pipx install --python "$PYTHON_BIN" "$REPO_URL"
    warn_if_not_on_path "$(pipx environment --value PIPX_BIN_DIR 2>/dev/null \
        || "$PYTHON_BIN" -c 'import os; print(os.path.expanduser("~/.local/bin"))')"
else
    log "pipx not found; bootstrapping it so the install stays isolated..."
    # pipx lands in the user base bin dir, which isn't necessarily on PATH yet,
    # so invoke it as a module ('python -m pipx') rather than the `pipx` command.
    if "$PYTHON_BIN" -m pip install --user pipx && "$PYTHON_BIN" -m pipx ensurepath; then
        "$PYTHON_BIN" -m pipx install --python "$PYTHON_BIN" "$REPO_URL"
        PIPX_BIN="$("$PYTHON_BIN" -m pipx environment --value PIPX_BIN_DIR 2>/dev/null \
            || "$PYTHON_BIN" -c 'import os; print(os.path.expanduser("~/.local/bin"))')"
        warn_if_not_on_path "$PIPX_BIN"
    else
        err "Could not bootstrap pipx; falling back to a plain pip --user install."
        install_with_pip_user
    fi
fi

log "Done. Verify with: study-notes-runner --dry-run"
