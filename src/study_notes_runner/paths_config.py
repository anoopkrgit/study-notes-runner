"""
paths_config.py -- resolves TRANSCRIPT_SRC/COLLECTED_SRC/TARGET_ROOT before
study-notes-automation's config/settings.py reads them at import time (each
is os.environ.get(VAR, "<a generic placeholder path>")).

This module is now the ONLY way real paths reach the pipeline. settings.py
deliberately ships inert placeholders (".../Education/Student/...") and has no
.env or local config of its own -- that repo is public, and it previously
carried the original author's real Google Drive paths as the defaults, which
leaked a student's name and their coaching programme.

So without this module the failure is the quiet one: the placeholders don't
exist on anyone's machine, Stage 1 finds 0 files, and the run reports success
having done nothing. It does not error. Anything that invokes the pipeline
without going through here has to guarantee those three vars itself.

Precedence, checked in ensure_source_target_paths():
  1. Already-set env vars -- an explicit override always wins, is never
     prompted for or persisted. Keeps CI/unattended use working exactly as
     study-notes-automation's own docs describe.
  2. Saved config (~/.config/study-notes-runner/paths.json on POSIX,
     %APPDATA%\\study-notes-runner\\paths.json on Windows) -- printed
     every run for visibility (this module's whole point is to stop values
     being silently inherited), but NOT re-prompted unless --reconfigure.
  3. Neither present: first run. Prompts interactively, then saves.

Deliberately NOT re-prompting on every run (only confirming what's saved)
even though a new user's first instinct might be "ask every time" -- an
interactive prompt on every invocation would make the tool impossible to
run unattended/from a scheduler, which is the whole point of the pipeline
this wraps. --reconfigure is the explicit escape hatch for changing them.
"""

import json
import os
import platform
from pathlib import Path

import click
from rich.console import Console

from . import platform_config

console = Console()


def _config_base() -> Path:
    """Per-OS base dir for this tool's saved config. On Windows the idiomatic
    location is %APPDATA% (roaming), not ~/.config -- XDG_CONFIG_HOME is a
    POSIX convention. Falls back to the conventional default if the usual
    env var is unset."""
    if platform.system() == "Windows":
        return Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
    return Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))


CONFIG_DIR = _config_base() / "study-notes-runner"
CONFIG_FILE = CONFIG_DIR / "paths.json"

# Order matches the DEFAULT_* path definitions in study-notes-automation's
# config/settings.py (no line numbers -- they drift).
_FIELDS = (
    ("TRANSCRIPT_SRC", "Folder where raw lecture transcripts arrive"),
    ("COLLECTED_SRC", "Folder with other collected reference/study materials"),
    ("TARGET_ROOT", "Folder where generated chapter notes should be written"),
)

# Run settings saved alongside the paths. Unlike _FIELDS, a missing entry is
# NOT a reason to re-prompt (configs saved before these existed keep working):
# it just takes its default. PLATFORM's default is computed (where we run now).
_SETTINGS = (
    ("PLATFORM", "Run the pipeline natively on 'windows' or inside 'wsl'", None),
    ("WSL_USER", "WSL user to run as when PLATFORM=wsl (blank = WSL's default user)", ""),
    ("WSL_RUNNER", "Command that starts study-notes-runner inside WSL", "study-notes-runner"),
    ("CLAUDE_MODEL", "Claude model for note generation (uses your subscription)", "claude-opus-5-5"),
)


def _setting_default(var: str) -> str:
    if var == "PLATFORM":
        return platform_config.default_platform()
    return next(d for v, _, d in _SETTINGS if v == var)


def resolve_settings(saved: dict, platform_override: str = None) -> dict:
    """Saved run settings with defaults filled in; --platform wins for this run."""
    out = {var: saved.get(var, _setting_default(var)) for var, _, _ in _SETTINGS}
    if platform_override:
        out["PLATFORM"] = platform_override
    if out["PLATFORM"] not in platform_config.PLATFORM_CHOICES:
        raise click.UsageError(f"PLATFORM must be one of {platform_config.PLATFORM_CHOICES}, "
                               f"got {out['PLATFORM']!r} (from {CONFIG_FILE})")
    return out


def load_settings(platform_override: str = None) -> dict:
    """Run settings without prompting or writing anything (safe for --dry-run)."""
    return resolve_settings(_load_saved(), platform_override)


def _load_saved() -> dict:
    if not CONFIG_FILE.exists():
        return {}
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save(values: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")


def _prompt_for_paths(defaults: dict) -> dict:
    console.print(
        "[bold]First-time setup:[/bold] study-notes-automation needs to know where "
        "[bold]your[/bold] own source/output folders are. Without this it silently "
        "falls back to the original author's own personal folder paths.\n"
    )
    values = {}
    for var, description in _FIELDS:
        default = defaults.get(var, "")
        raw = click.prompt(f"{description} ({var})", default=default or None, show_default=bool(default))
        # Users routinely paste a path wrapped in quotes -- Windows' Explorer
        # "Copy as path" adds them, and quoting is the natural way to handle
        # the spaces in these Google-Drive paths. A leading quote would make
        # Path() treat it as relative and resolve it against the CWD (e.g.
        # C:\Windows\System32\"G:\..."). Strip surrounding whitespace/quotes.
        raw = raw.strip().strip('"').strip("'").strip()
        # Accept either form (G:\... or /mnt/g/...) and store this OS's form.
        try:
            raw = platform_config.to_native_path(raw)
        except ValueError as exc:
            raise click.UsageError(str(exc))
        path = Path(raw).expanduser().resolve()
        if var == "TARGET_ROOT" and not path.exists():
            if click.confirm(f"  {path} doesn't exist yet -- create it?", default=True):
                path.mkdir(parents=True, exist_ok=True)
        elif not path.exists():
            console.print(f"  [yellow]Warning: {path} doesn't exist -- double-check this path.[/yellow]")
        values[var] = str(path)
    for var, description, _ in _SETTINGS:
        default = defaults.get(var, _setting_default(var))
        if var == "PLATFORM":
            values[var] = click.prompt(description, default=default,
                                       type=click.Choice(platform_config.PLATFORM_CHOICES))
        else:
            values[var] = click.prompt(description, default=default, show_default=True).strip()
    return values


def _export(var: str, value: str) -> None:
    """Export a folder path in the form native to this OS."""
    try:
        os.environ[var] = platform_config.to_native_path(value)
    except ValueError as exc:
        raise click.UsageError(f"{var}: {exc}")


def ensure_source_target_paths(reconfigure: bool = False, platform_override: str = None) -> dict:
    """Resolve and export the folder paths (and CLAUDE_MODEL); return the run
    settings (see _SETTINGS)."""
    env_vars = [var for var, _ in _FIELDS]

    if all(os.environ.get(var) for var in env_vars):
        # Explicit env vars always win, even under --reconfigure -- that flag
        # is for updating the SAVED config, not overriding a deliberate
        # per-invocation env var (e.g. from CI or a scheduler, or the Windows
        # side of a --platform wsl run handing its paths across).
        console.print("[dim]Using TRANSCRIPT_SRC/COLLECTED_SRC/TARGET_ROOT from the environment.[/dim]")
        for var in env_vars:
            _export(var, os.environ[var])
        settings = load_settings(platform_override)
    else:
        saved = _load_saved()
        if reconfigure or not all(var in saved for var in env_vars):
            saved = _prompt_for_paths(saved)
            _save(saved)
            console.print(f"[green]Saved to {CONFIG_FILE}. Re-run with --reconfigure to change these later.[/green]")
        else:
            console.print(
                f"[dim]Using saved settings from {CONFIG_FILE} (--reconfigure to change):[/dim]"
            )
            for var, _ in _FIELDS:
                console.print(f"[dim]  {var} = {saved[var]}[/dim]")
        for var, _ in _FIELDS:
            _export(var, saved[var])
        settings = resolve_settings(saved, platform_override)

    # The model setting reaches study-notes-automation's config/settings.py as
    # CLAUDE_MODEL; an explicitly set environment variable still wins.
    os.environ.setdefault("CLAUDE_MODEL", settings["CLAUDE_MODEL"])
    console.print(f"[dim]  PLATFORM = {settings['PLATFORM']}, "
                  f"CLAUDE_MODEL = {os.environ['CLAUDE_MODEL']}[/dim]")
    return settings
