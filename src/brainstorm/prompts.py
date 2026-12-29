"""Load prompt files from the prompts/ dir, hash for frontmatter provenance."""
from __future__ import annotations
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from brainstorm import paths
from brainstorm.errors import ConfigError


PROMPT_NAMES = ("extract", "synthesize", "slug")


@dataclass
class Prompt:
    name: str
    body: str       # The prompt text minus the # header lines
    sha256: str
    version: str    # From "# prompt_version: X.Y" header
    path: Path


def load(name: str, prompt_dir: Path | None = None) -> Prompt:
    """Load one prompt by name. Falls back to bundled prompts/ if not in user dir."""
    if name not in PROMPT_NAMES:
        raise ConfigError(
            code="unknown_prompt",
            user_message=f"Unknown prompt name: {name}",
            next_action=f"Must be one of: {', '.join(PROMPT_NAMES)}",
        )

    candidates: list[Path] = []
    if prompt_dir:
        candidates.append(prompt_dir / f"{name}.txt")
    candidates.append(paths.bundled_prompts_dir() / f"{name}.txt")

    for p in candidates:
        if p.exists():
            raw = p.read_text()
            version = _extract_version(raw)
            body = _strip_header_comments(raw)
            # Review #21: hash the FULL file (including header comments). The
            # version field is for humans; the hash is the ground truth — must
            # change whenever any byte does.
            sha = hashlib.sha256(raw.encode("utf-8")).hexdigest()
            return Prompt(name=name, body=body.strip(), sha256=sha, version=version, path=p)

    raise ConfigError(
        code="prompt_not_found",
        user_message=f"Couldn't find prompts/{name}.txt in user dir or bundled dir.",
        next_action=f"Checked: {[str(p) for p in candidates]}",
    )


def load_all(prompt_dir: Path | None = None) -> dict[str, Prompt]:
    return {name: load(name, prompt_dir) for name in PROMPT_NAMES}


def _extract_version(raw: str) -> str:
    match = re.search(r"^#\s*prompt_version:\s*(\S+)", raw, re.MULTILINE)
    return match.group(1) if match else "unknown"


def _strip_header_comments(raw: str) -> str:
    """Drop leading '# key: value' lines until the first non-comment line."""
    lines = raw.splitlines()
    i = 0
    while i < len(lines) and (lines[i].startswith("#") or not lines[i].strip()):
        i += 1
    return "\n".join(lines[i:])
