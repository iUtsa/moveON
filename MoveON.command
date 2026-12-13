#!/bin/bash
# Double-click this file to run MoveON.
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  osascript -e 'display dialog "MoveON needs Python 3. macOS will now offer to install it (Command Line Tools). Open MoveON again when that is done." with title "MoveON" buttons {"OK"}'
  xcode-select --install 2>/dev/null
  exit 1
fi
echo "MoveON: follow the dialogs. This window shows progress."
python3 -m moveon "$@"
status=$?
echo
echo "You can close this window."
exit $status
