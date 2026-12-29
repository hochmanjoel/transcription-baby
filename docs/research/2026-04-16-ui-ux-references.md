# UI/UX Reference Review — Granola, Fireflies, Bluedot

**Date:** 2026-04-16
**Status:** Active — informed PRD v0.1 options and the Option A decision in v0.2

## Question

What can we borrow from popular AI notetaking apps, and what should we deliberately not borrow?

## References examined

### Granola (granola.ai)

**What Granola does well:**
- Minimal interface — gets out of the way during meetings
- Opinionated default behavior (works immediately without configuration)
- Real-time transcription that updates as the meeting happens
- Tight integration with Notion and Obsidian for export

**What doesn't apply to this project:**
- Real-time meeting-focused flow (we're file-based, solo, async)
- Multi-speaker diarization (we're solo voice memos)
- Template-based meeting notes (brainstorms have a different shape)

**What we're borrowing:** aggressive minimalism. The product should do one thing and get out of the way. No dashboards, no analytics, no "insights" modules.

### Fireflies (fireflies.ai)

**What Fireflies does well:**
- Unified library with search across all past recordings
- Audio + transcript synchronized scrubbing
- Team features (shared notes, comments)
- Strong dashboard for browsing history

**What doesn't apply to this project:**
- Library / dashboard: we have Obsidian for that
- Team features: single-user product
- Multi-platform (web, mobile, etc.): macOS-only by design
- Cloud-first: violates our on-device constraint

**What we're borrowing:** essentially nothing. Fireflies is a good product for its audience, but its feature list is the anti-pattern of what we're building.

### Bluedot (bluedothq.com)

**What Bluedot does well:**
- Contextual — lives next to the tools you're actually working in
- Lightweight footprint
- Hybrid CLI + GUI approach for technical users
- Less opinionated than Granola, more focused than Fireflies

**What doesn't apply to this project:**
- Meeting-focused again

**What we're borrowing:** the "lives next to other tools" philosophy. Our product should complement Obsidian, not try to replace any of its functions. This is also why Option A (menu bar app) ultimately won — it's the minimal surface that complements an existing workflow rather than trying to own it.

## Three UX options considered

See PRD v0.1 §7 for the original analysis. The three options were:

- **Option A:** Menu bar app (Granola-inspired minimalism)
- **Option B:** Full desktop app with sidebar / library / editor (Fireflies-inspired)
- **Option C:** CLI + menu bar hybrid (Bluedot-inspired composability)

Initial recommendation was Option C for a technical user comfortable with CLIs. User overrode in favor of Option A on 2026-04-17.

## Why Option A won

1. **Smaller surface, faster to ship.** Sequences the work right: build the minimal thing, run it on real data, then decide what's actually missing.
2. **Obsidian is the library/editor.** Don't duplicate its functionality.
3. **The CLI can still be added later** — the pipeline core is separable. Deferring isn't foreclosing.
4. **User's workflow fits naturally:** record on phone → iCloud sync → drag to drop folder → click Process → summary in Obsidian. The menu bar app covers every step of that flow.

## Design principles crystallized from this review

- **Don't compete with Obsidian.** No in-app editor, no library, no search.
- **One thing, done well.** Transcribe and summarize, nothing else.
- **Minimal state in the app.** Last 10 recent files in the menu, rest lives in the vault.
- **Settings are files.** Prompts and config are plain text files the user can edit with any editor. No complex settings UI.
- **Fail visible.** A failed processing run should be obvious in the menu bar UI, with a clear path to the logs.

## Sources

- granola.ai (site + positioning)
- fireflies.ai (site + positioning)
- bluedothq.com (site + positioning)
- Project preferences recorded in the PRD
