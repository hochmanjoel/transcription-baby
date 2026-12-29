# Transcription Baby Menu Bar App

A SwiftUI menu bar shell that wraps the Python `brainstorm` CLI. Drop audio files into the unprocessed folder, click **Process Unprocessed**, and watch live progress as each file moves through transcription + summarization.

## Status

**v0.3 (post-UX-pivot v2).** Bundle name: `Transcription Baby.app`. Installs to `/Applications/`. Canonical workflow:

1. Drop audio into `~/Documents/Transcription Baby/unprocessed/` via Finder
2. Click the menu bar icon
3. Hit **Process Unprocessed (N)**

The menu bar app:
- Shows current pipeline stage during runs (Transcribing → Loading model → Extracting (chunk N of M) → Synthesizing → Naming → Writing)
- Lists files in the unprocessed folder (read-only)
- Lists last 5 completed runs (click → reveal summary in Finder)
- Shows recent activity log
- Surfaces `unprocessed/failed/` count if leftover failures exist
- Reads `current_run.json` via FSEvents so progress shows for ANY brainstorm process running on the system, not just runs spawned by this app

Deferred: Settings UI, drag-onto-icon, animated status icon, Developer-ID signing, programmatic Login Items via SMAppService, pre-built `.shortcut` file, "Import from Downloads" button, .dmg installer.

## Requirements

- macOS 14+ (Sonoma) — uses the modern `MenuBarExtra(.window)` API
- Swift 6.0+ toolchain (check with `swift --version`)
- The Python `brainstorm` CLI installed and discoverable on PATH

## Build

```bash
cd app/BrainstormMenuBar
./build.sh             # builds release + wraps as Transcription Baby.app, signs, installs to /Applications
open "/Applications/Transcription Baby.app"
```

Or for debugging (foreground, see logs):

```bash
swift build
.build/debug/BrainstormMenuBar
```

## How it finds the CLI

GUI-launched processes don't inherit your shell PATH. The app checks these paths in order:

1. `/opt/homebrew/bin/brainstorm`
2. `/usr/local/bin/brainstorm`
3. `~/.local/bin/brainstorm`
4. `/bin/sh -l -c command -v brainstorm` (fallback)

If none find it, the panel shows a red error banner. Install the CLI:

```bash
cd /path/to/transcription-baby
pip install -e .
which brainstorm   # should print one of the above paths
```

## How it talks to the CLI

`PipelineRunner.swift` spawns `brainstorm run --json` as a subprocess and reads stdout one line at a time. Each line is one JSON event (queue_start, file_start, stage, file_done, file_failed, queue_done, log). Events drive the SwiftUI state via `AppState`.

`Config.swift` shells out to `brainstorm config --show` to learn where the unprocessed folder, vault, and audio archive live. So the app and the CLI always agree on paths even if you customize `~/.config/brainstorm-transcriber/config.toml`.

## How it watches state

- `UnprocessedObserver.swift` — FSEvents on the unprocessed folder. Debounced 250ms after the OS event arrives. Reports the current top-level audio files + count of files in `failed/` subfolder.
- `LedgerReader.swift` — FSEvents on `~/.local/state/brainstorm-transcriber/recent.json`. CLI writes; app reads.

The CLI is the sole writer to all of these files. The app never modifies the recent ledger or moves files.

## Why there is no file picker

`MenuBarExtra(.window)` panels close on any outside click, including the click that starts a Finder drag, so dragging files into the panel doesn't work. Files go in through Finder instead, or through the [optional Shortcut](../shortcuts/README.md).

The app is ad-hoc signed only. It runs on the Mac that built it, but Gatekeeper will warn if you copy it to another one.

## Debugging

If the menu bar icon doesn't appear after `open`:

```bash
pgrep -lf BrainstormMenuBar           # confirm process is alive
log show --last 2m | grep -i brainstorm   # search system log
```

To force-quit:

```bash
pgrep -f BrainstormMenuBar | xargs kill
```

To run in foreground and see Swift print/log output:

```bash
.build/debug/BrainstormMenuBar
```

## File layout

```
app/BrainstormMenuBar/
├── Package.swift                       SwiftPM manifest, macOS 14+
├── README.md                           This file
├── build.sh                            Bundle into .app + ad-hoc sign
├── Sources/BrainstormMenuBar/
│   ├── BrainstormMenuBarApp.swift      @main, MenuBarExtra
│   ├── AppState.swift                  @Observable root state
│   ├── PipelineEvents.swift            Codable event mirror of CLI --json
│   ├── PipelineRunner.swift            actor; subprocess + JSON-Lines parser
│   ├── BrainstormCLI.swift             Static helpers: find binary, augment PATH
│   ├── Config.swift                    Shells out to `brainstorm config --show`
│   ├── UnprocessedObserver.swift       FSEvents wrapper, debounced rescans
│   ├── LedgerReader.swift              FSEvents on recent.json
│   ├── CurrentRunReader.swift          FSEvents on current_run.json
│   ├── Notifier.swift                  macOS notifications
│   └── Views/
│       ├── MenuBarPanel.swift          The popover panel
│       ├── UnprocessedRevealView.swift Folder path + Reveal button
│       ├── ActionRowView.swift         Process button + run progress
│       ├── PendingListView.swift       Unprocessed + failed files
│       └── RecentListSection.swift     Recent + activity log
├── Resources/
│   └── Info.plist                      LSUIElement=YES, bundle id, min macOS 14
└── build/                              (gitignored) Transcription Baby.app output
```
