"""
_preflight.py -- the actual console_scripts entry point (see pyproject.toml),
NOT cli.py directly. Deliberately written with no syntax newer than
Python 3.6 anywhere in this file.

Why this file has to exist separately from cli.py: cli.py and core.py use
PEP 604 union type hints ("str | None"), which is Python 3.10+ only.
Annotations are evaluated eagerly at function-definition time unless a
module opts into postponed evaluation, and neither of those modules does --
so on Python < 3.10, just importing cli.py raises a raw
"TypeError: unsupported operand type(s) for |: 'type' and 'NoneType'"
pointing at a def line, before setup_check's own checks could ever run.
This module's job is to catch "Python is too old" FIRST, using syntax that
parses on any Python 3.x, and only import cli.py once that's confirmed --
turning that cryptic TypeError into an actionable message.

Unlike the git check (setup_check.ensure_git_installed), a too-old
interpreter can't be fixed and continued in the same process: even after
installing a newer Python via apt/brew, this package and its dependencies
were never pip-installed under that new interpreter, so re-executing into
it would just fail on the next import instead. The best this can honestly
do is install a newer Python for NEXT time and tell the user to reinstall
under it -- see ensure_python_installed() below.
"""

import platform
import subprocess
import sys

MIN_PYTHON = (3, 10)


def python_ok():
    return tuple(sys.version_info[:2]) >= MIN_PYTHON


def _print_manual_python_instructions():
    system = platform.system()
    print("Please install Python 3.10 or newer, then reinstall study-notes-runner under it:")
    if system == "Linux":
        print("  sudo apt-get install -y python3.10   # or your distro's equivalent")
        print("  python3.10 -m pip install --user pipx")
        print("  pipx install git+https://github.com/anoopkrgit/study-notes-runner.git")
    elif system == "Darwin":
        print("  brew install python@3.10")
        print("  python3.10 -m pip install --user pipx")
        print("  pipx install git+https://github.com/anoopkrgit/study-notes-runner.git")
    elif system == "Windows":
        print("  winget install -e --id Python.Python.3.12   # or https://www.python.org/downloads/")
        print("  py -m pip install --user pipx")
        print("  pipx install git+https://github.com/anoopkrgit/study-notes-runner.git")
    else:
        print("  https://www.python.org/downloads/")


def ensure_python_installed():
    """Best-effort: install a newer Python system-wide for NEXT time. Does
    NOT make the current process usable -- see module docstring."""
    if python_ok():
        return True

    print("study-notes-runner requires Python 3.10+; this interpreter is %s.%s." % (
        sys.version_info[0], sys.version_info[1]))
    print("Attempting to install Python 3.10 for future use (this run cannot continue)...")

    system = platform.system()
    installed = False
    try:
        if system == "Linux":
            if _which("apt-get"):
                subprocess.run(["sudo", "apt-get", "update"], check=True)
                subprocess.run(["sudo", "apt-get", "install", "-y", "python3.10"], check=True)
                installed = True
            elif _which("dnf"):
                subprocess.run(["sudo", "dnf", "install", "-y", "python3.10"], check=True)
                installed = True
        elif system == "Darwin":
            if _which("brew"):
                subprocess.run(["brew", "install", "python@3.10"], check=True)
                installed = True
        elif system == "Windows":
            if _which("winget"):
                subprocess.run(
                    ["winget", "install", "-e", "--id", "Python.Python.3.12",
                     "--accept-source-agreements", "--accept-package-agreements"],
                    check=True,
                )
                installed = True
    except (OSError, subprocess.SubprocessError) as exc:
        print("Automatic Python install failed: %s" % (exc,))

    if installed:
        print("Python 3.10 installed. Re-run the install command below under it:")
    _print_manual_python_instructions()
    return False


def _which(name):
    # shutil.which exists on 3.3+, but keep this file dependency-minimal
    # and obviously safe on anything -- a plain PATH scan.
    import os
    path = os.environ.get("PATH", "")
    exts = [""] if platform.system() != "Windows" else [".exe", ".bat", ".cmd"]
    for directory in path.split(os.pathsep):
        for ext in exts:
            candidate = os.path.join(directory, name + ext)
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate
    return None


def main():
    if not ensure_python_installed():
        sys.exit(1)
    from .cli import main as cli_main
    return cli_main()


if __name__ == "__main__":
    main()
