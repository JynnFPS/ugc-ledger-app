#!/bin/bash
# Builds UGC Ledger and puts it in ~/Applications. Run it again any time you change the code.
# Your data is never touched by this: it lives in ~/Library/Application Support/UGC Ledger/.
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST_DIR="$HOME/Applications"
APP="$DEST_DIR/UGC Ledger.app"

if ! xcrun --find swiftc >/dev/null 2>&1; then
  echo "UGC Ledger needs Apple's Command Line Tools to build. A window will open to install them."
  echo "When it finishes, run this again."
  xcode-select --install 2>/dev/null || true
  exit 1
fi

echo "Building…"
mkdir -p "$DEST_DIR"
NEW="$(mktemp -d)"; trap 'rm -rf "$NEW"' EXIT
"$SRC/build.sh" "$NEW/UGC Ledger.app"   # built first, so a failed build leaves the installed app alone

# Quit a running copy the normal way first, so it writes any last edits, then force it if it's stuck.
if pgrep -f "UGC Ledger.app/Contents/MacOS/" >/dev/null; then
  osascript -e 'tell application id "com.jynn.ugcledger" to quit' >/dev/null 2>&1 || true
  for _ in 1 2 3 4 5 6 7 8 9 10; do pgrep -f "UGC Ledger.app/Contents/MacOS/" >/dev/null || break; sleep 0.5; done
  pkill -f "UGC Ledger.app/Contents/MacOS/" 2>/dev/null || true
fi
rm -rf "$APP"
ditto "$NEW/UGC Ledger.app" "$APP"

LSREG=/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister
[ -x "$LSREG" ] && "$LSREG" -f "$APP" >/dev/null 2>&1 || true

echo "Installed to $APP"
# A clean start: without this the app would inherit the settings of whatever ran the install.
env -i HOME="$HOME" USER="$USER" PATH=/usr/bin:/bin:/usr/sbin:/sbin open "$APP"
