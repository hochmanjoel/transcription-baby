#!/usr/bin/env bash
# Build the Swift menu bar app, wrap as Transcription Baby.app, install to /Applications/.
# Usage: ./build.sh [debug|release] [--skip-install]
# Output: ./build/Transcription Baby.app  (and /Applications/Transcription Baby.app)
set -euo pipefail

CONFIG="release"
SKIP_INSTALL=0
for arg in "$@"; do
  case "$arg" in
    debug|release) CONFIG="$arg" ;;
    --skip-install) SKIP_INSTALL=1 ;;
    *) echo "unknown arg: $arg" >&2; exit 2 ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "==> swift build -c $CONFIG"
swift build -c "$CONFIG"

BIN_DIR="$(swift build -c "$CONFIG" --show-bin-path)"
BINARY="$BIN_DIR/BrainstormMenuBar"

if [[ ! -x "$BINARY" ]]; then
    echo "error: built binary not found at $BINARY"
    exit 1
fi

APP_DIR="$SCRIPT_DIR/build/Transcription Baby.app"
echo "==> wrapping as $APP_DIR"
rm -rf "$APP_DIR"
mkdir -p "$APP_DIR/Contents/MacOS"
mkdir -p "$APP_DIR/Contents/Resources"

cp "$BINARY" "$APP_DIR/Contents/MacOS/BrainstormMenuBar"
cp "$SCRIPT_DIR/Resources/Info.plist" "$APP_DIR/Contents/Info.plist"

# Ad-hoc sign so Gatekeeper accepts it for local use
echo "==> ad-hoc code sign"
codesign --force --sign - "$APP_DIR"

if [[ "$SKIP_INSTALL" -eq 1 ]]; then
    echo
    echo "Built (skipped /Applications install): $APP_DIR"
    exit 0
fi

# Install to /Applications/ so it's discoverable via Spotlight + Launchpad.
INSTALL_PATH="/Applications/Transcription Baby.app"
echo "==> installing to $INSTALL_PATH"

# If an app is currently running from /Applications/, quit it first so we can replace it.
if pgrep -lf "Transcription Baby.app/Contents/MacOS" >/dev/null; then
    pgrep -lf "Transcription Baby.app/Contents/MacOS" | awk '{print $1}' | while read pid; do
        kill -9 "$pid" 2>/dev/null || true
    done
    sleep 1
fi

# Try to replace. /Applications/ is admin-writable on most Macs.
if rm -rf "$INSTALL_PATH" 2>/dev/null && cp -R "$APP_DIR" "$INSTALL_PATH" 2>/dev/null; then
    echo
    echo "✓ Installed: $INSTALL_PATH"
    echo "  Launch via Spotlight (cmd-space) → 'Transcription Baby'"
    echo "  Auto-start on login: System Settings → General → Login Items → drag 'Transcription Baby' to the list"
else
    echo
    echo "⚠ Could not auto-install to /Applications/."
    echo "  Open Finder and drag '$APP_DIR' to /Applications/ manually."
fi
