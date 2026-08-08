# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`study-notes-runner` is a thin CLI wrapper, intended for PyPI but not currently
published there (see "PyPI publishing is aspirational" below); distributed
personally via `install.sh` / a git-URL `pip`/`pipx` install instead. It does
four things before handing off to the real logic:

1. `_preflight.py` (the actual console_scripts entry point, not `cli.py`):
   is the interpreter itself new enough? See "Python-version and git checks"
   below for why this has to be a separate, syntax-safe module.
2. Pre-flight checks (`setup_check.py`): is `git` on PATH, is the `claude`
   CLI on PATH, and is it authenticated (`claude auth status` → parses the
   `loggedIn` JSON field — exit code alone isn't reliable). Prompts to run
   `claude login` if not. Missing tools (git, the `claude` CLI, and the
   Poppler/LibreOffice converters) are auto-installed via the OS package
   manager. (Runs on WSL/Linux/macOS/native Windows — see "Platform support"
   below.)
3. Runs the actual pipeline (`core.py`), which lives entirely in the
   `study-notes-automation` package — a separate repo, pulled in as a
   dependency (`pyproject.toml` pins it via
   `git+https://github.com/anoopkrgit/study-notes-automation.git@develop`).
   This repo contains no notes-generation logic itself.

## Install / run

```bash
pip install -e .
study-notes-runner --target-dir "path/to/chapter"
study-notes-runner --dry-run   # print the plan without invoking the claude CLI
```

For end users (not local dev), see `install.sh` (WSL/Linux/macOS) /
`install.ps1` (native Windows) / README.md's Install section instead —
`pip install -e .` above assumes git and Python 3.10+ already exist, which is
only guaranteed for a dev checkout, not a fresh machine. `install.bat` is a
double-click wrapper that just fetches and runs `install.ps1` from `main`
(kept as CRLF via `.gitattributes` `*.bat -text` so the raw download runs
cleanly under cmd.exe).

No test suite, linter, or CI checks exist yet — `.github/workflows/publish.yml`
only builds and publishes to PyPI on GitHub release.

## Python-version and git checks

Both git and Python 3.10+ are needed before `pip install` can even resolve
this package's dependencies (git for the `study-notes-automation` VCS
reference; 3.10 because `cli.py`/`core.py` use PEP 604 `X | Y` type hints).
They're handled asymmetrically, because only one of them can actually be
fixed *after* the fact from inside an already-running process:

- **git** (`setup_check.ensure_git_installed()`): checked at `cli.py`
  runtime too, not just in `install.sh`. If missing, attempts an OS
  package-manager install (`apt-get`/`dnf`/`pacman`/`brew`/`winget`) and
  re-checks.
  This is genuinely belt-and-suspenders — if `pip install` succeeded at all,
  git necessarily existed at that point — but it's cheap insurance against
  git being removed afterward, or someone bypassing `install.sh` in an
  environment it would have fixed.
- **Python version** (`_preflight.py`): CANNOT be fixed-and-continued in the
  same process. Even after auto-installing a newer Python via apt/brew,
  this package was never `pip install`-ed under that new interpreter, so
  re-executing into it would just fail on the next import. `_preflight.py`
  installs a newer Python for *next time* and tells the user to reinstall
  under it, rather than pretending to recover.

`install.sh` is the real fix for both — it runs before `pip install`, so it
can install a missing interpreter/git and then actually use them.

## PyPI publishing is aspirational

`pyproject.toml`'s dependency on `study-notes-automation` is a `git+https://`
direct/VCS reference. PyPI's upload validation (Warehouse) rejects packages
whose own metadata declares a direct/VCS reference in `Requires-Dist` — so
`publish.yml`'s `pypa/gh-action-pypi-publish` step will very likely fail even
though `python -m build` succeeds. Don't treat `publish.yml` as a working,
verified release path until `study-notes-automation` itself is on PyPI (or
this dependency is otherwise resolved) — current distribution is git-install
only (`pip install git+https://github.com/<owner>/study-notes-runner.git`).

## Platform support

WSL, Linux, macOS, and **native Windows** are all supported. This used to
reject native Windows: `study-notes-automation`'s
`src/common/skill_package.py` imported `fcntl` (POSIX-only) at module level,
so importing it crashed on Windows — and `setup_check.check_platform_supported()`
existed to fail fast with a clear message before that surfaced as an
unhandled `ModuleNotFoundError` deep inside Stage 2.

That root cause is fixed: `skill_package.py` now branches its file lock
(`msvcrt` on Windows, `fcntl` elsewhere), and `func_tools_and_utils.tool_bash`
services the Unix-only coreutils (`ls`/`cat`/`cp`/`mv`/`mkdir`) in Python on
Windows. So the reject gate is gone (both `check_platform_supported()` and
`print_platform_unsupported_message()` were removed).

The pipeline also shells out to LibreOffice (`soffice`) and Poppler
(`pdftoppm`) for the Stage-2 diagram/PDF steps, and to Node.js + the global
`docx` package to build the actual .docx. The wizard auto-installs all of
these — `setup_check.ensure_external_tools()` (best-effort, warn-and-continue,
called on every non-`--dry-run` run; `_ensure_node_docx()` handles the npm
package) — alongside the mandatory
`ensure_claude_installed()`/`ensure_git_installed()`. All three go through
`_pkg_install()`, which picks `winget`/`apt`/`dnf`/`pacman`/`brew` per OS. A
just-installed tool won't be on the current process's PATH (Windows resolves
PATH at process start), so the first run may report "installed but not on
PATH -- open a new terminal", which is expected.

Note: `pyproject.toml` pins `study-notes-automation@develop`, so a fresh
Windows `pip install` only picks up the `msvcrt` branch once that automation
fix is on `develop`.

## Architecture notes specific to this wrapper

- **`bootstrap.py`** exists because `study-notes-automation`'s own code does
  `import settings as config` and `from src...` as bare top-level names
  (matching how that repo's own `src/main.py` sets up `sys.path` against a
  git clone). When installed as a *pip dependency* instead, those modules
  land in site-packages, not on `sys.path`. `ensure_study_notes_on_path()`
  locates the install root via `config.__path__` (implicit namespace
  package) and inserts `root` and `root/config` into `sys.path` before any
  such import can happen. Must run before any `import settings` /
  `from src...` reaching into that dependency.

  Known risk, inherited from `study-notes-automation` and not fixed here:
  it installs a top-level package literally named `config` — a generic name
  a git clone never had to share a Python environment with anything else,
  but a pip-installed package does. If another installed package or a local
  `config.py`/`config/` on `sys.path` also claims that name, resolution
  order decides which one wins, silently. Worth knowing if imports here
  ever behave unexpectedly in a shared/system Python environment.

- **`core.run_agent`** hardcodes `impl="subprocess"` for both stages of the
  study-notes-automation pipeline — `--stage1-impl`/`--stage2-impl` are
  deliberately NOT exposed as CLI flags, by scope decision. That's the
  entire point of this package: the subprocess impl shells out to the
  `claude` CLI and bills against a Claude subscription, avoiding a metered
  API key.
  - Stage 1 (`run_assemble`) handles file routing, state dedup, and hold
    markers internally — no need to reimplement that here.
  - Stage 2 (`generate_notes`) processes exactly one chapter per call and
    returns `EXIT_OK` both when it generates a chapter *and* when nothing is
    ready — these aren't distinguishable from the return value alone. So
    when `--stage2-mode` resolves to a live run and no `--target-dir` is
    given, the drain loop in `run_agent` calls `select_target_chapter()`
    itself each iteration and stops when it returns `None`, rather than
    looping on `generate_notes`'s exit code (which would spin forever on an
    empty backlog).

- **`--stage1-mode`/`--stage2-mode`/`--doctor`/`--verbose`/`--quiet`** are
  wired straight through to study-notes-automation's own `src/main.py` --
  `resolve_stage_mode()` and `run_doctor()` are imported and called
  directly (after `ensure_study_notes_on_path()`), not reimplemented, so
  their semantics can't drift from upstream. One thing this wrapper does
  NOT copy from main.py: `--stage2-mode no-llm` hits
  `stage2_cli.run_stage2_chapter`'s MOCK MODE branch, which returns
  `EXIT_OK` without writing a completion marker. main.py calls
  `generate_notes()` once per invocation regardless of mode, so this is a
  non-issue there; `run_agent`'s drain loop would infinite-loop on it, so
  `no-llm` mode short-circuits to a single `generate_notes()` call instead
  of draining (see `core.py`'s module docstring for the full reasoning).
  `--doctor` also bypasses the claude-CLI-installed/authenticated checks in
  `cli.main()` (but not the platform/git checks) — it's a diagnostic that
  doesn't invoke the `claude` CLI itself, so gating it behind that CLI
  being present would defeat its purpose as a "why isn't this working"
  tool. `run_doctor()` is ALSO called automatically on every real run (not
  just when `--doctor` is passed) — see `core.run_agent`'s module docstring
  — so a new user is never expected to know `--doctor` exists or run it as
  a separate step before their first real invocation. `--doctor` as a flag
  now only means "diagnostics WITHOUT running the pipeline."

- **`paths_config.py`** exists because `study-notes-automation`'s
  `DEFAULT_TRANSCRIPT_SRC`/`DEFAULT_COLLECTED_SRC`/`DEFAULT_TARGET_ROOT` in
  `config/settings.py` are inert **generic placeholders**, settable only via
  the `TRANSCRIPT_SRC`/`COLLECTED_SRC`/`TARGET_ROOT` env vars. (They used to
  default to the original author's own WSL Google Drive paths, which leaked a
  student's name and coaching programme from a public repo; that is fixed, and
  this module is now the only route real paths take.) Left alone, the
  placeholders resolve to folders nobody has, so Stage 1 finds 0 files and the
  run reports success having done nothing — a silent no-op, not an error.
  `core.run_agent` calls `paths_config.ensure_source_target_paths()` before
  `ensure_study_notes_on_path()` (must run before `import settings as
  config`, which reads these at import time) on every real invocation,
  with three-way precedence: an already-set env var always wins and is
  never touched; a saved `~/.config/study-notes-runner/paths.json` is
  reused silently (just printed for visibility) on every run after the
  first; absent both, it prompts interactively and saves the answers.
  Deliberately does NOT re-prompt every run by default — that would make
  unattended/scheduled use impossible, which defeats the point of the
  pipeline this wraps — `--reconfigure` is the explicit way to change
  saved values later. Skipped entirely under `--dry-run` (no prompting, no
  file writes) so `--dry-run` stays a true no-op.
