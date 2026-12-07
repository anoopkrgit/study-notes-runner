"""
platform_config.py -- which platform the pipeline runs on, and path
translation between the Windows and WSL views of the same folder.

The pipeline can run in two places on a Windows machine:

  - "windows": natively, in this Windows Python process.
  - "wsl":     inside WSL. When the runner is started on Windows with this
               setting, it re-launches itself inside WSL via wsl.exe and
               passes the source/target folders across already translated
               (G:\\My Drive\\x  <->  /mnt/g/My Drive/x).

The setting is saved next to the folder paths (see paths_config) and can be
overridden per run with --platform. Paths are always handed to the pipeline
in the form native to the OS that actually runs it, whichever form they were
typed or saved in -- so one saved config works for both platforms.
"""

import os
import platform
import re
import shlex
import shutil
import subprocess
from pathlib import Path

PLATFORM_CHOICES = ("windows", "wsl")

_WIN_DRIVE = re.compile(r"^([A-Za-z]):[\\/]*(.*)$")
_WSL_MOUNT = re.compile(r"^/mnt/([A-Za-z])(?:/(.*))?$")


def is_wsl() -> bool:
    if platform.system() != "Linux":
        return False
    try:
        return "microsoft" in Path("/proc/version").read_text(encoding="utf-8").lower()
    except OSError:
        return False


def current_platform() -> str:
    """'windows', 'wsl', or 'posix' (plain Linux/macOS) for THIS process."""
    if platform.system() == "Windows":
        return "windows"
    return "wsl" if is_wsl() else "posix"


def default_platform() -> str:
    """The platform to use when nothing is saved or passed: where we are now
    (plain Linux/macOS behaves like WSL for path purposes: POSIX paths)."""
    cur = current_platform()
    return "windows" if cur == "windows" else "wsl"


def to_wsl_path(path: str) -> str:
    """'G:\\My Drive\\x' -> '/mnt/g/My Drive/x'. POSIX paths pass through.
    Raises ValueError for a Windows path with no drive letter (e.g. UNC),
    which has no /mnt equivalent."""
    m = _WIN_DRIVE.match(path)
    if m:
        rest = m.group(2).replace("\\", "/").rstrip("/")
        return f"/mnt/{m.group(1).lower()}" + (f"/{rest}" if rest else "")
    if path.startswith("\\\\"):
        raise ValueError(f"cannot translate UNC path to WSL: {path}")
    return path


def to_windows_path(path: str) -> str:
    """'/mnt/g/My Drive/x' -> 'G:\\My Drive\\x'. Windows paths pass through.
    Raises ValueError for a POSIX path outside /mnt/<drive> (it lives only
    inside the Linux filesystem)."""
    if _WIN_DRIVE.match(path) or path.startswith("\\\\"):
        return path
    m = _WSL_MOUNT.match(path)
    if m:
        rest = (m.group(2) or "").replace("/", "\\").rstrip("\\")
        return f"{m.group(1).upper()}:\\" + rest
    raise ValueError(f"cannot translate a Linux-only path to Windows: {path}")


def to_native_path(path: str) -> str:
    """Translate a path to the form this OS understands."""
    if current_platform() == "windows":
        return to_windows_path(path)
    return to_wsl_path(path)


def run_in_wsl(args: list, env_vars: dict, wsl_user: str = "", wsl_runner: str = "study-notes-runner") -> int:
    """Re-run `<wsl_runner> <args>` inside WSL and return its exit code.

    env_vars are passed across via WSLENV (values must already be in WSL form).
    stdin/stdout/stderr are inherited, so prompts (e.g. `claude login`) and
    live progress work exactly as in a native run.
    """
    wsl = shutil.which("wsl.exe") or shutil.which("wsl")
    if not wsl:
        raise RuntimeError("platform is 'wsl' but wsl.exe was not found -- is WSL installed?")
    cmd = [wsl]
    if wsl_user:
        cmd += ["-u", wsl_user]
    script = " ".join([shlex.quote(wsl_runner)] + [shlex.quote(a) for a in args])
    cmd += ["-e", "bash", "-lc", script]
    env = os.environ.copy()
    env.update(env_vars)
    names = [n for n in env_vars if n]
    if names:
        existing = env.get("WSLENV", "")
        env["WSLENV"] = ":".join([p for p in existing.split(":") if p] + names)
    return subprocess.run(cmd, env=env).returncode
