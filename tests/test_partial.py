"""Unit tests for the partial-transcript cache (skip Whisper on retry)."""
from datetime import date

from brainstorm import partial
from brainstorm.models import RawTranscript, Segment


def _make_transcript(sha: str = "deadbeef" * 8) -> RawTranscript:
    return RawTranscript(
        audio_path="/tmp/example.m4a",
        audio_sha256=sha,
        duration_seconds=120.5,
        language="en",
        model="whisper-large-v3",
        segments=[
            Segment(start=0.0, end=2.5, text="Hello world."),
            Segment(start=2.5, end=5.0, text="More text."),
        ],
        recording_date=date(2026, 4, 27),
    )


def test_save_then_load_roundtrips(tmp_path):
    t = _make_transcript()
    saved = partial.save(tmp_path, t)
    assert saved is not None
    assert saved.exists()

    loaded = partial.load(tmp_path, t.audio_sha256)
    assert loaded is not None
    assert loaded.audio_sha256 == t.audio_sha256
    assert loaded.duration_seconds == t.duration_seconds
    assert len(loaded.segments) == 2
    assert loaded.segments[0].text == "Hello world."
    assert loaded.recording_date == date(2026, 4, 27)


def test_load_missing_returns_none(tmp_path):
    assert partial.load(tmp_path, "no-such-sha") is None


def test_load_corrupt_file_returns_none(tmp_path):
    """Garbled cache file shouldn't crash — fall through to fresh transcribe."""
    sha = "abc" * 16
    target = tmp_path / partial.PARTIAL_SUBDIR / f"{sha}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("not valid json {{{")
    assert partial.load(tmp_path, sha) is None


def test_load_schema_mismatch_returns_none(tmp_path):
    """A JSON file that parses but doesn't match RawTranscript also returns None."""
    sha = "f" * 64
    target = tmp_path / partial.PARTIAL_SUBDIR / f"{sha}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text('{"unrelated": "shape"}')
    assert partial.load(tmp_path, sha) is None


def test_clear_removes_cache_entry(tmp_path):
    t = _make_transcript()
    partial.save(tmp_path, t)
    partial.clear(tmp_path, t.audio_sha256)
    assert partial.load(tmp_path, t.audio_sha256) is None


def test_clear_is_idempotent(tmp_path):
    """Clearing a never-saved entry must not raise."""
    partial.clear(tmp_path, "no-such-sha")  # must not raise


def test_save_creates_subdir(tmp_path):
    """Cache dir doesn't have to exist beforehand."""
    t = _make_transcript()
    partial.save(tmp_path, t)
    assert (tmp_path / partial.PARTIAL_SUBDIR).is_dir()
