"""
cli.py -- `study-notes-runner` entry point.

Every invocation runs the setup wizard (git present? claude CLI present?
authenticated?) before touching the actual agent logic
in core.py -- except --doctor, which is diagnostic and doesn't call the
claude CLI itself, so it's allowed to run even if the claude-CLI checks
below it would otherwise fail (see the early-exit branch in main()).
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
@click.option("--doctor", is_flag=True, default=False,
              help="Run environment health check diagnostics and exit, WITHOUT running the "
                   "pipeline (ignores every other flag). Not required before a normal run -- "
                   "every real run does this same check automatically first.")
@click.option("--provision", is_flag=True, default=False, hidden=True,
              help="Install the Stage-2 generation tools (Poppler/LibreOffice/Node>=18/docx/"
                   "python shim) and exit. install.sh calls this so provisioning lives in ONE "
                   "place; not needed by hand -- a real run installs these too.")
@click.option("--dry-run", is_flag=True, default=False, help="Print what would happen without calling the claude CLI.")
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
    doctor: bool,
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

    if doctor:
        sys.exit(core.run_agent(target_dir, dry_run, stage1_mode, stage2_mode, doctor, verbose, quiet, reconfigure, reset_state))

    if not setup_check.ensure_claude_installed():
        sys.exit(1)

    # Poppler/LibreOffice are only needed for a real generation (diagrams +
    # PDF proofreading), so skip the install attempt on a --dry-run.
    if not dry_run:
        setup_check.ensure_external_tools()

    try:
        authenticated = setup_check.check_claude_authenticated()
    except RuntimeError as exc:
        console.print(f"[bold red]{exc}[/bold red]")
        sys.exit(1)

    if not authenticated:
        if not click.confirm("claude CLI is not logged in. Log in now?", default=True):
            console.print("[yellow]Cannot continue without authentication.[/yellow]")
            sys.exit(1)
        if not setup_check.run_claude_login(dry_run=dry_run):
            console.print("[bold red]Login did not complete successfully.[/bold red]")
            sys.exit(1)

    sys.exit(core.run_agent(target_dir, dry_run, stage1_mode, stage2_mode, doctor, verbose, quiet, reconfigure, reset_state))


if __name__ == "__main__":
    main()
