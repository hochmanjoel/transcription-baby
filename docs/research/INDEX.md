# Research Index

One-page map of all research conducted for this project. Each entry points to a dated artifact with the full analysis. Read this file before conducting new research — half of what you're about to investigate may already be here.

## How to use this

- Scan the table below by topic
- If the question you have overlaps with a past entry, read that artifact first
- If you conduct new research, add an entry here with a link to the artifact
- Keep artifacts in `docs/research/` with filename prefix `YYYY-MM-DD-topic-in-kebab-case.md`
- When research is superseded, move the artifact to `docs/research/archive/` and update this index

## Active research

| Date | Topic | Artifact | Key finding |
|---|---|---|---|
| 2026-04-18 | Phase 0 spike — end-to-end pipeline test on real audio | [2026-04-18-phase-0-spike-findings.md](./2026-04-18-phase-0-spike-findings.md) | Stack works; model loading is sequential not co-resident (peak RAM ~6.5 GB, not 14 GB — could fit Qwen 14B); spec-doc Qwen repo path is wrong (`Qwen3-8B-4bit`, no Instruct suffix); whisperkit-cli is silent without `--verbose`; segment text contains internal special tokens that need stripping. |
| 2026-04-17 | Transcription model landscape on Apple Silicon | [2026-04-17-transcription-model-survey.md](./2026-04-17-transcription-model-survey.md) | Whisper large-v3 via WhisperKit wins for noisy/outdoor audio. Parakeet TDT v3 wins on clean-audio benchmarks but degrades harder on real-world recordings. |
| 2026-04-17 | Local LLM landscape for summarization on 16GB M3 | [2026-04-17-local-llm-survey.md](./2026-04-17-local-llm-survey.md) | Qwen 3 8B Instruct is the v1 pick. Gemma 4 (released April 2) is a credible challenger but too new and its 26B MoE won't fit comfortably on 16 GB. |
| 2026-04-17 | Realistic WER expectations for voice-memo audio | [2026-04-17-wer-expectations.md](./2026-04-17-wer-expectations.md) | Sub-2% WER is LibriSpeech-only. Real voice memos: 6–12% is the realistic floor with any current model. Biggest lever is mic placement, not model choice. |
| 2026-04-16 | UI/UX reference review (Granola, Fireflies, Bluedot) | [2026-04-16-ui-ux-references.md](./2026-04-16-ui-ux-references.md) | Granola-style minimalism is the best match for a solo-user tool that lives alongside Obsidian. |

## Archived research

(None yet.)

## Research done but not yet written up

These came up in conversation and informed decisions but don't have their own artifact files. If any of them becomes important enough to revisit, promote to a dated artifact.

- **WhisperKit configuration parameters** — `compression_ratio_threshold`, `no_speech_threshold`, `condition_on_previous_text`, `initial_prompt` for domain vocab. Details in MODEL-SELECTION.md §2.
- **MLX vs Ollama performance delta** — MLX is ~20–30% faster on Apple Silicon for the same model/quant. Chosen over Ollama for this reason despite Ollama's ecosystem advantages.
- **Memory budget arithmetic for 16 GB** — ~14.4 GB total with OS + Whisper + Qwen 3 8B + KV cache + headroom. Won't fit a 14B LLM alongside Whisper without memory pressure. Full table in MODEL-SELECTION.md §4.
- **Map-reduce summarization rationale** — Single-pass summarization of 60 min audio either loses detail or exceeds context. Per-chunk extract + synthesize is more debuggable and makes prompt iteration cheap. Details in PRD §6.2.

## Not yet researched — gaps to fill before implementation

- **Real-world WER on this user's actual recordings.** Targets in PRD §5 are from published benchmarks, not measurements of Voice Memos recorded while walking outdoors. Phase 0 of the build plan (PRD §12) addresses this.
- **Obsidian wikilink rendering of `YYYY-MM-DD-slug-audio.m4a` filenames.** Does the Audio embed work? Is a custom plugin needed? Not investigated.
- **iCloud Drive sync timing.** How reliably do Voice Memos sync from iPhone to Mac, and what's the typical latency? Affects whether the user experiences "drop immediately after recording" vs. "wait 5 minutes for sync."
- **Qwen 3 8B "thinking mode" behavior.** Docs say it can be disabled, but it's worth verifying no residual reasoning tokens leak into summaries.
