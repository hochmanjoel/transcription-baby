"""Sequential queue runner. Holds a single-instance lock, processes the drop
folder one file at a time, doesn't abort on per-file failures, appends to the
recent.json ledger on success, routes failures to drop/failed/ with sidecars.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from brainstorm import files, ledger, notify, paths
from brainstorm import unprocessed as unprocessed_mod
from brainstorm.config import Config
from brainstorm.errors import BrainstormError, FilesystemError
from brainstorm.pipeline import run_one
from brainstorm.progress import Progress


@dataclass
class QueueResult:
    succeeded: int = 0
    failed: int = 0
    rejected: int = 0
    icloud_pending: int = 0
    succeeded_files: list[str] = field(default_factory=list)
    failed_files: list[tuple[str, str]] = field(default_factory=list)


def run(
    config: Config,
    progress: Progress,
    dry_run: bool = False,
    allow_long: bool = False,
) -> QueueResult:
    """Process every file in the unprocessed folder sequentially. Acquires a global lock."""
    paths.ensure_dirs(
        config.paths.unprocessed,
        config.paths.vault,
        config.paths.audio_archive,
        paths.state_dir(),
        paths.log_dir(),
        paths.cache_dir(),
    )
    paths.ensure_toplevel_readme(config.paths.vault)
    unprocessed_mod.ensure_unprocessed_marker(config.paths.unprocessed)

    # Review #14: sweep stale temp/staging artifacts left by killed runs.
    swept = (
        files.sweep_stale_temps(config.paths.vault)
        + files.sweep_stale_temps(config.paths.audio_archive)
        + files.sweep_stale_temps(paths.state_dir())
    )
    if swept > 0:
        progress.info(f"swept {swept} stale temp file(s) from vault/archive/state")

    candidates = unprocessed_mod.scan(config.paths.unprocessed)

    # Surface accumulated failures from prior runs so the user knows they exist
    # (review #25 — `failed_count` was defined but never called).
    accumulated = unprocessed_mod.failed_count(config.paths.unprocessed)
    if accumulated > 0:
        progress.warn(
            f"{accumulated} file(s) in unprocessed/failed/ from prior runs — "
            f"see {config.paths.unprocessed / 'failed'}"
        )

    progress.queue_start(files_total=len(candidates))

    if not candidates:
        progress.info("nothing to process")
        progress.queue_done(succeeded=0, failed=0)
        return QueueResult()

    if dry_run:
        for c in candidates:
            v = unprocessed_mod.validate(c, config.paths.audio_archive,
                                     max_duration_seconds=_max_duration(allow_long),
                                     on_warn=progress.warn)
            status = "ok" if v.ok else f"reject ({v.reason})"
            progress.info(f"  {c.path.name} → {status}")
        progress.queue_done(succeeded=0, failed=0)
        return QueueResult()

    # Lock acquisition is handled at the CLI boundary (see cli.py `with_run_lock`),
    # so both `brainstorm process` and `brainstorm run` share the same global
    # single-instance lock.
    result = QueueResult()
    for c in candidates:
        v = unprocessed_mod.validate(c, config.paths.audio_archive,
                                 max_duration_seconds=_max_duration(allow_long),
                                 on_warn=progress.warn)
        if not v.ok:
            if v.reason == "icloud_pending":
                progress.warn(f"{c.path.name}: {v.user_message}")
                result.icloud_pending += 1
                continue
            _route_to_failed(
                c.path, config.paths.unprocessed, progress,
                error_code=v.reason, error_message=v.user_message,
                stage="validation",
            )
            progress.file_failed(c.path.name, "validation", v.user_message)
            result.failed += 1
            result.failed_files.append((c.path.name, v.reason))
            continue

        try:
            run_result = run_one(c.path, config, progress)
        except BrainstormError as e:
            # Move to failed/. If the audio file is gone (move-to-archive
            # succeeded but a later step failed — should not happen with the
            # publish ordering, but be defensive), skip the move.
            if c.path.exists():
                _route_to_failed(
                    c.path, config.paths.unprocessed, progress,
                    error_code=e.code, error_message=e.user_message,
                    stage="pipeline",
                    log_path=e.log_path,
                    next_action=e.next_action or None,
                )
            progress.file_failed(c.path.name, "pipeline", e.user_message, log_path=e.log_path)
            result.failed += 1
            result.failed_files.append((c.path.name, e.code))
            continue

        # Success: append to ledger
        entry = ledger.LedgerEntry(
            slug=run_result.output_paths.slug,
            date_recorded=run_result.output_paths.recording_date.isoformat(),
            date_processed=ledger.utc_now_iso(),
            duration_seconds=run_result.duration_seconds,
            audio_path=str(run_result.output_paths.audio),
            summary_path=str(run_result.output_paths.summary),
            transcript_path=str(run_result.output_paths.transcript),
            transcription_model=run_result.transcription_model,
            summarization_model=run_result.summarization_model,
            prompt_versions=run_result.prompt_versions or {},
        )
        ledger.append(entry)
        result.succeeded += 1
        result.succeeded_files.append(c.path.name)

    progress.queue_done(succeeded=result.succeeded, failed=result.failed)
    # Queue-level summary notification. no-ops if only 1 file was processed
    # (pipeline.run_one already fired per-file start + done notifications).
    notify.notify_queue_done(succeeded=result.succeeded, failed=result.failed)
    return result


def _max_duration(allow_long: bool) -> int:
    return 24 * 3600 if allow_long else unprocessed_mod.MAX_DURATION_SECONDS_DEFAULT


def _route_to_failed(
    src: Path,
    unprocessed_folder: Path,
    progress: Progress,
    error_code: str,
    error_message: str,
    stage: str,
    log_path: str | None = None,
    next_action: str | None = None,
) -> None:
    """Move a failed file to drop/failed/ with sidecar. If the move ITSELF fails
    (review #10), don't silently swallow — write an in-place sidecar next to the
    file and warn the user, so the file isn't stuck in a silent infinite retry loop.
    """
    try:
        unprocessed_mod.move_to_failed(
            src, unprocessed_folder,
            error_code=error_code, error_message=error_message,
            stage=stage, log_path=log_path, next_action=next_action,
        )
    except (FilesystemError, OSError) as e:
        # The move failed. Surface loudly + drop a sidecar in-place so the user
        # sees the file is broken without it cycling through retries forever.
        progress.warn(
            f"couldn't move {src.name} to failed/: {e}. Writing in-place sidecar."
        )
        try:
            sidecar_in_place = src.with_suffix(src.suffix + ".error.txt")
            timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            body = (
                f"timestamp:    {timestamp}\n"
                f"error_code:   {error_code}\n"
                f"stage:        {stage}\n"
                f"message:      {error_message}\n"
                f"move_failure: {e}\n"
            )
            if log_path:
                body += f"log:          {log_path}\n"
            if next_action:
                body += f"next_action:  {next_action}\n"
            sidecar_in_place.write_text(body)
        except OSError as inner:
            progress.warn(f"in-place sidecar also failed: {inner}")
