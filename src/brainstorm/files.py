"""Filename pattern + collision suffix + atomic move into vault/archive."""
from __future__ import annotations
import os
import shutil
import time
import uuid
from datetime import date
from pathlib import Path

from brainstorm.errors import FilesystemError


def base_stem(recording_date: date, slug: str, suffix: int = 0) -> str:
    """Return YYYY-MM-DD-<slug>[-N]."""
    s = slug if suffix == 0 else f"{slug}-{suffix + 1}"
    return f"{recording_date.isoformat()}-{s}"


def transcript_name(stem: str) -> str:
    return f"{stem}-transcript.md"


def summary_name(stem: str) -> str:
    return f"{stem}-summary.md"


def audio_name(stem: str, ext: str) -> str:
    return f"{stem}-audio{ext}"


def raw_hidden_name(stem: str) -> str:
    return f".{stem}-raw.md"


def resolve_collision_suffix(
    recording_date: date,
    slug: str,
    vault: Path,
    archive: Path,
) -> int:
    """Return the smallest suffix N where none of the four files exist anywhere."""
    for n in range(0, 100):
        stem = base_stem(recording_date, slug, n)
        candidates = [
            vault / transcript_name(stem),
            vault / summary_name(stem),
            vault / raw_hidden_name(stem),
        ]
        for f in archive.glob(f"{stem}-audio.*"):
            candidates.append(f)
        if not any(c.exists() for c in candidates):
            return n
    raise FilesystemError(
        code="too_many_collisions",
        user_message=f"Couldn't find a free filename for {recording_date} / {slug} after 100 attempts.",
        next_action="Manually delete or rename old files in the vault.",
    )


def atomic_write(path: Path, content: str) -> None:
    """Write content via tmp file + os.replace (atomic on same FS)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".tmp-{uuid.uuid4().hex}-{path.name}"
    tmp.write_text(content)
    os.replace(tmp, path)


def move_audio_atomic(src: Path, dst: Path) -> None:
    """Move audio file. Cross-volume safe (review #11): for same-FS moves uses
    os.replace (atomic), for cross-FS moves copies to a tmp file on the
    destination volume, fsyncs, atomically renames into place, then unlinks
    the source. Either way, no half-moved state is observable.
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        raise FilesystemError(
            code="audio_dst_exists",
            user_message=f"Refusing to overwrite existing audio at {dst}.",
        )

    if _same_volume(src, dst.parent):
        # Atomic same-FS rename
        try:
            os.replace(str(src), str(dst))
            return
        except OSError as e:
            raise FilesystemError(
                code="audio_move_failed",
                user_message=f"Couldn't move {src.name} → {dst}: {e}",
            ) from e

    # Cross-volume: copy to staging on destination FS, fsync, replace, unlink
    staging = dst.parent / f".tmp-{uuid.uuid4().hex}-{dst.name}"
    try:
        try:
            shutil.copy2(str(src), str(staging))
            with open(staging, "rb") as f:
                os.fsync(f.fileno())
        except OSError as e:
            staging.unlink(missing_ok=True)
            raise FilesystemError(
                code="audio_copy_failed",
                user_message=f"Cross-volume copy of {src.name} failed: {e}",
            ) from e

        try:
            os.replace(str(staging), str(dst))
        except OSError as e:
            staging.unlink(missing_ok=True)
            raise FilesystemError(
                code="audio_publish_failed",
                user_message=f"Couldn't publish {src.name} to archive: {e}",
            ) from e

        try:
            src.unlink()
        except OSError:
            # Source delete failed; the audio is safely in the archive though.
            # Leave the source in place — no data loss.
            pass
    except FilesystemError:
        raise
    except Exception as e:
        # Any other unexpected failure during staging
        staging.unlink(missing_ok=True)
        raise FilesystemError(
            code="audio_move_unexpected",
            user_message=f"Unexpected error moving {src.name}: {e}",
        ) from e


def _same_volume(a: Path, b: Path) -> bool:
    """Return True if a and b are on the same filesystem (st_dev match)."""
    try:
        return os.stat(a).st_dev == os.stat(b).st_dev
    except OSError:
        return False


def publish_outputs(
    vault: Path,
    files: list[tuple[Path, str]],
) -> None:
    """Atomically publish a group of files into the vault (review #1 + #3).

    Strategy:
    1. Write every (path, text) pair into vault/.staging-<uuid>/<basename>
    2. fsync each file (so data hits disk before we publish names)
    3. os.replace each from staging into its final path

    If any step fails, we roll back: unlink any already-published files and
    raise FilesystemError. The staging directory is always cleaned up.

    `files` is a list of (final_path, content) tuples. All final paths must
    be under `vault` (or its descendants — we don't enforce same dir).
    """
    if not files:
        return
    staging = vault / f".staging-{uuid.uuid4().hex}"
    staging.mkdir(parents=True, exist_ok=True)

    staged: list[tuple[Path, Path]] = []  # (staged_path, final_path)
    try:
        # Write + fsync each
        for final_path, content in files:
            staged_path = staging / final_path.name
            with open(staged_path, "w") as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
            staged.append((staged_path, final_path))

        # Publish: atomic renames into final positions
        published: list[Path] = []
        try:
            for staged_path, final_path in staged:
                final_path.parent.mkdir(parents=True, exist_ok=True)
                os.replace(str(staged_path), str(final_path))
                published.append(final_path)
        except OSError as e:
            # Roll back any files we already published
            for p in published:
                try:
                    p.unlink()
                except OSError:
                    pass
            raise FilesystemError(
                code="publish_partial",
                user_message=f"Couldn't publish all output files atomically: {e}",
                next_action="Check disk space and write permissions on the vault.",
            ) from e
    finally:
        try:
            shutil.rmtree(staging, ignore_errors=True)
        except OSError:
            pass


def sweep_stale_temps(directory: Path, max_age_seconds: int = 3600) -> int:
    """Remove `.tmp-<uuid>-*` files (and `.staging-<uuid>` dirs) older than
    max_age_seconds. Idempotent. Returns count removed."""
    if not directory.exists():
        return 0
    cutoff = time.time() - max_age_seconds
    removed = 0
    for f in directory.glob(".tmp-*"):
        try:
            if f.is_file() and f.stat().st_mtime < cutoff:
                f.unlink()
                removed += 1
        except OSError:
            pass
    for d in directory.glob(".staging-*"):
        try:
            if d.is_dir() and d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)
                removed += 1
        except OSError:
            pass
    return removed
