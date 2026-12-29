"""Top-level orchestrator. run_one(audio_path) -> Result.

Order of operations:
  1. ffmpeg + WhisperKit transcribe → raw transcript (special tokens stripped)
  2. Build raw markdown
  3. Chunk if needed
  4. LLM extract per chunk → ChunkExtract
  5. Merge extracts
  6. LLM synthesize → markdown body
  7. LLM slug → kebab string
  8. Atomic publish (review #1, #3): all three vault files staged + atomically
     renamed as a group; audio moved to archive last; on partial failure
     anywhere in the publish sequence, vault rolls back to pre-publish state.

Sequential model loading: whisperkit-cli subprocess exits before LLM.load() runs.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path

from brainstorm import audio as audio_mod
from brainstorm import caffeinate as caffeinate_mod
from brainstorm import chunk as chunk_mod
from brainstorm import extract as extract_mod
from brainstorm import files as files_mod
from brainstorm import frontmatter as frontmatter_mod
from brainstorm import notify as notify_mod
from brainstorm import paths as paths_mod
from brainstorm import partial as partial_mod
from brainstorm import slug as slug_mod
from brainstorm import synthesize as synthesize_mod
from brainstorm import transcribe as transcribe_mod
from brainstorm.config import Config
from brainstorm.errors import BrainstormError
from brainstorm.llm import LLM
from brainstorm.models import OutputPaths
from brainstorm.progress import Progress
from brainstorm.prompts import load_all


@dataclass
class Result:
    output_paths: OutputPaths
    chunk_count: int
    extract_summary: dict
    duration_seconds: float = 0.0
    transcription_model: str = ""
    summarization_model: str = ""
    prompt_versions: dict | None = None


def run_one(audio_path: Path, config: Config, progress: Progress) -> Result:
    """Process one audio file end-to-end. Raises BrainstormError on failure."""
    # Keep the Mac awake for the duration of the run. Idempotent; safe to call
    # from queue.run() too (the child caffeinate auto-exits when this Python
    # process exits).
    caffeinate_mod.spawn_keep_awake()

    # Fire a start notification so the user knows a long-running job is on.
    notify_mod.notify_start(audio_path.name)

    progress.file_start(audio_path.name)

    try:
        return _run_one_inner(audio_path, config, progress)
    except BrainstormError as e:
        notify_mod.notify_fail(audio_path.name, e.user_message)
        raise


def _run_one_inner(audio_path: Path, config: Config, progress: Progress) -> Result:
    # 1. Transcribe (subprocess to whisperkit-cli; weights freed on exit).
    #    SHA the audio first so we can hit the partial-transcript cache and
    #    skip Whisper if a prior run got past transcribe but failed downstream.
    state_dir = paths_mod.state_dir()
    audio_sha = audio_mod.sha256_file(audio_path)
    cached = partial_mod.load(state_dir, audio_sha)
    if cached is not None:
        progress.info(f"resuming from cached transcript ({audio_sha[:12]}…); skipping Whisper")
        raw_transcript = cached
    else:
        raw_transcript = transcribe_mod.transcribe(audio_path, config.transcription, progress)
        # Persist BEFORE the LLM passes run so a parse/synthesize/publish
        # failure leaves the user with an immediate-restart cache hit.
        saved_to = partial_mod.save(state_dir, raw_transcript)
        if saved_to is not None:
            progress.info(f"transcript cached at {saved_to}")

    # 2. Build raw markdown
    raw_md = transcribe_mod.to_markdown(raw_transcript)

    # 3. Load LLM (sequential — Whisper has already exited)
    llm = LLM(config.summarization, progress)
    llm.load()

    # 4. Load prompts
    prompts = load_all(config.paths.prompt_dir)

    # 5. Chunk
    progress.stage("chunk")
    chunks = chunk_mod.split(raw_md, raw_transcript, llm,
                              max_tokens=config.summarization.max_tokens_per_chunk)
    progress.done(chunk_count=len(chunks))

    # 6. Extract per chunk
    progress.stage("extract", chunk_total=len(chunks))
    extracts = []
    failure_dumper = extract_mod.make_failure_dumper(
        state_dir=paths_mod.state_dir(),
        audio_name=audio_path.name,
    )
    for c in chunks:
        ex = extract_mod.extract_one(
            c, raw_md, llm, prompts["extract"], progress,
            debug_dump=failure_dumper,
        )
        extracts.append(ex)
    merged = extract_mod.merge(extracts)
    progress.done(
        ideas=len(merged.ideas),
        claims=len(merged.claims),
        quotes=len(merged.quotes),
        questions=len(merged.questions),
        tangents=len(merged.tangents),
        action_items=len(merged.action_items),
        references=len(merged.references),
    )

    # 7. Synthesize
    progress.stage("synthesize")
    summary_body = synthesize_mod.synthesize(merged, llm, prompts["synthesize"], progress)
    progress.done(summary_chars=len(summary_body))

    # 8. Slug
    progress.stage("slug")
    slug_str = slug_mod.slug(summary_body, llm, prompts["slug"], progress)
    progress.done(slug=slug_str)

    # 9. File assembly
    progress.stage("write_files")
    suffix = files_mod.resolve_collision_suffix(
        raw_transcript.recording_date, slug_str, config.paths.vault, config.paths.audio_archive
    )
    stem = files_mod.base_stem(raw_transcript.recording_date, slug_str, suffix)
    audio_filename = files_mod.audio_name(stem, audio_path.suffix.lower())
    transcript_filename = files_mod.transcript_name(stem)
    summary_filename = files_mod.summary_name(stem)
    raw_hidden_filename = files_mod.raw_hidden_name(stem)

    transcript_fm = frontmatter_mod.transcript_frontmatter(
        raw_transcript, audio_filename
    )
    transcript_full = frontmatter_mod.render_with_frontmatter(transcript_fm, raw_md)

    summary_fm = frontmatter_mod.summary_frontmatter(
        transcript=raw_transcript,
        slug=slug_str,
        audio_archive_filename=audio_filename,
        transcript_filename_stem=Path(transcript_filename).stem,
        summarization_model=config.summarization.model,
        summary_mode=config.summarization.summary_mode,
        prompt_hashes={k: p.sha256 for k, p in prompts.items()},
        prompt_versions={k: p.version for k, p in prompts.items()},
    )
    summary_full = frontmatter_mod.render_with_frontmatter(summary_fm, summary_body)

    raw_hidden_full = (
        "Hidden debug copy of the transcript.\n\n"
        + raw_md  # Same content for v1; could include raw JSON later for debug
    )

    transcript_path = config.paths.vault / transcript_filename
    summary_path = config.paths.vault / summary_filename
    raw_hidden_path = config.paths.vault / raw_hidden_filename
    audio_dst = config.paths.audio_archive / audio_filename

    # Group-atomic publish (review #1, #3): stage all three vault files, fsync,
    # then atomic-rename as a group. If anything in this group fails, all
    # already-published files are rolled back.
    files_mod.publish_outputs(
        config.paths.vault,
        [
            (transcript_path, transcript_full),
            (summary_path, summary_full),
            (raw_hidden_path, raw_hidden_full),
        ],
    )

    # Audio archive comes last, after vault is fully published. If the move
    # fails here, the vault has correct files but audio is still in the drop
    # folder — recoverable by the user (they can move the audio manually) and
    # the queue layer will surface the failure clearly.
    try:
        files_mod.move_audio_atomic(audio_path, audio_dst)
    except Exception:
        # Roll back the three vault files so the next retry isn't blocked by
        # collision-suffix logic.
        for p in (transcript_path, summary_path, raw_hidden_path):
            try:
                p.unlink()
            except OSError:
                pass
        raise

    # Vault + archive both published; the partial-transcript cache has done
    # its job and would otherwise grow unbounded. Clear it.
    partial_mod.clear(state_dir, audio_sha)

    progress.done(
        transcript=str(transcript_path),
        summary=str(summary_path),
        audio=str(audio_dst),
    )

    output = OutputPaths(
        audio=audio_dst,
        transcript=transcript_path,
        summary=summary_path,
        raw_hidden=raw_hidden_path,
        slug=slug_str,
        recording_date=raw_transcript.recording_date,
    )
    progress.file_done(audio_path.name, slug_str, str(summary_path))

    # Fire success notification (start notification was at the top of run_one).
    notify_mod.notify_done(slug_str, summary_path)

    return Result(
        output_paths=output,
        chunk_count=len(chunks),
        extract_summary={
            "ideas": len(merged.ideas),
            "claims": len(merged.claims),
            "quotes": len(merged.quotes),
            "questions": len(merged.questions),
            "tangents": len(merged.tangents),
            "action_items": len(merged.action_items),
            "references": len(merged.references),
        },
        duration_seconds=raw_transcript.duration_seconds,
        transcription_model=raw_transcript.model,
        summarization_model=config.summarization.model,
        prompt_versions={k: p.version for k, p in prompts.items()},
    )
