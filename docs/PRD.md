# Brainstorm Transcriber — Product Requirements Document

**Version:** 0.2
**Owner:** Joel Hochman
**Last updated:** April 17, 2026
**Status:** Living document — see CHANGELOG.md for history

> This is a **living PRD**. There is one PRD, always kept current. Historical versions are preserved in `docs/prds/archive/` only when a major direction change makes the previous spec fundamentally obsolete. All ongoing change tracking happens in `CHANGELOG.md`. See `docs/README.md` for the documentation philosophy.

---

## 1. Summary

A local-first macOS utility that transcribes solo voice-memo brainstorms (typically 20–60 minutes) and produces structured markdown summaries. All processing happens on-device on Apple Silicon — no cloud calls, no accounts, no recurring cost. Output drops directly into an Obsidian vault.

The product is intentionally narrow: one user, one use case, one chip family. Every design decision should optimize for that, not for a hypothetical broader audience.

---

## 2. Goals & non-goals

### Goals

- Transcribe 20–60 min audio files with near-cloud accuracy, fully offline.
- Produce markdown summaries that **preserve ideas and tangents** (not compress them away), with timestamps that link back to the original audio.
- Make output land in an Obsidian vault with zero friction.
- Be stable enough to be a daily-driver: same input → same output, no silent failures.

### Non-goals (v1)

- Real-time / live transcription.
- Multi-speaker meetings or diarization (deferred — see §11).
- Cross-platform support (Windows, Linux, iOS).
- Cloud sync, sharing, collaboration, accounts.
- Editing transcripts inside the app (Obsidian is the editor).
- Recording audio (use Voice Memos, QuickTime, or a dedicated recorder).

---

## 3. User & use case

**Primary user:** A single technical user (you) who thinks out loud while walking or sitting down to brainstorm. Records into a phone or Mac, drops the file in. Wants to retrieve ideas later.

**The actual job:** "I had 40 minutes of thoughts about X. Don't make me re-listen to find the good parts. Show me the ideas, the tangents, and where to find each one in the audio if I want the full version."

This framing — **idea capture, not meeting minutes** — is the most important constraint in the document. Most summarization tooling in 2026 is built for meetings (decisions, action items, attendees). That model is wrong here. A brainstorm summary that says "decided to think about pricing" is useless; what matters is the *texture* of the thinking.

---

## 4. Functional requirements

### 4.1 Input

- Accept the most common audio formats: **`.mp3`, `.m4a`, `.wav`, `.flac`, `.aac`, `.ogg`, `.mp4`** (audio track extracted via ffmpeg).
- Accept files via:
  - Drag-and-drop onto a designated folder (user-initiated, not automatic)
  - Drag-and-drop onto the menu bar icon
  - CLI invocation (`brainstorm transcribe path/to/file.m4a`)
- Explicitly **not** an automatic watch-folder. The user decides when to process a file. Files sitting in the drop folder wait until the user triggers processing (menu bar "Process pending" button or `brainstorm run` in CLI).
- Reject corrupt / unreadable files with a clear error, never silently skip.
- Handle files up to **3 hours** without degradation. Anything longer, warn and ask for confirmation.

### 4.2 Transcription

- Word-level timestamps preserved end-to-end.
- A hidden dot-file keeps a debug copy of the transcript. The original goal was the full Whisper JSON, including decoder special tokens; today it holds the same text as the primary transcript.
- The **primary transcript** is the same content with WhisperKit's internal decoder special tokens (`<|startoftranscript|>`, `<|endoftext|>`, `<|N.NN|>` time markers, etc.) stripped via regex. Disfluencies are NOT removed in v1 — the transcript is verbatim with technical artifacts cleaned. Reading it requires tolerance for "um, uh, like." Optional: a polish-time `brainstorm clean <slug>` command can produce a disfluency-cleaned variant later.
- Both transcripts include `[MM:SS]` timestamp anchors at segment boundaries.

> **Why no LLM cleanup pass:** The Phase 0 spike showed the cleanup pass was the wall-clock bottleneck (~13 min on a 21-min audio file) and didn't reliably honor its prompt — Whisper's special tokens confused it and disfluencies frequently survived. Dropping the pass cut wall-clock 5× and improved summary quality (the synthesize pass handles disfluent input fine when the prompt explicitly says so). See [research log](research/2026-04-18-phase-0-spike-findings.md) and CHANGELOG entry for 2026-04-18.

### 4.3 Summarization

Default summary mode: **expansive**. The summary should err on the side of including too much rather than too little. We will tighten later once we see what gets ignored vs. valued.

A summary file contains, in this order:

1. **Frontmatter** — YAML block with: source filename, duration, date recorded, date processed, model versions, audio file path (for Obsidian linking).
2. **TL;DR** — 3–5 sentences. The single thing the user would read if they only read one thing.
3. **Themes** — 2–6 named threads of thinking, each with: a short description, the timestamp range where it appears, and a bulleted list of sub-points. Cross-references when one theme connects to another.
4. **Ideas / hypotheses / claims** — extracted as a list, each with a timestamp. These are the extractable facts.
5. **Notable quotes** — 3–10 verbatim quotes from yourself, each with timestamp. Useful when re-reading later because your own phrasing is the best handle for retrieval.
6. **Open questions / threads to pull on** — things you said you wanted to come back to.
7. **Tangents** — explicitly preserved, not discarded. Labeled as such so they're easy to find or skip.
8. **Action items** — only if you actually said "I need to do X". Empty section if none, not invented.

Every timestamped item links to the audio: `[12:34](file://path/to/audio.m4a#t=754)`. Obsidian honors `file://` links and the `#t=` query is a convention some players support; even if Obsidian doesn't auto-seek, the timestamp is there as text.

### 4.4 Output & filename conventions

Every processed brainstorm produces **three files sharing a common AI-generated slug**, so they sort and group naturally in Finder and Obsidian.

**Slug generation.** After transcription and summarization, the LLM produces a short (2–5 word) kebab-case slug capturing the core topic of the brainstorm. It's factual, not cute — think `community-garden-planning` or `balcony-irrigation-ideas`, not `deep-thoughts-on-stuff`. The slug is lowercased, ASCII-only, no special characters except hyphens.

**File naming pattern** (date is the recording date, not processing date, extracted from audio metadata when available, falling back to file creation time):

| File | Pattern | Example |
|---|---|---|
| Archived audio | `YYYY-MM-DD-<slug>-audio.<ext>` | `2026-04-12-community-garden-planning-audio.m4a` |
| Transcript (cleaned) | `YYYY-MM-DD-<slug>-transcript.md` | `2026-04-12-community-garden-planning-transcript.md` |
| Summary | `YYYY-MM-DD-<slug>-summary.md` | `2026-04-12-community-garden-planning-summary.md` |
| Raw transcript (hidden/debug) | `.YYYY-MM-DD-<slug>-raw.md` | `.2026-04-12-community-garden-planning-raw.md` |

The raw transcript is dot-prefixed so it hides by default in Finder and Obsidian but is available for debugging.

**Collision handling.** If the slug + date already exist, append `-2`, `-3`, etc. to the slug: `2026-04-12-community-garden-planning-2-audio.m4a`. Never overwrite.

**Destinations.**
- Audio → `<archive_path>/` (default: `~/Documents/Transcription Baby/audio-archive/`). Moved after successful processing. Originals in the unprocessed folder are deleted only after the move completes.
- Transcript and summary → `<vault_path>/` (default: `~/Documents/Transcription Baby/`). Open in Obsidian, nvim, or any markdown editor.
- All destinations are configurable.

**Cross-linking.** The summary file's frontmatter includes Obsidian-style wikilinks to the transcript and the audio so they're discoverable from any of them:

```yaml
---
date_recorded: 2026-04-12
date_processed: 2026-04-17
duration_seconds: 2487
source_audio: "[[2026-04-12-community-garden-planning-audio.m4a]]"
transcript: "[[2026-04-12-community-garden-planning-transcript]]"
transcription_model: whisper-large-v3
summarization_model: Qwen3-8B-Instruct-4bit
summary_mode: expansive
prompt_version: 0.1
---
```

### 4.5 Configuration

- Single config file at `~/.config/brainstorm-transcriber/config.toml`.
- Settings: drop folder, output vault path, audio archive path, model selections (transcription + summarization), summary mode (expansive / balanced / terse — see §6.2), system prompt path (so you can edit and version it yourself).
- All defaults work out of the box; the config file is optional.

---

## 5. Non-functional requirements

| Requirement | Target |
|---|---|
| Transcription accuracy (quiet indoor monologue) | WER ≤ 5% |
| Transcription accuracy (walking / outdoor / typical voice memo) | WER ≤ 10% |
| Transcription accuracy (windy / noisy environments) | WER ≤ 15% |
| Throughput | 60 min audio processed in ≤ 10 min wall-clock on M3 16GB |
| Stability — same input, same output | Deterministic transcription (fixed seed, temp 0); summarization uses temp ≤ 0.2 |
| Offline | Goal: works with WiFi off after the first model download. Not enforced: the model library may contact Hugging Face to check for updates unless `HF_HUB_OFFLINE=1` is set |
| Failure mode | Crash early, log loudly, never produce a partial summary file without flagging it |
| Privacy | No telemetry, no analytics, no crash reporting that leaves the device |

> **Note on WER.** A target of "WER ≤ 2%" was considered and rejected. Sub-2% WER is achievable only on studio-quality audio — the conditions under which Whisper large-v3 is evaluated on LibriSpeech. Real-world voice memos recorded while walking, with variable mic distance and ambient noise, realistically land in the 6–12% range even with the best open-source model available in April 2026. No amount of model swapping changes this meaningfully; the bottleneck is audio quality, not model quality. See the [Model Selection Report](./MODEL-SELECTION.md) for detailed WER ranges per audio condition and for practical techniques (mic placement, domain prompting, LLM post-correction) to actually move the number.

---

## 6. Technical architecture

### 6.1 Stack

| Layer | Choice | Why |
|---|---|---|
| Audio decode / format conversion | `ffmpeg` (bundled or Homebrew dep) | Universally handles every format you listed |
| Transcription | **WhisperKit** with `large-v3` (Core ML, runs on Neural Engine) | Best-in-class accuracy on Apple Silicon in 2026; uses ANE so RAM stays free for the LLM; mature and actively maintained by Argmax |
| LLM runtime | **MLX** via `mlx-lm` | Apple's native framework, 20–30% faster than llama.cpp/Ollama on M-series, uses unified memory natively |
| Summarization model | **Qwen 3 8B 4-bit** (`mlx-community/Qwen3-8B-4bit`) — confirmed for 16GB | Best summarization quality at this RAM tier per current benchmarks; long-context capable; permissive license. See companion model-selection report for full analysis. Phase 0 spike confirmed it works on real audio. |
| App shell | Swift + SwiftUI (menu bar app) + Python CLI sharing the same core | Native feel for the GUI, hackable CLI for scripting |
| Config | TOML | Human-readable, comments allowed, no quoting traps |

> **RAM tier:** 16GB confirmed. This puts us in the 8B-parameter class for the summarization LLM. See the companion model-selection report for the full shortlist and rationale.

### 6.2 Pipeline

```
Audio file (dropped in drop folder, user hits "Process")
   ↓
ffmpeg → 16kHz mono WAV (in /tmp)
   ↓
WhisperKit large-v3 → raw transcript with word timestamps
   ↓
Save raw transcript (hidden .dot file), for debug
   ↓
Strip Whisper decoder special tokens (`<|...|>`) via regex; sort segments
   ↓
Save primary transcript (verbatim with technical artifacts removed; disfluencies preserved)
   ↓
Chunk transcript (≤ 8K tokens per chunk, on natural pauses ≥ 2 sec)
   ↓
LLM pass 1 (extract): per-chunk structured JSON (ideas, claims, references, quotes, questions, tangents, action_items with kind, theme_signals)
   ↓
LLM pass 2 (synthesize): merge chunks into final markdown summary
   ↓
LLM pass 3 (slug): generate 2-5 word kebab-case topic slug from the summary
   ↓
Rename all three files to YYYY-MM-DD-<slug>-*.{m4a,md}
   ↓
Move audio to archive folder, write transcript and summary to vault
```

Three LLM passes (down from four — Phase 0 spike dropped the cleanup pass). Each is small, structured as a separate pass to keep prompts simple and failure modes debuggable. A `brainstorm resummarize` command that re-runs only these passes from a saved transcript is planned but not built.

### 6.3 Long-audio handling

- Files > 60 min: chunk transcription itself into 30-min segments (WhisperKit handles this internally but we set the boundaries on silence ≥ 1 sec to avoid mid-word cuts).
- Timestamp offsets are tracked and re-anchored to the original timeline after stitching.
- A single 2-hour file should produce a single summary, not multiple.

### 6.4 Determinism & stability

- Transcription: WhisperKit with `temperature=0`, fixed `compression_ratio_threshold` and `logprob_threshold`.
- Summarization: `temperature=0.1`, `top_p=0.9`, with a fixed seed planned (the `seed` setting is not used yet).
- Model names set in config and recorded (exact revisions are not pinned yet) in output frontmatter — so a re-run a year later either reproduces the same output or tells you why it can't.
- Not implemented yet: every run logs to `~/.local/state/brainstorm-transcriber/runs/<timestamp>.log` with: input file hash, model versions, prompt hash, duration, exit status. This is the audit trail.

---

## 7. UI/UX — decided: Menu bar app (Granola-inspired)

**Decision:** Option A — minimal menu bar app. The full desktop app (Option B) is deferred indefinitely. A CLI was later built as the engine behind the menu bar app.

### Why Option A won

The v0.2 direction is to ship a polished minimal thing and discover what's missing from usage, rather than front-load infrastructure. The menu bar app:

- Matches the actual workflow (drop file, hit process, get markdown, move on).
- Gets out of the way — no library, no search, no editing. Obsidian is the library.
- Is the smallest thing that could plausibly be daily-driven.
- Leaves the door open to a CLI later if scripting becomes needed. The core pipeline is separable.

### The app (specifically) — post UX pivot (2026-04-19)

The originally-drafted "menu bar app with drop zone + Process All button + pending file management" proved wrong in first-contact testing: `MenuBarExtra(.window)` panels dismiss on any click outside, including the click that starts a Finder drag, so drag-from-Finder into the panel is structurally broken. The mental model was also off — the natural workflow starts with the user already looking at a file in Finder, not with an app that asks to be given files.

**The app is now a status-only dashboard.** File picking has been moved out of the app entirely; see §7a for the Services/Shortcuts primary trigger.

A single icon in the menu bar. Clicking it opens a panel with these elements, top to bottom:

1. **Dropbox row** — a single compact row showing the configured dropbox folder path + a Reveal button. Underneath, one line of caption text explaining the Services-menu primary trigger and the batch-via-dropbox secondary trigger. No drop zone. No file picker.
2. **Action row** — "Process pending (N)" button when there are files in the dropbox AND no run is active. Live stage progress + Cancel button when a run IS active. Nothing otherwise.
3. **Pending list (read-only)** — list of files currently in the dropbox. Shows filename + size. No delete button (deletion happens in Finder). Only visible when there are pending files or leftover failures from prior runs.
4. **Recent** — last 5 processed brainstorms. Click a row → reveal summary in Finder. No right-click menu yet (Phase 5 polish).
5. **Activity log** — last 8 CLI log events (info / warn / error). Ephemeral; helps surface warnings like "dropped 2 paraphrased quotes" or "1 enum value normalized".

### What's deliberately *not* in the app

- No file drop zone
- No in-app file picker
- No per-row delete buttons (deletion = Finder operation)
- No in-app transcript viewer (Obsidian or QuickLook)
- No in-app audio playback (QuickTime)
- No search (Obsidian)
- No editing (Obsidian)
- No settings UI (edit TOML directly for v1; Phase 5 polish)
- No drag-onto-menu-bar-icon (would force older `NSStatusItem` API; Phase 5)

### States the app must handle gracefully

| State | UX |
|---|---|
| No files in dropbox + no recent runs | Empty-state caption pointing at the Services trigger and the dropbox folder |
| File being processed | Action row shows spinner + current file + stage label; bar icon shifts to filled variant |
| Processing failed (current run) | Activity log shows "file failed at stage: reason"; failed/ count increments |
| Pre-run failures accumulated | "N failed" indicator above the pending list, clicking reveals `dropbox/failed/` in Finder |
| Another instance already processing | Process button disabled (the CLI's file lock handles the race) |
| CLI not on PATH | Red error banner with installation hint |

## 7a. Services + Shortcuts integration (primary trigger)

The primary way to process a file is via a macOS **Shortcut** that the user configures once, which surfaces in the Finder right-click menu as **Services → Process Brainstorm** (or as a keyboard shortcut).

Flow:
1. User right-clicks an audio file in Finder (or selects and hits a hotkey).
2. Services menu → "Process Brainstorm".
3. Shortcut invokes `nohup /path/to/brainstorm process "$1" &` (detached, so the Shortcut returns immediately).
4. The CLI fires a macOS notification ("Starting — <filename>") via `osascript`.
5. The CLI wraps itself in `caffeinate -i -w <pid>` so idle sleep doesn't pause the run.
6. Pipeline runs (~25 min for ~20 min audio).
7. Completion notification fires ("Done: <slug>"). Failure notification fires ("Failed: <filename>") if something breaks.
8. Menu bar icon shifts state (filled = running, outline = idle) for at-a-glance status checks between notifications.

**Setup:** one-time user configuration of the Shortcut. See [`app/shortcuts/README.md`](../app/shortcuts/README.md) for the step-by-step recipe. No bundled installer in v1; Phase 5 can ship a pre-built `.shortcut` file.

**Sleep semantics:**
- Idle sleep (display off from inactivity) — prevented by `caffeinate -i` for the duration of the run.
- Clamshell sleep (lid closed) — not preventable; fundamental macOS behavior. Pipeline pauses. On wake, subprocess pipes survive and the run resumes where it was.
- pmset-forced sleep (battery critical) — same as clamshell.

**Why not auto-watch the dropbox folder:** PRD §4.1 explicitly rejects a watch-folder model; processing is user-initiated. Shortcuts invocation is explicitly manual and does not violate that constraint.

---

## 8. System prompts — v1 (post-Phase-0)

System prompt design matters more than the model choice for output quality. Three prompts, since the pipeline is map-reduce + slug. The drafts here reflect Phase 0 spike learnings — the v0 drafts were less specific and produced abstract slop. Live versions ship in `prompts/{extract,synthesize,slug}.txt`; this section is the canonical reference.

### 8.1 Extract prompt (per chunk)

```
You are processing a verbatim brainstorm transcript recorded by a single
person thinking out loud. The speaker is exploring ideas — not delivering
a presentation, not running a meeting. Tangents, half-formed thoughts, and
self-correction are signal, not noise.

The input contains disfluencies (um, uh, like, false starts, repeated
words). For QUOTES, preserve them verbatim including disfluencies. For
other items, you may write them as clean restatements.

SPECIFICITY RUBRIC — apply to every item you extract:
- Reject anything generic enough to appear in another person's brainstorm.
- Each item must reference a specific project name, person, tool, place,
  or quoted opinion from this transcript.
- Prefer concrete over abstract every time.

Return a JSON object with these keys (each timestamp must be MM:SS from
the input markers):

- ideas: NEW things the speaker proposed building or starting. Each:
  {text, timestamp, confidence: "stated"|"speculated"|"questioned"}.
  Only ideas that don't already exist (use the speaker's verb cues).

- claims: factual STATEMENTS or OBSERVATIONS the speaker makes that are
  NOT actions and NOT just self-quotes. Things they believe, have learned,
  have noticed — the kind of thing they might want to find again later.
  Each: {text, timestamp}.

- quotes: VERBATIM sentences worth preserving as quotes-of-self. Each:
  {text, timestamp}. STRICT: each quote.text must appear in the input
  character-for-character (modulo whitespace and [MM:SS] markers). Do
  NOT paraphrase. If you cannot find a verbatim sentence, return [].

- questions: open questions the speaker raised. Each: {text, timestamp}.

- tangents: UNIQUE digressions from the main thread. Each: {text,
  timestamp, returns_to_main: bool}.

- action_items: things the speaker EXPLICITLY committed to doing. Each:
  {text, timestamp, kind}. kind is one of:
    * "build_new"        — speaker said build/create/start something new.
    * "improve_existing" — speaker said make better/improve/fix/add to
                           something they reference as already existing.
    * "adopt_habit"      — behavioral change ("water before breakfast",
                           "stop overwatering").
    * "investigate"      — research/figure out/look into.
  Use the speaker's verb as the cue. Only include real commitments,
  not "I wonder if" or "it would be nice to."

- references: proper nouns mentioned that connect this brainstorm to
  other concepts in the speaker's life. Each: {name, kind,
  first_timestamp}. kind is one of: "project", "person", "tool",
  "place", "concept". Each unique reference once with its first
  appearance.

- theme_signals: 3-6 concrete topic phrases. STRICT: each must reference
  a concrete project name, person, tool, or specific idea. Bad: "AI
  integration", "personal productivity". Good: "balcony irrigation
  controller", "Juniper plant log".

Return ONLY the JSON object. No markdown fences, no commentary.
```

The Python pipeline post-processes this output: dedup all categories,
verbatim-validate quotes against the raw transcript with whitespace
normalization, drop quotes that fail validation.

### 8.2 Synthesize prompt (across all chunks)

```
You are assembling a final markdown summary from a structured extract of
a brainstorm transcript. The reader is the person who recorded it. They
want to re-find their own ideas later — not be impressed by your prose.

STRICT RULES:
- Preserve the speaker's voice. Do NOT corporate-ify ("synergize",
  "leverage", "stakeholder", "actionable", "ecosystem", "drive").
- Use the speaker's own project names directly. If they call it Juniper,
  call it Juniper. Do not generalize.
- Quotes section: copy quotes from the extract VERBATIM. Do not edit.
- Themes: list the concrete theme_signals from the extract as-is.
- Carry every [MM:SS] timestamp through.
- Tangents go in their own labeled section. Do not delete. Do not promote
  to themes unless they recur.
- TL;DR is 3-5 sentences answering: "What was this brainstorm about, and
  what's the most specific/novel thing in it?" Use project names. No
  abstractions.
- Action items: group by `kind`. Show kind in section subheader.
- References: list at the end. Include kind. Will become wiki-links.
- Do not invent. Empty category → "None recorded."
- If two extracts conflict, surface both — do not pick one.

SPECIFICITY RUBRIC — applies to everything you write:
- Anything generic enough to appear in another person's brainstorm
  should be cut. The summary's value is the specific connection it
  enables to OTHER ideas the speaker has had.

Output structure (in this order, all sections required):

  # <Concrete title using project names>

  ## TL;DR
  ## Themes
  ## Ideas (new things proposed)
  ## Claims & observations
  ## Notable quotes
  ## Open questions
  ## Tangents
  ## Action items
  ### Improvements to existing things
  ### New things to build
  ### Habits to adopt
  ### To investigate
  ## References

Bias: include rather than exclude.
```

### 8.3 Slug prompt

```
Read the brainstorm summary and produce a 2-5 word kebab-case topic slug
capturing the most concrete and specific topic. Lowercase ASCII only,
hyphens between words, no quotes, no punctuation. Reference specific
project names or topics from the summary, not abstract categories.
Return only the slug, nothing else.
```

### 8.4 Why these prompts look the way they do

Five deliberate techniques (three from v0, two added in Phase 0):

1. **Anti-compression instruction.** Default LLM behavior is to compress aggressively. We explicitly counter-train: "tangents are signal," "include rather than exclude."
2. **Structured intermediate (JSON).** Extract phase produces JSON, not prose. Failures are debuggable, synthesis can re-run with a different prompt, no hallucinated narrative connective tissue at extract.
3. **Voice preservation.** Verbatim quotes section + "use their phrasing" rule. Single biggest differentiator between useful and useless brainstorm summaries.
4. **Specificity rubric (added Phase 0).** Without explicit "reject anything generic" instruction, the model produces abstract slop ("AI integration", "personal productivity"). With it, themes become concrete project names.
5. **Claims & references categories (added Phase 0).** Original schema only had ideas/quotes — claims (statements/observations) and references (proper nouns) were lost. New categories capture the connecting tissue between brainstorms.

### 8.5 Known limitations (Phase 0)

- **The "Juniper problem":** without external context, the model can't distinguish "improve existing X" from "build new X" reliably for project-scoped work. Plant-log-module-for-Juniper still gets classified as `build_new` because the model doesn't know Juniper exists. Fix: a static `~/.config/brainstorm-transcriber/context.md` file describing existing projects, prepended to the extract prompt. Deferred to Phase 5 polish.
- **Topic-first restructure** (one section per theme, with all related ideas/claims/quotes nested under it) was considered as a more invasive structural change. Held until v1 ships and we see whether category-first with claims+references is sufficient.

These prompts will continue to iterate. §10 covers the eval-driven improvement loop.

---

## 9. Decisions locked (from user review)

1. **RAM:** 16GB. Summarization model is in the 8B class. (See §6.1 and the [Model Selection Report](./MODEL-SELECTION.md).)
2. **iCloud / phone workflow:** Voice Memos on phone → iCloud sync → user drags file from Finder into the tool's drop folder → user triggers processing manually. **No automatic watch-folder.** Processing is always user-initiated.
3. **Audio retention:** Original audio file is moved to an archive folder after successful processing. Links in the summary point to the archived copy. Filenames follow the `YYYY-MM-DD-<slug>-*.ext` convention in §4.4.
4. **Bulk / retroactive mode:** Deferred to a future version. v1 processes one file at a time (or sequentially through a small queue).
5. **Disfluency cleanup:** Phase 0 spike dropped the LLM cleanup pass (5× wall-clock improvement, no quality loss). The primary transcript is verbatim with WhisperKit's internal special tokens stripped via regex; disfluencies are preserved. A debug copy of the transcript is kept as a dot-file. Optional `brainstorm clean <slug>` for a disfluency-cleaned variant is a Phase 5 polish item.
6. **UI/UX:** Menu bar app (Option A). Minimal by design. Obsidian is the library, the editor, the search, and the viewer.
7. **Prompt-correction loop:** User edits the system prompt file directly at `~/.config/brainstorm-transcriber/prompts/*.txt`. Reprocessing from the UI is deferred; for v1, the user can trigger re-summarization by deleting the summary file and reprocessing the (still-archived) audio from a small "Resummarize" action in the Recent list.

## 9a. Remaining open questions

None blocking v1. The next decisions surface during Phase 0 (spike) when real output is in front of you.

---

## 10. Quality & evaluation plan

You can't iterate on prompt quality without measurement. Suggested approach:

- **Build a 5-file gold set.** Pick 5 of your existing brainstorms (varied length, varied subject matter). Hand-write what you wish the summary said for each.
- **Track 4 metrics per run:**
  - **Coverage** — what fraction of items in your gold set appear in the generated summary?
  - **Hallucination rate** — what fraction of items in the generated summary are not actually in the transcript?
  - **Voice preservation** — subjective 1–5: does the summary sound like you?
  - **Re-findability** — given a topic, how fast can you locate the audio timestamp via the summary?
- **Re-run after every prompt change.** The pipeline is deterministic enough that improvements are visible.
- **Eval harness runs as a dev tool** — it does not need to be exposed in the menu bar app. A small Python script in the repo's `eval/` folder reads the gold set, re-runs summarization against cached transcripts, and prints the metrics.

This is the difference between "shipping a tool" and "shipping a tool that actually works." It's also the part most local-LLM projects skip and then wonder why their output gets worse over time without anyone noticing.

---

## 11. Future / deferred

- **Diarization** for collab brainstorms. WhisperKit's SpeakerKit module is the natural extension.
- **Cross-brainstorm synthesis** — "what have I been thinking about pricing across the last 3 months?" Embed all summaries, query with a local model.
- **Obsidian plugin** — invoke the tool from inside Obsidian via a hotkey instead of dropping files.
- **Auto-linking** — detect when a brainstorm references a concept that appears in another note in your vault, insert wiki-links.
- **Voice-memo-app integration** — direct ingestion from Apple Voice Memos library instead of file drop.

---

## 12. Build plan (high level)

| Phase | Scope | Done means |
|---|---|---|
| 0. Spike | WhisperKit CLI test on one of your existing brainstorms; MLX with Qwen 3 8B summarizing it via the §8 prompts | You read the output and form an opinion |
| 1. Core CLI | `transcribe` and `summarize` commands; map-reduce pipeline; deterministic output; logs | One command, one file in, two files out, runs offline |
| 2. Drop folder + manual trigger | `brainstorm run` processes everything in the drop folder on demand; audio moves to archive on success | Drop a file from Finder into the folder, run one command, summary appears in Obsidian, audio moves to archive |
| 3. Menu bar | SwiftUI menu bar app wrapping the CLI | Drag-and-drop works; status indicator shows processing |
| 4. Eval harness | Gold set + metrics command | You can iterate on prompts with feedback |
| 5. Polish | Error messages, config validation, docs | You'd hand it to a friend |

Phase 0 is the only one that has to happen before everything else. Ship phases 1 and 2, run on real data for two weeks, then decide whether to build 3 or just keep using the CLI.
