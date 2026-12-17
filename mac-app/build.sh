#!/bin/bash
# Builds and opens "AirPods Sender", a small Mac app that replaces Headitude.
# It reads AirPods head movement and sends it to mac_relay.py on this Mac.
# Usage: bash mac-app/build.sh      (needs macOS 14 or later)
set -euo pipefail

if ! xcrun --find swiftc >/dev/null 2>&1; then
  echo "Apple's command line tools are needed. Run:  xcode-select --install"
  echo "When that has finished, run this script again."
  exit 1
fi

HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$HERE/AirPods Sender.app"

pkill -x AirPodsSender 2>/dev/null || true
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
if [ -f "$HERE/AirPodsSender.icns" ]; then cp "$HERE/AirPodsSender.icns" "$APP/Contents/Resources/"; fi
cp "$HERE/Info.plist" "$APP/Contents/Info.plist"

echo "Building..."
xcrun --sdk macosx swiftc -O -swift-version 5 -target "$(uname -m)-apple-macos14.0" \
  "$HERE/main.swift" -o "$APP/Contents/MacOS/AirPodsSender"
codesign --force --sign - "$APP"
open "$APP"
echo "Done. AirPods Sender is open."
