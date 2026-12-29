"""Resolve user paths (~ expansion, symlink resolution) and ensure dirs exist.

Default paths live at `~/Documents/Transcription Baby/` so the folder is
easy to find in Finder + Spotlight and doesn't entangle with an Obsidian
vault. Yes, the folder name contains a space — it's user-facing, and that
matches the app's display name.
"""
from __future__ import annotations
from pathlib import Path


TOPLEVEL_README_NAME = "README.txt"
TOPLEVEL_README_CONTENT = """\
Transcription Baby
==================

Local transcription + summarization for voice-memo brainstorms. Runs on-device.
Your audio and transcripts never leave this Mac.

How to process a new recording
------------------------------
  1. Get the audio file into the `unprocessed/` folder here. See below.
  2. Open Transcription Baby (menu bar icon, or Spotlight → "Transcription Baby")
  3. Click "Process Unprocessed" in the panel

Voice Memos on iPhone
---------------------
  Voice Memos → tap recording → Share → AirDrop → your Mac.
  The file lands in ~/Downloads. Drag it from there to ./unprocessed/.

What's in this folder
---------------------
  unprocessed/                             audio files waiting to be processed
  unprocessed/failed/                      files that failed + .error.txt explaining why
  audio-archive/                           processed audio moves here after success
  YYYY-MM-DD-<slug>-summary.md             structured summary (the output you want)
  YYYY-MM-DD-<slug>-transcript.md          full transcript with timestamps
  .YYYY-MM-DD-<slug>-raw.md                hidden raw transcript (for debugging)

Troubleshooting
---------------
  - Menu bar icon missing? Spotlight (cmd-space) → "Transcription Baby" → open.
  - Auto-start on login: System Settings → General → Login Items →
    drag "Transcription Baby" to the list.
  - Something broken? Open Terminal and run: brainstorm doctor
"""


def expand(p: str | Path) -> Path:
    """Expand ~ but DO NOT resolve symlinks (preserves user-visible paths)."""
    return Path(str(p)).expanduser()


def ensure_dirs(*paths: Path) -> None:
    """mkdir -p for each path. Idempotent."""
    for p in paths:
        p.mkdir(parents=True, exist_ok=True)


def ensure_toplevel_readme(vault: Path) -> None:
    """Write the single top-level README into the vault folder on first create.
    Does NOT overwrite if already present so the user can edit it if they want.
    """
    vault.mkdir(parents=True, exist_ok=True)
    readme = vault / TOPLEVEL_README_NAME
    if not readme.exists():
        readme.write_text(TOPLEVEL_README_CONTENT)


def state_dir() -> Path:
    """Where run logs, locks, recent.json, cache live."""
    return expand("~/.local/state/brainstorm-transcriber")


def log_dir() -> Path:
    return state_dir() / "runs"


def cache_dir() -> Path:
    return state_dir() / "cache" / "by-hash"


def config_dir() -> Path:
    return expand("~/.config/brainstorm-transcriber")


def config_file() -> Path:
    return config_dir() / "config.toml"


def default_unprocessed() -> Path:
    return expand("~/Documents/Transcription Baby/unprocessed")


# Backward-compat alias — some old code still references default_drop_folder().
# Will remove once all callers migrate.
def default_drop_folder() -> Path:
    return default_unprocessed()


def default_vault() -> Path:
    return expand("~/Documents/Transcription Baby")


def default_archive() -> Path:
    return expand("~/Documents/Transcription Baby/audio-archive")


def bundled_prompts_dir() -> Path:
    """The repo's prompts/ dir, used as fallback if user hasn't customized."""
    # src/brainstorm/paths.py → ../../prompts
    return Path(__file__).resolve().parent.parent.parent / "prompts"
