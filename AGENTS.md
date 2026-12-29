# AGENTS.md

Instructions for any AI agent working in this repository. Read this before doing anything else.

## The 30-second orientation

This repo builds a local-first macOS tool that transcribes solo voice-memo brainstorms and writes structured markdown summaries into a local folder you can open in Obsidian. One user, one use case, one chip family (Apple Silicon). The Python CLI and Swift menu bar app are both working; the evaluation harness is not built.

**If you need to act on this project:** read `README.md` first, then the relevant spec in `docs/`. Do not re-derive decisions that have already been made.

## Reading order for a fresh agent

1. **`README.md`** — what the project does and its current state (1 min)
2. **`docs/PRD.md`** — the product spec (5 min)
3. **`docs/MODEL-SELECTION.md`** — model choices and rationale (5 min)
4. **`docs/research/INDEX.md`** — what has already been investigated (skim, 2 min)
5. **`CHANGELOG.md`** — recent decisions and why (skim, 2 min)

That's enough to make a useful contribution. Pull in other research docs only if the task touches their specific area.

## How this repo is organized

```
.
├── README.md              For humans. What this project is.
├── AGENTS.md              This file. For any AI agent.
├── CHANGELOG.md           History of decisions. Append-only.
│
├── docs/
│   ├── PRD.md             Living product spec. One file, always current.
│   ├── MODEL-SELECTION.md Model choices and why (companion to PRD).
│   ├── prds/archive/      Old PRDs. Create when first needed.
│   └── research/
│       ├── INDEX.md       One-page map of all research done.
│       ├── YYYY-MM-DD-*.md  Dated research artifacts.
│       └── archive/       Superseded research. Create when first needed.
│
├── prompts/               System prompts for the LLM pipeline. Versioned.
│   ├── extract.txt        Pass 1: per-chunk JSON extract.
│   ├── synthesize.txt     Pass 2: merge into final markdown.
│   └── slug.txt           Pass 3: generate filename slug.
│
├── eval/                  Plan for the quality evaluation harness (not built).
├── app/                   Swift menu bar app and Shortcuts guide.
├── src/brainstorm/        Python CLI and pipeline.
└── tests/                 Unit tests.
```

## Documentation philosophy

Inspired by the pretext repo (chenglou/pretext), which pioneered this style.

**One living PRD, not a new PRD per push.** The PRD is always current. Major direction pivots can archive the old one to `docs/prds/archive/YYYY-MM-DD-old-prd.md`, but this should be rare. The normal rhythm is: edit the PRD in place, record the change in CHANGELOG.md.

**CHANGELOG.md is append-only.** Every material decision gets an entry. This is the audit trail — if someone asks "why did we choose X," the answer is either in the PRD (current rationale) or CHANGELOG (history of the decision).

**Research is dated and indexed.** Every research artifact goes in `docs/research/` with a filename prefix of `YYYY-MM-DD-`. When research supersedes older research, move the old one to `docs/research/archive/` rather than deleting it. The `INDEX.md` in that folder is a one-page map so future agents can find what was studied without reading everything.

## Conventions

### Filename conventions (for the product's output files)

The product generates files with this pattern, and any code that creates or reads these files must honor it:

- Audio archive: `YYYY-MM-DD-<slug>-audio.<ext>`
- Transcript: `YYYY-MM-DD-<slug>-transcript.md`
- Summary: `YYYY-MM-DD-<slug>-summary.md`
- Raw transcript (hidden): `.YYYY-MM-DD-<slug>-raw.md`

The `<slug>` is AI-generated — 2–5 words, lowercase, ASCII, hyphen-separated. The date is the recording date (not processing date), from audio metadata with fallback to file creation time.

See PRD §4.4 for the full spec.

### Filename conventions (for docs)

- Research files: `docs/research/YYYY-MM-DD-topic-in-kebab-case.md`
- Archived PRDs: `docs/prds/archive/YYYY-MM-DD-description.md`

### Date format

ISO 8601 only (`YYYY-MM-DD`). Never `MM/DD/YYYY`.

### Tone in documentation

Direct. Second-person ("you") is fine. Avoid "we" unless actually describing a team decision. Avoid marketing language. No emojis in docs.

## What you should NOT do

- **Do not silently re-derive decisions that are already in the PRD or CHANGELOG.** If you disagree with a decision, raise it explicitly with your reasoning.
- **Do not create a new PRD for a new phase of work.** Edit the existing PRD, record the change in CHANGELOG.md.
- **Do not delete research docs.** Move them to `docs/research/archive/` if superseded.
- **Do not add features outside the PRD scope without flagging it.** This project is deliberately narrow. "While we're at it" features are a failure mode.
- **Do not introduce cloud dependencies.** Audio and transcripts must never leave the device.
- **Do not add telemetry, analytics, or crash reporting that leaves the device.** Privacy is non-negotiable.
- **Do not assume the user wants a meeting summarizer.** This is an idea-capture tool. The distinction changes everything — see PRD §3.

## What you SHOULD do

- **Add a CHANGELOG entry for any spec change.** One-line summary plus a link to the section of the PRD that changed.
- **Cross-reference.** If the PRD mentions the model selection, link to MODEL-SELECTION.md. If a decision was informed by research, link to the research doc.
- **Flag your assumptions explicitly.** If you had to assume something because the spec was silent, say so — don't bury it in an implementation.
