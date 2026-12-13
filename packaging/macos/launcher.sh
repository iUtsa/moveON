#!/bin/bash
# MoveON.app's entry point: run MoveON with the first suitable Python 3 on this Mac.
RES="$(cd "$(dirname "$0")/../Resources" && pwd)"
for PY in /opt/homebrew/bin/python3 /usr/local/bin/python3 "$HOME/homebrew/bin/python3" /usr/bin/python3; do
  [ -x "$PY" ] || continue
  # /usr/bin/python3 is only a stub until Apple's Command Line Tools are installed.
  if [ "$PY" = /usr/bin/python3 ] && ! xcode-select -p >/dev/null 2>&1; then continue; fi
  "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null || continue
  cd "$RES" && exec "$PY" -m moveon "$@"
done
osascript -e 'display dialog "MoveON needs Python 3, which comes free with Apple’s Command Line Tools.\n\nClick Install, wait for it to finish, then open MoveON again." with title "MoveON" buttons {"Cancel", "Install"} default button "Install" with icon caution' >/dev/null 2>&1 \
  && xcode-select --install
