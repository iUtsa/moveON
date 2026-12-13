from __future__ import annotations  # `Path | None` below must not crash on Python 3.9

import os
import sys
import traceback
from pathlib import Path


def _windowless() -> Path | None:
    """Started without a console (pythonw.exe from the Windows download): there is nowhere to
    print, so output goes to a log file and a crash is shown in a dialog instead."""
    if sys.stdout is not None and sys.stderr is not None:
        return None
    log = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "MoveON" / "moveon.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = open(log, "a", encoding="utf-8", buffering=1)
    return log


def _alert(text: str) -> None:
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "MoveON", 0x10)
    except (OSError, AttributeError):
        pass


log = _windowless()
try:
    from moveon.cli import main
    code = main()
except SystemExit:
    raise
except BaseException as e:
    traceback.print_exc()
    if log is None:
        raise
    _alert(f"MoveON stopped unexpectedly:\n\n{e}\n\nDetails are in {log}")
    code = 1
sys.exit(code)
