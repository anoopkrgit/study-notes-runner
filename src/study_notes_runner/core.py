"""
core.py -- runs study-notes-automation's pipeline (Stage 1 assemble, Stage 2
generate) using ONLY the claude_cli_subprocess implementation. "subprocess"
is hardcoded below for both stages, not exposed as a flag -- this package's
whole reason to exist is that one implementation (billed against a Claude
subscription via the `claude` CLI, no metered API key needed).

--stage1-mode/--stage2-mode ({off,no-llm,llm-token-saver,llm-full}) and
--doctor/--verbose/--quiet are wired straight through to
study-notes-automation's own src/main.py functions (resolve_stage_mode,
run_doctor) rather than reimplemented here, matching its exact semantics --
see src/main.py's build_parser() docstring in that repo for the full
mode-flag design rationale.

Every REAL run (not --dry-run, not --doctor) also runs run_doctor() itself
automatically as a pre-flight, before Stage 1/2 -- a new user shouldn't
need to know --doctor exists or run it as a separate command before their
first real invocation. --doctor still exists for diagnostics WITHOUT
running the pipeline (e.g. troubleshooting without spending anything).

Before any of that, paths_config.ensure_source_target_paths() resolves
TRANSCRIPT_SRC/COLLECTED_SRC/TARGET_ROOT -- see that module's docstring for
why: those three env vars are the only way to point study-notes-automation at
real folders, since its DEFAULT_* paths in config/settings.py are deliberately
inert placeholders, and most users won't know the vars exist.

  - Stage 1: src.direct_api.stage1_api.run_assemble(stage1_impl="subprocess")
    handles the whole file-routing pass itself (both source folders, state
    dedup, hold-marker logic) -- no need to reimplement any of that here.

  - Stage 2: src.agents.dispatch.generate_notes(impl="subprocess") processes
    exactly ONE chapter per call. When --stage2-mode resolves to a live run
    (llm-token-saver or llm-full), it returns EXIT_OK both when it generates
    a chapter AND when nothing is ready -- those two cases are NOT
    distinguishable from its return value alone (confirmed by reading
    stage2_cli.run_stage2_chapter). So "run the whole backlog" is driven
    from OUR side: call select_target_chapter() first each iteration and
    stop when it returns None, rather than looping on generate_notes's exit
    code, which would spin forever on an empty backlog.

    --stage2-mode no-llm is different: it hits stage2_cli.run_stage2_chapter's
    MOCK MODE branch, which returns EXIT_OK immediately WITHOUT writing a
    completion marker -- driving the same drain loop under that mode would
    re-select and re-preview the same chapter forever. So no-llm mode makes
    a single generate_notes() call instead, matching main.py's own
    one-shot-per-invocation behavior, rather than draining.
"""

from pathlib import Path

from rich.console import Console

from . import paths_config
from .bootstrap import ensure_study_notes_on_path

console = Console()


def _apply_log_level(verbose: bool, quiet: bool) -> None:
    """Same precedence as study-notes-automation's main.py: quiet wins over
    verbose if both are somehow set. Must run after ensure_study_notes_on_path()."""
    import logging
    from src.func_tools_and_utils import logger
    if quiet:
        logger.setLevel(logging.WARNING)
    elif verbose:
        logger.setLevel(logging.DEBUG)


def _reset_assembler_state(config) -> None:
    """Delete Stage 1's processed-files record (assemble-state.json) so every
    source file is re-evaluated this run. Deliberately narrow: does NOT touch
    Stage 2 per-chapter progress, retry epochs, or already-generated chapter
    folders -- only the "which files have I already routed" ledger."""
    from src.func_tools_and_utils import logger
    state_file = config.STATE_FILE
    if state_file.exists():
        state_file.unlink()
        console.print(f"[yellow]--reset-state: deleted {state_file}; Stage 1 will re-evaluate every file.[/yellow]")
        logger.info(f"--reset-state: deleted assembler state {state_file}")
    else:
        console.print(f"[dim]--reset-state: nothing to delete ({state_file} does not exist).[/dim]")


def run_agent(
    target_dir: str | None,
    dry_run: bool,
    stage1_mode: str,
    stage2_mode: str,
    doctor: bool,
    verbose: bool,
    quiet: bool,
    reconfigure: bool,
    reset_state: bool = False,
) -> int:
    if doctor:
        # Ignores every other flag, matching main.py -- a diagnostic pass,
        # not a pipeline run, so --dry-run doesn't apply to it either. Paths
        # still need resolving first, though, since run_doctor() reports
        # DEFAULT_TRANSCRIPT_SRC/DEFAULT_COLLECTED_SRC/DEFAULT_TARGET_ROOT.
        paths_config.ensure_source_target_paths(reconfigure=reconfigure)
        ensure_study_notes_on_path()
        _apply_log_level(verbose, quiet)
        from src.main import run_doctor
        return run_doctor()

    if dry_run:
        # A dry run is a preflight, so it must actually TELL you what's wrong --
        # run the same doctor pass a real run does (it only reports, never
        # installs or prompts) so missing tools/keys/paths surface here instead
        # of only blowing up mid-generation later. Source/target folder setup is
        # still skipped so nothing gets prompted or written -- see paths_config.
        ensure_study_notes_on_path()
        _apply_log_level(verbose, quiet)
        console.print("[bold]Pre-flight: environment health check[/bold]")
        from src.main import run_doctor
        run_doctor()
        console.print(
            f"[yellow]--dry-run: would run Stage 1 (mode={stage1_mode!r}, subprocess impl), "
            f"then Stage 2 (mode={stage2_mode!r}, subprocess impl) for target_dir={target_dir!r} "
            "-- or, if stage2 spends tokens and no target-dir is given, drain every ready "
            "chapter one at a time until none remain. Source/target folder setup "
            "(TRANSCRIPT_SRC/COLLECTED_SRC/TARGET_ROOT) is skipped under --dry-run to avoid "
            "prompting/writing anything -- see paths_config.py.[/yellow]"
        )
        return 0

    paths_config.ensure_source_target_paths(reconfigure=reconfigure)
    ensure_study_notes_on_path()
    _apply_log_level(verbose, quiet)
    import settings as config
    # EXIT_OK comes from the dependency itself rather than being redefined
    # here, so it can't silently drift from its own exit codes (this module
    # never constructs EXIT_FATAL/EXIT_RATE_LIMITED -- it only passes them
    # through from generate_notes()/run_assemble() below).
    from src.func_tools_and_utils import EXIT_OK
    from src.main import resolve_stage_mode, run_doctor
    from src.direct_api.stage1_api import run_assemble
    from src.direct_api.stage2_api import select_target_chapter
    from src.agents.dispatch import generate_notes

    if reset_state:
        _reset_assembler_state(config)

    # Every real run gets a doctor pre-flight automatically -- not gated
    # behind --doctor -- so a new user never has to know that flag exists
    # or run it as a separate step before their first real invocation.
    # run_doctor() is purely informational (always returns EXIT_OK, never
    # blocks); --doctor still exists for anyone who wants diagnostics
    # WITHOUT also running the pipeline.
    console.print("[bold]Pre-flight: environment health check[/bold]")
    run_doctor()

    stage1 = resolve_stage_mode(stage1_mode)
    stage2 = resolve_stage_mode(stage2_mode)

    if stage1 is None and stage2 is None:
        console.print("[yellow]Both --stage1-mode and --stage2-mode are 'off'; nothing to do.[/yellow]")
        return EXIT_OK

    if stage1 is not None:
        with_llm, token_saver = stage1
        # Set directly on the already-imported config module, not via
        # os.environ -- settings.py only reads DEV_TOKEN_SAVER_MODE from the
        # environment at import time, which has already happened by now.
        config.DEV_TOKEN_SAVER_MODE = token_saver
        console.print(f"[bold]Stage 1: assembling chapter folders (mode={stage1_mode}, subprocess impl)[/bold]")
        exit_code = run_assemble(dry_run=False, no_llm=not with_llm, verbose=verbose, stage1_impl="subprocess")
        if exit_code != EXIT_OK:
            console.print("[bold red]Stage 1 failed; skipping generation.[/bold red]")
            return exit_code

    if stage2 is None:
        return EXIT_OK

    with_llm, token_saver = stage2
    config.DEV_TOKEN_SAVER_MODE = token_saver

    if target_dir:
        console.print(f"[bold]Stage 2: generating {target_dir} (mode={stage2_mode})[/bold]")
        return generate_notes(target_dir=Path(target_dir), live_mode=with_llm, impl="subprocess")

    if not with_llm:
        console.print(f"[bold]Stage 2: preview only (mode={stage2_mode}); no chapters will be marked done[/bold]")
        return generate_notes(target_dir=None, live_mode=False, impl="subprocess")

    console.print(f"[bold]Stage 2: draining every ready chapter (mode={stage2_mode})[/bold]")
    while True:
        next_chapter = select_target_chapter(config.DEFAULT_TARGET_ROOT)
        if next_chapter is None:
            console.print("[green]No chapters ready. Done.[/green]")
            return EXIT_OK
        console.print(f"  -> {next_chapter.name}")
        exit_code = generate_notes(target_dir=next_chapter, live_mode=True, impl="subprocess")
        if exit_code != EXIT_OK:
            console.print(f"[bold red]Generation failed on {next_chapter.name}; stopping.[/bold red]")
            return exit_code
