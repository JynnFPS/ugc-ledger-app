#!/bin/bash
# Builds the app:  ./build.sh "/where/UGC Ledger.app" [universal]
# install.sh and package.sh both use this, so what people download is what you run.
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
APP="$1"; [ -n "$APP" ] || { echo "Say where to put the app."; exit 1; }
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
# One copy per kind of Mac, side by side. "universal" makes an app for both Apple and Intel Macs.
ARCHS="$(uname -m)"; [ "$2" = universal ] && ARCHS="arm64 x86_64"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT; PIDS=""
for A in $ARCHS; do
  swiftc -O -parse-as-library -target "$A-apple-macos13.0" "$SRC/app/App.swift" "$SRC/app/Social.swift" "$SRC/app/Tools.swift" "$SRC/app/Extras.swift" "$SRC/app/Studio.swift" "$SRC/app/MCP.swift" "$SRC/app/DMs.swift" "$SRC/app/Timeline.swift" "$SRC/app/MenuBar.swift" "$SRC/app/Check.swift" "$SRC/app/Screens.swift" "$SRC/app/Finds.swift" -o "$T/$A" -framework Cocoa -framework WebKit -framework PDFKit -framework UserNotifications &
  PIDS="$PIDS $!"
done
for P in $PIDS; do wait "$P"; done
(cd "$T" && lipo -create $ARCHS -output "$APP/Contents/MacOS/UGCLedger")
cp "$SRC/app/index.html" "$SRC/app/plusjakarta.woff2" "$APP/Contents/Resources/"

# App icon from app/icon.png
if [ -f "$SRC/app/icon.png" ]; then
  SET="$T/AppIcon.iconset"; mkdir -p "$SET"
  for s in 16 32 128 256 512; do
    sips -z $s $s "$SRC/app/icon.png" --out "$SET/icon_${s}x${s}.png" >/dev/null
    sips -z $((s*2)) $((s*2)) "$SRC/app/icon.png" --out "$SET/icon_${s}x${s}@2x.png" >/dev/null
  done
  iconutil -c icns "$SET" -o "$APP/Contents/Resources/AppIcon.icns"
fi

cat > "$APP/Contents/Info.plist" <<IP
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>UGC Ledger</string>
  <key>CFBundleDisplayName</key><string>UGC Ledger</string>
  <key>CFBundleIdentifier</key><string>com.jynn.ugcledger</string>
  <key>CFBundleExecutable</key><string>UGCLedger</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleVersion</key><string>42</string>
  <key>CFBundleShortVersionString</key><string>2.30.1</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.finance</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSDownloadsFolderUsageDescription</key><string>So clips you AirDrop from your phone show up in Studio.</string>
</dict></plist>
IP

# Sign with a "UGC Ledger Local Signing" certificate if it's there, otherwise ad-hoc.
SIGN="-"
security find-identity -p codesigning 2>/dev/null | grep -q "UGC Ledger Local Signing" && SIGN="UGC Ledger Local Signing"
codesign --force -s "$SIGN" "$APP" >/dev/null 2>&1 || codesign --force -s - "$APP" >/dev/null 2>&1 || true

