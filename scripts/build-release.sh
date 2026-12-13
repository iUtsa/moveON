#!/bin/bash
# Builds the downloads attached to each GitHub release:
#   dist/MoveON-mac.zip        MoveON.app: double-click, no Terminal
#   dist/MoveON-windows.zip    MoveON folder with its own Python: double-click MoveON.cmd, nothing to install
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

# Windows edition. Python's official "embeddable" build travels with it (checksum from python.org).
PY_VERSION=3.14.11
PY_SHA256=52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/moveon-build"
EMBED="$CACHE/python-$PY_VERSION-embed-amd64.zip"
mkdir -p "$CACHE"
[ -f "$EMBED" ] || curl -fsSL -o "$EMBED" "https://www.python.org/ftp/python/$PY_VERSION/python-$PY_VERSION-embed-amd64.zip"
echo "$PY_SHA256  $EMBED" | shasum -a 256 -c - >/dev/null || { echo "Python download failed its checksum" >&2; exit 1; }
WIN=dist/win/MoveON
mkdir -p "$WIN/files/python"
unzip -q "$EMBED" -d "$WIN/files/python"
PTH=$(ls "$WIN"/files/python/python3*._pth)
ZIPNAME=$(basename "$PTH" ._pth).zip
printf '%s\r\n.\r\n..\r\n' "$ZIPNAME" > "$PTH"   # "..": the files folder, where moveon/ lives
cp -R moveon "$WIN/files/moveon"
cp LICENSE "$WIN/files/LICENSE.txt"
cp packaging/windows/MoveON.cmd "packaging/windows/Read me.txt" "$WIN/"
find "$WIN" -name __pycache__ -prune -exec rm -rf {} +
(cd dist/win && zip -qr ../MoveON-windows.zip MoveON) && rm -rf dist/win

# Folder edition
mkdir -p dist/MoveON
cp -R moveon MoveON.command README.md LICENSE dist/MoveON/
find dist/MoveON -name __pycache__ -prune -exec rm -rf {} +
(cd dist && zip -qr MoveON-desktop.zip MoveON && rm -rf MoveON)

# Extension
(cd extension && zip -qr ../dist/MoveON-extension.zip . -x 'tests/*' -x '.*')
ls -lh dist/*.zip
