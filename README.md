# study-notes-runner

CLI wrapper that runs a setup wizard (checks the platform is supported, the
`claude` CLI is installed, and it's authenticated) before invoking the
study-notes-automation Claude Code agent.

## Requirements

- WSL, Linux, or macOS. Native Windows Python isn't supported — the
  underlying pipeline's skill-sync step depends on `fcntl` (POSIX file
  locking), which doesn't exist on Windows. Checked automatically on
  startup.
- Python 3.10+ and git — both needed to `pip install` this package at all
  (git to resolve the `study-notes-automation` dependency, Python 3.10 for
  language features this code and its dependency use). `install.sh` checks
  for and installs both automatically; see below.

This package isn't published on PyPI (see `CLAUDE.md`'s "PyPI publishing is
aspirational" note) — install directly from GitHub.

## Install

```bash
curl -fsSL https://raw.githubusercontent.com/anoopkrgit/study-notes-runner/main/install.sh | bash
```

This checks for git and Python 3.10+, installs either if missing, then
installs `study-notes-runner` itself via `pipx` (preferred) or `pip --user`.

Or, if you already have git and Python 3.10+:

```bash
pipx install git+https://github.com/anoopkrgit/study-notes-runner.git
# or: pip install --user git+https://github.com/anoopkrgit/study-notes-runner.git
```

Verify the install:

```bash
study-notes-runner --dry-run
```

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

## Usage

```bash
study-notes-runner                                  # real run, both stages, full cost (the default)
study-notes-runner --target-dir "path/to/chapter"    # Stage 2 only, one specific chapter
study-notes-runner --dry-run                         # print the plan, touch nothing
study-notes-runner --doctor                          # environment health check, then exit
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
`claude login`. `--doctor` is the exception — it doesn't call the `claude`
CLI itself, so it still runs even if those checks would otherwise fail.
