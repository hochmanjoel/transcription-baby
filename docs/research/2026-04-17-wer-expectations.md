# Realistic WER Expectations for Voice-Memo Audio

**Date:** 2026-04-17
**Status:** Active — informed PRD v0.2 target revision
**Next review:** After Phase 0 spike, when we have WER numbers on actual user recordings

## Question

Can we get WER below 2%? Is that achievable for this product's use case?

## Short answer

**No, not with any current open-source model, and probably not with any closed one either.** The question confuses two different things: WER on LibriSpeech-style audio (where sub-2% is possible and widely reported) vs. WER on real-world voice-memo audio (where the realistic floor is 6–12%).

## What the benchmark numbers actually measure

Published "Whisper large-v3: 2.5% WER" and "Parakeet TDT v3: 1.8% WER" claims are on specific clean-audio evaluation datasets — LibriSpeech test-clean, LibriSpeech test-other, FLEURS, CommonVoice. These datasets share characteristics:

- Professional microphones or high-quality consumer mics
- Trained readers speaking clearly
- Scripted content (read audiobooks, read news articles)
- Studio or quiet-room acoustic conditions
- No wind, traffic, HVAC, or other background noise

These conditions do not match voice memos recorded on an iPhone while walking outdoors.

## What the numbers look like on real audio

Different sources report different numbers but the rough pattern is consistent:

| Audio type | Whisper large-v3 WER |
|---|---|
| LibriSpeech test-clean (benchmark) | ~2.5% |
| "Clean audio" (studio, single speaker) | 2–3% |
| Podcast in quiet studio | 4–7% |
| Podcast recorded in a coffee shop | 8–12% |
| General "challenging real-world audio" (Gladia benchmarks) | 15–16% |
| Multilingual + noise (SambaNova cross-benchmark average) | ~10.3% |

For voice memos specifically — phone mic, variable distance, ambient noise, walking — expect 8–14% WER. The model can't retrieve what the mic didn't capture.

## What actually moves WER down

In priority order, with rough impact estimates:

1. **Better mic.** A $30 lavalier mic clipped to the shirt collar can drop WER by 3–6 percentage points. AirPods Pro 2 with voice isolation similarly. This is the single biggest lever.

2. **Domain prompting.** WhisperKit's `initial_prompt` parameter seeds the decoder with vocabulary — proper nouns, jargon, rare terms. The speaker's collaborators and project names are good candidates. Expect 1–3 points of improvement.

3. **LLM post-correction.** After Whisper produces a transcript, an LLM pass can fix obvious errors using semantic context ("clearly meant 'Obsidian' not 'oxidation'"). Doesn't actually change the WER metric (WER is computed on the Whisper output) but improves the effective usefulness of the transcript. The pipeline already runs the LLM, so an added cleanup pass is cheap.

4. **Audio preprocessing.** Denoising, high-pass filter to remove wind rumble, normalization. Mixed results; sometimes hurts more than it helps. Not worth the complexity for v1.

5. **Recording technique.** Speaking clearly, keeping the phone at consistent distance, avoiding wind — user-side fixes. Worth mentioning in the product docs but not a system feature.

## What doesn't meaningfully move WER

- **Swapping Whisper large-v3 for Parakeet.** Might improve by 0.5 pts on clean audio, likely makes noisy audio worse.
- **Higher-precision quantization.** Whisper runs at FP16 already; further precision doesn't help.
- **Beam search tuning.** Minor gains, significant speed cost.
- **Paying for a cloud model.** Modern closed models (gpt-4o-transcribe, Deepgram Nova-3) are better on some benchmarks but the violation of the "on-device" constraint is disqualifying.

## Revised PRD targets

Replaced the previous "WER ≤ 5% (clean) / ≤ 10% (walking)" with:

| Condition | Target |
|---|---|
| Quiet indoor monologue | WER ≤ 5% |
| Typical voice memo (walking, outdoor, variable) | WER ≤ 10% |
| Windy or heavy-noise environments | WER ≤ 15% |

These are honest and roughly achievable with Whisper large-v3 on phone-recorded audio, assuming the `initial_prompt` vocabulary is populated and the phone's mic is pointed reasonably toward the mouth.

## Measurement plan

Phase 0 of the build plan produces a first data point: run Whisper large-v3 against one of the user's existing brainstorms, hand-verify a 2-minute sample, compute actual WER. If the result is significantly outside the range above, revisit.

## Sources

- SayToWords "Whisper V3 Benchmarks" (2.1% WER on clean)
- Gladia blog "OpenAI Whisper vs Google Speech-to-Text vs Amazon Transcribe" (15–16% WER on challenging real-world audio)
- UCStrategies "Whisper v3 Large: Open-Source Speech-to-Text Guide" (8–12% on noisy podcasts)
- SambaNova "Introducing Whisper Large-V3" (10.3% average multilingual)
- Whisper Notes blog (March 2026) on Parakeet vs Whisper FLEURS comparisons
- Voicci blog on Apple Silicon Whisper performance
