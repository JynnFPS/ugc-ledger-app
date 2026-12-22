#!/bin/bash
# Makes the download for other people: dist/UGC-Ledger.dmg, for Apple and Intel Macs. Nothing is uploaded.
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
D="$(mktemp -d)"; trap 'rm -rf "$D"' EXIT
# Personal paths and server addresses never go out in the download.
if grep -niE '/Users/|@gmail|up\.railway\.app/' "$SRC/app/index.html"; then echo "Take those out first. Nothing was made."; exit 1; fi
echo "Building for Apple and Intel Macs…"
"$SRC/build.sh" "$D/UGC Ledger.app" universal
codesign --verify --strict "$D/UGC Ledger.app"
ln -s /Applications "$D/Applications"
cat > "$D/Open it the first time.txt" <<'T'
UGC Ledger: opening it the first time

1. Drag UGC Ledger onto Applications.
2. Open it from Applications. Your Mac says it can't check the app, because it
   isn't from the App Store. Press Done.
3. Open System Settings > Privacy & Security, scroll down, and press
   Open Anyway next to UGC Ledger. Confirm with your password or Touch ID.

You only do this once. The app then shows you the rest on its Home page.
Needs macOS 13 or newer.
T
mkdir -p "$SRC/dist"
hdiutil create -quiet -ov -volname "UGC Ledger" -srcfolder "$D" -format UDZO "$SRC/dist/UGC-Ledger.dmg"
echo "Made $SRC/dist/UGC-Ledger.dmg"
