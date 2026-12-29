"""Unit tests for the run lock."""
import os
import multiprocessing
import time
from pathlib import Path

import pytest

from brainstorm import lock
from brainstorm.errors import FilesystemError


def _hold_lock_for_test(lock_path_str: str, barrier_path_str: str, hold_seconds: float) -> None:
    """Module-level so multiprocessing.spawn can pickle it."""
    with lock.acquire(Path(lock_path_str)):
        Path(barrier_path_str).write_text("ready")
        time.sleep(hold_seconds)


def test_basic_acquire_release(tmp_path):
    lock_path = tmp_path / "test.lock"
    with lock.acquire(lock_path):
        assert lock_path.exists()
    # Lock file persists after release by design (review #9 — don't unlink on release).
    # Stale-PID detection on the next acquire handles cleanup.
    assert lock_path.exists()


def test_reacquire_after_release(tmp_path):
    """Same process can re-acquire after releasing — proves the lock is actually released."""
    lock_path = tmp_path / "test.lock"
    with lock.acquire(lock_path):
        pass
    # Should not raise
    with lock.acquire(lock_path):
        assert int(lock_path.read_text().strip()) == os.getpid()


def test_pid_recorded(tmp_path):
    lock_path = tmp_path / "test.lock"
    with lock.acquire(lock_path):
        assert int(lock_path.read_text().strip()) == os.getpid()


def test_stale_lock_reclaimed(tmp_path):
    """A lockfile with a dead PID should be reclaimable."""
    lock_path = tmp_path / "test.lock"
    # Write a known-dead PID. PID 0 is invalid; any never-allocated high PID also works.
    lock_path.write_text("99999999\n")
    with lock.acquire(lock_path):
        # We acquired despite the stale lock — PID is now ours
        assert int(lock_path.read_text().strip()) == os.getpid()


def test_concurrent_acquire_blocks(tmp_path):
    """A second acquire() while the first is held should raise FilesystemError."""
    lock_path = tmp_path / "test.lock"
    barrier = tmp_path / "ready"
    proc = multiprocessing.Process(
        target=_hold_lock_for_test,
        args=(str(lock_path), str(barrier), 2.0),
    )
    proc.start()

    try:
        # Wait for the subprocess to acquire
        deadline = time.time() + 5
        while not barrier.exists() and time.time() < deadline:
            time.sleep(0.05)
        assert barrier.exists(), "subprocess never acquired the lock"

        # Now we try — should get FilesystemError
        with pytest.raises(FilesystemError) as exc:
            with lock.acquire(lock_path):
                pass
        assert exc.value.code == "run_lock_held"
    finally:
        proc.join(timeout=5)
        if proc.is_alive():
            proc.terminate()
            proc.join()


def test_pid_alive_check():
    assert lock._pid_alive(os.getpid()) is True
    assert lock._pid_alive(99999999) is False
    assert lock._pid_alive(0) is False
    assert lock._pid_alive(-1) is False
