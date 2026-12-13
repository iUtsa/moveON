#!/bin/bash
# Builds the two downloads attached to each GitHub release:
#   dist/MoveON-desktop.zip    the one-click desktop app (macOS double-click, any OS from a terminal)
#   dist/MoveON-extension.zip  the browser extension, ready for "Load unpacked" or a store upload
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf dist && mkdir -p dist/MoveON
cp -R moveon MoveON.command README.md LICENSE dist/MoveON/
find dist/MoveON -name __pycache__ -prune -exec rm -rf {} +
(cd dist && zip -qr MoveON-desktop.zip MoveON && rm -rf MoveON)
(cd extension && zip -qr ../dist/MoveON-extension.zip . -x 'tests/*' -x '.*')
ls -lh dist
