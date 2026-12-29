"""ffmpeg/ffprobe wrappers. Convert to 16kHz mono WAV; probe duration + recording date.

Timeouts (review #8): every subprocess call has a generous timeout to avoid
hanging the CLI forever on a malformed or network-mounted file.
"""
from __future__ import annotations
import hashlib
import json
import shutil
import subprocess
from datetime import date, datetime
from pathlib import Path
from typing import Callable

from brainstorm.errors import AudioError


# Timeout budgets (seconds). Generous; failure here is probably a pathological file.
FFPROBE_TIMEOUT = 30
FFMPEG_TIMEOUT = 600  # 10 min for a 3hr file is plenty
SHA256_CHUNK = 1 << 20


def _resolve_binary(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    # Common Homebrew locations
    for p in (f"/opt/homebrew/bin/{name}", f"/usr/local/bin/{name}"):
        if Path(p).exists():
            return p
    raise AudioError(
        code=f"{name}_not_found",
        user_message=f"Couldn't find `{name}` on your system.",
        next_action=f"Install with: brew install ffmpeg",
    )


def to_16k_mono_wav(src: Path, dst: Path) -> None:
    """Convert any audio file to 16kHz mono PCM s16le WAV. Required by WhisperKit."""
    ffmpeg = _resolve_binary("ffmpeg")
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run(
            [ffmpeg, "-y", "-i", str(src),
             "-ac", "1", "-ar", "16000",
             "-c:a", "pcm_s16le",
             str(dst)],
            capture_output=True, text=True,
            timeout=FFMPEG_TIMEOUT,
        )
    except subprocess.TimeoutExpired as e:
        raise AudioError(
            code="ffmpeg_timeout",
            user_message=f"ffmpeg ran for {FFMPEG_TIMEOUT}s without finishing on {src.name}.",
            next_action="The file may be on a slow network mount or corrupted in a way that hangs ffmpeg.",
        ) from e
    if proc.returncode != 0:
        raise AudioError(
            code="ffmpeg_failed",
            user_message=f"Couldn't decode {src.name}. It might be corrupt or in an unsupported format.",
            next_action="Try opening it in QuickTime first to confirm it plays.",
        )


def probe_duration(path: Path) -> float:
    """Return audio duration in seconds. Raises AudioError if probe fails."""
    ffprobe = _resolve_binary("ffprobe")
    try:
        proc = subprocess.run(
            [ffprobe, "-v", "error",
             "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1",
             str(path)],
            capture_output=True, text=True,
            timeout=FFPROBE_TIMEOUT,
        )
    except subprocess.TimeoutExpired as e:
        raise AudioError(
            code="ffprobe_timeout",
            user_message=f"ffprobe ran for {FFPROBE_TIMEOUT}s without finishing on {path.name}.",
            next_action="The file may be unreachable (network mount disconnected?) or corrupt.",
        ) from e
    if proc.returncode != 0:
        raise AudioError(
            code="ffprobe_failed",
            user_message=f"Couldn't probe {path.name} for duration.",
            next_action="The file may be corrupt or unsupported.",
        )
    try:
        return float(proc.stdout.strip())
    except ValueError as e:
        raise AudioError(
            code="ffprobe_bad_output",
            user_message=f"ffprobe didn't return a duration for {path.name}.",
        ) from e


def recording_date(
    path: Path,
    on_fallback: Callable[[str], None] | None = None,
) -> date:
    """Get recording date from audio metadata, falling back to file birthtime.

    If `on_fallback` is provided and we have to fall back to filesystem timestamps,
    it's called with a one-line description (review #6 — silent fallback was too
    quiet, e.g. files copied from backups got today's date).
    """
    ffprobe = _resolve_binary("ffprobe")
    try:
        proc = subprocess.run(
            [ffprobe, "-v", "quiet",
             "-print_format", "json",
             "-show_format",
             str(path)],
            capture_output=True, text=True,
            timeout=FFPROBE_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        proc = None  # fall through to filesystem timestamp

    if proc is not None and proc.returncode == 0:
        # Review #19: only catch what can actually fail. `.get()` everywhere
        # means no KeyError; if someone changes that later the breakage will
        # be visible rather than silently turning into a stat-fallback.
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError:
            data = None

        if data is not None:
            tags = data.get("format", {}).get("tags", {})
            for key in ("creation_time", "date", "DATE"):
                if key in tags:
                    raw = tags[key]
                    for fmt in ("%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ",
                                "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
                        try:
                            return datetime.strptime(raw, fmt).date()
                        except ValueError:
                            continue

    # Fallback: file birthtime (macOS) or mtime. Surface a warning.
    stat = path.stat()
    if hasattr(stat, "st_birthtime"):
        ts, source = stat.st_birthtime, "filesystem birthtime (file creation date on this Mac)"
    else:
        ts, source = stat.st_mtime, "filesystem mtime (last-modified date)"
    fallback_date = datetime.fromtimestamp(ts).date()
    if on_fallback is not None:
        on_fallback(
            f"no recording date in {path.name} metadata; using {source} → {fallback_date.isoformat()}"
        )
    return fallback_date


def sha256_file(path: Path, chunk_size: int = SHA256_CHUNK) -> str:
    """Stream sha256 of a file. Used as the cache key."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()
