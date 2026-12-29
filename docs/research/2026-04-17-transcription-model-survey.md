# Transcription Model Survey — Apple Silicon, April 2026

**Date:** 2026-04-17
**Status:** Active — informed PRD v0.2 and MODEL-SELECTION v0.2
**Next review:** October 2026 or when Parakeet releases a noisy-audio-trained variant

## Question

Which open-source speech-to-text model should the Brainstorm Transcriber use on an M3 MacBook with 16 GB RAM, for 20–60 minute solo voice memos recorded in variable conditions (indoor, walking, outdoor)?

## Models evaluated

| Model | Params | English WER (clean / LibriSpeech) | Noisy audio WER | Apple Silicon runtime |
|---|---|---|---|---|
| Whisper large-v3 | 1.55 B | ~2.5% | ~8–14% (walking), 20–30% (heavy noise) | WhisperKit (Core ML + ANE) |
| Whisper large-v3 turbo | ~800 M | ~2.5% | Slightly worse than v3 | WhisperKit |
| Parakeet TDT v3 (0.6B) | 600 M | ~1.8% (LibriSpeech SOTA) | Degrades sharply — trained on clean speech | parakeet-mlx, FluidAudio |
| Canary Qwen 2.5B | 2.5 B | 5.63% (Open ASR leaderboard) | Decent | Limited MLX support |
| Apple SpeechAnalyzer | — | ~mid | Weak on long-form | Native macOS 26+ |
| Voxtral Mini 3B | 3 B | Competitive with Whisper | Unknown | Limited on Apple Silicon |

## Key findings

1. **Leaderboard winners do not match our distribution.** Parakeet tops the Hugging Face Open ASR leaderboard at 1.8% WER, but its training corpus emphasizes clean, read speech. Independent benchmarking (Ionio, 2025) shows Parakeet degrades harder on noisy audio than Whisper: "Whisper-large-v3-turbo is the most robust of the three on noisy and accented audio, reflecting its training on hundreds of thousands of hours of diverse web audio."

2. **Whisper's 680k-hour training corpus is close to our distribution.** Podcasts, lectures, ambient recordings, accents, silence — the messy stuff that resembles Voice Memos recorded on a walk. This matters more than the 0.7% WER gap on LibriSpeech.

3. **WhisperKit is the most mature runtime on Apple Silicon.** Active maintenance by Argmax, Core ML models pre-built on Hugging Face, Swift + CLI interface. Parakeet-on-Mac paths (parakeet-mlx, FluidAudio) are newer and less battle-tested.

4. **Whisper large-v3 has a hallucination failure mode during silence** (Deepgram blog, June 2024, reporting on v3 specifically showing 4x more hallucinations than v2 on real-world data). WhisperKit's `no_speech_threshold=0.6` and `compression_ratio_threshold=2.4` suppress most of it. For continuous voice memos this isn't a dominant failure mode anyway.

5. **Parakeet's "trained on silence" advantage is real but overrated for our use case.** NVIDIA trained Parakeet on 36k hours of pure non-speech audio paired with empty-string targets, so it doesn't hallucinate "Subtitles by Amara.org" in silence. Important for always-on dictation; largely irrelevant for file-based processing of recordings that are talking the whole time.

## Decision

**Whisper large-v3 via WhisperKit.** Prioritizes graceful degradation on the user's actual audio over benchmark wins on clean audio the user will never record.

## What would flip this

- Parakeet releases a variant trained on diverse/noisy audio matching Whisper's distribution
- The user's actual recordings turn out to be ~95% quiet indoor monologues (measure after Phase 0 spike)
- A new open-source model surpasses both on noisy-audio WER
- Apple's SpeechAnalyzer in macOS 27 closes the accuracy gap

## Sources

- Northflank "Best open source speech-to-text (STT) model in 2026" (late 2026 benchmarks)
- Ionio "2025 Edge Speech-to-Text Model Benchmark"
- Deepgram "Whisper-v3 Hallucinations on Real World Data" (June 2024)
- Argmax WhisperKit GitHub (March 2026)
- Dictato "Whisper vs Parakeet vs Apple Speech Engine" (March 2026)
- 9to5Mac "How accurate is Apple's new transcription AI?" (July 2025)
- Caasify "Parakeet v3: NVIDIA's ASR Model Competing with Whisper" (September 2025)
- Whisper Notes blog "Parakeet V3 vs Whisper" (March 2026)
