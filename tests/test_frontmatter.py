"""Unit tests for YAML frontmatter rendering."""
from datetime import date
from pathlib import Path

import yaml

from brainstorm import frontmatter
from brainstorm.models import RawTranscript, Segment


def _make_transcript() -> RawTranscript:
    return RawTranscript(
        audio_path=Path("/tmp/x.m4a"),
        audio_sha256="abc123def",
        duration_seconds=2487.5,
        language="en",
        model="whisper-large-v3",
        segments=[Segment(start=0.0, end=5.0, text="hello")],
        recording_date=date(2026, 4, 12),
    )


def test_transcript_frontmatter_keys():
    fm = frontmatter.transcript_frontmatter(_make_transcript(), "2026-04-12-x-audio.m4a")
    assert "audio_sha256" in fm
    assert fm["date_recorded"] == "2026-04-12"
    assert fm["source_audio"] == "[[2026-04-12-x-audio.m4a]]"
    assert fm["transcription_model"] == "whisper-large-v3"


def test_summary_frontmatter_includes_prompts():
    fm = frontmatter.summary_frontmatter(
        transcript=_make_transcript(),
        slug="x",
        audio_archive_filename="2026-04-12-x-audio.m4a",
        transcript_filename_stem="2026-04-12-x-transcript",
        summarization_model="mlx-community/Qwen3-8B-4bit",
        summary_mode="expansive",
        prompt_hashes={"extract": "deadbeef" * 8, "synthesize": "cafebabe" * 8, "slug": "f00d" * 16},
        prompt_versions={"extract": "0.3", "synthesize": "0.3", "slug": "0.1"},
    )
    assert fm["transcript"] == "[[2026-04-12-x-transcript]]"
    assert fm["summarization_model"] == "mlx-community/Qwen3-8B-4bit"
    assert fm["prompt_versions"]["extract"] == "0.3"
    assert fm["prompt_hashes"]["extract"].startswith("sha256:")


def test_render_with_frontmatter_round_trips():
    fm = {"date_recorded": "2026-04-12", "duration_seconds": 100.0}
    rendered = frontmatter.render_with_frontmatter(fm, "# Hello\n\nBody here.")
    assert rendered.startswith("---\n")
    # Parse the frontmatter back
    parts = rendered.split("---\n", 2)
    assert len(parts) == 3
    parsed_fm = yaml.safe_load(parts[1])
    assert parsed_fm["date_recorded"] == "2026-04-12"
    assert parsed_fm["duration_seconds"] == 100.0
    body = parts[2].strip()
    assert body.startswith("# Hello")


def test_wikilinks_preserved_through_yaml():
    """Obsidian wikilinks contain [[ ]] which YAML must quote properly."""
    fm = {"source_audio": "[[2026-04-12-x-audio.m4a]]"}
    rendered = frontmatter.render_with_frontmatter(fm, "body")
    parsed = yaml.safe_load(rendered.split("---\n", 2)[1])
    assert parsed["source_audio"] == "[[2026-04-12-x-audio.m4a]]"
