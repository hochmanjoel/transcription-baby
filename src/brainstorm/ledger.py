"""Recent-runs ledger. Atomic JSON file at state_dir/recent.json.

CLI is the sole writer. Menu bar app (Phase 3) reads only.
Schema versioned for forward compatibility.
"""
from __future__ import annotations
import json
import os
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from brainstorm import paths


LEDGER_VERSION = 1
RING_BUFFER_SIZE = 50


@dataclass
class LedgerEntry:
    slug: str
    date_recorded: str           # ISO 8601 date
    date_processed: str          # ISO 8601 datetime UTC
    duration_seconds: float
    audio_path: str
    summary_path: str
    transcript_path: str
    transcription_model: str
    summarization_model: str
    prompt_versions: dict[str, str]


def _ledger_path() -> Path:
    return paths.state_dir() / "recent.json"


def read(path: Path | None = None) -> list[LedgerEntry]:
    """Return entries, newest first. Empty list if missing/corrupt."""
    p = path or _ledger_path()
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text())
        if data.get("version") != LEDGER_VERSION:
            return []  # incompatible — caller decides what to do
        return [LedgerEntry(**e) for e in data.get("entries", [])]
    except (json.JSONDecodeError, TypeError):
        return []


def append(entry: LedgerEntry, path: Path | None = None) -> None:
    """Atomic append to the ring buffer. Newest first; trims to RING_BUFFER_SIZE."""
    p = path or _ledger_path()
    p.parent.mkdir(parents=True, exist_ok=True)

    existing = read(p)
    entries = [entry, *existing][:RING_BUFFER_SIZE]
    payload = {
        "version": LEDGER_VERSION,
        "entries": [asdict(e) for e in entries],
    }

    tmp = p.parent / f".tmp-{uuid.uuid4().hex}-recent.json"
    tmp.write_text(json.dumps(payload, indent=2))
    os.replace(tmp, p)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
