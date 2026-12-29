# docs/

Project documentation. The folder has three layers:

## Top-level specs (always current)

- **`PRD.md`** — the product requirements document. Living doc, edited in place. One PRD, not one-per-push.
- **`MODEL-SELECTION.md`** — companion doc to the PRD. Model choices and rationale. Revised as the landscape changes.

## prds/archive/

Only populated when a major direction pivot makes the previous PRD fundamentally obsolete. If this happens, the old PRD is frozen with a dated filename: `YYYY-MM-DD-description.md`. In the normal rhythm this folder stays empty and all evolution happens via edits to the main PRD + entries in CHANGELOG.md.

## research/

Dated research artifacts. One topic per file. See `research/INDEX.md` for the map.

Filename convention: `YYYY-MM-DD-topic-in-kebab-case.md`.

When research is superseded, move the artifact to `research/archive/` rather than deleting it, and update the INDEX.

## Why this structure

Taken from the pretext repo pattern (chenglou/pretext). The key principle: **the current state should always be easy to find**, and **the history should be preserved but not in the way**.

- Current state: top-level specs and `research/INDEX.md`
- History: `CHANGELOG.md`, `research/archive/`, `prds/archive/`, git log

A fresh agent landing in the repo should be able to orient themselves in under 5 minutes by reading README.md → AGENTS.md → PRD.md → research/INDEX.md, in that order.
