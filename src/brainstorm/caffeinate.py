"""Prevent macOS idle sleep while long-running pipeline jobs are active.

Spawns `caffeinate -i -w <our_pid>` as a child process. The `-w <pid>` flag
tells caffeinate to stay alive only as long as the given PID is alive, so we
don't need explicit cleanup — when the brainstorm CLI exits, caffeinate exits
too, and the sleep-prevention assertion is released.

Scope of `-i`:
- Prevents idle sleep (display off / user away → sleep)
- Does NOT prevent clamshell sleep (lid closed) — fundamental macOS behavior
- Does NOT prevent pmset-forced sleep (e.g. low battery)

If the Mac does sleep (clamshell or forced), the pipeline's subprocesses
(whisperkit-cli, mlx-lm in-process) pause along with everything else. On
wake, they resume where they left off.
"""
from __future__ import annotations
import os
import shutil
import subprocess
from typing import Optional


_spawned: Optional[subprocess.Popen] = None


def spawn_keep_awake() -> Optional[subprocess.Popen]:
    """Spawn caffeinate as a child of the current process. Idempotent.

    Returns the Popen if spawned (or already spawned), None if caffeinate
    isn't available on this system (non-macOS, unlikely in production).
    """
    global _spawned
    if _spawned is not None and _spawned.poll() is None:
        return _spawned  # already running

    binary = shutil.which("caffeinate")
    if binary is None:
        return None

    try:
        # -i: prevent idle sleep
        # -w <pid>: exit when pid is gone
        _spawned = subprocess.Popen(
            [binary, "-i", "-w", str(os.getpid())],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return _spawned
    except OSError:
        return None
