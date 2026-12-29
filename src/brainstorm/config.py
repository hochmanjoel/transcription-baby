"""Load + write TOML config. Uses tomllib for read, tomlkit for round-trip writes."""
from __future__ import annotations
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from brainstorm import paths
from brainstorm.errors import ConfigError


DEFAULT_CONFIG_TOML = """\
# Transcription Baby configuration.
# Tilde paths are expanded at use time. Edit and save; the app reads on next run.

[paths]
unprocessed   = "~/Documents/Transcription Baby/unprocessed"
vault         = "~/Documents/Transcription Baby"
audio_archive = "~/Documents/Transcription Baby/audio-archive"
# Optional: override the bundled prompts directory.
# prompt_dir  = "~/.config/brainstorm-transcriber/prompts"

[transcription]
model                       = "large-v3"
language                    = "en"
temperature                 = 0.0
compression_ratio_threshold = 2.4
logprob_threshold           = -1.0
no_speech_threshold         = 0.6
# Optional: domain vocabulary to seed the decoder.
initial_prompt              = ""

[summarization]
model                = "mlx-community/Qwen3-8B-4bit"
temperature          = 0.1
top_p                = 0.9
seed                 = 42
max_tokens_per_chunk = 8000
summary_mode         = "expansive"   # expansive | balanced | terse
"""


@dataclass
class PathsConfig:
    # Field renamed from `drop_folder` to `unprocessed` (UX pivot v2). Keep the
    # attribute name `drop_folder` in code paths that still use it via a property
    # alias; new code uses `unprocessed`.
    unprocessed: Path
    vault: Path
    audio_archive: Path
    prompt_dir: Path | None = None

    @property
    def drop_folder(self) -> Path:
        """Backward-compat alias for old code paths. Prefer `.unprocessed`."""
        return self.unprocessed


@dataclass
class TranscriptionConfig:
    model: str = "large-v3"
    language: str = "en"
    temperature: float = 0.0
    compression_ratio_threshold: float = 2.4
    logprob_threshold: float = -1.0
    no_speech_threshold: float = 0.6
    initial_prompt: str = ""


@dataclass
class SummarizationConfig:
    model: str = "mlx-community/Qwen3-8B-4bit"
    temperature: float = 0.1
    top_p: float = 0.9
    seed: int = 42
    max_tokens_per_chunk: int = 8000
    summary_mode: str = "expansive"


@dataclass
class Config:
    paths: PathsConfig
    transcription: TranscriptionConfig = field(default_factory=TranscriptionConfig)
    summarization: SummarizationConfig = field(default_factory=SummarizationConfig)
    config_file: Path | None = None


def write_default(path: Path) -> None:
    """Write the default config TOML to `path`. Creates parent dirs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(DEFAULT_CONFIG_TOML)


def load(path: Path | None = None) -> Config:
    """Load config from path or default location.

    Writes a default file if and only if the user is using the DEFAULT location
    and it doesn't exist yet. If the caller passed an explicit `path` (e.g. from
    `--config`), that path must exist — never auto-create at user-supplied paths
    (review #5: typos in --config silently created bogus configs).
    """
    if path is None:
        cfg_path = paths.config_file()
        if not cfg_path.exists():
            write_default(cfg_path)
    else:
        cfg_path = path
        if not cfg_path.exists():
            raise ConfigError(
                code="config_not_found",
                user_message=f"Config file not found: {cfg_path}",
                next_action="Check the path or omit --config to use the default at "
                            f"{paths.config_file()}.",
            )

    try:
        data = tomllib.loads(cfg_path.read_text())
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(
            code="bad_config_toml",
            user_message=f"Couldn't parse {cfg_path} as TOML.",
            next_action=f"Fix the syntax error: {e}",
        ) from e

    paths_section = data.get("paths", {})
    transcription_section = data.get("transcription", {})
    summarization_section = data.get("summarization", {})

    # Accept either `unprocessed` (canonical) or legacy `drop_folder` from older configs.
    unprocessed_value = paths_section.get(
        "unprocessed",
        paths_section.get("drop_folder", str(paths.default_unprocessed())),
    )
    pcfg = PathsConfig(
        unprocessed=paths.expand(unprocessed_value),
        vault=paths.expand(paths_section.get("vault", str(paths.default_vault()))),
        audio_archive=paths.expand(paths_section.get("audio_archive", str(paths.default_archive()))),
        prompt_dir=paths.expand(paths_section["prompt_dir"]) if "prompt_dir" in paths_section else None,
    )

    tcfg = TranscriptionConfig(**{k: v for k, v in transcription_section.items()
                                   if k in TranscriptionConfig.__dataclass_fields__})
    scfg = SummarizationConfig(**{k: v for k, v in summarization_section.items()
                                   if k in SummarizationConfig.__dataclass_fields__})

    return Config(paths=pcfg, transcription=tcfg, summarization=scfg, config_file=cfg_path)
