"""YAML frontmatter assembly for transcript + summary files."""
from __future__ import annotations
from datetime import date, datetime, timezone
from pathlib import Path

import yaml

from brainstorm.models import RawTranscript


def transcript_frontmatter(
    transcript: RawTranscript,
    audio_archive_filename: str,
    prompts_strip_version: str = "regex-v1",
) -> dict:
    return {
        "audio_sha256": transcript.audio_sha256,
        "duration_seconds": round(transcript.duration_seconds, 1),
        "date_recorded": transcript.recording_date.isoformat(),
        "source_audio": f"[[{audio_archive_filename}]]",
        "transcription_model": transcript.model,
        "tokens_stripped": prompts_strip_version,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def summary_frontmatter(
    transcript: RawTranscript,
    slug: str,
    audio_archive_filename: str,
    transcript_filename_stem: str,
    summarization_model: str,
    summary_mode: str,
    prompt_hashes: dict[str, str],
    prompt_versions: dict[str, str],
) -> dict:
    return {
        "date_recorded": transcript.recording_date.isoformat(),
        "date_processed": date.today().isoformat(),
        "duration_seconds": round(transcript.duration_seconds, 1),
        "audio_sha256": transcript.audio_sha256,
        "source_audio": f"[[{audio_archive_filename}]]",
        "transcript": f"[[{transcript_filename_stem}]]",
        "transcription_model": transcript.model,
        "summarization_model": summarization_model,
        "summary_mode": summary_mode,
        "prompt_versions": prompt_versions,
        "prompt_hashes": {k: f"sha256:{v[:16]}" for k, v in prompt_hashes.items()},
    }


def render_with_frontmatter(frontmatter: dict, body: str) -> str:
    """Wrap body with --- frontmatter ---."""
    yaml_block = yaml.safe_dump(frontmatter, sort_keys=False, default_flow_style=False).strip()
    return f"---\n{yaml_block}\n---\n\n{body.strip()}\n"
