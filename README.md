# study-notes-runner

CLI wrapper that runs a setup wizard (checks `git` and the `claude` CLI are
installed and it's authenticated) before invoking the study-notes-automation
Claude Code agent.

## Requirements

- WSL, Linux, macOS, **or native Windows**. The underlying pipeline is
  cross-platform (its skill-sync locking uses `msvcrt` on Windows and `fcntl`
  elsewhere).
- The `claude` CLI, **Node.js ≥18** (+ the global `docx` package, used to build
  the .docx), **LibreOffice** (`soffice`) and **Poppler** (`pdftoppm`, for the
  diagram/PDF steps) — **the installer provisions all of these** up front via
  the OS package manager (`winget` on Windows, `apt`/`dnf`/`brew` elsewhere),
  and the runner re-checks and installs any that are still missing at run time.
  Node must be ≥18 (the `docx` toolchain rejects older Node); the installer
  drops the official prebuilt Node tarball into `/usr/local` (which shadows any
  stale distro `node` on PATH without removing it, and needs no package
  manager), so this never conflicts with an existing `nodejs`/`npm` and never
  uninstalls anything. On Windows a freshly installed tool isn't on PATH until you open a
  new terminal, so the first run may ask you to restart and re-run. The Claude
  *desktop app* does **not** count — it's a different product and doesn't put
  `claude` on PATH.
- Python 3.10+ and git — both needed to `pip install` this package at all
  (git to resolve the `study-notes-automation` dependency, Python 3.10 for
  language features this code and its dependency use). `install.sh`
  (WSL/Linux/macOS) and `install.ps1` (native Windows) check for and install
  both automatically; see below.

This package isn't published on PyPI (see `CLAUDE.md`'s "PyPI publishing is
aspirational" note) — install directly from GitHub.

## Install

### Windows — one click

**Download [`install.bat`](https://raw.githubusercontent.com/anoopkrgit/study-notes-runner/main/install.bat) and double-click it.** That's the only manual step. It installs git, Python, the `claude` CLI, Poppler and LibreOffice as needed (via `winget`, no admin), then installs `study-notes-runner` itself.

Prefer not to download a file? Paste this into **PowerShell** (or the Win+R Run box, prefixed with `powershell `) — same result, nothing saved to disk:

```powershell
iwr -useb https://raw.githubusercontent.com/anoopkrgit/study-notes-runner/main/install.ps1 | iex
```

After it finishes, open a **new** terminal, run `claude login` if prompted, then `study-notes-runner`.

### WSL / Linux / macOS

```bash
curl -fsSL https://raw.githubusercontent.com/anoopkrgit/study-notes-runner/main/install.sh | bash
```

Each installer checks for git and Python 3.10+, installs either if missing, then
installs `study-notes-runner` itself via `pipx` (preferred) or `pip --user`. It
then provisions the Stage-2 generation tools (Poppler, LibreOffice, Node ≥18 +
the global `docx` package, and a `python` shim) so the machine is fully set up
in one pass — these steps are best-effort, and anything still missing is
reported by `--dry-run` and installed by the runner on first use.

Or, if you already have git and Python 3.10+:

```bash
pipx install git+https://github.com/anoopkrgit/study-notes-runner.git
# or: pip install --user git+https://github.com/anoopkrgit/study-notes-runner.git
```

That's it — just run `study-notes-runner`. First run prompts for your own
source/output folders (see "First run" below) and walks you through `claude`
CLI login if needed; every run after that just works.

Verify the install without doing anything real:

```bash
study-notes-runner --dry-run
```

`--dry-run` is the full, no-cost preflight: it runs the environment health
check and prints what a real run *would* do (which stages/chapters), without
producing notes or spending tokens. It checks `claude` login **last** — the one
setup step it leaves for the real run — so if you skip or cancel that, it still
confirms everything else is ready. Use it to verify every required tool, key and
path before a real generation.

### Upgrading / reinstalling

```bash
pipx upgrade study-notes-runner
# or, if it was installed with pip:
pip install --user --upgrade --force-reinstall git+https://github.com/anoopkrgit/study-notes-runner.git
```

There's no version-check or self-update mechanism — since the
`study-notes-automation` dependency is pinned to a moving branch
(`@develop`), re-running the upgrade command above is the only way to pick
up its changes.

## First run

The underlying `study-notes-automation` pipeline defaults to the original
author's own personal Google Drive folder paths if you don't tell it
otherwise. The first time you run `study-notes-runner` for real (not
`--dry-run`), it interactively asks for three folders instead:

- where your raw lecture transcripts arrive
- where other collected reference materials live
- where generated chapter notes should be written (offers to create it if
  it doesn't exist yet)

These are saved to `~/.config/study-notes-runner/paths.json` (or
`%APPDATA%\study-notes-runner\paths.json` on native Windows) and reused
silently on every later run (each run prints what it's using, so you always
know). Run with `--reconfigure` any time to change them. Setting the
`TRANSCRIPT_SRC`/`COLLECTED_SRC`/`TARGET_ROOT` env vars yourself always
takes precedence over both the prompt and the saved file — useful for CI or
a scheduler.

Every real run also runs an environment health check automatically first —
the same one `--dry-run` shows — so there's no separate diagnostics step.

## Usage

```bash
study-notes-runner                                  # real run, both stages, full cost (the default)
study-notes-runner --target-dir "path/to/chapter"    # Stage 2 only, one specific chapter
study-notes-runner --dry-run                         # health check + plan, no tokens (checks login last)
study-notes-runner --reconfigure                     # re-prompt for source/output folders
study-notes-runner --reset-state                     # re-evaluate every file (clears Stage 1's processed-files record)
```

`--stage1-mode`/`--stage2-mode` (`off` / `no-llm` / `llm-token-saver` / `llm-full`,
each independently, default `llm-full`) let you try a stage cheaply before
committing to a real run:

```bash
study-notes-runner --stage1-mode llm-token-saver --stage2-mode llm-token-saver
    # cheap end-to-end smoke test of both stages' wiring (real CLI calls, near-zero cost)
study-notes-runner --stage1-mode no-llm --stage2-mode off
    # deterministic filename routing only, zero LLM calls, skip generation entirely
```

`--stage1-impl`/`--stage2-impl` aren't exposed here — this wrapper always
runs the `subprocess` (claude CLI) implementation; see CLAUDE.md.

`--verbose`/`--quiet` control log level (quiet wins if both are given).

On first run, if the `claude` CLI is missing, you'll get OS-specific install
instructions. If it's installed but not logged in, you'll be prompted to run
`claude login` — up front on a real run, or as the last step on a `--dry-run`
(where skipping it is fine and leaves everything else verified).
