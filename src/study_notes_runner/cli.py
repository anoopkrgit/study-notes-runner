"""
cli.py -- `study-notes-runner` entry point.

Every invocation runs the setup wizard (git present? claude CLI present?
authenticated?) before touching the actual agent logic in core.py.

A --dry-run does the FULL preflight without spending anything: it reports the
environment health check (the old standalone --doctor, now folded in) and the
run plan, then checks claude login LAST -- because login is the one step a dry
run leaves for the real run, so skipping/cancelling it still reports that
everything else is ready. A real run gates on login up front instead, since it
must be authenticated before it can spend.
"""

import sys

import click
from rich.console import Console

from . import setup_check, core

console = Console()

STAGE_MODE_CHOICES = ["off", "no-llm", "llm-token-saver", "llm-full"]


@click.command()
@click.option("--target-dir", default=None, help="Chapter folder to generate notes for.")
@click.option("--stage1-mode", type=click.Choice(STAGE_MODE_CHOICES), default="llm-full",
              help="Stage 1 (assemble/route files): 'off' don't run, 'no-llm' deterministic "
                   "filename routing only (zero LLM calls), 'llm-token-saver' cheap "
                   "smoke-test mode (real CLI call, near-zero cost, dummy content), "
                   "'llm-full' real routing at full cost (default).")
@click.option("--stage2-mode", type=click.Choice(STAGE_MODE_CHOICES), default="llm-full",
              help="Stage 2 (generate notes): 'off' don't run, 'no-llm' zero-token preview "
                   "only (no .docx produced), 'llm-token-saver' cheap smoke-test mode (real "
                   "CLI call, near-zero cost, dummy prompt), 'llm-full' real generation at "
                   "full cost -- actually produces the .docx (default).")
@click.option("--provision", is_flag=True, default=False, hidden=True,
              help="Install the Stage-2 generation tools (Poppler/LibreOffice/Node>=18/docx/"
                   "python shim) and exit. install.sh calls this so provisioning lives in ONE "
                   "place; not needed by hand -- a real run installs these too.")
@click.option("--dry-run", is_flag=True, default=False,
              help="Full no-cost preflight: environment health check + run plan, no notes or "
                   "tokens; checks claude login LAST so skipping it still verifies everything else.")
@click.option("--verbose", is_flag=True, default=False, help="Enable verbose logging.")
@click.option("--quiet", is_flag=True, default=False, help="Suppress INFO logs; show only warnings and errors.")
@click.option("--reconfigure", is_flag=True, default=False,
              help="Re-prompt for TRANSCRIPT_SRC/COLLECTED_SRC/TARGET_ROOT and overwrite the saved "
                   "config, even if one already exists.")
@click.option("--reset-state", is_flag=True, default=False,
              help="Delete Stage 1's processed-files record (assemble-state.json) before running, so "
                   "every source file is re-evaluated. Does NOT touch generated chapters or Stage 2 "
                   "progress. Useful after switching --stage1-mode (e.g. llm-full -> no-llm).")
def main(
    target_dir: str | None,
    stage1_mode: str,
    stage2_mode: str,
    provision: bool,
    dry_run: bool,
    verbose: bool,
    quiet: bool,
    reconfigure: bool,
    reset_state: bool,
) -> None:
    """Set up and run the study-notes Claude Code agent."""
    if not setup_check.ensure_git_installed():
        sys.exit(1)

    if provision:
        # Just install the Stage-2 tools and exit -- the installer's single entry
        # into the same provisioning code a real run uses (no bash duplicate).
        setup_check.ensure_external_tools()
        sys.exit(0)

    if not setup_check.ensure_claude_installed():
        sys.exit(1)

    # Poppler/LibreOffice are only needed for a real generation (diagrams +
    # PDF proofreading), so skip the install attempt on a --dry-run.
    if not dry_run:
        setup_check.ensure_external_tools()

    if dry_run:
        # Health check + run plan FIRST (the folded-in --doctor pass), so the dry
        # run confirms everything is ready -- THEN the claude-login check LAST, so
        # a skip/cancel still leaves everything else green for the real run.
        core.run_agent(target_dir, dry_run, stage1_mode, stage2_mode, verbose, quiet, reconfigure, reset_state)
        _dry_run_login_check()
        sys.exit(0)

    # Real run: authentication must succeed before we can spend, so it gates the
    # run up front.
    if not _ensure_authenticated():
        sys.exit(1)
    sys.exit(core.run_agent(target_dir, dry_run, stage1_mode, stage2_mode, verbose, quiet, reconfigure, reset_state))


def _ensure_authenticated() -> bool:
    """Real-run auth gate: True only if the claude CLI is logged in, prompting
    for login if needed. Any failure here is fatal to a real run."""
    try:
        authenticated = setup_check.check_claude_authenticated()
    except RuntimeError as exc:
        console.print(f"[bold red]{exc}[/bold red]")
        return False
    if authenticated:
        return True
    if not click.confirm("claude CLI is not logged in. Log in now?", default=True):
        console.print("[yellow]Cannot continue without authentication.[/yellow]")
        return False
    if not setup_check.run_claude_login():
        console.print("[bold red]Login did not complete successfully.[/bold red]")
        return False
    return True


def _dry_run_login_check() -> None:
    """Dry-run's LAST step: check claude login and report. Never fatal -- login
    is the only thing a dry run leaves for the real run, so a skip/cancel just
    reports that everything ELSE is ready."""
    try:
        authenticated = setup_check.check_claude_authenticated()
    except RuntimeError as exc:
        console.print(f"[yellow]Could not verify Claude login ({exc}). Everything ELSE is "
                      "ready -- a real run will handle authentication before it starts.[/yellow]")
        return
    if authenticated:
        console.print("[green]Claude login: authenticated -- everything is ready for a real run.[/green]")
        return
    if click.confirm("claude CLI is not logged in. Log in now?", default=True):
        if setup_check.run_claude_login():
            console.print("[green]Claude login complete -- everything is ready for a real run.[/green]")
            return
        console.print("[yellow]Login did not complete. Everything ELSE checked out -- a real run "
                      "will prompt you to authorize before it starts.[/yellow]")
        return
    console.print("[yellow]Skipped Claude login. Everything ELSE is ready -- a real run will "
                  "prompt you to authorize before it starts.[/yellow]")


if __name__ == "__main__":
    main()
