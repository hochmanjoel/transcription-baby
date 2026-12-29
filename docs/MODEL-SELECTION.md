# Model Selection Report — Brainstorm Transcriber

**Prepared by:** Model Selection Expert (AI research analyst persona)
**For:** Brainstorm Transcriber v1 — see PRD
**Version:** 0.2 (updated April 17, 2026 to include Gemma 4 analysis and realistic WER discussion)
**Hardware target:** Apple M3 MacBook, 16 GB unified memory
**Scope:** Audio transcription model, summarization LLM, supporting components

**Changelog from v0.1:**
- Added Gemma 4 (released April 2, 2026) as a primary summarization candidate
- Kept Qwen 3 8B as the v1 recommendation but flagged Gemma 4 E4B as a planned re-evaluation
- Added realistic WER expectations section — sub-2% WER target from original PRD is not achievable on outdoor voice memos with any current open-source model
- Added practical WER-reduction techniques (mic placement, domain prompting, LLM post-correction)

---

## TL;DR

| Component | Recommendation | Runner-up | Why this vs. that |
|---|---|---|---|
| **Transcription** | **Whisper large-v3 via WhisperKit** | Parakeet TDT v3 (via FluidAudio) | Parakeet is faster and leads English-clean-audio leaderboards, but degrades harder on noisy / walking / outdoor audio. Your use case is outdoor brainstorms. Whisper's robustness matters more than Parakeet's speed here. |
| **Summarization** | **Qwen 3 8B Instruct (Q4_K_M via MLX)** | Gemma 4 26B MoE (A4B, Q4 via MLX) | Close call. Qwen 3 8B is the safer default: smaller memory footprint, battle-tested, mature MLX support. Gemma 4 26B MoE is the upside pick — potentially better quality since only 3.8B params activate per token, but newer (released April 2, 2026) and tighter on 16GB. See §3 for the full argument. |
| **Audio preprocessing** | **ffmpeg** | — | No real alternative. Bundled or via Homebrew. |
| **Diarization (deferred)** | **SpeakerKit** (part of WhisperKit SDK) | pyannote.audio 3.x | When you eventually want multi-speaker support, SpeakerKit is already in the stack. |

**The single most important thing in this report:** default leaderboard rankings will mislead you here. Parakeet is "better" on paper for English transcription, but its training distribution is clean, structured speech — not someone thinking out loud on a walk with wind in the mic. Whisper large-v3's training distribution is closer to your real audio, and its failure modes are more graceful. **Pick the tool that fails well on your actual data, not the one that wins leaderboards you don't care about.**

**On WER targets:** the PRD mentions a target of WER ≤ 5% for clean audio. Sub-2% is achievable on studio-grade recordings (single speaker, proper mic, no noise — the conditions of LibriSpeech). On real-world audio — walks, variable mic distance, ambient noise — expect 6–12% WER even from the best model. This is a distribution problem, not a model problem: no open-source model available in April 2026 reliably breaks below 2% on outdoor solo voice memos. I'd recommend revising the WER target in the PRD to reflect this reality (see §2).

---

## 1. How I evaluated

Five criteria, weighted for this specific application:

1. **Accuracy on the target distribution** (40%) — Not LibriSpeech WER. Conversational, solo, variable-environment audio: indoor monologues, walking, light background noise. Whisper's training data matches this much better than Parakeet's.
2. **Apple Silicon fit** (20%) — Does it use ANE/GPU efficiently? Does it fit in 16 GB with the summarization model co-resident?
3. **Word-level timestamp quality** (15%) — The entire summary pipeline depends on accurate timestamps. Models that emit segment-level timestamps only are disqualified.
4. **Determinism & stability** (10%) — Same input, same output. Matters for the evaluation harness described in the PRD.
5. **License** (10%) — Permissive (Apache 2.0, MIT) preferred. Llama 3.x community license is acceptable for personal use but not ideal.
6. **Ecosystem maturity** (5%) — Active maintenance, published MLX/CoreML weights, debug tooling.

I did not weight speed heavily. This project favors accuracy over speed. The tool should process a 60-minute file in under 10 minutes wall-clock on M3 16GB with any of the candidates here; that's well within the "leave it running, come back" threshold.

---

## 2. Transcription model

### The finalists

| Model | Params | English WER (clean) | Robustness (noisy/outdoor) | Timestamps | Apple Silicon support |
|---|---|---|---|---|---|
| **Whisper large-v3** | 1.55 B | ~2.5% | Strongest of the three | Word-level, mature | WhisperKit (Core ML, ANE) |
| Whisper large-v3 turbo | ~800 M | ~2.5% | Slightly less robust than v3 | Word-level | WhisperKit |
| Parakeet TDT v3 (0.6 B) | 0.6 B | ~1.8% | Degrades more on noisy audio | Word-level (newer) | FluidAudio / parakeet-mlx |
| Canary Qwen 2.5B | 2.5 B | ~5.6% leaderboard — varies by setup | Decent | Word-level | Limited on Apple Silicon |
| Apple SpeechAnalyzer | — | Mid | Weaker on long-form | Yes | Native, free |

### Why Whisper large-v3 wins for this use case

**1. Your audio is not LibriSpeech.** Parakeet's training corpus emphasizes clean, structured read speech. Whisper was trained on 680k hours of messy, diverse web audio — podcasts, lectures, ambient recordings, accents, noise, silence. Your brainstorms (walking, variable mic distance, occasional wind, natural pauses, "ums") look like Whisper's training distribution. This matters more than the 0.7% WER gap on LibriSpeech.

**2. Whisper degrades gracefully; Parakeet degrades sharply.** Benchmarks comparing the two on augmented/noisy audio show Whisper's WER rising from ~20% to ~30% on noisy audio (50% relative), while Parakeet drops further. For your use case — where the audio *is* the harder distribution — Whisper's baseline robustness is exactly the right choice.

**3. Parakeet can be silent, but so can Whisper large-v3 with the right settings.** Parakeet's big pitch is that it won't hallucinate "Subtitles by Amara.org" during silence. Whisper can do this, but WhisperKit with `compression_ratio_threshold=2.4` and `no_speech_threshold=0.6` suppresses almost all of it. And for voice memos where you're talking throughout, this isn't a dominant failure mode.

**4. WhisperKit is more mature than any Parakeet path on Apple Silicon.** WhisperKit has been the de facto on-device Whisper runtime since 2024, with active Argmax maintenance, Core ML model distribution, and an established Swift + CLI interface. Parakeet-on-Mac paths (parakeet-mlx, FluidAudio) are newer and less battle-tested.

### When you'd revisit this

- **If your audio is 95% quiet indoor monologues with no noise:** Parakeet TDT v3 becomes very competitive, and its speed advantage (10x faster than Whisper large-v3) might matter.
- **If Apple ships a significantly improved SpeechAnalyzer** in macOS 27: free, native, zero-download is worth rechecking.
- **If you start doing multi-speaker recordings:** re-evaluate the whole stack — some Parakeet-based products have superior diarization integration now.

### Configuration recommendations

```toml
[transcription]
model = "whisper-large-v3"
runtime = "whisperkit"          # Core ML, uses Neural Engine
compute_units = "cpu_and_ne"    # let WhisperKit pick ANE where it helps
word_timestamps = true
temperature = 0.0               # determinism
compression_ratio_threshold = 2.4
logprob_threshold = -1.0
no_speech_threshold = 0.6
condition_on_previous_text = true   # helps long-form coherence
language = "en"                 # skip detection — you record in English
```

Expected wall-clock on M3 16GB: ~6–8 min for a 60-min file.

### Realistic WER expectations

One correction to the earlier PRD target of "WER ≤ 5%" on clean audio:

| Audio condition | Achievable WER with Whisper large-v3 |
|---|---|
| Studio-quality, single speaker, broadcast mic | 2–3% |
| Quiet indoor monologue, phone mic, close-talking | 4–6% |
| Indoor but with some room noise / variable distance | 6–9% |
| Walking outdoors, moderate wind, variable mic distance | 8–14% |
| Walking in windy / urban / traffic noise | 12–20% |

Sub-2% WER is a LibriSpeech-specific claim. It requires clean, read speech from trained speakers with professional microphones — nothing about that matches your use case. **For voice memos recorded while walking, expect 8–12% WER even from the best open-source model available today.** No amount of model swapping changes this meaningfully; the bottleneck is audio quality, not model quality.

Three practical levers for actually lowering WER on your real audio, in priority order:

1. **Mic placement.** A simple lavalier clipped to your shirt collar (or AirPods Pro 2 with their improved voice isolation) will reduce WER more than any model choice. This is the single biggest lever.
2. **Domain prompting.** WhisperKit accepts an `initial_prompt` parameter that seeds the decoder with domain vocabulary — names of people, products, jargon you use. Your own collaborators, project names, and technical terms would all help.
3. **Post-processing with the LLM.** After transcription, before summarization, run the raw transcript through Qwen 3 8B with a "correct obvious transcription errors without changing meaning" prompt. This can lower effective WER by another 1–3 points on noisy audio. The existing pipeline already runs the LLM — adding a lightweight cleanup pass is cheap.

I'd recommend the PRD update its target to **WER ≤ 10% on typical voice-memo audio**, with a stretch target of ≤ 5% on clean indoor recordings.

---

## 3. Summarization LLM

### The finalists

At 16 GB RAM on an M3, with WhisperKit ANE-resident, realistic budget for the LLM is 4–6 GB (Q4_K_M quantization), leaving enough headroom for OS, context, and KV cache. This puts us in the 7B–9B dense class — or a Mixture-of-Experts model with ~4B active parameters.

| Model | Size on disk (Q4) | Active params | Instruction following | Long context | License | MLX support |
|---|---|---|---|---|---|---|
| **Qwen 3 8B Instruct** | ~4.9 GB | 8 B (dense) | Best-in-class for 8B | 32K–40K | Apache 2.0 | Mature (mlx-community) |
| **Gemma 4 26B MoE (A4B)** | ~14 GB weights, but only ~3.8 B active | 3.8 B per token | Strong; Gemma 4 family is well-tuned for instructions | 256K | Apache 2.0 | Day-one MLX support (google/gemma-4-26B-A4B-it) |
| Gemma 4 E4B | ~3 GB | 4 B effective | Good for size | 128K | Apache 2.0 | Day-one MLX support |
| Llama 3.1 8B Instruct | ~4.9 GB | 8 B | Strong, but older | 128K (degrades past ~16K) | Llama Community License | Mature |
| Mistral 7B Instruct v0.3 | ~4.3 GB | 7 B | Older, weaker IF | 32K | Apache 2.0 | Mature |
| Phi-4 Mini | ~2.5 GB | 3.8 B | Weaker than 8B class | 128K | MIT | Good |
| Qwen 3 14B (Q4) | ~8 GB | 14 B (dense) | Better than 8B | 32K | Apache 2.0 | Mature — but **won't fit comfortably with Whisper co-resident** at 16 GB |

### The real decision: Qwen 3 8B vs. Gemma 4 26B MoE

This is the most consequential call in the report and it's genuinely close. Here's the honest framing:

**Gemma 4's 26B MoE (A4B) is a Mixture-of-Experts model released April 2, 2026.** It has 26 B total parameters but only activates 3.8 B per token. In practice this means:
- Inference speed comparable to a dense ~4B model
- Output quality approaching a dense 26B model (Google claims ~97% of the dense 31B's quality)
- Arena ELO of 1441, #6 among all open models globally
- 256K context window — wildly more than any 8B dense model
- Benchmark scores in the stratosphere: 88.3% on AIME 2026, 77.1% on LiveCodeBench

**The catch for 16 GB Macs:** MoE models store all experts in memory even though only a few activate per token. A Q4 quantization of Gemma 4 26B A4B is roughly 14 GB of weights. With Whisper's ANE resident weights (~2 GB), macOS (~3 GB), KV cache (~1.5 GB at decent context), that's 20+ GB. On a 16 GB machine you'd be swapping to SSD constantly — and swap kills LLM inference performance (10–50x slowdown per the benchmarks).

**Gemma 4 E4B** is the smaller variant. At ~3 GB it fits comfortably alongside Whisper and has surprisingly strong benchmarks for its size (42.5% AIME 2026 — more than the previous full-size Gemma 3 27B managed). But it's a 4 B effective-parameter model, meaningfully less capable than Qwen 3 8B on complex instruction-following tasks.

### Recommendation: Qwen 3 8B for v1, with a planned Gemma 4 evaluation

Ship v1 on Qwen 3 8B. Three reasons:

1. **It fits.** ~4.9 GB with real headroom on 16 GB, no memory pressure, no swap risk.
2. **It's battle-tested.** Qwen 3 has been in the wild since mid-2025; Gemma 4 is two weeks old as of this writing. Fresh models often have quirks (tokenizer edge cases, template issues, quantization artifacts) that take a month or two to shake out.
3. **MLX community support is mature.** The `mlx-community/Qwen3-8B-4bit` artifact is well-maintained. Gemma 4's MLX support was announced at launch but the community hasn't stress-tested it yet.

**But:** as part of the eval harness described in PRD §10, explicitly A/B-test Qwen 3 8B vs. Gemma 4 E4B (the one that fits) after 4 weeks of usage. If Gemma 4 E4B matches Qwen 3 8B's summary quality, the smaller footprint is worth the swap — and if it beats it (which is plausible given the generational gains), the swap is obvious. Set a calendar reminder for mid-May 2026.

**Harder swap (requires RAM upgrade):** if you ever move to a 24 GB or 32 GB Mac, Gemma 4 26B MoE (A4B) becomes the clear best choice — frontier-class quality at small-model inference cost.

### Why Qwen 3 wins over Llama 3.1 (previously the default choice)

**1. Instruction following.** Summarization quality at this scale is bottlenecked by whether the model follows structured prompts (JSON output, timestamp preservation, "don't invent action items"). Qwen 3 has consistently led small-model instruction-following benchmarks (IFEval, structured-output evals) in 2025–2026. Llama 3.1 8B, while solid, is a year older and shows its age.

**2. Structured output reliability.** The pipeline's extract phase requires valid JSON every time. Qwen 3 produces clean JSON under prompting more reliably than Llama 3.1 — fewer escaped-quote bugs, fewer trailing-comma issues.

**3. Long context without the Llama 3.1 degradation cliff.** Llama 3.1 8B nominally supports 128K but accuracy degrades noticeably past ~16K tokens. Qwen 3 8B's 32–40K effective context is smaller but more reliable — and you need ~10–12K tokens per chunk in the map phase, well within its sweet spot.

**4. Permissive license.** Apache 2.0 vs. Llama's community license. Irrelevant for personal use, relevant if this ever becomes something you share or open-source.

**5. Thinking mode off by default.** Qwen 3 has a "thinking" mode that produces verbose reasoning chains. Leave it disabled (`enable_thinking=false`) for summarization — you want clean output, not chain-of-thought.

### Why not Qwen 3 14B

It's a better model. It would fit (at ~8 GB for Q4). But "fit" and "fit with another 2+ GB model co-resident, with context, with OS, without memory pressure" are different things. On 16 GB, running Whisper-via-Core-ML (which also holds its weights in unified memory) plus a 14B LLM plus Obsidian plus a browser puts you in yellow/red memory pressure territory. You'll see it as slow swap-to-disk and occasional app kills. Don't do this on 16 GB.

### Why not a reasoning-tuned model (R1-distill, QwQ, etc.)

Reasoning models over-explain. For extract-and-synthesize summarization, you want a model that **follows instructions quietly and returns the requested structure** — not one that narrates its thinking. The R1-distill 14B and similar are better at math and code; they are *worse* at "shut up and produce the JSON."

### Configuration recommendations

```toml
[summarization]
model = "mlx-community/Qwen3-8B-4bit"
runtime = "mlx-lm"
temperature = 0.1
top_p = 0.9
max_tokens = 4096
context_length = 16384          # plenty for per-chunk extract
seed = 42                       # determinism where MLX supports it
enable_thinking = false         # no chain-of-thought in output
```

Expected wall-clock on M3 16GB: ~2–4 min for the map-reduce summary of a 60-min brainstorm (varies with chunk count and summary length).

---

## 4. The full stack summary

```
┌─────────────────────────────────────────────────────────────┐
│ Input: Voice Memo file (.m4a) dragged into drop folder     │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ ffmpeg → 16kHz mono WAV                                     │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ WhisperKit + whisper-large-v3 (Core ML / ANE)               │
│ → verbatim transcript with word-level timestamps            │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ MLX + Qwen 3 8B 4-bit (Metal)                               │
│   Map:     per-chunk extract → JSON (ideas, claims,         │
│            references, quotes, questions, tangents,         │
│            action_items with kind, theme_signals)           │
│   Reduce:  synthesize across chunks → markdown              │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ Output: <basename>.md + <basename>.transcript.md            │
│         in Obsidian vault; audio moved to archive           │
└─────────────────────────────────────────────────────────────┘
```

Memory budget on M3 16GB during processing.

**Updated 2026-04-18 after Phase 0 spike:** the original budget below assumed Whisper and Qwen are co-resident in unified memory. In the actual implementation they are NOT — `whisperkit-cli` is a subprocess that exits and frees its memory before mlx-lm loads Qwen. Peak memory is `MAX(whisper, qwen+KV)`, not the sum. The original "co-resident" budget below is preserved for reference but the **actual peak** is closer to ~9–10 GB on a 16 GB Mac.

**Implication:** Qwen 3 14B (~8 GB) would also fit comfortably under sequential loading. The historical "won't fit" justification for choosing 8B over 14B was based on the wrong (co-resident) budget. v1 stays on 8B because Phase 0 confirmed 8B is sufficient quality; the option to upgrade to 14B is a real one if the eval harness reveals 8B can't keep up. See [research log](research/2026-04-18-phase-0-spike-findings.md).

Original co-resident budget (no longer accurate, kept for history):

| Component | RAM |
|---|---|
| macOS + essential apps | ~3 GB |
| WhisperKit large-v3 (Core ML, ANE-resident) | ~2 GB |
| Qwen 3 8B (Q4_K_M in unified memory) | ~4.9 GB |
| KV cache at 16K context | ~1.5 GB |
| Buffers, Obsidian open, slack headroom | ~3 GB |
| **Total (co-resident, hypothetical)** | ~14.4 GB |
| **Actual peak (sequential, measured)** | ~9–10 GB |

---

## 5. Things I deliberately did not recommend

- **OpenAI's Whisper Python reference implementation.** Works, but slower than WhisperKit by 5–10x on Apple Silicon because it doesn't use Core ML / ANE. No reason to choose it over WhisperKit.
- **Ollama as the LLM runtime.** Popular and easy, but MLX is consistently 20–30% faster on Apple Silicon for the same model at the same quantization. For a tool where the user explicitly prefers accuracy (and accepts the speed trade), the correct move is the faster runtime *at the same quality*, not the easier one.
- **Running a larger summarization model in cloud.** The PRD explicitly requires on-device. Listed here only to be explicit: this is a conscious choice to accept slightly lower summary quality in exchange for full privacy and offline capability.
- **A fine-tuned model for brainstorm summarization.** Would be better, eventually. Not v1 — you don't have the labeled data yet. After a few months of usage with the eval harness from §10 of the PRD, you'd have enough gold-set examples to consider LoRA fine-tuning Qwen 3 8B on your own brainstorms. That's a v2 conversation.
- **Voxtral (Mistral's audio-LLM).** Interesting — does transcription and understanding in one model. Too new, too unvetted for long-form content, and doesn't yet have a mature Apple Silicon runtime. Revisit in 6 months.
- **Canary Qwen 2.5B.** Tops leaderboards but not well-supported on Apple Silicon as of April 2026; MLX port exists but is less mature than Whisper's.

---

## 6. What I'd check in 6 months

The landscape moves fast enough that this report is a snapshot, not a decision forever.

- **Qwen 3 8B vs. Gemma 4 E4B (IMMEDIATE):** After 4 weeks of real usage with the eval harness, A/B these head-to-head. Gemma 4 E4B is the only realistic challenger to Qwen 3 8B at this hardware tier and was released too recently (April 2, 2026) to trust on community consensus alone.
- **Parakeet TDT on robust/noisy audio benchmarks.** If NVIDIA or the community releases a Parakeet variant trained on more diverse audio, the transcription recommendation could flip.
- **Qwen 4 (or equivalent next-gen 8B).** Every generation has delivered meaningful quality gains at the same size.
- **Gemma 4 fine-tunes.** The Gemmaverse is producing hundreds of fine-tuned variants. A brainstorm-specific or summarization-specific Gemma 4 fine-tune could emerge.
- **Apple SpeechAnalyzer in macOS 27.** If Apple closes the accuracy gap with Whisper large-v3 and it's already on your machine, the free/native option is tempting.
- **Smaller, smarter models.** Phi-4 family and similar "punch above weight" models are improving rapidly. A 4B model that matches 8B quality would change the memory math entirely and free room for better long-context handling.
- **Anthropic or other vendors publishing open-weight models.** Unlikely, but would be a meaningful disruption if it happened.

Set a calendar reminder. Re-read this in October 2026. If nothing has changed, the recommendation still stands. If it has, the eval harness from the PRD will tell you whether a swap is actually an improvement or just hype.
