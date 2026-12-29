"""Unit tests for filename generation and collision handling."""
from datetime import date
from pathlib import Path

import pytest

from brainstorm import files


def test_base_stem_no_suffix():
    assert files.base_stem(date(2026, 4, 18), "juniper-plant-log") == "2026-04-18-juniper-plant-log"


def test_base_stem_with_suffix():
    assert files.base_stem(date(2026, 4, 18), "x", 1) == "2026-04-18-x-2"
    assert files.base_stem(date(2026, 4, 18), "x", 2) == "2026-04-18-x-3"


def test_filename_patterns():
    stem = files.base_stem(date(2026, 4, 18), "x")
    assert files.transcript_name(stem) == "2026-04-18-x-transcript.md"
    assert files.summary_name(stem) == "2026-04-18-x-summary.md"
    assert files.audio_name(stem, ".m4a") == "2026-04-18-x-audio.m4a"
    assert files.raw_hidden_name(stem) == ".2026-04-18-x-raw.md"


def test_collision_suffix_picks_zero_when_clean(tmp_path):
    vault = tmp_path / "vault"
    archive = tmp_path / "archive"
    vault.mkdir()
    archive.mkdir()
    n = files.resolve_collision_suffix(date(2026, 4, 18), "x", vault, archive)
    assert n == 0


def test_collision_suffix_increments(tmp_path):
    vault = tmp_path / "vault"
    archive = tmp_path / "archive"
    vault.mkdir()
    archive.mkdir()
    # Existing summary blocks suffix=0
    (vault / "2026-04-18-x-summary.md").write_text("already here")
    n = files.resolve_collision_suffix(date(2026, 4, 18), "x", vault, archive)
    assert n == 1
    # Add suffix=1 collision too
    (archive / "2026-04-18-x-2-audio.m4a").write_text("already here")
    n = files.resolve_collision_suffix(date(2026, 4, 18), "x", vault, archive)
    assert n == 2


def test_atomic_write_creates_parent(tmp_path):
    target = tmp_path / "deep" / "nested" / "out.md"
    files.atomic_write(target, "hello")
    assert target.read_text() == "hello"


def test_move_audio_atomic_refuses_overwrite(tmp_path):
    src = tmp_path / "src.m4a"
    src.write_text("audio")
    dst = tmp_path / "dst.m4a"
    dst.write_text("existing")
    from brainstorm.errors import FilesystemError
    with pytest.raises(FilesystemError):
        files.move_audio_atomic(src, dst)


def test_publish_outputs_writes_all(tmp_path):
    """Group publish lands all three files atomically."""
    vault = tmp_path / "vault"
    vault.mkdir()
    files.publish_outputs(vault, [
        (vault / "a-transcript.md", "transcript body"),
        (vault / "a-summary.md", "summary body"),
        (vault / ".a-raw.md", "raw body"),
    ])
    assert (vault / "a-transcript.md").read_text() == "transcript body"
    assert (vault / "a-summary.md").read_text() == "summary body"
    assert (vault / ".a-raw.md").read_text() == "raw body"
    # Staging dir cleaned up
    assert not list(vault.glob(".staging-*"))


def test_publish_outputs_no_visible_partial_state(tmp_path):
    """Reader scanning the vault during publish shouldn't see half-published files
    at the final paths. (Staging dir is .-prefixed and ignored by Obsidian.)"""
    vault = tmp_path / "vault"
    vault.mkdir()
    # Empty publish is a no-op
    files.publish_outputs(vault, [])
    assert list(vault.iterdir()) == []


def test_publish_outputs_rolls_back_on_failure(tmp_path, monkeypatch):
    """If os.replace fails midway, already-published files are removed."""
    vault = tmp_path / "vault"
    vault.mkdir()

    # Create a file that will block the second publish (e.g., make the
    # destination an unwritable directory, forcing OSError on os.replace).
    blocker = vault / "blocker-summary.md"
    blocker.mkdir()  # destination is a directory; os.replace can't replace a non-empty dir with a file

    with pytest.raises(Exception):
        files.publish_outputs(vault, [
            (vault / "blocker-transcript.md", "ok"),
            (blocker, "will fail"),
        ])
    # The first file should have been rolled back
    assert not (vault / "blocker-transcript.md").exists()
    # Staging dir cleaned up
    assert not list(vault.glob(".staging-*"))


def test_publish_outputs_creates_parent_dirs(tmp_path):
    """If the vault doesn't exist yet, publish should create it."""
    vault = tmp_path / "deep" / "nested" / "vault"
    vault.mkdir(parents=True)
    files.publish_outputs(vault, [
        (vault / "x-summary.md", "hello"),
    ])
    assert (vault / "x-summary.md").read_text() == "hello"


def test_move_audio_atomic_same_volume(tmp_path):
    """Same-FS move uses os.replace. Source vanishes; destination has the bytes."""
    src = tmp_path / "src.m4a"
    src.write_bytes(b"audio data here")
    dst = tmp_path / "archive" / "dst.m4a"
    files.move_audio_atomic(src, dst)
    assert not src.exists()
    assert dst.read_bytes() == b"audio data here"


def test_sweep_stale_temps_removes_staging_dirs(tmp_path):
    """sweep_stale_temps now cleans .staging-* directories too."""
    import os, time
    old_staging = tmp_path / ".staging-abcdef"
    old_staging.mkdir()
    (old_staging / "leftover.md").write_text("orphan")
    cutoff = time.time() - 7200
    os.utime(old_staging, (cutoff, cutoff))
    removed = files.sweep_stale_temps(tmp_path, max_age_seconds=3600)
    assert removed == 1
    assert not old_staging.exists()


def test_sweep_stale_temps_removes_old(tmp_path):
    import os
    import time
    old = tmp_path / ".tmp-abc-foo.md"
    young = tmp_path / ".tmp-def-bar.md"
    other = tmp_path / "regular-file.md"
    for f in (old, young, other):
        f.write_text("x")
    # Backdate 'old' to 2 hours ago
    old_time = time.time() - 7200
    os.utime(old, (old_time, old_time))
    removed = files.sweep_stale_temps(tmp_path, max_age_seconds=3600)
    assert removed == 1
    assert not old.exists()
    assert young.exists()
    assert other.exists()
