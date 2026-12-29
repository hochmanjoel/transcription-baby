# CHANGELOG

Append-only history of material decisions and changes. Most recent first.

Entries link to the part of the spec they affected. For minor edits (typos, reformatting) no entry is needed.

---

## 2026-12-29 — More failures reach the menu bar

- When a file fails with a known pipeline error partway through a batch, `brainstorm run` now emits a `file_failed` event. An unexpected error still stops the batch without one. Previously the menu bar app never heard about it and showed no notification.
- The run-status file is now cleared when a run succeeds, fails, or is cancelled. A force-quit or crash can still leave it behind. Previously a failed `brainstorm process` could leave the menu bar stuck on "running".
- `brainstorm run --dry-run` and `brainstorm transcribe` no longer overwrite the status of a run in progress.
- Prompt examples now use fictional names. `extract` and `synthesize` are at version 0.4. The effect on summary quality has not been measured.
- Licensed under MIT. The app's bundle identifier changed, so macOS asks for notification permission again after a rebuild.

---

## 2026-04-29 — Notifications moved into the Swift app (UNUserNotificationCenter)

After the extract-failure fixes shipped, the success notification on the recovered run silently failed to appear. Root cause: `osascript display notification` from Python's [notify.py](./src/brainstorm/notify.py) attributes notifications to Script Editor (or whatever process owns the AppleScript context), which has flaky / revoked notification permissions on most modern macOS installs and silently drops the alert when denied.

**The fix:** the Swift menu bar app is a properly bundled, signed app with a stable bundle identifier (set in Info.plist). It's the natural owner of the notification surface — permission grants stick because the system shows the entry as "Transcription Baby" in System Settings → Notifications.

- New [Notifier.swift](./app/BrainstormMenuBar/Sources/BrainstormMenuBar/Notifier.swift) wraps `UNUserNotificationCenter` with start/done/fail/queue-done helpers matching the existing `notify.py` shape.
- `AppState.bootstrap()` requests notification permission once on first launch (macOS only prompts the user once; subsequent launches are a no-op).
- The event reducer in `AppState.apply(_:)` fires notifications on `.fileStart`, `.fileDone`, `.fileFailed`, and `.queueDone` events from `PipelineRunner`.
- `PipelineRunner` now sets `BRAINSTORM_NOTIFY_HANDLED_BY_APP=1` in the spawned CLI's environment. `notify.py` honors this env var and skips its osascript path so the user doesn't get duplicate (or dueling-permissions) notifications.
- Direct CLI users (`brainstorm process foo.m4a` from a terminal, no menu bar app in the spawn chain) still get the osascript best-effort fallback — they're typically watching the terminal, so a missing notification is a minor cosmetic miss rather than a blocker.

**One-time UX note:** the first time the user launches the rebuilt app, macOS will show a "Transcription Baby would like to send you notifications" prompt. Allow it.

**Test additions:** `tests/test_notify.py` now asserts that `BRAINSTORM_NOTIFY_HANDLED_BY_APP=1` suppresses osascript across all four notification entry points. 118/118 pass.

---

## 2026-04-29 — Extract-failure resilience: raw response capture + transcript caching

A 27.5 min brainstorm failed twice on `extract_json_invalid`. Both attempts threw away every byte of intermediate state — the 6-min Whisper run, the chunk text, and most importantly the actual model response that failed parsing — leaving a one-line sidecar that didn't tell us *why* the JSON was bad.

**Likely root cause:** the extract pass capped output at `max_tokens=6144`. For a 27-min brainstorm packed into one chunk, the JSON output (ideas + claims + quotes + questions + tangents + actions + references + themes) exceeded the budget and got truncated mid-string. The retry at the same `max_tokens` reproduced the same truncation under different sampling params, so the error message ("after retry") was misleading — the retry never had room to succeed.

**Four fixes:**

1. **Bumped extract output budget.** `EXTRACT_MAX_TOKENS = 12288`, `EXTRACT_RETRY_MAX_TOKENS = 16384`. The retry now genuinely escapes the failure mode instead of repeating it. Local inference, no token cost — see [src/brainstorm/extract.py:23-29](./src/brainstorm/extract.py#L23-L29).
2. **Raw response captured on parse failure.** `make_failure_dumper(state_dir, audio_name)` writes the chunk text + both attempt responses to `~/.local/state/brainstorm-transcriber/extract_failures/<UTC>-<audio>.txt`. The path is attached to the `LLMError` and lands in the `failed/*.error.txt` sidecar so the next failure is diagnosable instead of opaque.
3. **Raw transcript cached after Whisper.** New `partial.py` module: after transcribe completes, `save(state_dir, raw_transcript)` writes a JSON dump keyed by audio SHA-256 to `~/.local/state/brainstorm-transcriber/partial/<sha>.json`. On a retry of the same audio, `load()` finds the cache and skips Whisper entirely. `clear()` is called once vault + archive publish succeed. A 6-min Whisper run is no longer wasted by an extract failure.
4. **`next_action` now surfaces in the failed-file sidecar.** Plumbed through `move_to_failed` and the in-place fallback in `queue.py`, so the user sees "Raw model output saved to <path>" without having to dig.

**Test additions:** 15 new tests across `test_extract.py`, `test_partial.py`, `test_unprocessed.py` cover the dumper, the retry budget escalation, the cache round-trip + corruption-resilience, and the sidecar fields. 117/117 pass.

**Operator note for users hit by this before the fix shipped:** moving the audio from `unprocessed/failed/` back to `unprocessed/` after this update is enough — the partial cache won't have anything yet on first run, but the bigger token budget should be sufficient. If extract still fails, the dump file will tell us why.

---

## 2026-04-22 — UX Pivot v2: Memory-durable design

The 2026-04-19 Shortcuts/Services pivot also missed the mark in real first-use. Concrete pains: app discoverability (hard to find again after quitting), Voice Memos export friction (iCloud unreliable, VM stores files in opaque `~/Library/Group Containers/...`), folder location/name (`~/Obsidian/Brainstorms/dropbox/` was buried + the name conflicts with Dropbox the service + shouldn't be inside the Obsidian vault), and memory durability (too many alternative paths to remember).

**The pivot:** undo the Shortcuts-as-primary direction; restore the menu bar with a "Process Unprocessed" button as the canonical trigger; rename + relocate everything for memory-durability.

**Changes:**

- **App rename:** `Brainstorm.app` → `Transcription Baby.app`. Bundle display name in Info.plist updated. Internal Swift target name (`BrainstormMenuBar`) and Python package (`brainstorm`) and CLI command (`brainstorm`) unchanged — git history stays clean, repo layout intact.
- **Folder rename + relocate:** `~/Obsidian/Brainstorms/dropbox/` → `~/Documents/Transcription Baby/unprocessed/`. Top-level vault → `~/Documents/Transcription Baby/`. Audio archive → `~/Documents/Transcription Baby/audio-archive/`.
- **Code identifier renames:**
  - `dropfolder.py` → `unprocessed.py`
  - `DropFolderObserver.swift` → `UnprocessedObserver.swift`
  - `DropboxRevealView.swift` → `UnprocessedRevealView.swift`
  - `PathsConfig.drop_folder` → `PathsConfig.unprocessed` (with `.drop_folder` property alias for backward-compat)
  - Config TOML field: `drop_folder` → `unprocessed` (loader accepts either)
  - CLI `--drop-folder` → `--unprocessed` (both work)
  - Marker filename: `.brainstorm-dropbox` → `.transcription-baby-unprocessed`
- **App install:** `build.sh` now copies `Transcription Baby.app` to `/Applications/` so Spotlight + Launchpad find it. Old `Brainstorm.app` removed during build if present. User can drag from /Applications/ to System Settings → General → Login Items for auto-start (one-time, manual; programmatic SMAppService deferred to Phase 5).
- **Top-level README.txt** auto-created at `~/Documents/Transcription Baby/README.txt` on first run. **Single README** in the tree — no separate one inside `unprocessed/`. Documents the workflow (drop file → click menu bar → Process), Voice Memos AirDrop export, folder layout, and troubleshooting.
- **Voice Memos workflow documented as AirDrop:** Voice Memos on iPhone → Share → AirDrop → Mac → file lands in `~/Downloads` → drag to `unprocessed/`. iCloud-free path.
- **Notification title** updated: `APP_TITLE` `Brainstorm` → `Transcription Baby`.
- **Menu bar UI labels:** "Brainstorm" → "Transcription Baby" header. "Pending (N)" → "Unprocessed (N)". "Process all" → "Process Unprocessed". `UnprocessedRevealView` caption rewritten to point at the AirDrop workflow instead of Shortcuts.
- **`brainstorm doctor` added:** new CLI subcommand. Checks config, paths, system deps (ffmpeg, ffprobe, whisperkit-cli), `/Applications/Transcription Baby.app` install, and (best-effort, may need TCC permission) Login Items registration. Prints actionable fixes for anything red.
- **Shortcut path demoted, not deleted:** `app/shortcuts/README.md` is now flagged as "optional alternative for power users." Canonical workflow is drop-in-unprocessed + click menu bar.
- **Tests:** 101 → 102. `test_dropfolder.py` renamed to `test_unprocessed.py`. New `test_legacy_drop_folder_field_still_loads` confirms backward-compat config loading. `test_load_explicit_existing_path_works` updated for new vault path. `test_enabled_fires_osascript` updated for new APP_TITLE.

**Cleanup performed during the pivot:** killed running menu bar app, removed `~/Obsidian/Brainstorms/`, removed old `~/.config/brainstorm-transcriber/config.toml`, removed `/Applications/Brainstorm.app` (none present). Fresh first-run regenerated everything cleanly.

**What survives from the previous pivot:**
- `caffeinate.py` — sleep prevention, useful regardless of trigger
- `notify.py` — macOS notifications (just the title changed)
- `progress.py` status file emission + `CurrentRunReader.swift` — cross-process visibility still works
- The CLI-boundary lock fix (`with_run_lock`) — both `process` and `run` covered

---

## 2026-04-22 — Cross-process status file + lock at CLI boundary

First real Shortcut-triggered run surfaced two distinct bugs:

**Bug 1 — concurrent runs not blocked.** The run lock at `~/.local/state/brainstorm-transcriber/run.lock` was acquired by `brainstorm run` (queue) but NOT by `brainstorm process` (single file). Double-clicking the Shortcut spawned two `brainstorm process` invocations on the same audio file in parallel — wasted ~25 min of compute, no data loss but obviously wrong.

**Fix:** Moved lock acquisition out of `queue.run()` and up to a `with_run_lock(progress)` context manager at the CLI boundary. Both `process` and `run` (non-dry-run) wrap their work in it. On lock contention, the second invocation fires a notification ("Another brainstorm process is already running. Try again when it finishes.") and exits cleanly. Dry-run is exempt — it's read-only and should coexist with running queues. See [src/brainstorm/cli.py](./src/brainstorm/cli.py).

**Bug 2 — menu bar invisible to externally-triggered runs.** The menu bar app's `currentRun` state only updated when the menu bar **itself** spawned the brainstorm subprocess (via the "Process pending" button). It captured stdout JSON-Lines events from that one specific child. When the Shortcut spawned brainstorm with `nohup ... >/dev/null 2>&1 &`, the events flowed to /dev/null and the menu bar had no way to see the run. User saw nothing in the panel for ~25 min.

**Fix:** Added a small cross-process status file at `~/.local/state/brainstorm-transcriber/current_run.json`. The CLI's `progress.py` writes to it on every stage transition (atomic via tmp+replace); the file is deleted on run completion (so missing-file = idle). Schema: `{pid, started_at, file, file_duration_seconds, stage, stage_started_at, chunk_index, chunk_total, files_total, files_processed}`. The menu bar app's new `CurrentRunReader.swift` (mirror of `LedgerReader` pattern) watches the file via FSEvents and drives `AppState.currentRun` from it. **The file watcher is now the SOLE driver of the panel's progress display** — JSON-Lines events from menu-bar-spawned subprocesses still flow to the activity log, but the in-progress display is fed entirely by the file. This means the panel correctly shows progress regardless of who triggered the CLI: Shortcut, terminal, or the menu bar's own button.

**Schema details for status file:**
```json
{
  "pid": 36774,
  "started_at": "2026-04-22T19:30:00Z",
  "files_total": 1,
  "files_processed": 0,
  "file": "sample-brainstorm.m4a",
  "file_duration_seconds": 1274.0,
  "stage": "extract",
  "chunk_index": 1,
  "chunk_total": 3,
  "stage_started_at": "2026-04-22T19:30:05Z"
}
```

Tests: 101/101 still pass. Verified status file emission via in-process Python test. Verified menu bar UI picks up file changes via injected fake status.

---

## 2026-04-19 — UX pivot: Services + Shortcuts trigger; menu bar demoted to dashboard

First-contact testing of the Phase 3 menu bar app surfaced fundamental UX friction: `MenuBarExtra(.window)` panels dismiss on any click outside, including the click that starts a Finder drag. Drag-from-Finder to panel is structurally broken. An NSOpenPanel "Choose files…" workaround works but the menu bar panel still conflates "accept files" and "show status" in a cramped space. The mental model is wrong — the user's actual workflow is "I recorded this file, I want to process that specific file I'm already looking at in Finder," not "I open an app to upload files to."

**Pivot locked:** Services menu via user-configured Shortcut becomes the primary trigger. Menu bar app demoted to a pure status-only dashboard.

**Python CLI changes:**
- **`src/brainstorm/caffeinate.py` (new):** `spawn_keep_awake()` spawns `caffeinate -i -w <our_pid>` as a child. Prevents idle sleep during long runs. Auto-exits when the brainstorm CLI exits. Does NOT prevent clamshell sleep (fundamental macOS behavior).
- **`src/brainstorm/notify.py` (new):** fires macOS notifications via `osascript` at start / done / fail transitions. Opt-out via `BRAINSTORM_NO_NOTIFY=1` env var. Notifications are best-effort; failures never propagate into the pipeline.
- **`src/brainstorm/pipeline.py`:** `run_one()` now spawns caffeinate at entry and fires notify_start/done/fail around the pipeline.
- **`src/brainstorm/queue.py`:** fires a queue-summary notification at batch end (single-file runs don't duplicate, since they already get per-file done notifications).
- **`tests/test_notify.py` (new):** 7 new tests covering disabled-by-env, no-osascript, AppleScript string escaping, queue-done single-file suppression, long-message truncation.
- Test suite: 94 → 101 passing.

**Swift menu bar app changes (simplification, not rewrite):**
- **Deleted:** `DropZoneView.swift` (drop zone + NSOpenPanel button) — no longer needed.
- **Added:** `DropboxRevealView.swift` — single compact row showing the dropbox path + Reveal button + a caption explaining the Services-menu workflow.
- **`AppState.swift`:** removed `acceptDroppedFiles(_:)` and `deleteFromDropbox(_:)`. The app is now a sole READER of the dropbox; writes happen via CLI / Finder / Services.
- **`PendingListView.swift`:** removed the per-row delete button. Read-only display.
- **`MenuBarPanel.swift`:** swapped `DropZoneView()` for `DropboxRevealView()`.
- Everything else carries over: `PipelineRunner` (actor + JSON-Lines parser), `AppState`, `DropFolderObserver`, `LedgerReader`, `Config`, `BrainstormCLI`, `PipelineEvents`, `ActionRowView`, `RecentListSection`, `LogSection`.

**New docs:**
- [`app/shortcuts/README.md`](./app/shortcuts/README.md): step-by-step recipe to create the "Process Brainstorm" macOS Shortcut, with troubleshooting.

The PRD constraint that processing is user-initiated still holds — Shortcuts invocation is manual per-file, not a watch-folder.

---

## 2026-04-19 — Phase 3 menu bar app (v0.1)

A SwiftUI menu bar app shell shipped at `app/BrainstormMenuBar/`. Builds with `swift build` (no Xcode project — SwiftPM only); a small `build.sh` wraps the binary in a `.app` bundle with `LSUIElement=YES` (no Dock icon) and ad-hoc signs it.

**What works:**
- Drop zone (drag audio files in from Finder; copies to drop folder)
- Pending list (live FSEvents-watched, debounced 250ms; per-row delete)
- Process button → spawns `brainstorm run --json` and streams events
- Live stage progress (Transcribing / Loading model / Splitting / Extracting (chunk N of M) / Synthesizing / Naming / Writing files)
- Cancel button (sends SIGINT, CLI cleans up via the cancellation path it already supports)
- Recent runs list (top 5, FSEvents-watched ledger)
- Activity log (last 8 events from CLI: warnings, completions, failures)
- Accumulated-failures indicator (warns about prior-run leftovers in `failed/`)
- Error banner if `brainstorm` CLI not on PATH

**Architecture decisions locked:**
- **macOS 14+**, target 15. Uses modern `MenuBarExtra(.window)` API.
- **Engine boundary: subprocess + JSON-Lines.** App spawns `brainstorm run --json`, parses one event per stdout line. Stderr drained but discarded (CLI emits everything important on stdout in JSON mode).
- **Path discovery**: GUI processes don't inherit shell PATH; app checks `/opt/homebrew/bin`, `/usr/local/bin`, `~/.local/bin`, falls back to `/bin/sh -l -c command -v brainstorm`.
- **Config alignment**: app shells out to `brainstorm config --show` to learn paths so it can never disagree with the CLI.
- **Sole-writer discipline**: CLI writes recent.json, drop folder failure routing, etc. App reads + drag-and-drops only.
- **Async safe via `actor PipelineRunner`** with `AsyncThrowingStream<PipelineEvent>`. Swift 6 strict concurrency satisfied throughout (after 3 build iterations resolving MainActor / deinit / NSLock issues).

**Known limitation discovered after first manual test:** `MenuBarExtra(.window)` panels dismiss on any click outside, including the click that starts a Finder drag. Drag-from-Finder-into-the-panel doesn't work as a result.

**Workarounds shipped in v0.1:**
- **Choose files… button** in the drop zone opens an `NSOpenPanel` modal (modal takes focus; menu-bar dismissal doesn't affect it)
- **Reveal button** next to the Drop folder path opens the dropbox in Finder so you can drag files directly into it

**Proper fix (Phase 5):** Replace `MenuBarExtra` with `NSStatusItem` + custom `NSPanel` (`becomesKey = false`, `worksWhenModal = true`). Gives full control over the panel's persistence behavior and also enables drag-onto-menu-bar-icon. Bigger rewrite; deferred until v1 is being daily-driven.

**Other deferred to Phase 5 polish:**
- Settings UI (edit TOML directly for now)
- Animated status icon with progress ring + fail badge
- First-run model-download UX (CLI's `brainstorm setup` doesn't exist either)
- Developer-ID code signing + notarization (currently ad-hoc signed only)
- Auto-launch at login
- `.dmg` installer

See [app/BrainstormMenuBar/README.md](./app/BrainstormMenuBar/README.md) for build + debug instructions.

---

## 2026-04-19 — Polish pass (low-priority code-review items)

After the main bug-fix cycle, applied the remaining low-priority code-review findings + a couple of dead-code items noticed in passing.

- **#19 audio.py: dropped dead `except KeyError`.** `.get()` is used everywhere so KeyError can't fire; the broad except was hiding hypothetical future regressions. Now only catches `JSONDecodeError`.
- **#21 prompts.py: hash full file, not just body.** The version field is for humans; the sha256 is the ground truth and now changes on any byte edit (including the `# prompt_version:` header).
- **#22 cli.py: don't mutate config dataclass for `--drop-folder` override.** Uses `dataclasses.replace` to construct new `PathsConfig` + `Config` instead of in-place mutation.
- **#23 cli.py: `config --show` now prints resolved config** (post tilde expansion + defaults applied) — matches the docstring promise. Added `config --raw` for the previous behavior (printing the raw TOML file).
- **#24 transcribe.py: removed no-op `progress.tick(progress=None)` call.**
- **#25 queue.py: wired `failed_count` into queue startup warning.** `dropfolder.failed_count()` was defined but never called. Now: at the start of every `brainstorm run`, if the `failed/` subfolder has prior-run leftovers, the user gets a one-line warning.
- **Dead code: removed `PartialOutputError`** from `errors.py` — defined but never raised. The pipeline's actual error semantics live in the typed `BrainstormError` subclasses.
- **Dead code: removed `getattr(e, "stage", "pipeline")`** in `queue.py` — `BrainstormError` has no `stage` attribute, so the getattr always returned the default. Replaced with a literal "pipeline" string.

94/94 tests still pass.

---

## 2026-04-19 — Code-review bug-fix pass (Phase 1 + 2 hardening)

Independent code review surfaced 25 findings; 12 were applied as a focused bug-fix cycle. Tests grew from 68 → 94 (all passing).

**Atomicity (review #1, #3):** Pipeline now publishes the three vault files (transcript, summary, hidden raw) as a group via `files.publish_outputs()` — staged in `<vault>/.staging-<uuid>/`, fsynced, then atomic-renamed into final positions. If the group publish fails partway, already-published files are rolled back. Audio archive move comes last; if that fails, vault files are unwound so the next retry isn't blocked by a `-2` collision suffix. See [pipeline.py](src/brainstorm/pipeline.py).

**Cross-volume safe audio move (review #11):** `move_audio_atomic()` detects same-FS vs cross-FS via `st_dev` comparison. Same-FS uses `os.replace` (atomic). Cross-FS copies to a `.tmp-<uuid>-` staging file on the destination volume, fsyncs, atomically renames into place, then unlinks source. No more half-moved state on iCloud Drive / external SSD setups.

**Lock cleanup race (review #9):** `lock.py` no longer unlinks the lockfile on release. The unlink-on-release pattern raced against concurrent acquirers who had already opened the same path. Now the lockfile persists; stale-PID detection on the next acquire handles cleanup.

**Subprocess timeouts (review #8):** Every `subprocess.run` for `ffmpeg`, `ffprobe`, and `whisperkit-cli` now has a `timeout=`. ffprobe: 30s. ffmpeg: 10min. whisperkit-cli: 4× audio duration with 5min floor. Prevents the CLI from hanging forever on a malformed file or stuck network mount.

**Recording-date silent fallback (review #6):** `audio.recording_date()` accepts an `on_fallback` callback. When ffprobe metadata lacks `creation_time` and we fall back to `st_birthtime`/`st_mtime`, we now warn the user via `progress.warn()`. Files copied from backups won't silently get filed under today's date without the user knowing.

**Extract retry breaks deterministic failure (review #7):** When `extract_one`'s JSON parse fails and we retry, the retry now uses `temperature=0.4 / top_p=0.95` so it can actually escape the failure mode. Previously retry used the same temperature/seed → deterministic re-failure → 25-min job aborted.

**Cross-chunk dedup (review #13):** `extract.merge()` now dedups all categories (ideas, claims, quotes, questions, tangents, action_items) by `(text, timestamp)`, not just references. Themes deduped case-insensitively.

**theme_signals truncation pre-validation (review #16):** A model emitting 9+ themes used to crash the whole pipeline with a pydantic ValidationError. Now `_enforce_pre_validation_limits` truncates to 8 before validation. No more 25-min jobs failing on a chatty model.

**Balanced-brace JSON parser (review #18):** Replaced the greedy `re.search(r"\{.*\}")` regex with a brace-counting walker that respects strings and escapes. Handles nested objects, multiple JSON blocks, and strings containing braces. Plus catches code-fence-wrapped output.

**Stale-temp sweep wired up (review #14):** `files.sweep_stale_temps()` was defined but never called. Now invoked at the start of every `brainstorm run` against the vault, archive, and state dir. Cleans both `.tmp-<uuid>-*` files and `.staging-<uuid>` directories older than 1hr.

**move_to_failed failure no longer silent (review #10):** If routing a failed file to `dropbox/failed/` itself fails (read-only volume, permission error), the queue now warns loudly and writes an in-place `.error.txt` sidecar next to the file instead of silently letting it cycle through retries forever.

**`--config <typo-path>` no longer silently creates the file (review #5):** When the user passes an explicit `--config` path that doesn't exist, `config.load()` now raises `ConfigError` instead of writing a default. Auto-creation only happens at the default location. CLI subcommands wrap config loading in their try/except so the user sees a clean error message, not a Python traceback.

**Slug truncation no longer leaves trailing hyphen (review #15):** `slug.sanitize()` now applies `rstrip("-")` after truncation; previously a slug truncated mid-hyphen-group would land with a dangling hyphen.

**Type annotation fix (review #20):** `Result.prompt_versions: dict | None = None` (was `dict = None`).

---

## 2026-04-19 — Phase 1 complete

**Core CLI ships.** `brainstorm process <audio>` runs the full pipeline end-to-end: Whisper transcribe → special-token strip → chunk → extract (with pydantic dedup + verbatim quote validation + enum normalization) → synthesize → slug → atomic write to vault + audio move to archive. 42/42 unit tests pass. Validated on the Phase 0 audio file: produced a summary with 5 themes, 5 ideas, 5 claims, 2 verbatim quotes (3 paraphrases auto-rejected), 5 references for cross-brainstorm graph view. Frontmatter records prompt sha256 + version per stage for provenance.

**Pydantic enum-like fields relaxed to `str`.** Phase 1 e2e caught the model returning `kind="platform"` for a website, outside the 5 allowed reference kinds. Crashing on unknown enum values is the wrong default for an LLM-driven pipeline. Now: enum-like fields are `str` in the schema, with normalization in `extract.py` post-processing that coerces unknowns to a safe default and warns. The prompt still tells the model what kinds to use; production code is robust to deviation. See [PRD §8](./docs/PRD.md#8-system-prompts--v1-post-phase-0).

**Phase 1 wall-clock measured.** ~5 min Whisper transcribe + ~4 min LLM passes = ~9 min for 21-min audio. Extrapolating to 60-min audio: ~26 min, vs PRD §5 NFR target of 10 min. NFR remains aggressive; not blocking Phase 2. Will revisit after Phase 4 eval harness gives cleaner measurements.

---

## 2026-04-18 — Phase 0 spike complete; spec changes

**LLM cleanup pass dropped from the pipeline.** Phase 0 spike on a real 21-min brainstorm showed the cleanup pass was the wall-clock bottleneck (~13 min for cleanup alone vs ~3 min for extract+synthesize+slug combined) and didn't reliably honor its prompt — Whisper's internal special tokens confused it and disfluencies frequently survived. Dropping the pass cut total wall-clock 5× and the synthesize prompt handles disfluent input fine when explicitly told to. The primary transcript is now Whisper output with regex-stripped special tokens (verbatim, with disfluencies preserved). An optional `brainstorm clean <slug>` pass for a disfluency-cleaned variant is deferred to Phase 5 polish. See [PRD §4.2](./docs/PRD.md#42-transcription), [PRD §6.2](./docs/PRD.md#62-pipeline), and [Phase 0 research log](./docs/research/2026-04-18-phase-0-spike-findings.md).

**Extract schema gained two categories: `claims` and `references`.** Spike v1 (with the original PRD §8.1 prompt) produced abstract slop themes and lost the speaker's specific observations. Adding `claims` (factual statements the speaker makes about themselves/projects/world — the "novel things to think back on") and `references` (proper nouns: projects, people, tools, places — the wiki-link targets enabling cross-brainstorm graph traversal) recovered the missing content. Both are now first-class extract fields. See [PRD §8.1](./docs/PRD.md#81-extract-prompt-per-chunk).

**Action items gained a `kind` field.** Distinguishes `build_new` / `improve_existing` / `adopt_habit` / `investigate`. Synthesize renders these grouped. Without external context the model still misclassifies project-scoped work as new (the "Juniper problem" — "plant-log module FOR Juniper" gets classified as build_new because the model doesn't know Juniper exists). Static `~/.config/brainstorm-transcriber/context.md` to fix this is a Phase 5 polish item, deliberately deferred from v1. See [PRD §8.5](./docs/PRD.md#85-known-limitations-phase-0).

**Specificity rubric added to extract + synthesize prompts.** "Reject anything generic enough to appear in another person's brainstorm. Each item must reference a specific project name, person, tool, place, or quoted opinion." Empirically this is the single biggest prompt-level lever for output quality.

**Verbatim quote validation added to the extract pass.** Pydantic post-processing strips `[MM:SS]` markers and normalizes whitespace, then substring-checks each quote against the raw transcript. Quotes that fail the check are dropped. Stops the model from quietly paraphrasing.

**Qwen 3 model repo path corrected.** PRD §6.1 + MODEL-SELECTION §3 referenced `mlx-community/Qwen3-8B-Instruct-4bit` which does not exist. Correct path is `mlx-community/Qwen3-8B-4bit` (Qwen 3 8B is the instruct model in this lineage; no "Instruct" suffix in the canonical naming).

**Sequential model loading insight (memory budget revised).** The original [MODEL-SELECTION §4](./docs/MODEL-SELECTION.md) memory budget summed Whisper + Qwen + KV cache = 14.4 GB on 16 GB, implying co-residency. Spike confirmed they actually run sequentially (whisperkit-cli is a subprocess that exits before mlx-lm loads Qwen). Actual peak is ~9–10 GB, not 14.4. Implication: **Qwen 3 14B (~8 GB) would also fit comfortably under sequential loading.** Staying on 8B for v1 since Phase 0 confirmed it's sufficient; flagging the upgrade as a real option if the eval harness later shows 8B can't keep up.

**WhisperKit special tokens stripped in the transcribe stage.** WhisperKit's `segments[].text` field includes raw decoder output with `<|startoftranscript|>`, `<|en|>`, `<|N.NN|>` time markers, etc. These were polluting the input to every downstream LLM pass and breaking the "verbatim" guarantee. Now stripped via regex during raw-transcript construction. Also: segments are sorted by start time (Whisper occasionally emits non-monotonic ordering).

**CLI progress reporting promoted to first-class concern.** Phase 0 spike trapped all progress prints behind `tail -100`'s buffer for 17 minutes — a working CLI looked frozen. Plan now mandates `sys.stdout.reconfigure(line_buffering=True)` at CLI entry, three explicit modes (plain default / `--json` / `-v/--verbose`), per-stage strategy table, and `mlx_lm.generate(verbose=True)` for live tokens-per-second during LLM passes. New `progress.py` module owns all emission; bare `print()` not allowed in pipeline modules.

**Wall-clock NFR flagged for re-evaluation.** PRD §5 targets "60 min audio in ≤ 10 min wall-clock." Phase 0 measured ~26 min wall-clock for 21 min of audio (extrapolating: ~75 min for 60 min audio). Even after dropping cleanup, the pipeline is ~3× slower than target on M3 16 GB. Will measure cleanly after Phase 1 ships and decide: tighten the pipeline (smaller chunks, faster model) or revise the NFR. Not blocking Phase 1.

---

## 2026-04-17 — PRD v0.2

**UI/UX form factor decided: menu bar app (Option A).** The previous recommendation was Option C (CLI + menu bar). User overrode in favor of the simpler surface. CLI is deferred. See [PRD §7](./docs/PRD.md#7-uiux--decided-menu-bar-app-granola-inspired).

**Filename convention specified.** All outputs use `YYYY-MM-DD-<slug>-{role}.{ext}`, where the slug is AI-generated (2–5 words, kebab-case). Three files per brainstorm (audio + transcript + summary), plus a hidden raw transcript for debugging. See [PRD §4.4](./docs/PRD.md#44-output--filename-conventions).

**Disfluency cleanup enabled.** Previous version preserved "ums" and false starts verbatim. Now the primary transcript is cleaned (by an LLM pass that preserves wording, just removes disfluencies); raw verbatim is preserved as a hidden dot-file. See [PRD §4.2](./docs/PRD.md#42-transcription).

**WER targets calibrated to reality.** Sub-2% WER is only achievable on studio-grade audio (LibriSpeech conditions). For outdoor voice memos, realistic range is 6–12% with any current open-source model. PRD targets revised to 5/10/15% for indoor/typical/noisy conditions. See [PRD §5](./docs/PRD.md#5-non-functional-requirements) and [MODEL-SELECTION §2](./docs/MODEL-SELECTION.md).

**Gemma 4 added to model report.** Released April 2, 2026; previous report missed it. Recommendation stays Qwen 3 8B for v1 (battle-tested, comfortable memory fit on 16 GB), but scheduled a 4-week A/B against Gemma 4 E4B. See [MODEL-SELECTION §3](./docs/MODEL-SELECTION.md).

**Documentation restructured to pretext-style living docs.** Single PRD edited in place (not a new PRD per push); append-only CHANGELOG; dated research artifacts in `docs/research/` with an INDEX. AGENTS.md added for agent orientation. See [AGENTS.md](./AGENTS.md).

## 2026-04-16 — PRD v0.1 (initial draft)

**Initial PRD drafted.** Scope: local, on-device macOS tool for solo voice-memo brainstorm transcription + summarization. Obsidian as the output target. Informed by UI references (Granola, Fireflies, Bluedot) and the user's explicit preferences:

- 16 GB M3 MacBook
- Voice Memos workflow: phone → iCloud → Mac drop folder → manual trigger
- Audio archived (not deleted) after processing
- Idea-capture framing (not meeting-summarizer)
- Accuracy over speed
- Apple Silicon optimal (MLX preferred over Ollama)

**Model selection report v0.1 drafted.** Recommended Whisper large-v3 via WhisperKit for transcription (robustness to noisy audio outweighs Parakeet's leaderboard win on clean audio), and Qwen 3 8B via MLX for summarization (instruction-following, structured output, Apache 2.0).

**Decisions locked in initial review:**
- RAM: 16 GB (confirms 8B-class LLM)
- Drop folder with manual trigger, not automatic watch
- Audio moved to archive after successful processing
- Bulk/retroactive mode deferred
- Prompt iteration via direct file editing
