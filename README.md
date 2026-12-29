<p align="center">
  <img src="docs/images/banner.jpg" width="75%" alt="Transcription Baby: a cartoon baby in red headphones writes on a long scroll while a phone plays a recording">
</p>

# Transcription Baby

A local-first macOS utility that transcribes voice-memo brainstorms and writes structured markdown summaries. Everything runs on-device on Apple Silicon — no cloud, no accounts, no recurring cost.

## What it does

1. Record a voice-memo brainstorm on your phone.
2. Get the file onto your Mac and into `~/Documents/Transcription Baby/unprocessed/`. Voice Memos: Share → AirDrop → Mac → drag from `~/Downloads/`.
3. Open **Transcription Baby** from the menu bar (or Spotlight) and click **Process Unprocessed**.
4. Walk away. ~25 min later, a notification fires. The transcript and summary land in `~/Documents/Transcription Baby/`, and the audio moves to `audio-archive/` inside it, all sharing an AI-generated kebab-case slug.

A 60-minute recording takes ~25–35 minutes to process on an M3 MacBook with 16 GB RAM.

## Status

The CLI and menu bar app work end-to-end. The evaluation harness, settings UI, and signed releases are not built yet. See [CHANGELOG.md](./CHANGELOG.md) for history.

## Install

Requires an Apple Silicon Mac, macOS 14 or later, and a Swift 6 toolchain.

```bash
# System deps
brew install ffmpeg whisperkit-cli python@3.12

# Repo + Python package
git clone <this-repo>
cd transcription-baby
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e .

# Put the CLI where the menu bar app looks for it
mkdir -p ~/.local/bin
ln -s "$PWD/.venv/bin/brainstorm" ~/.local/bin/brainstorm

# Build + install the menu bar app (creates /Applications/Transcription Baby.app)
cd app/BrainstormMenuBar
./build.sh release

# Optional: auto-launch on login
#   System Settings → General → Login Items → drag "Transcription Baby" from /Applications/

# Verify everything is wired up
brainstorm doctor
```

First Whisper run downloads ~3 GB; first Qwen run downloads ~5 GB. Cached after that.

## Use

**Canonical workflow:**

1. Get an audio file into `~/Documents/Transcription Baby/unprocessed/` via Finder. Voice Memos: Share → AirDrop → Mac → drag from `~/Downloads`.
2. Open **Transcription Baby** from the menu bar (or Spotlight: cmd-space → "Transcription Baby").
3. Click **Process Unprocessed (N)**.
4. Walk away. Notification fires when done. Summary appears in `~/Documents/Transcription Baby/`.

**Alternatives:**

- CLI: `brainstorm process /path/to/audio.m4a` (single file) or `brainstorm run` (process the whole `unprocessed/` folder)
- Right-click in Finder via Shortcut: see [app/shortcuts/README.md](./app/shortcuts/README.md). Demoted from primary to "alternative for power users."

**Config:** `~/.config/brainstorm-transcriber/config.toml` (auto-created on first run). View with `brainstorm config --show`.

## Privacy

Audio and transcripts are processed on your Mac, and this project has no telemetry. Two things to know:

- **Network:** the models download on first use. After that, the model library may still contact Hugging Face to check for updates. To stop it in the terminal, run the CLI with `HF_HUB_OFFLINE=1`. The menu bar app has no setting for this yet. `whisperkit-cli` manages its own model downloads.
- **Working files:** `~/.local/state/brainstorm-transcriber/` holds private data. `partial/` keeps a transcript until its recording finishes successfully. `extract_failures/` keeps transcript text and model output from failed runs until you delete it. `recent.json` lists recent topics and file paths. These files use your default file permissions.

## Output

Three files per brainstorm, plus a hidden debug copy, sharing an AI-generated kebab-case slug:

- `YYYY-MM-DD-<slug>-transcript.md` — verbatim transcript with `[MM:SS]` anchors (disfluencies preserved; Whisper artifacts stripped)
- `YYYY-MM-DD-<slug>-summary.md` — structured markdown: TL;DR, themes, ideas, claims, quotes, questions, tangents, action items (grouped by kind), references
- `YYYY-MM-DD-<slug>-audio.<ext>` — the original audio, moved to the archive directory
- `.YYYY-MM-DD-<slug>-raw.md` — hidden raw transcript (debug)

## Who this is for

Exactly one person: a solo user recording voice-memo brainstorms (20–60 min, walking or sitting), who wants to re-find their own ideas later. It is **not** a meeting summarizer, a podcasting tool, or a general dictation app. Outputs are markdown — open them in Obsidian, `nvim`, anything.

## Documentation map

- **[docs/PRD.md](./docs/PRD.md)** — product requirements (the living spec)
- **[docs/MODEL-SELECTION.md](./docs/MODEL-SELECTION.md)** — why these specific models
- **[docs/research/INDEX.md](./docs/research/INDEX.md)** — map of research done
- **[CHANGELOG.md](./CHANGELOG.md)** — history of decisions and changes
- **[AGENTS.md](./AGENTS.md)** — orientation for AI agents working in this repo

## Tests

```bash
pip install -e '.[dev]'
pytest tests/
```

These are unit tests. They don't run the real transcription or language models.

## License

[MIT](./LICENSE). The models and command-line tools you download have their own licenses.
