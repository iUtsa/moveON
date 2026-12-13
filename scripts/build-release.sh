#!/bin/bash
# Builds the downloads attached to each GitHub release:
#   dist/MoveON-mac.zip        MoveON.app: double-click, no Terminal
#   dist/MoveON-desktop.zip    the same app as a folder with MoveON.command, for any OS with Python 3.9+
#   dist/MoveON-extension.zip  the browser extension, ready for "Load unpacked" or a store upload
set -euo pipefail
cd "$(dirname "$0")/.."
VERSION=$(python3 -c 'import moveon; print(moveon.__version__)')
rm -rf dist && mkdir -p dist

# MoveON.app
APP=dist/MoveON.app
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
sed "s/VERSION/$VERSION/g" packaging/macos/Info.plist > "$APP/Contents/Info.plist"
cp packaging/macos/launcher.sh "$APP/Contents/MacOS/MoveON" && chmod +x "$APP/Contents/MacOS/MoveON"
cp assets/MoveON.icns "$APP/Contents/Resources/MoveON.icns"
cp -R moveon "$APP/Contents/Resources/moveon"
find "$APP" -name __pycache__ -prune -exec rm -rf {} +
codesign --force --deep --sign - "$APP" 2>/dev/null || true   # ad-hoc signature keeps macOS happy locally
(cd dist && ditto -c -k --keepParent MoveON.app MoveON-mac.zip)

# Folder edition
mkdir -p dist/MoveON
cp -R moveon MoveON.command README.md LICENSE dist/MoveON/
find dist/MoveON -name __pycache__ -prune -exec rm -rf {} +
(cd dist && zip -qr MoveON-desktop.zip MoveON && rm -rf MoveON)

# Extension
(cd extension && zip -qr ../dist/MoveON-extension.zip . -x 'tests/*' -x '.*')
ls -lh dist/*.zip
