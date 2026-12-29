"""macOS native notifications via osascript.

Fires three kinds of notifications at the transitions the user actually cares
about: start, done, fail. Stage-level progress (Transcribing / Extracting /
etc.) lives in the menu bar dashboard — firing notifications for every stage
transition would be obnoxious.

Suppression env vars:
  - BRAINSTORM_NO_NOTIFY=1            tests, eval harness, non-interactive use
  - BRAINSTORM_NOTIFY_HANDLED_BY_APP=1  menu bar app is firing UNUserNotifications
                                      itself, so the CLI's osascript path would
                                      silently double-up (or worse, fire from
                                      Script Editor with broken permissions).
                                      Set automatically by the Swift app's
                                      PipelineRunner; do not set by hand.

Direct CLI users (no menu bar app in the spawn chain) still get osascript
notifications as a best-effort fallback — they're typically watching the
terminal, so a missing notification is a minor cosmetic miss.
"""
from __future__ import annotations
import os
import shutil
import subprocess
from pathlib import Path


APP_TITLE = "Transcription Baby"
ENV_DISABLE = "BRAINSTORM_NO_NOTIFY"
ENV_HANDLED_BY_APP = "BRAINSTORM_NOTIFY_HANDLED_BY_APP"


def _notify(title: str, subtitle: str = "", message: str = "") -> None:
    """Fire a macOS notification via osascript. Silent no-op if disabled or unavailable."""
    if os.environ.get(ENV_DISABLE):
        return
    if os.environ.get(ENV_HANDLED_BY_APP):
        return
    binary = shutil.which("osascript")
    if binary is None:
        return

    # AppleScript string escaping: backslash + double-quote
    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace('"', '\\"')

    parts = [f'display notification "{esc(message)}"', f'with title "{esc(title)}"']
    if subtitle:
        parts.append(f'subtitle "{esc(subtitle)}"')
    script = " ".join(parts)

    try:
        subprocess.run(
            [binary, "-e", script],
            capture_output=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        # Notifications are best-effort. Never fail the pipeline over them.
        pass


def notify_start(filename: str) -> None:
    """Fired when a file begins processing."""
    _notify(APP_TITLE, subtitle="Starting", message=filename)


def notify_done(slug: str, summary_path: Path | str) -> None:
    """Fired when a file completes successfully."""
    summary_name = Path(str(summary_path)).name
    _notify(APP_TITLE, subtitle=f"Done: {slug}", message=summary_name)


def notify_fail(filename: str, reason: str) -> None:
    """Fired when a file fails mid-pipeline."""
    # Truncate long reasons so the notification card fits
    short = reason if len(reason) <= 120 else reason[:117] + "…"
    _notify(APP_TITLE, subtitle=f"Failed: {filename}", message=short)


def notify_queue_done(succeeded: int, failed: int) -> None:
    """Fired when a batch run finishes. Only fire if >1 file was processed;
    single-file runs already notified via notify_done/notify_fail."""
    if succeeded + failed <= 1:
        return
    if failed == 0:
        _notify(APP_TITLE, subtitle="Queue done", message=f"{succeeded} succeeded")
    else:
        _notify(APP_TITLE, subtitle="Queue done",
                message=f"{succeeded} succeeded, {failed} failed")
