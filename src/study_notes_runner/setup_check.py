"""
setup_check.py -- pre-flight checks run before every `study-notes-runner`
invocation: is `git` present, is the `claude` CLI installed and
authenticated, and are the Stage-2 external tools (Poppler, LibreOffice,
Node >=18 + the global `docx` package, and a `python` shim) present.
Anything missing is auto-installed via the OS package manager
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
from pathlib import Path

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


def word_available() -> bool:
    """True if Microsoft Word is installed and scriptable over COM -- natively
    on Windows, or on the Windows host from inside WSL via powershell.exe.
    Same check as study-notes-automation's func_tools_and_utils.word_available()
    (not imported: this runs before that package is put on sys.path)."""
    from .platform_config import is_wsl
    if platform.system() == "Windows":
        ps = shutil.which("powershell.exe") or shutil.which("powershell")
    elif is_wsl():
        ps = shutil.which("powershell.exe")
    else:
        return False
    if not ps:
        return False
    try:
        r = subprocess.run(
            [ps, "-NoProfile", "-NonInteractive", "-Command",
             "if ([type]::GetTypeFromProgID('Word.Application')) { 'yes' } else { 'no' }"],
            capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and r.stdout.strip().endswith("yes")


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
    # The skill's layout-QA PDF is made by Microsoft Word when it is installed
    # (tools/docx2pdf.py); LibreOffice is only the fallback, so don't install it
    # on a machine that has Word.
    if not shutil.which("soffice") and word_available():
        console.print("[green]Microsoft Word found -- used for PDF rendering; "
                      "LibreOffice not needed.[/green]")
        tools = [t for t in tools if t[0] != "soffice"]
    # `node` counts as "present" only if it's >=18 -- a stale system Node (e.g.
    # Ubuntu's v12) is on PATH but the docx toolchain rejects it, so treat it as
    # a gap to fill rather than something to skip past.
    def _present(exe: str) -> bool:
        return _node_ok() if exe == "node" else bool(shutil.which(exe))

    for exe, label, pkgs, link in tools:
        if _present(exe):
            continue
        if exe == "node" and shutil.which("node"):
            console.print(f"[yellow]Node.js {_node_version() or '?'} is too old "
                          "(the docx toolchain needs >=18); attempting to upgrade it...[/yellow]")
        else:
            console.print(f"[yellow]{label} ({exe}) not found; attempting to install it...[/yellow]")
        installed = _install_node() if exe == "node" else _pkg_install(pkgs)
        if _present(exe):
            console.print(f"[green]{label} installed successfully.[/green]")
        elif exe == "node" and shutil.which("node"):
            # We install Node from the official /usr/local tarball, so reaching
            # here means BOTH that and the distro fallback failed; the old node
            # is still on PATH. Point at the official prebuilt binaries.
            console.print(
                "[yellow]Node.js is still older than 18 after the install attempt. "
                f"Install a current Node from {link} (official prebuilt binaries), "
                "then re-run.[/yellow]"
            )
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
    _ensure_python_shim()
    _ensure_node_docx()


def _node_version() -> str | None:
    """The `node --version` string (e.g. 'v20.20.2'), or None if unavailable."""
    node = shutil.which("node")
    if not node:
        return None
    try:
        r = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=15)
        return r.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def _node_ok() -> bool:
    """True only if a Node >=18 is on PATH. That's the docx toolchain's floor --
    its transitive `nanoid` dep refuses to run on Node <18 (confirmed live: a
    v12 host failed the .docx build with an EBADENGINE error)."""
    node = shutil.which("node")
    if not node:
        return False
    try:
        r = subprocess.run(
            [node, "-e", "process.exit(parseInt(process.versions.node,10)>=18?0:1)"],
            capture_output=True, timeout=15)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# The official Node download dir for the current v20 LTS. The exact patch
# version floats, so the concrete tarball name is read from SHASUMS256.txt
# rather than hardcoded (Node keeps every past release, so this never 404s).
_NODE_DIST = "https://nodejs.org/dist/latest-v20.x"
_NODE_ARCH = {"x86_64": "x64", "amd64": "x64", "aarch64": "arm64", "arm64": "arm64"}


def _install_node() -> bool:
    """Install Node >=18 in a way that satisfies three hard constraints: no
    uninstall of anything already present, no user intervention, and Node on
    PATH for *every* shell (so unattended/subprocess execution works too).

    How: drop the official prebuilt Node tarball into /usr/local. /usr/local/bin
    precedes /usr/bin on the default PATH, so a stale distro `node` is SHADOWED,
    not removed (no uninstall), and /usr/local/bin is on PATH for interactive,
    non-interactive and cron-ish shells alike (unlike nvm). Using the tarball
    (not apt/NodeSource) also sidesteps the NodeSource-`nodejs` vs distro-`npm`
    dpkg conflict entirely -- no package is touched.

    Writing /usr/local needs root, so this uses `sudo` (already cached by the
    time provisioning runs -- the LibreOffice/Poppler apt installs above sudo
    too, so no new prompt). Falls back to the distro package (best-effort, may
    be too old) only if the download itself fails. Returns True if an install
    ran; the caller re-checks the real version via _node_ok()."""
    arch = _NODE_ARCH.get(platform.machine().lower())
    if arch and shutil.which("curl") and shutil.which("tar"):
        try:
            shas = subprocess.run(["curl", "-fsSL", f"{_NODE_DIST}/SHASUMS256.txt"],
                                  capture_output=True, text=True, timeout=60)
            fname = next((ln.split()[-1] for ln in shas.stdout.splitlines()
                          if ln.strip().endswith(f"linux-{arch}.tar.gz")), "")
            if shas.returncode == 0 and fname:
                # Pipe download straight into a sudo tar; --strip-components=1
                # puts bin/ lib/ etc. directly under /usr/local (-> /usr/local/
                # bin/node, /usr/local/bin/npm). .tar.gz (not .xz) so we only
                # depend on gzip, which is always present.
                extract = subprocess.run(
                    f"curl -fsSL {_NODE_DIST}/{fname} "
                    "| sudo tar -xz -C /usr/local --strip-components=1",
                    shell=True, timeout=600)
                if extract.returncode == 0:
                    return True
        except (OSError, subprocess.SubprocessError) as exc:
            console.print(f"[yellow]Node tarball install failed ({exc}); "
                          "falling back to the distro package.[/yellow]")
    return _pkg_install(_NODE_PKGS)


def _ensure_python_shim() -> None:
    """Some of the skill's bash steps call a bare `python`; Ubuntu/WSL ships
    only `python3`, so those steps fail with 'python: command not found'
    (confirmed live via the doctor pass). Create the shim -- prefer the
    distro's python-is-python3, fall back to a user-level symlink."""
    if shutil.which("python"):
        return
    python3 = shutil.which("python3")
    if not python3:
        return  # nothing to point a shim at; the Python check upstream handles this
    console.print("[yellow]'python' not found (only python3); adding a shim...[/yellow]")
    if shutil.which("apt-get") and _pkg_install({"apt-get": ["python-is-python3"]}) \
            and shutil.which("python"):
        console.print("[green]python shim installed (python-is-python3).[/green]")
        return
    try:
        bindir = Path.home() / ".local" / "bin"
        bindir.mkdir(parents=True, exist_ok=True)
        link = bindir / "python"
        if not link.exists():
            link.symlink_to(python3)
        console.print(f"[yellow]Created {link} -> python3; make sure {bindir} is on PATH "
                      "(open a new terminal, or 'source ~/.bashrc').[/yellow]")
    except OSError as exc:
        console.print(f"[yellow]Could not create a 'python' shim ({exc}); some skill steps "
                      "call bare 'python'. Install python-is-python3 manually.[/yellow]")


def _ensure_node_docx() -> None:
    """Ensure the global Node `docx` package is present (the .docx builder
    depends on it). No-op if npm isn't on PATH yet -- e.g. Node was just
    installed and needs a new terminal first -- or if Node is too old to run
    docx at all (installing it under a doomed runtime just wastes time)."""
    npm = shutil.which("npm")
    if not npm:
        return
    if not _node_ok():
        console.print("[yellow]Skipping the global 'docx' install: Node >=18 is required "
                      "and the current Node is older. Upgrade Node, then re-run.[/yellow]")
        return
    try:
        listed = subprocess.run([npm, "ls", "-g", "docx"],
                                capture_output=True, text=True, timeout=60)
        if "docx@" in listed.stdout:
            return
        console.print("[yellow]Installing the Node 'docx' package (global)...[/yellow]")
        first = subprocess.run([npm, "install", "-g", "docx"],
                               capture_output=True, text=True, timeout=300)
        if first.returncode == 0:
            return
        # Only the EACCES case is worth the user-prefix retry -- that's the
        # default global prefix (e.g. /usr/local) being root-owned so an
        # unprivileged 'npm install -g' can't write it (confirmed live:
        # /usr/local/lib EACCES). Any OTHER failure (network, registry, a bad
        # build) isn't fixed by moving the prefix, and repointing npm on those
        # would be a surprising, unrelated global side effect -- so bail with
        # the raw error instead.
        if "EACCES" not in (first.stderr or ""):
            console.print(f"[yellow]Could not install the Node 'docx' package "
                          f"(npm exited {first.returncode}): {(first.stderr or '').strip()[:300]}\n"
                          "Run 'npm install -g docx' manually.[/yellow]")
            return
        # EACCES: the global prefix (/usr/local, where the Node tarball lands) is
        # root-owned. Retry with a NON-INTERACTIVE sudo (`-n`) rather than
        # repointing the user's npm prefix -- during provisioning sudo creds are
        # already cached (the Node install just used sudo), so this is silent and
        # leaves npm's config untouched. The GLOBAL docx is only cosmetic: the
        # Stage-2 build installs docx per-chapter into a user-owned workspace, so
        # execution never depends on it -- hence no prompt and no hard failure.
        console.print("[yellow]Global npm dir is root-owned (EACCES); retrying 'docx' "
                      "with sudo -n...[/yellow]")
        retry = subprocess.run(["sudo", "-n", "npm", "install", "-g", "docx"],
                               capture_output=True, text=True, timeout=300)
        if retry.returncode != 0:
            console.print("[yellow]Skipped the GLOBAL 'docx' install (cosmetic only -- the "
                          "build installs docx per-chapter). To clear the doctor warning "
                          "later: sudo npm install -g docx[/yellow]")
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


def run_claude_login() -> bool:
    """Invoke `claude login` interactively. Returns True on success. Called for
    real from both a real run and a --dry-run (login is the one setup step a dry
    run actually performs, if the user opts in when prompted)."""
    try:
        result = subprocess.run(["claude", "login"])
    except FileNotFoundError as exc:
        console.print(f"[bold red]Failed to launch `claude login`: {exc}[/bold red]")
        return False
    except subprocess.SubprocessError as exc:
        console.print(f"[bold red]`claude login` did not complete: {exc}[/bold red]")
        return False
    return result.returncode == 0
