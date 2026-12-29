"""WhisperKit CLI wrapper. Strips special tokens, sorts segments, returns RawTranscript."""
from __future__ import annotations
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from brainstorm import audio, paths
from brainstorm.config import TranscriptionConfig
from brainstorm.errors import TranscriptionError
from brainstorm.models import RawTranscript, Segment, WordTimestamp
from brainstorm.progress import Progress

# Whisper decoder special tokens like <|startoftranscript|>, <|en|>, <|1.38|>, <|endoftext|>
SPECIAL_TOKEN = re.compile(r"<\|[^|]*\|>")

# whisperkit-cli wall-clock budget = 4× audio duration (M3 transcription is ~15-30x
# realtime, so 4× is conservative even for first-run model load).
# Always at least 5 minutes to cover model load even on tiny clips.
WHISPERKIT_TIMEOUT_PER_SECOND = 4
WHISPERKIT_TIMEOUT_FLOOR = 300


def _whitespace_collapse(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def strip_special_tokens(text: str) -> str:
    return _whitespace_collapse(SPECIAL_TOKEN.sub("", text))


def _resolve_whisperkit_cli() -> str:
    found = shutil.which("whisperkit-cli")
    if found:
        return found
    for p in ("/opt/homebrew/bin/whisperkit-cli", "/usr/local/bin/whisperkit-cli"):
        if Path(p).exists():
            return p
    raise TranscriptionError(
        code="whisperkit_not_found",
        user_message="Couldn't find whisperkit-cli on your system.",
        next_action="Install with: brew install whisperkit-cli",
    )


def transcribe(
    audio_path: Path,
    config: TranscriptionConfig,
    progress: Progress,
) -> RawTranscript:
    """Transcribe audio. Returns a RawTranscript with stripped, sorted segments.

    Side effects: creates a /tmp WAV; spawns whisperkit-cli; writes JSON to a tmp dir.
    Both cleaned up before return.
    """
    binary = _resolve_whisperkit_cli()

    progress.stage("transcribe", model=config.model)

    with tempfile.TemporaryDirectory(prefix="brainstorm-") as tmp:
        tmp_dir = Path(tmp)
        wav_path = tmp_dir / "audio.wav"
        report_dir = tmp_dir / "report"
        report_dir.mkdir()

        # 1. Convert to 16kHz mono WAV
        audio.to_16k_mono_wav(audio_path, wav_path)

        # Probe duration once so we can budget the subprocess timeout.
        duration_for_budget = audio.probe_duration(audio_path)
        timeout_seconds = max(
            WHISPERKIT_TIMEOUT_FLOOR,
            int(duration_for_budget * WHISPERKIT_TIMEOUT_PER_SECOND),
        )

        # 2. Build CLI args. Use = syntax for negative-valued flags (Phase 0 lesson).
        args = [
            binary, "transcribe",
            "--audio-path", str(wav_path),
            "--model", config.model,
            "--word-timestamps",
            "--temperature", str(config.temperature),
            "--compression-ratio-threshold", str(config.compression_ratio_threshold),
            f"--logprob-threshold={config.logprob_threshold}",
            "--no-speech-threshold", str(config.no_speech_threshold),
            "--language", config.language,
            "--report",
            "--report-path", str(report_dir),
        ]
        if config.initial_prompt:
            args.extend(["--prompt", config.initial_prompt])

        try:
            proc = subprocess.run(
                args, capture_output=True, text=True,
                timeout=timeout_seconds,
            )
        except subprocess.TimeoutExpired as e:
            raise TranscriptionError(
                code="whisperkit_timeout",
                user_message=(
                    f"whisperkit-cli ran for {timeout_seconds}s without finishing "
                    f"({duration_for_budget:.0f}s audio at 4x budget)."
                ),
                next_action=(
                    "If this is the first run, the model download may be slow — "
                    "re-run and the cached weights will be much faster. Otherwise the "
                    "audio may be hanging the decoder."
                ),
            ) from e
        if proc.returncode != 0:
            raise TranscriptionError(
                code="whisperkit_failed",
                user_message=f"whisperkit-cli failed (exit {proc.returncode}).",
                next_action=f"Check stderr: {proc.stderr.strip()[:300]}",
            )

        # 3. Find the report JSON (whisperkit-cli writes <basename>.json)
        candidates = sorted(report_dir.glob("*.json"))
        if not candidates:
            raise TranscriptionError(
                code="whisperkit_no_output",
                user_message="whisperkit-cli ran but produced no JSON output.",
                next_action=f"Check {report_dir}",
            )
        whisper_json = candidates[-1].read_text()

    data = json.loads(whisper_json)

    # 4. Strip special tokens, sort by start time (Phase 0 lesson — non-monotonic)
    raw_segments = sorted(data.get("segments", []), key=lambda s: s["start"])
    segments: list[Segment] = []
    for seg in raw_segments:
        cleaned_text = strip_special_tokens(seg.get("text") or "")
        if not cleaned_text:
            continue
        words = [
            WordTimestamp(
                word=strip_special_tokens(w.get("word", "")),
                start=w.get("start", 0.0),
                end=w.get("end", 0.0),
                probability=w.get("probability"),
            )
            for w in seg.get("words", [])
            if strip_special_tokens(w.get("word", ""))
        ]
        segments.append(Segment(
            start=seg["start"],
            end=seg["end"],
            text=cleaned_text,
            words=words,
        ))

    rec_date = audio.recording_date(audio_path, on_fallback=progress.warn)
    sha = audio.sha256_file(audio_path)

    progress.done(segments=len(segments), duration=duration_for_budget)

    return RawTranscript(
        audio_path=audio_path,
        audio_sha256=sha,
        duration_seconds=duration_for_budget,
        language=config.language,
        model=f"whisper-{config.model}",
        segments=segments,
        recording_date=rec_date,
    )


def to_markdown(transcript: RawTranscript) -> str:
    """Render transcript as [MM:SS] markdown lines, one per segment."""
    def mmss(seconds: float) -> str:
        s = int(seconds)
        return f"{s // 60:02d}:{s % 60:02d}"
    return "\n".join(f"[{mmss(seg.start)}] {seg.text}" for seg in transcript.segments)
