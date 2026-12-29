"""Unit tests for the unprocessed-folder scan + validation. Skips ffprobe-dependent
tests unless ffmpeg/ffprobe are available."""
import shutil
from pathlib import Path

import pytest

from brainstorm import unprocessed

HAS_FFPROBE = shutil.which("ffprobe") is not None
ffprobe_required = pytest.mark.skipif(not HAS_FFPROBE, reason="ffprobe not on PATH")


def _touch_audio(path: Path, size_bytes: int = 2048) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x00" * size_bytes)
    return path


def test_scan_returns_only_audio_files(tmp_path):
    _touch_audio(tmp_path / "a.m4a")
    _touch_audio(tmp_path / "b.mp3")
    _touch_audio(tmp_path / "c.txt")  # not audio
    (tmp_path / "README.txt").write_text("ignored")
    candidates = unprocessed.scan(tmp_path)
    names = sorted(c.path.name for c in candidates)
    assert names == ["a.m4a", "b.mp3"]


def test_scan_skips_hidden_files(tmp_path):
    _touch_audio(tmp_path / "visible.m4a")
    _touch_audio(tmp_path / ".hidden.m4a")
    _touch_audio(tmp_path / ".DS_Store")
    candidates = unprocessed.scan(tmp_path)
    names = [c.path.name for c in candidates]
    assert names == ["visible.m4a"]


def test_scan_skips_unprocessed_marker_and_readme(tmp_path):
    _touch_audio(tmp_path / "real.m4a")
    (tmp_path / unprocessed.UNPROCESSED_MARKER_NAME).touch()
    (tmp_path / "README.txt").write_text("hi")
    candidates = unprocessed.scan(tmp_path)
    names = [c.path.name for c in candidates]
    assert names == ["real.m4a"]


def test_scan_skips_subdirectories(tmp_path):
    _touch_audio(tmp_path / "top.m4a")
    sub = tmp_path / "failed"
    sub.mkdir()
    _touch_audio(sub / "old.m4a")
    candidates = unprocessed.scan(tmp_path)
    assert [c.path.name for c in candidates] == ["top.m4a"]


def test_scan_returns_empty_when_dir_missing(tmp_path):
    candidates = unprocessed.scan(tmp_path / "no-such-dir")
    assert candidates == []


def test_icloud_placeholder_via_sibling(tmp_path):
    real = _touch_audio(tmp_path / "memo.m4a")
    sibling = tmp_path / ".memo.m4a.icloud"
    sibling.touch()
    assert unprocessed.is_icloud_placeholder(real) is True


def test_icloud_placeholder_no_sibling(tmp_path):
    real = _touch_audio(tmp_path / "memo.m4a")
    assert unprocessed.is_icloud_placeholder(real) is False


def test_validate_rejects_too_small(tmp_path):
    p = _touch_audio(tmp_path / "tiny.m4a", size_bytes=10)
    candidate = unprocessed.CandidateFile(path=p, size_bytes=10)
    result = unprocessed.validate(candidate, archive_dir=tmp_path)
    assert result.ok is False
    assert result.reason == "empty_or_unreadable"


def test_validate_rejects_icloud_pending(tmp_path):
    p = _touch_audio(tmp_path / "memo.m4a")
    (tmp_path / ".memo.m4a.icloud").touch()
    candidate = unprocessed.CandidateFile(path=p, size_bytes=2048)
    result = unprocessed.validate(candidate, archive_dir=tmp_path)
    assert result.ok is False
    assert result.reason == "icloud_pending"


@ffprobe_required
def test_validate_rejects_unprobeable_file(tmp_path):
    """A 'fake' audio file that ffprobe can't parse should be rejected with ffprobe_failed."""
    p = _touch_audio(tmp_path / "bogus.m4a", size_bytes=4096)
    candidate = unprocessed.CandidateFile(path=p, size_bytes=4096)
    result = unprocessed.validate(candidate, archive_dir=tmp_path)
    assert result.ok is False
    assert result.reason == "ffprobe_failed"


def test_failed_count_counts_audio_only(tmp_path):
    failed = tmp_path / unprocessed.FAILED_SUBFOLDER_NAME
    failed.mkdir()
    _touch_audio(failed / "a.m4a")
    _touch_audio(failed / "b.mp3")
    (failed / "a.m4a.error.txt").write_text("err")
    assert unprocessed.failed_count(tmp_path) == 2  # sidecars not counted


def test_move_to_failed_creates_subfolder_and_sidecar(tmp_path):
    folder = tmp_path / "unprocessed"
    folder.mkdir()
    src = _touch_audio(folder / "broken.m4a")
    dst = unprocessed.move_to_failed(
        src, folder,
        error_code="ffprobe_failed",
        error_message="couldn't probe",
        stage="validation",
    )
    assert dst.exists()
    assert dst.parent.name == "failed"
    assert not src.exists()
    sidecar = dst.with_suffix(dst.suffix + ".error.txt")
    assert sidecar.exists()
    body = sidecar.read_text()
    assert "ffprobe_failed" in body
    assert "couldn't probe" in body
    assert "validation" in body


def test_move_to_failed_records_log_and_next_action_in_sidecar(tmp_path):
    folder = tmp_path / "unprocessed"
    folder.mkdir()
    src = _touch_audio(folder / "broken.m4a")
    dst = unprocessed.move_to_failed(
        src, folder,
        error_code="extract_json_invalid",
        error_message="model failed to produce valid JSON",
        stage="pipeline",
        log_path="/state/extract_failures/foo.txt",
        next_action="Raw model output saved to /state/extract_failures/foo.txt",
    )
    body = dst.with_suffix(dst.suffix + ".error.txt").read_text()
    assert "log:          /state/extract_failures/foo.txt" in body
    assert "next_action:  Raw model output saved to" in body


def test_move_to_failed_disambiguates_collisions(tmp_path):
    folder = tmp_path / "unprocessed"
    failed = folder / "failed"
    failed.mkdir(parents=True)
    _touch_audio(failed / "broken.m4a")  # already exists
    src = _touch_audio(folder / "broken.m4a")
    dst = unprocessed.move_to_failed(
        src, folder, error_code="x", error_message="x",
    )
    assert dst.name == "broken-2.m4a"


def test_ensure_unprocessed_marker_idempotent(tmp_path):
    folder = tmp_path / "unprocessed"
    unprocessed.ensure_unprocessed_marker(folder)
    assert (folder / unprocessed.UNPROCESSED_MARKER_NAME).exists()
    # Plan calls for NO README in the unprocessed folder — only sentinel
    assert not (folder / "README.txt").exists()
    # Second call doesn't fail
    unprocessed.ensure_unprocessed_marker(folder)
