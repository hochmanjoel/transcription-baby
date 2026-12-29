"""Single-instance lock for `brainstorm run`.

Uses fcntl.flock(LOCK_EX | LOCK_NB) and a PID file. If the lock is held but
the PID is dead (process crashed without releasing), reclaim it.

Design notes (from review #9):
- The lock file is left on disk after release. Stale-PID detection on the next
  acquire handles cleanup. Unlinking on release races against a concurrent
  acquirer that may have already opened the same path.
- We do NOT unlink the lockfile before opening it. Acquirers always open with
  O_CREAT, take the flock (which is per-open-file-description; macOS flock
  semantics give mutual exclusion across processes), and rewrite the PID under
  the lock. If a stale PID was recorded, the new acquirer overwrites it.
"""
from __future__ import annotations
import errno
import fcntl
import os
from contextlib import contextmanager
from pathlib import Path

from brainstorm.errors import FilesystemError


@contextmanager
def acquire(lock_path: Path):
    """Context manager that holds an exclusive flock for the duration of the block.

    Raises FilesystemError if the lock is held by a live process.
    """
    lock_path.parent.mkdir(parents=True, exist_ok=True)

    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o644)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            if e.errno in (errno.EWOULDBLOCK, errno.EAGAIN):
                # Lock is held — read the PID to see if it's alive
                try:
                    stored = os.read(fd, 64).decode("utf-8", errors="ignore").strip()
                    stored_pid = int(stored) if stored else 0
                except (OSError, ValueError):
                    stored_pid = 0

                if stored_pid > 0 and not _pid_alive(stored_pid):
                    # Stale lock from a dead process. The flock is also dead with
                    # the process (kernel released it on exit). Retry once.
                    try:
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except OSError:
                        # Some other process raced in and acquired — surface as held
                        raise FilesystemError(
                            code="run_lock_held",
                            user_message=f"Another `brainstorm run` just acquired the lock.",
                            next_action="Wait for it to finish.",
                        )
                else:
                    raise FilesystemError(
                        code="run_lock_held",
                        user_message=f"Another `brainstorm run` is in progress (PID {stored_pid or 'unknown'}).",
                        next_action=f"Wait for it to finish, or remove {lock_path} if you're sure it's stale.",
                    ) from e
            else:
                raise

        # Write our PID under the lock
        os.lseek(fd, 0, os.SEEK_SET)
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()}\n".encode())
        os.fsync(fd)

        try:
            yield
        finally:
            # Don't unlink the file. Just release the flock; the kernel does that
            # on close anyway. Leave the lockfile in place so concurrent acquirers
            # who already O_CREAT'd a different inode don't slip past us. Stale-PID
            # detection on next acquire handles cleanup.
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
    finally:
        try:
            os.close(fd)
        except OSError:
            pass


def _pid_alive(pid: int) -> bool:
    """Return True if a process with this PID is currently running."""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        # Process exists but we can't signal it — still alive
        return True
