"""Chunk a transcript at natural pause boundaries within a token budget.

Cascade fallback: pause boundary (≥2s gap) → [MM:SS] marker → sentence boundary
→ hard token cut. Phase 0 spike sent the whole transcript as one chunk; this
module handles the production case where transcripts exceed 8K tokens.
"""
from __future__ import annotations
import re
from dataclasses import dataclass

from brainstorm.llm import LLM
from brainstorm.models import Chunk, RawTranscript


PAUSE_THRESHOLD_SECONDS = 2.0
TIMESTAMP_LINE = re.compile(r"^\[(\d{1,3}):(\d{2})\]\s*(.*)$")


def mmss(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 60:02d}:{s % 60:02d}"


@dataclass
class _Boundary:
    """A candidate split point. Higher priority = better split."""
    line_index: int       # Index in the markdown line list
    timestamp: str        # MM:SS at this boundary
    priority: int         # 3=pause, 2=marker, 1=sentence, 0=hard


def _identify_pause_timestamps(transcript: RawTranscript) -> set[str]:
    """Mark every segment boundary where the gap to the next segment is ≥2s."""
    pause_starts: set[str] = set()
    segs = transcript.segments
    for i in range(len(segs) - 1):
        gap = segs[i + 1].start - segs[i].end
        if gap >= PAUSE_THRESHOLD_SECONDS:
            pause_starts.add(mmss(segs[i + 1].start))
    return pause_starts


def _line_boundaries(lines: list[str], pause_starts: set[str]) -> list[_Boundary]:
    """Score every [MM:SS]-prefixed line as a potential split point."""
    boundaries: list[_Boundary] = []
    for i, line in enumerate(lines):
        m = TIMESTAMP_LINE.match(line)
        if not m:
            continue
        mm, ss, body = m.groups()
        ts = f"{mm}:{ss}"
        if ts in pause_starts:
            priority = 3
        elif body.rstrip().endswith((".", "!", "?")):
            priority = 1
        else:
            priority = 2
        boundaries.append(_Boundary(line_index=i, timestamp=ts, priority=priority))
    return boundaries


def split(
    markdown: str,
    transcript: RawTranscript,
    llm: LLM,
    max_tokens: int = 8000,
) -> list[Chunk]:
    """Split a [MM:SS]-prefixed markdown into <=max_tokens chunks at pause boundaries.

    Returns at least one chunk even if the input is small.
    """
    lines = markdown.splitlines()
    if not lines:
        return []

    pause_starts = _identify_pause_timestamps(transcript)
    boundaries = _line_boundaries(lines, pause_starts)

    total_tokens = llm.count_tokens(markdown)
    if total_tokens <= max_tokens:
        first_ts = _first_timestamp(lines) or "00:00"
        last_ts = _last_timestamp(lines) or first_ts
        return [Chunk(
            text=markdown,
            start_timestamp=first_ts,
            end_timestamp=last_ts,
            token_count=total_tokens,
            chunk_index=0,
        )]

    chunks: list[Chunk] = []
    chunk_start = 0
    chunk_index = 0
    headroom = 500  # leave room for prompt overhead in extract pass

    while chunk_start < len(lines):
        chunk_end = _find_chunk_end(
            lines=lines,
            boundaries=boundaries,
            llm=llm,
            chunk_start=chunk_start,
            target_tokens=max_tokens - headroom,
        )
        chunk_lines = lines[chunk_start:chunk_end]
        chunk_text = "\n".join(chunk_lines)
        first_ts = _first_timestamp(chunk_lines) or "00:00"
        last_ts = _last_timestamp(chunk_lines) or first_ts
        chunks.append(Chunk(
            text=chunk_text,
            start_timestamp=first_ts,
            end_timestamp=last_ts,
            token_count=llm.count_tokens(chunk_text),
            chunk_index=chunk_index,
        ))
        chunk_index += 1
        chunk_start = chunk_end

    return chunks


def _find_chunk_end(
    lines: list[str],
    boundaries: list[_Boundary],
    llm: LLM,
    chunk_start: int,
    target_tokens: int,
) -> int:
    """Find the best line index to end a chunk starting at chunk_start.

    Walks forward until the running token count would exceed target_tokens, then
    backtracks to the highest-priority boundary in the chunk. If no boundary,
    forces a hard cut at the previous line.
    """
    relevant_boundaries = [b for b in boundaries if b.line_index > chunk_start]
    if not relevant_boundaries:
        return len(lines)

    # Walk through boundaries until adding the next would overflow
    last_safe_end = relevant_boundaries[0].line_index
    for b in relevant_boundaries:
        candidate_end = b.line_index
        candidate_text = "\n".join(lines[chunk_start:candidate_end])
        if llm.count_tokens(candidate_text) > target_tokens:
            break
        last_safe_end = candidate_end

    # Among boundaries up to last_safe_end, pick highest priority
    in_window = [b for b in relevant_boundaries if b.line_index <= last_safe_end]
    if not in_window:
        # Even the first boundary exceeds budget — hard cut
        return min(last_safe_end, len(lines))
    best = max(in_window, key=lambda b: (b.priority, b.line_index))
    return best.line_index


def _first_timestamp(lines: list[str]) -> str | None:
    for line in lines:
        m = TIMESTAMP_LINE.match(line)
        if m:
            return f"{m.group(1)}:{m.group(2)}"
    return None


def _last_timestamp(lines: list[str]) -> str | None:
    for line in reversed(lines):
        m = TIMESTAMP_LINE.match(line)
        if m:
            return f"{m.group(1)}:{m.group(2)}"
    return None
