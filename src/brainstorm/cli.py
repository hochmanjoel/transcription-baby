"""Typer CLI. Subcommands: process, transcribe, config. Phase 2 adds: run, resummarize."""
from __future__ import annotations
import sys
from pathlib import Path

import typer

from contextlib import contextmanager

from brainstorm import __version__, ledger, lock, notify, paths as paths_mod, queue
from brainstorm.config import load as load_config
from brainstorm.errors import BrainstormError, FilesystemError
from brainstorm.pipeline import run_one
from brainstorm.progress import Mode, Progress, reconfigure_buffering


def _run_lock_path() -> Path:
    return paths_mod.state_dir() / "run.lock"


@contextmanager
def with_run_lock(progress: Progress):
    """Acquire the global single-instance lock for any pipeline operation.
    Used by both `process` and `run` so two simultaneous brainstorm invocations
    can't race (e.g., user double-clicks the Shortcut, or runs `process` while
    a queue is in flight).
    """
    paths_mod.ensure_dirs(paths_mod.state_dir())
    try:
        with lock.acquire(_run_lock_path()):
            try:
                yield
            finally:
                # Clear while we still hold the lock, so this can never erase
                # the status of another run.
                progress.clear_status()
    except FilesystemError as e:
        if e.code == "run_lock_held":
            notify.notify_fail(
                "Brainstorm",
                "Another brainstorm process is already running. Try again when it finishes.",
            )
        raise


app = typer.Typer(
    name="brainstorm",
    help="Local-first macOS brainstorm transcription + summarization.",
    no_args_is_help=True,
)


def _resolve_progress(json_mode: bool, verbose: bool) -> Progress:
    """Build a Progress wired to the cross-process status file at
    state_dir/current_run.json. The menu bar app watches that file to show
    live status regardless of how the CLI was invoked."""
    status_path = paths_mod.state_dir() / "current_run.json"
    if json_mode:
        return Progress(mode=Mode.JSON, status_path=status_path)
    if verbose:
        return Progress(mode=Mode.VERBOSE, status_path=status_path)
    return Progress(mode=Mode.PLAIN, status_path=status_path)


@app.callback()
def _entry(
    ctx: typer.Context,
    config_path: Path | None = typer.Option(
        None, "--config", help="Path to config TOML (default: ~/.config/brainstorm-transcriber/config.toml)",
    ),
):
    """Brainstorm Transcriber. See subcommand help for usage."""
    reconfigure_buffering()
    ctx.obj = {"config_path": config_path}


def _load_config_from(ctx: typer.Context):
    """Load config honoring the --config flag passed at the top level."""
    cfg_path = (ctx.obj or {}).get("config_path") if ctx.obj else None
    return load_config(cfg_path)


@app.command()
def version():
    """Show version."""
    typer.echo(f"brainstorm {__version__}")


@app.command()
def config(
    ctx: typer.Context,
    show: bool = typer.Option(False, "--show", help="Print resolved config (post tilde expansion + defaults)"),
    raw: bool = typer.Option(False, "--raw", help="Print the raw TOML file as-is"),
    path: bool = typer.Option(False, "--path", help="Print config file path"),
):
    """Print config or its location."""
    cfg = _load_config_from(ctx)
    if path:
        typer.echo(str(cfg.config_file))
        return
    if raw:
        typer.echo(f"# {cfg.config_file}")
        typer.echo(cfg.config_file.read_text())
        return
    if show:
        # Review #23: print resolved (post tilde expansion + defaults applied),
        # not raw. This is what the pipeline will actually use.
        import dataclasses
        typer.echo(f"config_file: {cfg.config_file}")
        typer.echo("[paths]")
        for k, v in dataclasses.asdict(cfg.paths).items():
            typer.echo(f"  {k:14s} = {v}")
        typer.echo("[transcription]")
        for k, v in dataclasses.asdict(cfg.transcription).items():
            typer.echo(f"  {k:30s} = {v!r}")
        typer.echo("[summarization]")
        for k, v in dataclasses.asdict(cfg.summarization).items():
            typer.echo(f"  {k:22s} = {v!r}")
        return
    # Default: terse one-line summary
    typer.echo(f"config:      {cfg.config_file}")
    typer.echo(f"vault:       {cfg.paths.vault}")
    typer.echo(f"unprocessed: {cfg.paths.unprocessed}")
    typer.echo(f"archive:     {cfg.paths.audio_archive}")


@app.command()
def process(
    ctx: typer.Context,
    audio: Path = typer.Argument(..., help="Path to audio file (.m4a, .mp3, .wav, etc.)"),
    json_mode: bool = typer.Option(False, "--json", help="Emit JSON-Lines progress on stdout"),
    verbose: bool = typer.Option(False, "-v", "--verbose", help="Verbose stderr output"),
):
    """Process one audio file end-to-end. The Phase 1 workhorse command."""
    if not audio.exists():
        typer.echo(f"audio not found: {audio}", err=True)
        raise typer.Exit(code=1)

    progress = _resolve_progress(json_mode, verbose)
    try:
        cfg = _load_config_from(ctx)
        paths_mod.ensure_dirs(
            cfg.paths.drop_folder,
            cfg.paths.vault,
            cfg.paths.audio_archive,
            paths_mod.state_dir(),
            paths_mod.log_dir(),
            paths_mod.cache_dir(),
        )
        with with_run_lock(progress):
            result = run_one(audio, cfg, progress)
        if not json_mode:
            typer.echo(f"\nslug:    {result.output_paths.slug}")
            typer.echo(f"summary: {result.output_paths.summary}")
            typer.echo(f"transcript: {result.output_paths.transcript}")
            typer.echo(f"audio:   {result.output_paths.audio}")
            typer.echo(f"extract: {result.extract_summary}")
    except BrainstormError as e:
        typer.echo(f"\n✗ {e.code}: {e.user_message}", err=True)
        if e.next_action:
            typer.echo(f"  → {e.next_action}", err=True)
        raise typer.Exit(code=1)


@app.command()
def transcribe(
    ctx: typer.Context,
    audio: Path = typer.Argument(..., help="Path to audio file"),
    out_dir: Path = typer.Option(
        Path("."), "--out-dir", help="Where to write raw + transcript markdown",
    ),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
):
    """Transcribe-only: produce raw + cleaned transcript markdown without summarization."""
    if not audio.exists():
        typer.echo(f"audio not found: {audio}", err=True)
        raise typer.Exit(code=1)

    from brainstorm.transcribe import transcribe as run_transcribe, to_markdown
    progress = _resolve_progress(False, verbose)
    progress.status_path = None  # no lock here, so leave the shared status alone
    try:
        cfg = _load_config_from(ctx)
        out_dir.mkdir(parents=True, exist_ok=True)
        raw = run_transcribe(audio, cfg.transcription, progress)
        md = to_markdown(raw)
        (out_dir / "raw.md").write_text(md)
        typer.echo(f"\nwrote {out_dir / 'raw.md'} ({len(md)} chars, {len(raw.segments)} segments)")
    except BrainstormError as e:
        typer.echo(f"\n✗ {e.code}: {e.user_message}", err=True)
        if e.next_action:
            typer.echo(f"  → {e.next_action}", err=True)
        raise typer.Exit(code=1)


@app.command()
def run(
    ctx: typer.Context,
    unprocessed: Path | None = typer.Option(
        None, "--unprocessed", "--drop-folder", help="Override config unprocessed folder for this run only.",
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="List what would happen; don't process or move anything.",
    ),
    allow_long: bool = typer.Option(
        False, "--allow-long", help="Allow files longer than 3 hours.",
    ),
    json_mode: bool = typer.Option(False, "--json", help="JSON-Lines progress on stdout"),
    verbose: bool = typer.Option(False, "-v", "--verbose"),
):
    """Process every audio file in the drop folder sequentially. Phase 2 workhorse."""
    progress = _resolve_progress(json_mode, verbose)
    try:
        cfg = _load_config_from(ctx)
        if unprocessed:
            import dataclasses
            new_paths = dataclasses.replace(
                cfg.paths, unprocessed=paths_mod.expand(unprocessed)
            )
            cfg = dataclasses.replace(cfg, paths=new_paths)
        if dry_run:
            # Dry-run doesn't lock, so it can coexist with a running queue.
            # Without the lock it must not touch the shared status file.
            progress.status_path = None
            result = queue.run(cfg, progress, dry_run=True, allow_long=allow_long)
        else:
            with with_run_lock(progress):
                result = queue.run(cfg, progress, dry_run=False, allow_long=allow_long)
    except BrainstormError as e:
        typer.echo(f"\n✗ {e.code}: {e.user_message}", err=True)
        if e.next_action:
            typer.echo(f"  → {e.next_action}", err=True)
        raise typer.Exit(code=1)

    if not json_mode and not dry_run:
        if result.icloud_pending:
            typer.echo(f"  iCloud pending: {result.icloud_pending} (will retry on next run)")
        if result.failed_files:
            typer.echo("  failed:")
            for name, code in result.failed_files:
                typer.echo(f"    {name}  →  {code}")

    if result.failed > 0:
        raise typer.Exit(code=1)


@app.command()
def recent(
    limit: int = typer.Option(10, "--limit", "-n", help="How many entries to show."),
):
    """Show the most recent successful runs from the ledger."""
    entries = ledger.read()
    if not entries:
        typer.echo("(no recent runs yet)")
        return
    for e in entries[:limit]:
        dur_min = int(e.duration_seconds // 60)
        dur_sec = int(e.duration_seconds % 60)
        typer.echo(f"{e.date_recorded}  {e.slug:40s}  {dur_min:02d}:{dur_sec:02d}")
        typer.echo(f"                                                    {e.summary_path}")


@app.command()
def doctor(ctx: typer.Context):
    """Check that everything's wired up: paths, deps, app install, login items."""
    import shutil
    import subprocess

    def green(msg: str) -> None:
        typer.echo(f"  ✓ {msg}")

    def yellow(msg: str) -> None:
        typer.echo(f"  ⚠ {msg}")

    def red(msg: str) -> None:
        typer.echo(f"  ✗ {msg}")

    typer.echo("Transcription Baby — system check\n")

    # Config + paths
    typer.echo("Config:")
    try:
        cfg = _load_config_from(ctx)
        green(f"config file: {cfg.config_file}")
        for label, p in [
            ("vault", cfg.paths.vault),
            ("unprocessed", cfg.paths.unprocessed),
            ("audio archive", cfg.paths.audio_archive),
        ]:
            if p.exists():
                green(f"{label}: {p}")
            else:
                yellow(f"{label}: {p} (will be created on first run)")
    except BrainstormError as e:
        red(f"config error: {e.user_message}")

    # System deps
    typer.echo("\nSystem dependencies:")
    for tool in ("ffmpeg", "ffprobe", "whisperkit-cli"):
        path = shutil.which(tool)
        if path:
            green(f"{tool}: {path}")
        else:
            red(f"{tool}: NOT FOUND. Install: brew install {tool}")

    # App install + Login Items
    typer.echo("\nMenu bar app:")
    app_path = "/Applications/Transcription Baby.app"
    from pathlib import Path
    if Path(app_path).exists():
        green(f"installed: {app_path}")

        # Check Login Items via osascript. The first run will prompt for
        # System Events permission via TCC; if denied or pending, this hangs
        # or fails — handle both gracefully.
        try:
            login_items_check = subprocess.run(
                ["osascript", "-e",
                 'tell application "System Events" to get the name of every login item'],
                capture_output=True, text=True, timeout=2,
            )
            if login_items_check.returncode == 0:
                items = login_items_check.stdout.lower()
                if "transcription baby" in items:
                    green("auto-launches at login (in Login Items)")
                else:
                    yellow(
                        "not in Login Items — auto-start disabled. To enable:\n"
                        "    System Settings → General → Login Items → drag Transcription Baby to the list"
                    )
            else:
                yellow(
                    "couldn't check Login Items (System Events permission denied).\n"
                    "    To verify manually: System Settings → General → Login Items"
                )
        except subprocess.TimeoutExpired:
            yellow(
                "couldn't check Login Items (System Events permission prompt pending or no response).\n"
                "    To verify manually: System Settings → General → Login Items"
            )
    else:
        red(
            f"not installed in /Applications/. Build + install:\n"
            f"    cd app/BrainstormMenuBar && ./build.sh"
        )

    typer.echo("")


if __name__ == "__main__":
    app()
