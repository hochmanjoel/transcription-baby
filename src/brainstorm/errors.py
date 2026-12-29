"""Exception types for the pipeline. Crashes carry a stable code + user message."""
from __future__ import annotations
from dataclasses import dataclass


@dataclass
class BrainstormError(Exception):
    """Base for all pipeline errors. The CLI catches and surfaces .user_message."""

    code: str
    user_message: str
    next_action: str = ""
    log_path: str | None = None

    def __str__(self) -> str:
        return f"[{self.code}] {self.user_message}"


class AudioError(BrainstormError):
    """ffmpeg/ffprobe failures, unreadable audio, unsupported format."""


class TranscriptionError(BrainstormError):
    """whisperkit-cli failures, missing models, bad output."""


class LLMError(BrainstormError):
    """mlx-lm load failures, OOM, invalid JSON output after retry."""


class ConfigError(BrainstormError):
    """Bad TOML, missing paths, invalid values."""


class FilesystemError(BrainstormError):
    """Disk full, permission denied, atomic-rename failed."""
