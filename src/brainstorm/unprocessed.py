"""Scan the unprocessed folder and validate each candidate file.

Validation per file (PRD §4.1 + Phase 2 plan):
1. Extension whitelist
2. Readable + size > 1 KB
3. iCloud download status (skip placeholders, do not move to failed/)
4. ffprobe duration; >3hr requires --allow-long
5. Disk space check on archive volume
6. Recording date extraction (best-effort)

Skip rules: hidden files (dot prefix), files inside the failed/ subfolder,
common metadata files like .DS_Store.
"""
from __future__ import annotations
import shutil
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Callable

from brainstorm import audio


SUPPORTED_EXTENSIONS = {".mp3", ".m4a", ".wav", ".flac", ".aac", ".ogg", ".mp4"}
MAX_DURATION_SECONDS_DEFAULT = 3 * 3600  # 3 hours
MIN_FILE_SIZE_BYTES = 1024
ARCHIVE_HEADROOM_BYTES = 500 * 1024 * 1024  # 500 MB

FAILED_SUBFOLDER_NAME = "failed"
UNPROCESSED_MARKER_NAME = ".transcription-baby-unprocessed"


@dataclass
class CandidateFile:
    path: Path
    size_bytes: int


@dataclass
class ValidationResult:
    ok: bool
    reason: str = ""
    user_message: str = ""
    duration_seconds: float | None = None
    recording_date: date | None = None


def scan(unprocessed_folder: Path) -> list[CandidateFile]:
    """Return audio-extension files at the top level of unprocessed_folder, sorted by mtime."""
    if not unprocessed_folder.exists():
        return []
    candidates: list[CandidateFile] = []
    for entry in unprocessed_folder.iterdir():
        if not entry.is_file():
            continue
        if entry.name.startswith("."):
            continue
        if entry.name == UNPROCESSED_MARKER_NAME or entry.name == "README.txt":
            continue
        if entry.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        try:
            size = entry.stat().st_size
        except OSError:
            continue
        candidates.append(CandidateFile(path=entry, size_bytes=size))
    candidates.sort(key=lambda c: c.path.stat().st_mtime)
    return candidates


def is_icloud_placeholder(path: Path) -> bool:
    """Detect a not-yet-downloaded iCloud file. Two signals:

    - Sibling file named `.X.icloud` exists
    - File itself starts with `.` and ends with `.icloud` (rare; some setups expose this)
    """
    sibling = path.parent / f".{path.name}.icloud"
    if sibling.exists():
        return True
    if path.name.startswith(".") and path.name.endswith(".icloud"):
        return True
    return False


def failed_count(unprocessed_folder: Path) -> int:
    failed_dir = unprocessed_folder / FAILED_SUBFOLDER_NAME
    if not failed_dir.exists():
        return 0
    return sum(1 for f in failed_dir.iterdir()
               if f.is_file() and not f.name.endswith(".error.txt"))


def validate(
    candidate: CandidateFile,
    archive_dir: Path,
    max_duration_seconds: int = MAX_DURATION_SECONDS_DEFAULT,
    on_warn: "Callable[[str], None] | None" = None,
) -> ValidationResult:
    p = candidate.path

    # 2. Readable + size
    if candidate.size_bytes < MIN_FILE_SIZE_BYTES:
        return ValidationResult(
            ok=False, reason="empty_or_unreadable",
            user_message=f"File is too small ({candidate.size_bytes} bytes) to be valid audio.",
        )

    # 3. iCloud placeholder
    if is_icloud_placeholder(p):
        return ValidationResult(
            ok=False, reason="icloud_pending",
            user_message="File is still downloading from iCloud. Try again after sync completes.",
        )

    # 4. ffprobe duration
    try:
        duration = audio.probe_duration(p)
    except Exception as e:
        return ValidationResult(
            ok=False, reason="ffprobe_failed",
            user_message=f"Couldn't probe duration: {e}",
        )
    if duration > max_duration_seconds:
        hours = duration / 3600
        return ValidationResult(
            ok=False, reason="too_long",
            user_message=f"File is {hours:.1f}hr — exceeds {max_duration_seconds//3600}hr limit. Re-run with --allow-long to proceed.",
            duration_seconds=duration,
        )

    # 5. Disk space on archive volume
    try:
        usage = shutil.disk_usage(archive_dir if archive_dir.exists() else archive_dir.parent)
        needed = candidate.size_bytes + ARCHIVE_HEADROOM_BYTES
        if usage.free < needed:
            return ValidationResult(
                ok=False, reason="insufficient_disk",
                user_message=f"Not enough disk on archive volume: need {needed//(1024*1024)} MB, have {usage.free//(1024*1024)} MB.",
            )
    except OSError:
        pass  # disk_usage failures are non-fatal — let the move attempt fail later if it's real

    # 6. Recording date (non-fatal). Surface fallback warnings if a callback was given.
    rec_date: date | None = None
    try:
        rec_date = audio.recording_date(p, on_fallback=on_warn)
    except Exception:
        pass

    return ValidationResult(
        ok=True, duration_seconds=duration, recording_date=rec_date,
    )


def ensure_unprocessed_marker(unprocessed_folder: Path) -> None:
    """Write the zero-byte sentinel file. Idempotent. NO README inside —
    the top-level README at the vault root covers everything."""
    unprocessed_folder.mkdir(parents=True, exist_ok=True)
    marker = unprocessed_folder / UNPROCESSED_MARKER_NAME
    if not marker.exists():
        marker.touch()


def move_to_failed(
    src: Path,
    unprocessed_folder: Path,
    error_code: str,
    error_message: str,
    stage: str = "",
    log_path: str | None = None,
    next_action: str | None = None,
) -> Path:
    """Move a file to unprocessed_folder/failed/ with an .error.txt sidecar."""
    failed_dir = unprocessed_folder / FAILED_SUBFOLDER_NAME
    failed_dir.mkdir(parents=True, exist_ok=True)

    dst = failed_dir / src.name
    # Disambiguate if a same-named file already exists in failed/
    n = 2
    while dst.exists():
        dst = failed_dir / f"{src.stem}-{n}{src.suffix}"
        n += 1

    shutil.move(str(src), str(dst))

    sidecar = dst.with_suffix(dst.suffix + ".error.txt")
    from datetime import datetime, timezone
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = (
        f"timestamp:    {timestamp}\n"
        f"error_code:   {error_code}\n"
        f"stage:        {stage or 'validation'}\n"
        f"message:      {error_message}\n"
    )
    if log_path:
        body += f"log:          {log_path}\n"
    if next_action:
        body += f"next_action:  {next_action}\n"
    sidecar.write_text(body)
    return dst
