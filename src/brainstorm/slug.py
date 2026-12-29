"""LLM pass 3: generate a kebab-case topic slug from the summary."""
from __future__ import annotations
import re

from brainstorm.llm import LLM
from brainstorm.progress import Progress
from brainstorm.prompts import Prompt


FALLBACK_SLUG = "untitled-brainstorm"


def sanitize(raw: str, max_length: int = 60) -> str:
    """Normalize to lowercase ASCII kebab. Falls back if empty after normalization."""
    first_line = raw.strip().splitlines()[0] if raw.strip() else ""
    s = re.sub(r"[^a-z0-9-]+", "-", first_line.lower()).strip("-")
    s = re.sub(r"-+", "-", s)
    # Truncate then re-strip — review #15: truncation can leave a trailing hyphen
    s = s[:max_length].rstrip("-")
    return s or FALLBACK_SLUG


def slug(summary_md: str, llm: LLM, prompt: Prompt, progress: Progress) -> str:
    progress.tick()
    raw = llm.chat(prompt.body, summary_md, max_tokens=64)
    return sanitize(raw)
