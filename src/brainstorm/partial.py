"""Cache the raw transcript to disk after Whisper finishes so an LLM-stage
failure doesn't waste the (~6 min on M3 for 30 min audio) Whisper run.

Keyed by audio SHA-256: when the user re-drops the same audio file into
unprocessed/ after a failure, we recompute the SHA, find the cached transcript,
and skip transcribe entirely. The cache is cleared on successful publish.

Stored under `state_dir/partial/<sha>.json`. Self-contained JSON — no schema
migration story for v1; if the format ever changes, stale entries will fail
to deserialize and we'll fall through to re-transcribing, which is correct.
"""
from __future__ import annotations
import json
from pathlib import Path

from brainstorm.models import RawTranscript


PARTIAL_SUBDIR = "partial"


def _path_for(state_dir: Path, audio_sha256: str) -> Path:
    return state_dir / PARTIAL_SUBDIR / f"{audio_sha256}.json"


def save(state_dir: Path, transcript: RawTranscript) -> Path | None:
    """Write `transcript` to disk so a later LLM-stage failure can resume.

    Best-effort: any I/O error returns None and the caller continues. A
    failed cache write must never break the pipeline.
    """
    out = _path_for(state_dir, transcript.audio_sha256)
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        # mode="json" so date/Path serialize correctly
        out.write_text(transcript.model_dump_json())
    except OSError:
        return None
    return out


def load(state_dir: Path, audio_sha256: str) -> RawTranscript | None:
    """Return the cached transcript for this audio SHA, or None if absent or
    unreadable. Stale/incompatible cache entries are silently ignored — the
    pipeline will just re-transcribe."""
    src = _path_for(state_dir, audio_sha256)
    if not src.exists():
        return None
    try:
        data = json.loads(src.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    try:
        return RawTranscript.model_validate(data)
    except Exception:
        return None


def clear(state_dir: Path, audio_sha256: str) -> None:
    """Remove the cached transcript for this audio SHA. Idempotent."""
    target = _path_for(state_dir, audio_sha256)
    try:
        target.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        pass
