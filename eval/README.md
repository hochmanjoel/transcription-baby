# Eval

Quality evaluation harness for the summarization pipeline. See PRD §10 for the approach.

## Files (to be created in Phase 4)

- `gold-set/` — 5 hand-curated brainstorm transcripts with "what the summary should say" ground truth
- `run.py` — run summarization against the gold set, output metrics
- `metrics.py` — implementations of coverage, hallucination rate, voice preservation, re-findability
- `results/` — dated output files from each eval run

## Why this exists

Iterating on prompts without measurement is guessing. The eval harness answers: "Did the last prompt change actually improve things, or did it just shift the failures around?"

## Gold set rules

- 5 real brainstorms, varied in length and subject
- For each: a hand-written "ideal summary" — what you wish the model would produce
- Real recordings are personal. `gold-set/` and `results/` are in `.gitignore`; keep them out of the repo and never send them over the network.
