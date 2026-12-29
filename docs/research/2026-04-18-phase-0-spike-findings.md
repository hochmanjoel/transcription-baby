# Phase 0 Spike — Findings and Open Questions

**Date:** 2026-04-18
**Audio used:** `sample-brainstorm.m4a` — 21 min 14 sec, AAC mono 48kHz, 11 MB
**Hardware:** M3 MacBook, 16 GB RAM (per spec target)
**Stack tested:** WhisperKit `large-v3` via `whisperkit-cli` 0.x → MLX + `mlx-community/Qwen3-8B-4bit` via `mlx-lm` 0.31

This is a working log of what got asked, what got answered, what broke, and what changed in the plan as a result. Captured here so future agents (and future-you) don't re-derive any of it.

---

## What worked end-to-end

The pipeline ran. Order of operations:

1. `brew install ffmpeg whisperkit-cli python@3.12` — installed cleanly.
2. `mlx-lm` installed in a Python 3.12 venv.
3. WhisperKit large-v3 model auto-downloaded (~3 GB) on first invocation; transcribed the 21-min file in ~9 min wall-clock.
4. Qwen 3 8B 4bit auto-downloaded (~5 GB) via `mlx_lm.load(...)`.
5. Whisper output JSON parsed; `[MM:SS]` markdown built; 303 segments.

Sub-processes ran sequentially, not concurrently — see "Memory" question below.

---

## Q&A from this session

### Q: WhisperKit vs whisper.cpp — should we reconsider?

**A: Stay with WhisperKit.** The decisive fact for our 16 GB use case is that WhisperKit runs both the Whisper encoder *and* the decoder on the Apple Neural Engine (Argmax's ICML 2025 paper). whisper.cpp can run the encoder on ANE via Core ML when compiled with that flag, but its decoder still runs on CPU/Metal GPU. With Qwen 3 8B already pressuring unified memory and GPU during summarization, WhisperKit keeps the transcription work on a separate compute unit entirely.

Other considerations:
- **Maturity:** whisper.cpp has been around since 2022 and has the longer track record. WhisperKit is younger but commercially backed by Argmax with active enterprise customers — not a hobby project. ICML 2025 paper validates the engineering.
- **Future menu bar app:** WhisperKit ships a Swift package, so if Phase 5 ever wants to drop the subprocess hop and call the transcriber natively from Swift, it's already built for that. whisper.cpp would require Objective-C++ bridging.
- **Accuracy:** identical baseline (both run the same OpenAI Whisper weights). WhisperKit's compression keeps WER within ~1% of original at roughly ⅓ the disk size.
- **CLI ergonomics:** roughly equal; both produce JSON with word timestamps.

**When to reconsider:**
- If `whisperkit-cli` proves flaky in real use (it's newer, not battle-tested at the same scale).
- If you want quantized Whisper variants smaller than WhisperKit's compressed builds (whisper.cpp's ggml q4/q5 is well-trodden).
- Any cross-platform requirement (we don't have one).

Sources:
- [Argmax WhisperKit paper (ICML 2025)](https://arxiv.org/html/2507.10860v1)
- [whisper.cpp README — Core ML support](https://github.com/ggml-org/whisper.cpp)

### Q: Does `whisperkit-cli` give status updates while running?

**A: No, not by default.** Without `--verbose`, `whisperkit-cli transcribe` writes nothing to stdout or stderr until completion. Confirmed in the spike: 9 minutes of zero output, then a 1.1 MB JSON report appeared at the end.

`--verbose` produces human-readable lines but they're not designed for parsing. For our production pipeline this means:
- Spawning `whisperkit-cli` with `--verbose` and parsing its stderr line-buffered for segment-count progress is the only practical option without writing Swift.
- Or: emit a coarse "transcribing..." with a tick animation, no real progress %.
- Phase 5 polish: replace the subprocess with a thin Swift wrapper that uses the WhisperKit Swift package's progress callbacks. Required for true per-segment progress in the menu bar app.

This is now formalized in the plan as a first-class "Progress reporting" section in Phase 1, with three modes (plain / `--json` / `--verbose`), explicit line-buffering at CLI startup, and per-stage strategy table.

### Q: Did Qwen need to be loaded into memory while transcription was running? Can't they run one at a time?

**A: They DID run sequentially in the spike (and that's the right design for the production pipeline too).**

What actually happened:
1. The Qwen "download" Python invocation called `mlx_lm.load(...)`, which loaded weights into memory, printed "loaded", then **exited** — releasing the memory.
2. Separately, `whisperkit-cli transcribe` ran in its own process and held the Whisper weights (~1.2 GB resident per `ps`) until it exited — also releasing them.
3. Then `llm_passes.py` loaded Qwen *fresh*, the only model in unified memory.

The two model loads never overlapped.

The implication for the production architecture: the existing plan is correct. `transcribe.py` is a **subprocess wrapper** to `whisperkit-cli` (process dies → memory released), and `llm.py` is an **in-process** `mlx-lm` wrapper loaded once for all four LLM passes (cleanup → extract → synthesize → slug), then garbage-collected when `run_one` exits. So per-file: one Whisper subprocess, then one Qwen load that handles all four passes.

**Implication for [MODEL-SELECTION.md §4](../MODEL-SELECTION.md):** the memory budget table sums Whisper (~2 GB) + Qwen (~4.9 GB) + KV cache (~1.5 GB) = 14.4 GB on 16 GB, implying co-residency. With sequential loading, the actual peak is ~MAX(whisper, qwen+KV) = ~6.5 GB plus OS overhead. **This means we could comfortably run Qwen 14B (~8 GB) on 16 GB if quality demands it.** The MODEL-SELECTION rationale for "why not 14B" should be revisited — its primary justification (memory pressure with co-resident Whisper) doesn't apply under sequential loading. Flagging here, not auto-correcting; worth a separate decision and CHANGELOG entry.

**Open question for batch mode:** when `brainstorm run` processes 5 files in a row, do we load Whisper-then-Qwen-then-Whisper-then-Qwen for each file (file-by-file), or batch all transcriptions first then all summarizations (batch-by-stage)? Batch-by-stage saves N model loads (~30s × N) but loses per-file incremental output. Default for v1: file-by-file (simpler, visible progress). Batch-by-stage is a Phase 5 optimization.

---

## Spec discrepancies discovered

These need correction in the spec; not auto-fixed yet pending decision.

### 1. Qwen 3 model repo path is wrong in the spec

PRD §6.1 and MODEL-SELECTION §3 both reference `mlx-community/Qwen3-8B-Instruct-4bit`. **This repo does not exist on Hugging Face.** Querying the mlx-community org returns:

```
mlx-community/Qwen3-8B-bf16
mlx-community/Qwen3-8B-8bit
mlx-community/Qwen3-8B-6bit
mlx-community/Qwen3-8B-4bit          ← this is what we want
mlx-community/Qwen3-8B-3bit
mlx-community/Qwen3-8B-4bit-AWQ
mlx-community/Qwen3-8B-4bit-DWQ
```

Qwen 3 8B *is* the instruct model in this lineage (no "Instruct" suffix in the canonical naming). The correct repo for our v1 spec is `mlx-community/Qwen3-8B-4bit`.

**Action needed:** correct PRD §6.1 row + MODEL-SELECTION §3 references + CHANGELOG entry. (Plus the planned `~/.config/brainstorm-transcriber/config.toml` default.)

### 2. WhisperKit CLI flag parser doesn't handle negative-number values without `=`

`whisperkit-cli transcribe --logprob-threshold -1.0` fails with "Missing value for `--logprob-threshold`" because the parser interprets `-1.0` as the next flag. Workaround: `--logprob-threshold=-1.0`. Affects any negative-valued flag. Production code should always use `=` syntax for negatives when shelling out.

### 3. WhisperKit segment text contains internal special tokens

The spike's `raw.md` includes Whisper decoder special tokens mixed into the actual transcribed text. The words below are illustrative; the token patterns are real:

```
[00:01] <|startoftranscript|><|en|><|transcribe|><|1.38|> This is a garden planning brainstorm. ...<|8.64|>
[00:09] <|9.54|> Possible things I can plant...<|14.00|>
[00:36] <|6.74|> I can keep a single planting list...
[02:07] <|4.46|> AI<|4.78|>     ← also note: timestamps occasionally non-monotonic
```

Source: WhisperKit's `segments[].text` field includes the raw decoder output verbatim (not just the human-readable text). Production `transcribe.py` must strip these patterns before persisting:

```python
import re
SPECIAL_TOKEN = re.compile(r"<\|[^|]*\|>")
clean = SPECIAL_TOKEN.sub("", segment["text"]).strip()
```

Also: Whisper sometimes emits non-monotonic segment timestamps (a later `[02:07]` appearing between `[01:42]` and `[01:55]` segments). The chunking algorithm needs to tolerate this — sort segments by start time before consuming, don't assume monotonic input.

### 4. Stdout/stderr buffering disguises a working CLI as a hung one

The spike's `python llm_passes.py 2>&1 | tail -100` swallowed all progress prints because `tail` only flushes on EOF. The Python process was clearly working (CPU and memory climbing) but the user couldn't see it. **In production this would be terrifying.**

This is the single most important Phase 0 lesson for Phase 1 implementation. The plan now has a dedicated "Progress reporting" section under Phase 1 mandating:
- `sys.stdout.reconfigure(line_buffering=True)` AND `sys.stderr.reconfigure(line_buffering=True)` at CLI entry, every time
- Three explicit modes (plain default / `--json` / `-v/--verbose`)
- A `progress.py` module — emission centralized, never bare `print()` in pipeline modules
- Per-stage progress strategies (table in plan §Phase 1 → Progress reporting)
- mlx-lm's `generate(verbose=True)` for live tokens-per-second during LLM passes

---

## Other observations from the spike

### Whisper transcription quality on this audio

Spot-checked the first 5 minutes against the audio. Strong:
- Picked up proper nouns cleanly, including people, tools, and project names.
- Picked up the speaker's informal vocabulary and verbal habits.
- Punctuation is reasonable; sentence boundaries mostly right.

Weak:
- Some segment-internal duplications: a phrase restarted and repeated within one segment — disfluencies that the cleanup pass should fix.
- One "AI" mis-segmented onto its own line (timestamp `[02:07]`) when it logically belongs in the previous sentence.
- Special tokens mixed into text (see spec discrepancy #3).

This is roughly what was predicted in MODEL-SELECTION §2 ("8–14% WER on walking outdoors, moderate wind, variable mic distance"). No surprises.

### Wall-clock budget

For a 21-min audio file on M3 16 GB:
- ffmpeg conversion: <1 sec (negligible)
- WhisperKit transcribe: ~9 min including model load on first run; expect 4–6 min on cached model
- mlx-lm load Qwen 3 8B 4bit: ~30 sec
- Cleanup pass: ~5–10 min (unconfirmed; spike still running at time of writing)
- Extract pass (single chunk): ~1–2 min
- Synthesize pass: ~2–3 min
- Slug pass: ~30 sec

Estimated total for a 60-min file (linear extrapolation): ~25–35 min wall-clock. The PRD §5 NFR target is "60 min audio in ≤ 10 min wall-clock." **The spike suggests this target is aggressive for our pipeline, particularly the cleanup pass on raw 5K+ token transcripts.** Worth measuring against the target after Phase 1 is deterministic — and either tightening the pipeline (skip cleanup pass on already-clean audio? smaller cleanup chunks?) or revising the NFR.

---

## Status as of writing

- ✓ Spec is implementable with the chosen stack (modulo the corrections above)
- ✓ Both models download and run on this hardware
- ✓ Memory model (sequential loading) is sound
- ⏳ Cleanup → extract → synthesize → slug passes still running in background; will assess summary quality on completion
- ⏳ WER spot-check on full 21 min not yet done
- ⏳ Voice preservation, hallucination rate, re-findability not yet evaluated (Phase 4 work, but informal eyeball-check on the spike output is next)

---

## Action items going into Phase 1

1. **Fix Qwen 3 model repo path** in PRD §6.1 + MODEL-SELECTION §3 + CHANGELOG.
2. **Strip Whisper special tokens** in `transcribe.py` before persisting raw transcript.
3. **Sort segments by start time** in `transcribe.py` (don't assume monotonic).
4. **Use `=` syntax** for negative-valued whisperkit-cli flags in subprocess invocation.
5. **Implement `progress.py`** per the new plan section — line-buffered, three modes, per-stage strategies.
6. **Re-evaluate the wall-clock NFR** after Phase 1 lands (the 10 min/60 min target may be too tight).
7. **Re-evaluate whether to bump to Qwen 14B** given the sequential-loading memory budget allows it (separate decision, separate CHANGELOG entry).
