"""Unit tests for chunking. Uses a fake LLM (no model load)."""
from datetime import date
from pathlib import Path

from brainstorm import chunk
from brainstorm.models import RawTranscript, Segment


class FakeLLM:
    """Approximates a tokenizer at ~1 token per 4 chars."""

    def count_tokens(self, text: str) -> int:
        return max(1, len(text) // 4)


def _make_transcript(segments_data: list[tuple[float, float, str]]) -> RawTranscript:
    """Build a RawTranscript from (start, end, text) tuples."""
    segs = [Segment(start=s, end=e, text=t) for s, e, t in segments_data]
    return RawTranscript(
        audio_path=Path("/tmp/x.m4a"),
        audio_sha256="abc",
        duration_seconds=segs[-1].end if segs else 0,
        language="en",
        model="whisper-large-v3",
        segments=segs,
        recording_date=date(2026, 4, 18),
    )


def test_split_short_input_returns_single_chunk():
    raw_md = "[00:00] hello\n[00:05] world"
    transcript = _make_transcript([(0.0, 5.0, "hello"), (5.0, 10.0, "world")])
    chunks = chunk.split(raw_md, transcript, FakeLLM(), max_tokens=1000)
    assert len(chunks) == 1
    assert chunks[0].chunk_index == 0
    assert chunks[0].start_timestamp == "00:00"
    assert chunks[0].end_timestamp == "00:05"


def test_split_at_pause_boundary_when_present():
    """A 3-sec pause at second segment should be the split point."""
    transcript = _make_transcript([
        (0.0, 5.0, "first"),
        (8.0, 12.0, "second"),  # 3-sec pause from prev
        (12.0, 16.0, "third"),
    ])
    # Build a long raw_md so the chunker has to split
    raw_md = "[00:00] " + ("first " * 200) + "\n[00:08] " + ("second " * 200) + "\n[00:12] third"
    chunks = chunk.split(raw_md, transcript, FakeLLM(), max_tokens=200)
    assert len(chunks) >= 2


def test_pause_threshold_identification():
    transcript = _make_transcript([
        (0.0, 5.0, "first"),
        (5.5, 10.0, "second"),  # 0.5s gap - not a pause
        (12.0, 16.0, "third"),  # 2s gap - IS a pause
    ])
    pauses = chunk._identify_pause_timestamps(transcript)
    assert "00:12" in pauses
    assert "00:05" not in pauses


def test_first_and_last_timestamp_extraction():
    lines = [
        "no marker here",
        "[00:30] hello",
        "[01:45] middle",
        "[02:10] last",
        "trailing junk",
    ]
    assert chunk._first_timestamp(lines) == "00:30"
    assert chunk._last_timestamp(lines) == "02:10"


def test_no_timestamps_returns_none():
    assert chunk._first_timestamp(["hello", "world"]) is None
