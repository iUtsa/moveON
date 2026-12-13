"""Ask the user things: native dialogs on macOS, plain prompts in a terminal everywhere else."""

from __future__ import annotations

import subprocess

from moveon.browsers import SYSTEM

TITLE = "MoveON"


class Cancelled(Exception):
    pass


def _as(s: str) -> str:
    """Quote a Python string as an AppleScript string literal."""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _osascript(script: str) -> str:
    proc = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if proc.returncode != 0:
        if "-128" in proc.stderr:  # user pressed Cancel
            raise Cancelled()
        raise RuntimeError(proc.stderr.strip())
    return proc.stdout.rstrip("\n")


class MacDialogs:
    def choose(self, prompt: str, items: list[str], default: list[str] | None = None,
               multiple: bool = False, ok: str = "Next") -> list[str]:
        script = (
            f"set r to choose from list {{{', '.join(_as(i) for i in items)}}} with title {_as(TITLE)} "
            f"with prompt {_as(prompt)} OK button name {_as(ok)} cancel button name \"Cancel\""
            + (f" default items {{{', '.join(_as(i) for i in default)}}}" if default else "")
            + (" with multiple selections allowed" if multiple else "")
            + "\nif r is false then return \"\"\n"
            "set AppleScript's text item delimiters to linefeed\nreturn r as text")
        out = _osascript(script)
        if not out:
            raise Cancelled()
        return out.split("\n")

    def confirm(self, message: str, ok: str = "Continue") -> None:
        _osascript(f"display dialog {_as(message)} with title {_as(TITLE)} "
                   f"buttons {{\"Cancel\", {_as(ok)}}} default button {_as(ok)} with icon note")

    def info(self, message: str, error: bool = False) -> None:
        icon = "stop" if error else "note"
        _osascript(f"display dialog {_as(message)} with title {_as(TITLE)} buttons {{\"OK\"}} "
                   f"default button \"OK\" with icon {icon}")


class TerminalDialogs:
    def choose(self, prompt: str, items: list[str], default: list[str] | None = None,
               multiple: bool = False, ok: str = "Next") -> list[str]:
        print(f"\n{prompt}")
        for i, item in enumerate(items, 1):
            star = " *" if default and item in default else ""
            print(f"  {i}. {item}{star}")
        hint = "numbers separated by commas, Enter for the starred ones" if multiple else "a number"
        while True:
            raw = input(f"Choose ({hint}, q to quit): ").strip().lower()
            if raw in ("q", "quit"):
                raise Cancelled()
            if not raw and default:
                return list(default)
            try:
                picks = [items[int(x) - 1] for x in raw.replace(" ", "").split(",") if x]
            except (ValueError, IndexError):
                print("  Please type a number from the list.")
                continue
            if picks and (multiple or len(picks) == 1):
                return picks

    def confirm(self, message: str, ok: str = "Continue") -> None:
        print(f"\n{message}")
        if input(f"{ok}? [y/N] ").strip().lower() not in ("y", "yes"):
            raise Cancelled()

    def info(self, message: str, error: bool = False) -> None:
        print(f"\n{'Error: ' if error else ''}{message}")


def get_dialogs(gui: bool = True):
    return MacDialogs() if gui and SYSTEM == "Darwin" else TerminalDialogs()
