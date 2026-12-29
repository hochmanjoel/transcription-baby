"""LLM pass 1: per-chunk structured JSON extraction.

Strict post-processing: dedup all categories, verbatim-validate quotes against
the raw transcript with whitespace-normalized substring check, retry once on
JSON parse failure.
"""
from __future__ import annotations
import json
import re
from pathlib import Path
from typing import Callable

from brainstorm.errors import LLMError
from brainstorm.llm import LLM
from brainstorm.models import (
    Chunk, ChunkExtract,
    VALID_ACTION_KIND, VALID_CONFIDENCE, VALID_REFERENCE_KIND,
)
from brainstorm.progress import Progress
from brainstorm.prompts import Prompt


TIMESTAMP_MARKER = re.compile(r"\[\d+:\d+\]\s*")

# Subdir name (under state_dir) where extract failures dump their raw model
# response + chunk text for diagnosis.
EXTRACT_FAILURES_SUBDIR = "extract_failures"

# Output budget for the extract pass. A 25-30 min brainstorm packed into one
# chunk can produce a JSON object that genuinely needs 8K+ tokens (ideas +
# claims + quotes + questions + tangents + actions + references + themes).
# 6144 was empirically too low — a 27.5 min recording failed twice with
# truncated JSON. Bumped to 12288; retry uses an even higher cap so we don't
# repeat the same failure mode under different sampling params.
EXTRACT_MAX_TOKENS = 12288
EXTRACT_RETRY_MAX_TOKENS = 16384


def normalize_for_substring(text: str) -> str:
    """Strip [MM:SS] markers + collapse whitespace, lowercase. For verbatim quote check."""
    s = TIMESTAMP_MARKER.sub("", text)
    return re.sub(r"\s+", " ", s).strip().lower()


def _try_parse_json(raw: str) -> dict | None:
    """Try to parse JSON. Falls back to extracting the first balanced {} block.

    Review #18: original used a greedy regex that matched the LAST closing brace,
    which fails when the model emits multiple JSON objects or trailing text.
    Walk the string with a brace counter to find the first balanced object.
    """
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    block = _first_balanced_json(raw)
    if block is None:
        return None
    try:
        return json.loads(block)
    except json.JSONDecodeError:
        return None


def _first_balanced_json(s: str) -> str | None:
    """Find the first balanced {...} substring, respecting strings/escapes.

    Returns None if no balanced object is found.
    """
    in_str = False
    escape = False
    depth = 0
    start = -1
    for i, ch in enumerate(s):
        if escape:
            escape = False
            continue
        if in_str:
            if ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            if depth > 0:
                depth -= 1
                if depth == 0 and start >= 0:
                    return s[start:i + 1]
    return None


def extract_one(
    chunk: Chunk,
    raw_markdown: str,
    llm: LLM,
    prompt: Prompt,
    progress: Progress,
    debug_dump: Callable[[str, str, str], Path | None] | None = None,
) -> ChunkExtract:
    """Run one extract pass + post-process. Retries once on JSON failure with
    a higher sampling temperature AND a higher token budget — same temp and
    same budget would just reproduce the same failure (review #7 plus the
    truncated-output incident).

    `debug_dump`, if provided, is called with (chunk_text, first_response,
    retry_response) when both attempts fail, and may return a path to a
    debug file that gets attached to the raised LLMError so the failed/
    sidecar can point at it.
    """
    progress.tick(chunk_index=chunk.chunk_index)

    response = llm.chat(prompt.body, chunk.text, max_tokens=EXTRACT_MAX_TOKENS)
    parsed = _try_parse_json(response)
    retry_response: str | None = None

    if parsed is None:
        progress.warn(f"chunk {chunk.chunk_index}: JSON parse failed, retrying with higher temperature + budget")
        retry_user = (
            chunk.text
            + "\n\n[NOTE: your previous output did not parse as JSON. Return ONLY a JSON object with no fences, commentary, or preamble.]"
        )
        original_temp = llm._sampler
        try:
            from mlx_lm.sample_utils import make_sampler
            llm._sampler = make_sampler(temp=0.4, top_p=0.95)
            retry_response = llm.chat(prompt.body, retry_user, max_tokens=EXTRACT_RETRY_MAX_TOKENS)
        finally:
            llm._sampler = original_temp
        parsed = _try_parse_json(retry_response)
        if parsed is None:
            log_path: str | None = None
            if debug_dump is not None:
                try:
                    dumped = debug_dump(chunk.text, response, retry_response or "")
                    if dumped is not None:
                        log_path = str(dumped)
                except OSError:
                    pass
            raise LLMError(
                code="extract_json_invalid",
                user_message=f"chunk {chunk.chunk_index}: model failed to produce valid JSON after retry.",
                next_action=(
                    f"Raw model output saved to {log_path}. Most common cause: output exceeded "
                    f"max_tokens budget — check whether the response file is truncated mid-string."
                ) if log_path else (
                    "Most common cause: output exceeded max_tokens budget. Re-run with -v to see "
                    "the response live."
                ),
                log_path=log_path,
            )

    parsed = _dedup_all(parsed)
    parsed = _verify_quotes_verbatim(parsed, raw_markdown, progress)
    parsed = _normalize_enums(parsed, progress)
    parsed = _enforce_pre_validation_limits(parsed)

    try:
        return ChunkExtract.model_validate(parsed)
    except Exception as e:
        raise LLMError(
            code="extract_schema_invalid",
            user_message=f"chunk {chunk.chunk_index}: extract output failed schema validation.",
            next_action=str(e)[:300],
        ) from e


def _enforce_pre_validation_limits(parsed: dict) -> dict:
    """Truncate over-limit fields BEFORE pydantic validation so a chatty model
    doesn't fail the whole 25-min pipeline. (review #16 — theme_signals
    max_length=8 was strictly enforced; now we truncate first.)"""
    themes = parsed.get("theme_signals") or []
    if isinstance(themes, list) and len(themes) > 8:
        parsed["theme_signals"] = themes[:8]
    return parsed


def _dedup_all(parsed: dict) -> dict:
    """Remove duplicate items in each list category by (text, timestamp) signature."""
    list_keys = ("ideas", "claims", "quotes", "questions", "tangents",
                 "action_items", "references")
    for key in list_keys:
        items = parsed.get(key, []) or []
        seen = set()
        unique = []
        for item in items:
            if not isinstance(item, dict):
                continue
            if key == "references":
                sig = (item.get("name", "").lower(), item.get("kind", ""))
            else:
                sig = (item.get("text", ""), item.get("timestamp", ""))
            if sig not in seen:
                seen.add(sig)
                unique.append(item)
        parsed[key] = unique
    return parsed


def _normalize_enums(parsed: dict, progress: Progress) -> dict:
    """Coerce unknown enum values to safe defaults. The model occasionally invents
    new categories (e.g. kind='platform' for a website instead of one of the 5
    allowed). Don't crash — coerce + warn."""
    coercions: list[str] = []

    for idea in parsed.get("ideas", []) or []:
        c = (idea.get("confidence") or "").lower()
        if c not in VALID_CONFIDENCE:
            coercions.append(f"idea.confidence={c!r}→stated")
            idea["confidence"] = "stated"
        else:
            idea["confidence"] = c

    for action in parsed.get("action_items", []) or []:
        k = (action.get("kind") or "").lower()
        if k not in VALID_ACTION_KIND:
            coercions.append(f"action_items.kind={k!r}→build_new")
            action["kind"] = "build_new"
        else:
            action["kind"] = k

    for ref in parsed.get("references", []) or []:
        k = (ref.get("kind") or "").lower()
        if k not in VALID_REFERENCE_KIND:
            coercions.append(f"references.kind={k!r}→concept")
            ref["kind"] = "concept"
        else:
            ref["kind"] = k

    if coercions:
        progress.warn(f"normalized {len(coercions)} enum value(s): {', '.join(coercions[:5])}"
                      + ("..." if len(coercions) > 5 else ""))
    return parsed


def _verify_quotes_verbatim(parsed: dict, raw_markdown: str, progress: Progress) -> dict:
    """Drop any quote whose text doesn't appear in raw_markdown after normalization."""
    raw_norm = normalize_for_substring(raw_markdown)
    verbatim, rejected = [], []
    for q in parsed.get("quotes", []) or []:
        if not isinstance(q, dict):
            continue
        qnorm = normalize_for_substring(q.get("text", ""))
        if qnorm and qnorm in raw_norm:
            verbatim.append(q)
        else:
            rejected.append(q)
    parsed["quotes"] = verbatim
    if rejected:
        progress.warn(
            f"dropped {len(rejected)} non-verbatim 'quotes' (model paraphrased)"
        )
    return parsed


def make_failure_dumper(state_dir: Path, audio_name: str) -> Callable[[str, str, str], Path | None]:
    """Build a debug_dump callable suitable for `extract_one`.

    Writes a single human-readable file under `state_dir/extract_failures/`
    capturing the chunk text, the first response, and the retry response.
    Returns the file path on success, or None on any I/O failure (so a logging
    problem never masks the real LLM error).
    """
    def _dump(chunk_text: str, first_response: str, retry_response: str) -> Path | None:
        from datetime import datetime, timezone
        target_dir = state_dir / EXTRACT_FAILURES_SUBDIR
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            return None
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        # Sanitize audio_name for filename use
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", audio_name)[:60]
        out = target_dir / f"{ts}-{safe_name}.txt"
        body = (
            f"audio:           {audio_name}\n"
            f"timestamp_utc:   {ts}\n"
            f"first_response_chars:  {len(first_response)}\n"
            f"retry_response_chars:  {len(retry_response)}\n"
            "\n"
            "===== CHUNK TEXT =====\n"
            f"{chunk_text}\n"
            "\n"
            "===== FIRST RESPONSE =====\n"
            f"{first_response}\n"
            "\n"
            "===== RETRY RESPONSE =====\n"
            f"{retry_response}\n"
        )
        try:
            out.write_text(body)
        except OSError:
            return None
        return out
    return _dump


def merge(extracts: list[ChunkExtract]) -> ChunkExtract:
    """Merge per-chunk extracts into a single ChunkExtract for synthesize.

    Cross-chunk dedup applies to every list category (review #13 — original
    only deduped references, leaving duplicates of ideas/quotes/etc. when
    the model emitted similar items in adjacent chunks). Items are deduped
    by (text, timestamp); references by (name.lower(), kind).
    """
    merged = ChunkExtract()
    seen_text: dict[str, set[tuple[str, str]]] = {
        "ideas": set(), "claims": set(), "quotes": set(),
        "questions": set(), "tangents": set(), "action_items": set(),
    }
    seen_refs: set[tuple[str, str]] = set()
    seen_themes: set[str] = set()

    def _add_dedup(field_name: str, items: list, target: list) -> None:
        seen = seen_text[field_name]
        for item in items:
            sig = (getattr(item, "text", ""), getattr(item, "timestamp", ""))
            if sig not in seen:
                seen.add(sig)
                target.append(item)

    for ex in extracts:
        _add_dedup("ideas", ex.ideas, merged.ideas)
        _add_dedup("claims", ex.claims, merged.claims)
        _add_dedup("quotes", ex.quotes, merged.quotes)
        _add_dedup("questions", ex.questions, merged.questions)
        _add_dedup("tangents", ex.tangents, merged.tangents)
        _add_dedup("action_items", ex.action_items, merged.action_items)
        for ref in ex.references:
            sig = (ref.name.lower(), ref.kind)
            if sig not in seen_refs:
                seen_refs.add(sig)
                merged.references.append(ref)
        for theme in ex.theme_signals:
            t = (theme or "").strip()
            if t and t.lower() not in seen_themes:
                seen_themes.add(t.lower())
                merged.theme_signals.append(t)
    return merged
