"""
setup_check.py -- pre-flight checks run before every `study-notes-runner`
invocation: is the platform supported, is the `claude` CLI installed, and
is it authenticated.

All checks fail loudly (non-zero exit) rather than falling back to some
other behavior -- this tool has nothing useful to do without a supported
platform and a working, authenticated `claude` CLI on PATH.
"""

import json
import platform
import shutil
import subprocess

from rich.console import Console
from rich.panel import Panel

console = Console()

_INSTALL_INSTRUCTIONS = {
    "Windows": (
        "Install the Claude Code CLI on Windows:\n\n"
        "  [bold]winget install Anthropic.ClaudeCode[/bold]\n\n"
        "or via npm (requires Node.js):\n\n"
        "  [bold]npm install -g @anthropic-ai/claude-code[/bold]"
    ),
    "Darwin": (
        "Install the Claude Code CLI on macOS:\n\n"
        "  [bold]curl -fsSL https://claude.ai/install.sh | bash[/bold]\n\n"
        "or via npm (requires Node.js):\n\n"
        "  [bold]npm install -g @anthropic-ai/claude-code[/bold]"
    ),
    "Linux": (
        "Install the Claude Code CLI on Linux:\n\n"
        "  [bold]curl -fsSL https://claude.ai/install.sh | bash[/bold]\n\n"
        "or via npm (requires Node.js):\n\n"
        "  [bold]npm install -g @anthropic-ai/claude-code[/bold]"
    ),
}


def check_platform_supported() -> bool:
    """Return True unless running on native Windows Python.

    study-notes-automation's skill-sync locking (src/common/skill_package.py)
    imports fcntl at module level, which doesn't exist on native Windows --
    only discovered at Stage 2 runtime otherwise, well after this wizard's
    other checks have already passed. platform.system() reports "Linux"
    inside WSL, so this only rejects an actual native Windows interpreter.
    """
    return platform.system() != "Windows"


def print_platform_unsupported_message() -> None:
    console.print(
        Panel(
            "study-notes-runner requires WSL, Linux, or macOS.\n\n"
            "The underlying study-notes-automation pipeline depends on "
            "[bold]fcntl[/bold] (POSIX file locking) for its skill-sync step, "
            "which isn't available on native Windows Python.\n\n"
            "Install WSL and run this tool from inside your WSL distro:\n\n"
            "  [bold]wsl --install[/bold]",
            title="[bold red]Unsupported platform (native Windows)[/bold red]",
            border_style="red",
        )
    )


def check_git_installed() -> bool:
    """Return True if `git` is on PATH."""
    return shutil.which("git") is not None


def ensure_git_installed() -> bool:
    """Belt-and-suspenders check: `pip install` already needed git to
    resolve study-notes-automation's git+https dependency, so by the time
    this process is running, git was necessarily present at *install* time
    (see install.sh, which is the real place this gets handled). This only
    matters if git was later removed, or someone bypassed install.sh and
    hand-ran `pip install` in an environment install.sh would have fixed
    first. Attempts an OS package-manager install; falls back to printing
    manual instructions and returning False if that's not possible.
    """
    if check_git_installed():
        return True

    system = platform.system()
    console.print("[yellow]git not found; attempting to install it...[/yellow]")
    installed = False
    try:
        if system == "Linux":
            if shutil.which("apt-get"):
                subprocess.run(["sudo", "apt-get", "update"], check=True)
                subprocess.run(["sudo", "apt-get", "install", "-y", "git"], check=True)
                installed = True
            elif shutil.which("dnf"):
                subprocess.run(["sudo", "dnf", "install", "-y", "git"], check=True)
                installed = True
            elif shutil.which("pacman"):
                subprocess.run(["sudo", "pacman", "-Sy", "--noconfirm", "git"], check=True)
                installed = True
        elif system == "Darwin":
            if shutil.which("brew"):
                subprocess.run(["brew", "install", "git"], check=True)
                installed = True
    except (OSError, subprocess.SubprocessError) as exc:
        console.print(f"[bold red]Automatic git install failed: {exc}[/bold red]")

    if installed and check_git_installed():
        console.print("[green]git installed successfully.[/green]")
        return True

    console.print(
        Panel(
            "Could not install git automatically. Install it manually, then re-run:\n\n"
            "  [bold]sudo apt-get install -y git[/bold]   (Debian/Ubuntu)\n"
            "  [bold]sudo dnf install -y git[/bold]        (Fedora)\n"
            "  [bold]brew install git[/bold]               (macOS)\n\n"
            "https://git-scm.com/downloads",
            title="[bold red]git not found[/bold red]",
            border_style="red",
        )
    )
    return False


def check_claude_installed() -> bool:
    """Return True if a working `claude` binary is on PATH."""
    if shutil.which("claude") is None:
        return False
    try:
        result = subprocess.run(
            ["claude", "--version"], capture_output=True, text=True, timeout=15
        )
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def print_install_instructions() -> None:
    system = platform.system()
    body = _INSTALL_INSTRUCTIONS.get(
        system,
        "Install instructions: https://docs.claude.com/en/docs/claude-code",
    )
    console.print(
        Panel(
            body,
            title=f"[bold red]claude CLI not found[/bold red] ({system})",
            border_style="red",
        )
    )


def check_claude_authenticated() -> bool:
    """Auth check via `claude auth status`, which prints a JSON object
    with a "loggedIn" boolean (confirmed against a real logged-in CLI --
    exit code alone was not a reliable enough signal to trust blind).

    Returns True if authenticated, False otherwise. Raises RuntimeError if
    the check itself cannot run or its output can't be parsed (distinct
    from "not authenticated").
    """
    try:
        result = subprocess.run(
            ["claude", "auth", "status"], capture_output=True, text=True, timeout=15
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"could not run 'claude auth status': {exc}") from exc
    try:
        return bool(json.loads(result.stdout).get("loggedIn", False))
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"unexpected output from 'claude auth status': {result.stdout!r}"
        ) from exc


def run_claude_login(dry_run: bool = False) -> bool:
    """Invoke `claude login` interactively. Returns True on success."""
    if dry_run:
        console.print("[yellow]--dry-run: would invoke `claude login` here[/yellow]")
        return True
    try:
        result = subprocess.run(["claude", "login"])
    except FileNotFoundError as exc:
        console.print(f"[bold red]Failed to launch `claude login`: {exc}[/bold red]")
        return False
    except subprocess.SubprocessError as exc:
        console.print(f"[bold red]`claude login` did not complete: {exc}[/bold red]")
        return False
    return result.returncode == 0
