# Local LLM Survey for Summarization — 16 GB M3, April 2026

**Date:** 2026-04-17
**Status:** Active — informed PRD v0.2 and MODEL-SELECTION v0.2
**Next review:** Mid-May 2026 (after 4 weeks of real usage, for Qwen 3 8B vs. Gemma 4 E4B A/B)

## Question

Which open-source LLM should handle the four summarization passes (cleanup, extract, synthesize, slug) on a 16 GB M3 MacBook with Whisper large-v3 co-resident in memory?

## Memory constraint

With macOS (~3 GB), Whisper large-v3 Core ML weights on ANE (~2 GB), KV cache at 16K context (~1.5 GB), and headroom for Obsidian + a browser (~3 GB), the realistic budget for the LLM is **4–6 GB of weights**. This puts us firmly in the 7B–9B dense class, or a Mixture-of-Experts model with small active-parameter count.

## Models evaluated

| Model | Q4 size | Active params | Context | License | Instruction following | MLX maturity |
|---|---|---|---|---|---|---|
| Qwen 3 8B Instruct | ~4.9 GB | 8 B dense | 32–40K | Apache 2.0 | Best-in-class for 8B | Mature |
| Gemma 4 26B MoE (A4B) | ~14 GB weights | 3.8 B per token | 256K | Apache 2.0 | Strong | Day-one (April 2026) |
| Gemma 4 E4B | ~3 GB | 4 B effective | 128K | Apache 2.0 | Good | Day-one |
| Llama 3.1 8B Instruct | ~4.9 GB | 8 B dense | 128K (degrades past ~16K) | Llama Community | Strong, but older | Mature |
| Mistral 7B Instruct v0.3 | ~4.3 GB | 7 B dense | 32K | Apache 2.0 | Older, weaker | Mature |
| Phi-4 Mini | ~2.5 GB | 3.8 B dense | 128K | MIT | Weaker than 8B class | Good |
| Qwen 3 14B | ~8 GB | 14 B dense | 32K | Apache 2.0 | Better than 8B | Mature |

## Key findings

1. **Gemma 4 26B MoE is the most interesting model in the landscape right now** — released April 2, 2026 with Arena ELO of 1441 (#6 among all open models), activating only 3.8B params per token despite 26B total. But its Q4 weights are ~14 GB. On a 16 GB Mac with Whisper co-resident, running this would cause constant SSD swap, which kills LLM inference (10–50x slowdown).

2. **Gemma 4 E4B fits comfortably** (~3 GB) and has surprisingly strong benchmarks for its size: 42.5% on AIME 2026, exceeding what full-size Gemma 3 27B managed. But it's a 4B-effective-parameter model, meaningfully less capable than Qwen 3 8B on complex instruction-following.

3. **Qwen 3 8B consistently leads 8B-class summarization.** On IFEval, structured-output benchmarks, and long-context tasks it outperforms Llama 3.1 8B. It's been in the wild since mid-2025; quirks are well understood.

4. **Llama 3.1 8B's 128K context is misleading.** Nominal 128K but accuracy degrades noticeably past ~16K tokens. For our use case we need reliable performance at ~12K tokens per chunk, which Qwen 3's smaller but more honest 32–40K window handles better.

5. **Reasoning-tuned models are actively worse for this task.** R1-distill, QwQ, Qwen 3 in thinking mode all produce verbose chain-of-thought. For "shut up and return the JSON" summarization, disable thinking mode (`enable_thinking=false` on Qwen 3) or avoid reasoning tunes entirely.

6. **MLX is ~20–30% faster than Ollama/llama.cpp on Apple Silicon for the same model and quant.** The gap widens on larger models and longer context. For a tool where speed matters at the margin (1-minute vs 2-minute summarization can affect willingness to iterate on prompts), MLX is the right choice.

## Decision

**Qwen 3 8B Instruct (Q4_K_M) via MLX for v1.** Battle-tested, clean memory fit on 16 GB, best-in-class instruction following for the size, Apache 2.0 license, mature MLX community support.

**Scheduled A/B: Qwen 3 8B vs. Gemma 4 E4B in mid-May 2026** once there's 4 weeks of real usage + eval gold-set examples. Gemma 4 was released too recently (April 2, 2026) to trust community consensus, but its architecture gains are real and it may outperform Qwen 3 8B at a smaller memory footprint.

## What would flip this

- Gemma 4 E4B wins the A/B on the eval harness
- User upgrades to 24 GB or 32 GB RAM (at which point Gemma 4 26B MoE becomes the clear best choice)
- Qwen 4 ships (every Qwen generation has delivered meaningful gains)
- A brainstorm- or summarization-specific fine-tune of Gemma 4 emerges from the community

## Sources

- Google blog "Gemma 4: Our most capable open models to date" (April 2, 2026)
- InsiderLLM "Best Local LLMs for Mac in 2026" (March 2026)
- ToolHalla "Best Local LLM for Mac Apple Silicon in 2026"
- SolidAITech "Your Mac's RAM is its GPU: How Much Unified Memory for Local AI?" (April 2026)
- SiliconFlow "The Best Open Source LLMs for Summarization in 2026"
- distil labs "We Benchmarked 12 Small Language Models Across 8 Tasks" (December 2025)
- LLMCheck troubleshooting guide (2 weeks ago)
- artificialanalysis.ai model comparisons
- Gemma 4 developer docs (ai.google.dev/gemma/docs/core)
