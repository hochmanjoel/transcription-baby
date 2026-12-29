"""LLM pass 2: synthesize merged extract into final markdown summary."""
from __future__ import annotations

from brainstorm.llm import LLM
from brainstorm.models import ChunkExtract
from brainstorm.progress import Progress
from brainstorm.prompts import Prompt


def synthesize(
    merged_extract: ChunkExtract,
    llm: LLM,
    prompt: Prompt,
    progress: Progress,
) -> str:
    """Return the markdown summary body (no frontmatter)."""
    progress.tick()
    user = merged_extract.model_dump_json(indent=2)
    return llm.chat(prompt.body, user, max_tokens=6144).strip()
