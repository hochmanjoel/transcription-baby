"""Progress emission. Three modes: plain (default), --json, -v/--verbose.

CRITICAL: every emission goes through this module. Bare print() in pipeline
modules is forbidden. Phase 0 spike learned the hard way that block-buffered
stdout disguises a working CLI as a hung one.

Cross-process visibility: every Progress instance also writes a small status
JSON to `state_dir/current_run.json` on each relevant transition. This is what
the menu bar app (or any other observer) reads to know the live state of any
running brainstorm process — regardless of who spawned it (CLI directly, the
Shortcut, the menu bar's Process button).
"""
from __future__ import annotations
import json
import os
import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any


class Mode(str, Enum):
    PLAIN = "plain"
    JSON = "json"
    VERBOSE = "verbose"


def _safe_print(*args, **kwargs) -> None:
    """print() that survives closed stdout/stderr. Used everywhere in this
    module because the CLI may outlive its parent (e.g. menu bar app crash)
    and we don't want stdout/stderr writes to take the pipeline down."""
    try:
        print(*args, **kwargs)
    except (BrokenPipeError, OSError):
        pass


def reconfigure_buffering() -> None:
    """Force line-buffered stdout AND stderr. Call at CLI entry, every time.

    Also ignore SIGPIPE so the CLI survives its parent process (e.g. the menu
    bar app) dying or going away mid-run. Default Python behavior on SIGPIPE is
    to terminate, which would kill a 25-min pipeline just because whoever
    spawned us crashed. Writes to a closed stdout still raise BrokenPipeError,
    caught in `_json()` below.
    """
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)
    import signal
    try:
        signal.signal(signal.SIGPIPE, signal.SIG_IGN)
    except (AttributeError, ValueError):
        # SIGPIPE not available on Windows; ValueError if not in main thread
        pass


@dataclass
class Progress:
    """Single-instance emitter. Created at CLI entry, passed through pipeline."""

    mode: Mode = Mode.PLAIN
    status_path: Path | None = None  # if None, status-file emission is disabled

    _stage_start: float | None = None
    _current_stage: str | None = None
    _status_state: dict = field(default_factory=dict)

    # ----- stage transitions -----

    def stage(self, name: str, eta_hint: str | None = None, **detail: Any) -> None:
        """Mark the start of a new stage."""
        self._stage_start = time.monotonic()
        self._current_stage = name
        if self.mode == Mode.JSON:
            self._json({"type": "stage", "stage": name, **detail})
        else:
            ts = time.strftime("%H:%M:%S")
            extra = f" ({eta_hint})" if eta_hint else ""
            _safe_print(f"[{ts}] {name}...{extra}", file=sys.stderr, flush=True)
            if self.mode == Mode.VERBOSE and detail:
                for k, v in detail.items():
                    _safe_print(f"           {k}={v}", file=sys.stderr, flush=True)
        # Update status file
        self._status_state["stage"] = name
        self._status_state["stage_started_at"] = _utc_now_iso()
        # Carry chunk_total when stage emits it (extract stage does this).
        if "chunk_total" in detail:
            self._status_state["chunk_total"] = detail["chunk_total"]
            self._status_state["chunk_index"] = None
        self._write_status()

    def tick(self, progress: float | None = None, **detail: Any) -> None:
        """Mid-stage progress update. progress is 0..1 if known."""
        if self.mode == Mode.JSON:
            self._json({"type": "stage", "stage": self._current_stage,
                        "progress": progress, **detail})
        elif self.mode == Mode.VERBOSE:
            extras = ", ".join(f"{k}={v}" for k, v in detail.items())
            pct = f"{int(progress * 100)}%" if progress is not None else ""
            line = " ".join(filter(None, [pct, extras]))
            if line:
                _safe_print(f"           {line}", file=sys.stderr, flush=True)
        # Update status file with chunk progress if emitted
        if "chunk_index" in detail:
            self._status_state["chunk_index"] = detail["chunk_index"]
            self._write_status()

    def done(self, **detail: Any) -> None:
        """Mark end of current stage with elapsed time."""
        elapsed = (time.monotonic() - self._stage_start) if self._stage_start else 0
        if self.mode == Mode.JSON:
            self._json({"type": "stage_done", "stage": self._current_stage,
                        "elapsed_seconds": round(elapsed, 1), **detail})
        else:
            _safe_print(f"           done in {elapsed:.1f}s", file=sys.stderr, flush=True)
        self._stage_start = None
        self._current_stage = None

    # ----- file-level + queue-level events (Phase 2) -----

    def queue_start(self, files_total: int) -> None:
        if self.mode == Mode.JSON:
            self._json({"type": "queue_start", "files_total": files_total})
        else:
            _safe_print(f"queue: {files_total} file(s) to process", file=sys.stderr, flush=True)
        self._status_state = {
            "pid": os.getpid(),
            "started_at": _utc_now_iso(),
            "files_total": files_total,
            "files_processed": 0,
        }
        self._write_status()

    def file_start(self, file: str, duration: float | None = None) -> None:
        if self.mode == Mode.JSON:
            self._json({"type": "file_start", "file": file, "duration": duration})
        else:
            extra = f" ({_fmt_duration(duration)})" if duration else ""
            _safe_print(f"\n=== {file}{extra} ===", file=sys.stderr, flush=True)
        # If `process` invoked us directly (no queue_start), seed the state.
        if "pid" not in self._status_state:
            self._status_state = {
                "pid": os.getpid(),
                "started_at": _utc_now_iso(),
                "files_total": 1,
                "files_processed": 0,
            }
        self._status_state["file"] = file
        self._status_state["file_duration_seconds"] = duration
        self._status_state["stage"] = None
        self._status_state["chunk_index"] = None
        self._status_state["chunk_total"] = None
        self._write_status()

    def file_done(self, file: str, slug: str, summary_path: str) -> None:
        if self.mode == Mode.JSON:
            self._json({"type": "file_done", "file": file, "slug": slug,
                        "summary_path": summary_path})
        else:
            _safe_print(f"  → {summary_path}", file=sys.stderr, flush=True)
        self._status_state["files_processed"] = self._status_state.get("files_processed", 0) + 1
        self._status_state["file"] = None
        self._status_state["stage"] = None
        # If this was the last file in a single-file run, clear immediately.
        # Otherwise leave the queue counters in place so the next file_start updates them.
        if self._status_state.get("files_total") == self._status_state.get("files_processed"):
            self.clear_status()
        else:
            self._write_status()

    def file_failed(self, file: str, stage: str, error: str, log_path: str | None = None) -> None:
        if self.mode == Mode.JSON:
            self._json({"type": "file_failed", "file": file, "stage": stage,
                        "error": error, "log_path": log_path})
        else:
            _safe_print(f"  ✗ failed at {stage}: {error}", file=sys.stderr, flush=True)
            if log_path:
                _safe_print(f"    log: {log_path}", file=sys.stderr, flush=True)
        # Treat as a "file accounted for" — increment processed counter
        self._status_state["files_processed"] = self._status_state.get("files_processed", 0) + 1
        self._status_state["file"] = None
        self._status_state["stage"] = None
        if self._status_state.get("files_total") == self._status_state.get("files_processed"):
            self.clear_status()
        else:
            self._write_status()

    def queue_done(self, succeeded: int, failed: int) -> None:
        if self.mode == Mode.JSON:
            self._json({"type": "queue_done", "succeeded": succeeded, "failed": failed})
        else:
            _safe_print(f"\nqueue done: {succeeded} succeeded, {failed} failed",
                  file=sys.stderr, flush=True)
        self.clear_status()

    # ----- log-level (warnings, info) -----

    def warn(self, message: str) -> None:
        if self.mode == Mode.JSON:
            self._json({"type": "log", "level": "warn", "message": message})
        else:
            _safe_print(f"  ⚠ {message}", file=sys.stderr, flush=True)

    def info(self, message: str) -> None:
        if self.mode == Mode.JSON:
            self._json({"type": "log", "level": "info", "message": message})
        elif self.mode == Mode.VERBOSE:
            _safe_print(f"  · {message}", file=sys.stderr, flush=True)

    # ----- internal -----

    def _json(self, payload: dict) -> None:
        payload.setdefault("ts", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        try:
            _safe_print(json.dumps(payload), file=sys.stdout, flush=True)
        except (BrokenPipeError, OSError):
            # Parent went away; status file remains the source of truth. Keep going.
            pass

    # ----- status file (cross-process visibility) -----

    def _write_status(self) -> None:
        """Atomic write of the current status to status_path. Best-effort:
        any failure is silently ignored — status visibility is a nicety, not
        a correctness requirement."""
        if self.status_path is None:
            return
        try:
            self.status_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.status_path.parent / f".tmp-{uuid.uuid4().hex}-current_run.json"
            tmp.write_text(json.dumps(self._status_state, indent=2))
            os.replace(tmp, self.status_path)
        except OSError:
            pass

    def clear_status(self) -> None:
        """Remove the status file (means: idle / no run in progress)."""
        self._status_state = {}
        if self.status_path is None:
            return
        try:
            self.status_path.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            pass


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fmt_duration(seconds: float | None) -> str:
    if not seconds:
        return ""
    m, s = divmod(int(seconds), 60)
    return f"{m:02d}:{s:02d}"
