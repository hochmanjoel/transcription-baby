# Shortcuts setup (alternative path)

> **This is an optional alternative.** The canonical workflow is to drop files into `~/Documents/Transcription Baby/unprocessed/` (Voice Memos: Share → AirDrop → Mac → drag from Downloads) and click **Process Unprocessed** in the menu bar app. Use this Shortcut only if you'd rather trigger from a Finder right-click.

One-time: create a macOS Shortcut that wires "right-click an audio file in Finder → Services → Process Brainstorm" to the `brainstorm process` CLI.

## Prerequisites

- `brainstorm` CLI installed (see root [README.md](../../README.md) for install)
- Find your `brainstorm` binary path:
  ```bash
  readlink -f /path/to/transcription-baby/.venv/bin/brainstorm
  ```
  Write down the full path — you'll paste it into the Shortcut.

## Create the Shortcut

1. **Open Shortcuts.app** (cmd-space → "Shortcuts").
2. **File → New Shortcut.**
3. **Name:** `Process Brainstorm` (top of the editor).
4. **Sidebar → Shortcut Details (or ⌘-I):**
   - Check **Use as Quick Action**
   - Under it, check **Finder**
   - Uncheck **Services Menu** unless you also want it in every app
   - **Receive:** Any
5. **Add actions** (drag from the sidebar search):

   ### Action 1: Get Contents of Input
   - Just drag "Get Contents of Input" to the canvas. This pipes the selected file's URL into the next action.

   ### Action 2: Run Shell Script
   - **Shell:** `/bin/zsh`
   - **Input:** `Shortcut Input`
   - **Pass input:** `as arguments`
   - **Script:**
     ```bash
     # Replace the path below with your actual brainstorm binary path.
     # Run detached (with nohup) so the Shortcut returns immediately —
     # the CLI fires macOS notifications itself for start/done/fail.
     nohup /path/to/brainstorm process "$1" >/dev/null 2>&1 &
     echo "Brainstorm process started for $1"
     ```

6. **Optionally bind a hotkey:** Shortcut Details → Add Keyboard Shortcut → e.g., ⌃⌥⌘B.
7. **Close the shortcut editor.** macOS saves automatically.

## Verify

1. Open Finder, navigate to an audio file (.m4a, .mp3, .wav, etc.).
2. Right-click → **Quick Actions → Process Brainstorm** (or **Services → Process Brainstorm** depending on macOS version).
3. Within a second or two, a **Transcription Baby** notification should appear: "Starting — yourfile.m4a".
4. Click the Transcription Baby menu bar icon. The panel should show the file under a "Processing..." state with a live stage label.
5. ~25 min later, a "Done: <slug>" notification fires. Click → reveals the summary in Finder.

## Troubleshooting

**"command not found"** in the shell script:
- The path you used isn't correct. Re-run `which brainstorm` (or the `readlink` command from the Prerequisites). Paste the exact absolute path.

**No notification fires:**
- macOS may need to grant notification permission to "Shortcuts Events" or "osascript". System Settings → Notifications → look for Shortcuts or osascript. Allow notifications.

**Shortcut doesn't appear in right-click menu:**
- Check System Settings → Keyboard → Keyboard Shortcuts → Services → make sure "Process Brainstorm" is enabled.

**Shortcut hangs for the full ~25 min** (rather than returning immediately):
- You didn't include `nohup ... &` — rerun with the full script above. Without backgrounding, the Shortcut blocks until the pipeline finishes.

## Alternative: CLI directly

If you'd rather skip the Shortcut and just use the terminal:

```bash
brainstorm process /path/to/audio.m4a
```

Same behavior — notifications fire, caffeinate wakes the Mac, summary lands in your vault.

## Alternative: batch via the unprocessed folder

For processing multiple files at once:

1. Drop all the files into your unprocessed folder (default `~/Documents/Transcription Baby/unprocessed/`) via Finder.
2. Click the Transcription Baby menu bar icon → **Process Unprocessed (N)**.
3. Files process sequentially; each gets its own start/done notification; a queue-summary notification fires when all are done.
