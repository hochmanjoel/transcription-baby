"""Unit tests for the recent.json ledger."""
from brainstorm import ledger


def _make_entry(slug: str = "test-slug", **kwargs) -> ledger.LedgerEntry:
    defaults = dict(
        slug=slug,
        date_recorded="2026-04-18",
        date_processed="2026-04-19T03:00:00Z",
        duration_seconds=1274.0,
        audio_path="/archive/test-audio.m4a",
        summary_path="/vault/test-summary.md",
        transcript_path="/vault/test-transcript.md",
        transcription_model="whisper-large-v3",
        summarization_model="mlx-community/Qwen3-8B-4bit",
        prompt_versions={"extract": "0.3", "synthesize": "0.3", "slug": "0.1"},
    )
    defaults.update(kwargs)
    return ledger.LedgerEntry(**defaults)


def test_read_returns_empty_when_missing(tmp_path):
    p = tmp_path / "no-such.json"
    assert ledger.read(p) == []


def test_append_creates_file(tmp_path):
    p = tmp_path / "recent.json"
    ledger.append(_make_entry("first"), p)
    assert p.exists()
    entries = ledger.read(p)
    assert len(entries) == 1
    assert entries[0].slug == "first"


def test_append_prepends_newest(tmp_path):
    p = tmp_path / "recent.json"
    ledger.append(_make_entry("first"), p)
    ledger.append(_make_entry("second"), p)
    ledger.append(_make_entry("third"), p)
    entries = ledger.read(p)
    assert [e.slug for e in entries] == ["third", "second", "first"]


def test_ring_buffer_caps_at_size(tmp_path):
    p = tmp_path / "recent.json"
    for i in range(60):
        ledger.append(_make_entry(f"slug-{i:02d}"), p)
    entries = ledger.read(p)
    assert len(entries) == ledger.RING_BUFFER_SIZE
    # Newest first → slug-59 comes first
    assert entries[0].slug == "slug-59"
    # slug-09 should be the oldest kept (since 50 = 59-09 inclusive)
    assert entries[-1].slug == "slug-10"


def test_corrupt_file_returns_empty(tmp_path):
    p = tmp_path / "recent.json"
    p.write_text("{not valid json")
    assert ledger.read(p) == []


def test_wrong_version_returns_empty(tmp_path):
    p = tmp_path / "recent.json"
    p.write_text('{"version": 999, "entries": []}')
    assert ledger.read(p) == []


def test_atomic_write_no_partial_visible(tmp_path):
    """No .tmp-* files should be left behind after append."""
    p = tmp_path / "recent.json"
    ledger.append(_make_entry("test"), p)
    leftovers = list(tmp_path.glob(".tmp-*"))
    assert leftovers == []
