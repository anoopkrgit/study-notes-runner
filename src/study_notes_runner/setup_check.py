"""
setup_check.py -- pre-flight checks run before every `study-notes-runner`
invocation: is `git` present, is the `claude` CLI installed and
authenticated, and are the Stage-2 external tools (Poppler/LibreOffice)
present. Anything missing is auto-installed via the OS package manager
(apt/dnf/pacman/brew/winget) where possible.

The mandatory checks (git, claude CLI + auth) fail loudly (non-zero exit)
if they can't be satisfied -- this tool has nothing useful to do without a
working, authenticated `claude` CLI on PATH. The external converters are
best-effort (warn-and-continue): a run that generates no diagrams doesn't
need them, and a freshly installed tool won't be on PATH until a new
terminal opens anyway.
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

# winget needs these to run non-interactively (no license/agreement prompts).
_WINGET_ACCEPT = ["--accept-source-agreements", "--accept-package-agreements"]

# Per-tool package spec, keyed by package manager. A manager absent from a
# spec means "no package here" (e.g. the claude CLI isn't in apt/brew -- its
# non-Windows install is a curl|bash we won't auto-run). Values are the args
# appended after each manager's install verb.
_CLAUDE_PKGS = {
    "winget": ["-e", "--id", "Anthropic.ClaudeCode", *_WINGET_ACCEPT],
}
_POPPLER_PKGS = {
    "apt-get": ["poppler-utils"],
    "dnf": ["poppler-utils"],
    "pacman": ["poppler"],
    "brew": ["poppler"],
    "winget": ["-e", "--id", "oschwartz10612.Poppler", *_WINGET_ACCEPT],
}
_LIBREOFFICE_PKGS = {
    "apt-get": ["libreoffice"],
    "dnf": ["libreoffice"],
    "pacman": ["libreoffice-still"],
    "brew": ["--cask", "libreoffice"],
    "winget": ["-e", "--id", "TheDocumentFoundation.LibreOffice", *_WINGET_ACCEPT],
}
_NODE_PKGS = {
    "apt-get": ["nodejs", "npm"],
    "dnf": ["nodejs", "npm"],
    "pacman": ["nodejs", "npm"],
    "brew": ["node"],
    "winget": ["-e", "--id", "OpenJS.NodeJS.LTS", *_WINGET_ACCEPT],
}


def _pkg_install(pkgs: dict) -> bool:
    """Install a tool via whichever OS package manager is available, using
    the per-manager package args in `pkgs`. Returns True only if an install
    command actually ran and succeeded (which is distinct from the tool then
    being on PATH -- on Windows a winget-installed exe isn't visible to this
    already-running process until a new terminal opens). A manager not on
    PATH, or absent from `pkgs`, is skipped."""
    # (manager, commands-to-run builder). apt-get refreshes its index first.
    managers = [
        ("apt-get", lambda a: [["sudo", "apt-get", "update"],
                               ["sudo", "apt-get", "install", "-y", *a]]),
        ("dnf",     lambda a: [["sudo", "dnf", "install", "-y", *a]]),
        ("pacman",  lambda a: [["sudo", "pacman", "-Sy", "--noconfirm", *a]]),
        ("brew",    lambda a: [["brew", "install", *a]]),
        ("winget",  lambda a: [["winget", "install", *a]]),
    ]
    for name, build in managers:
        args = pkgs.get(name)
        if args is None or shutil.which(name) is None:
            continue
        try:
            for cmd in build(args):
                subprocess.run(cmd, check=True)
            return True
        except (OSError, subprocess.SubprocessError) as exc:
            console.print(f"[bold red]Install via {name} failed: {exc}[/bold red]")
            return False
    return False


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
        elif system == "Windows":
            if shutil.which("winget"):
                subprocess.run(
                    ["winget", "install", "-e", "--id", "Git.Git",
                     "--accept-source-agreements", "--accept-package-agreements"],
                    check=True,
                )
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
            "  [bold]brew install git[/bold]               (macOS)\n"
            "  [bold]winget install -e --id Git.Git[/bold] (Windows)\n\n"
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


def ensure_claude_installed() -> bool:
    """Ensure a working `claude` CLI is on PATH, auto-installing it via the
    OS package manager when missing (winget on Windows). Returns True only if
    the CLI is now usable. The CLI is mandatory, so a caller should exit if
    this returns False.

    Note: the Claude *desktop app* is a different product and does NOT put
    `claude` on PATH -- this still installs the Claude Code CLI. On
    non-Windows there's no package-manager entry (its official install is a
    curl|bash we won't auto-run), so this falls back to printed instructions.
    """
    if check_claude_installed():
        return True
    console.print("[yellow]claude CLI not found; attempting to install it...[/yellow]")
    installed = _pkg_install(_CLAUDE_PKGS)
    if check_claude_installed():
        console.print("[green]claude CLI installed successfully.[/green]")
        return True
    if installed:
        console.print(
            "[yellow]claude was installed but isn't on PATH in this terminal yet. "
            "Open a NEW terminal and re-run study-notes-runner.[/yellow]"
        )
        return False
    print_install_instructions()
    return False


def ensure_external_tools() -> None:
    """Best-effort: ensure the Stage-2 external tools are on PATH,
    auto-installing any that are missing -- `pdftoppm` (Poppler) and `soffice`
    (LibreOffice) for the diagram/PDF steps, and Node.js + the global `docx`
    package, which the generator uses to build the actual .docx. WARN-and-
    continue, never a hard gate: a just-installed tool won't be on this
    session's PATH until a new terminal opens.
    """
    tools = [
        ("pdftoppm", "Poppler", _POPPLER_PKGS,
         "https://github.com/oschwartz10612/poppler-windows (add its bin\\ to PATH)"),
        ("soffice", "LibreOffice", _LIBREOFFICE_PKGS,
         "https://www.libreoffice.org/download"),
        ("node", "Node.js", _NODE_PKGS, "https://nodejs.org/en/download"),
    ]
    for exe, label, pkgs, link in tools:
        if shutil.which(exe):
            continue
        console.print(f"[yellow]{label} ({exe}) not found; attempting to install it...[/yellow]")
        installed = _pkg_install(pkgs)
        if shutil.which(exe):
            console.print(f"[green]{label} installed successfully.[/green]")
        elif installed:
            console.print(
                f"[yellow]{label} was installed but isn't on PATH in this terminal yet -- "
                f"open a NEW terminal and re-run before a real generation.[/yellow]"
            )
        else:
            console.print(
                f"[yellow]Could not auto-install {label}; a real generation will fail "
                f"without it. Install it manually: {link}[/yellow]"
            )
    _ensure_node_docx()


def _ensure_node_docx() -> None:
    """Ensure the global Node `docx` package is present (the .docx builder
    depends on it). No-op if npm isn't on PATH yet -- e.g. Node was just
    installed and needs a new terminal first."""
    npm = shutil.which("npm")
    if not npm:
        return
    try:
        listed = subprocess.run([npm, "ls", "-g", "docx"],
                                capture_output=True, text=True, timeout=60)
        if "docx@" in listed.stdout:
            return
        console.print("[yellow]Installing the Node 'docx' package (global)...[/yellow]")
        subprocess.run([npm, "install", "-g", "docx"], timeout=300)
    except (OSError, subprocess.SubprocessError) as exc:
        console.print(f"[yellow]Could not install the Node 'docx' package: {exc} "
                      f"-- run 'npm install -g docx' manually.[/yellow]")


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
