#!/bin/bash
# Gives the AirPods Sender app its icon.
# Usage: bash mac-app/apply_icon.sh ["/path/to/AirPods Sender.app"]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="${1:-$HERE/AirPods Sender.app}"
APP="${APP%/}"
ICON="$HERE/AirPodsSender.icns"

[ -f "$ICON" ] || { echo "AirPodsSender.icns must be beside this script."; exit 1; }
if [ ! -f "$APP/Contents/Info.plist" ]; then
  echo "AirPods Sender was not found at: $APP"
  echo "Type  bash mac-app/apply_icon.sh  and a space, drag the app from Finder into Terminal, then press Return."
  exit 1
fi

pkill -x AirPodsSender 2>/dev/null || true
mkdir -p "$APP/Contents/Resources"
cp "$ICON" "$APP/Contents/Resources/AirPodsSender.icns"
plutil -replace CFBundleIconFile -string AirPodsSender "$APP/Contents/Info.plist"
codesign --force --sign - "$APP"   # the app changed, so it needs signing again
touch "$APP"                       # tells Finder to look at the icon again
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP" 2>/dev/null || true
open "$APP"
echo "Done. AirPods Sender has its new icon."
