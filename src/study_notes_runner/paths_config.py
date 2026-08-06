"""
paths_config.py -- resolves TRANSCRIPT_SRC/COLLECTED_SRC/TARGET_ROOT before
study-notes-automation's config/settings.py reads them at import time
(settings.py:33-35 -- each is os.environ.get(VAR, "<the original author's
own WSL Google Drive path>")). Without this module, a new user who doesn't
know those env vars exist silently inherits the author's own personal
folders instead of being asked for their own -- Stage 1 would then either
error against paths that don't exist on their machine, or (worse) find 0
files and report success having done nothing.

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

# Order matches config/settings.py:33-35 in study-notes-automation.
_FIELDS = (
    ("TRANSCRIPT_SRC", "Folder where raw lecture transcripts arrive"),
    ("COLLECTED_SRC", "Folder with other collected reference/study materials"),
    ("TARGET_ROOT", "Folder where generated chapter notes should be written"),
)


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
        path = Path(raw).expanduser().resolve()
        if var == "TARGET_ROOT" and not path.exists():
            if click.confirm(f"  {path} doesn't exist yet -- create it?", default=True):
                path.mkdir(parents=True, exist_ok=True)
        elif not path.exists():
            console.print(f"  [yellow]Warning: {path} doesn't exist -- double-check this path.[/yellow]")
        values[var] = str(path)
    return values


def ensure_source_target_paths(reconfigure: bool = False) -> None:
    env_vars = [var for var, _ in _FIELDS]

    if all(os.environ.get(var) for var in env_vars):
        # Explicit env vars always win, even under --reconfigure -- that flag
        # is for updating the SAVED config, not overriding a deliberate
        # per-invocation env var (e.g. from CI or a scheduler).
        console.print("[dim]Using TRANSCRIPT_SRC/COLLECTED_SRC/TARGET_ROOT from the environment.[/dim]")
        return

    saved = _load_saved()
    if reconfigure or not all(var in saved for var in env_vars):
        saved = _prompt_for_paths(saved)
        _save(saved)
        console.print(f"[green]Saved to {CONFIG_FILE}. Re-run with --reconfigure to change these later.[/green]")
    else:
        console.print(
            f"[dim]Using saved source/target folders from {CONFIG_FILE} (--reconfigure to change):[/dim]"
        )
        for var, _ in _FIELDS:
            console.print(f"[dim]  {var} = {saved[var]}[/dim]")

    for var, _ in _FIELDS:
        os.environ[var] = saved[var]
