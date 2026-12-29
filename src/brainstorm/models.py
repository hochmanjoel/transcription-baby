"""Pydantic dataclasses for the pipeline. Single source of truth for the JSON schema."""
from __future__ import annotations
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator


# ----- Whisper output -----

class WordTimestamp(BaseModel):
    word: str
    start: float
    end: float
    probability: float | None = None


class Segment(BaseModel):
    start: float
    end: float
    text: str
    words: list[WordTimestamp] = Field(default_factory=list)


class RawTranscript(BaseModel):
    """Whisper output with tokens stripped + segments sorted."""

    audio_path: Path
    audio_sha256: str
    duration_seconds: float
    language: str
    model: str
    segments: list[Segment]
    recording_date: date


# ----- Extract schema (codifies prompts/extract.txt) -----
#
# Enum-like fields use plain str (not Literal) so the pipeline doesn't crash
# when the model invents a new value (Phase 1 e2e test caught the model
# returning kind="platform" for a website — outside the 5 allowed values).
# Normalization happens in extract.py post-processing.

VALID_CONFIDENCE = {"stated", "speculated", "questioned"}
VALID_ACTION_KIND = {"build_new", "improve_existing", "adopt_habit", "investigate"}
VALID_REFERENCE_KIND = {"project", "person", "tool", "place", "concept"}

TIMESTAMP_RE = r"^\d{1,3}:\d{2}$"


class TimedItem(BaseModel):
    text: str
    timestamp: str = Field(pattern=TIMESTAMP_RE)


class Idea(TimedItem):
    confidence: str  # validated against VALID_CONFIDENCE in extract.py


class Tangent(TimedItem):
    returns_to_main: bool = False


class ActionItem(TimedItem):
    kind: str  # validated against VALID_ACTION_KIND in extract.py


class Reference(BaseModel):
    name: str
    kind: str  # validated against VALID_REFERENCE_KIND in extract.py
    first_timestamp: str = Field(pattern=TIMESTAMP_RE)


class ChunkExtract(BaseModel):
    """Output of one extract pass on one chunk."""

    ideas: list[Idea] = Field(default_factory=list)
    claims: list[TimedItem] = Field(default_factory=list)
    quotes: list[TimedItem] = Field(default_factory=list)
    questions: list[TimedItem] = Field(default_factory=list)
    tangents: list[Tangent] = Field(default_factory=list)
    action_items: list[ActionItem] = Field(default_factory=list)
    references: list[Reference] = Field(default_factory=list)
    theme_signals: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("theme_signals")
    @classmethod
    def trim_themes(cls, v: list[str]) -> list[str]:
        return [t.strip() for t in v if t and t.strip()]


# ----- Pipeline state -----

class Chunk(BaseModel):
    """One chunk of transcript ready for the extract pass."""

    text: str
    start_timestamp: str
    end_timestamp: str
    token_count: int
    chunk_index: int


class OutputPaths(BaseModel):
    """Where the three (or four) output files landed."""

    audio: Path
    transcript: Path
    summary: Path
    raw_hidden: Path | None = None
    slug: str
    recording_date: date
