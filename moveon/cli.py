"""Command line: `python3 -m moveon` (one-click flow) or `python3 -m moveon move FROM TO`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from moveon import __version__
from moveon import backup as backups
from moveon.app import interactive, perform_move, perform_undo
from moveon.browsers import KNOWN_BROWSERS, SYSTEM, Browser
from moveon.dialogs import Cancelled, TerminalDialogs, get_dialogs
from moveon.migrate import STEPS, STEP_KEYS


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="moveon",
        description="Move bookmarks, passwords, history, tabs, autofill, logins and more from one "
                    "browser profile to another. Run with no command for the guided one-click flow.")
    p.add_argument("--version", action="version", version=f"MoveON {__version__}")
    p.add_argument("--browser", choices=list(KNOWN_BROWSERS), default="chrome")
    p.add_argument("--user-data-dir", help="the browser's user data folder, if not the standard one")
    p.add_argument("--backup-dir", type=Path, default=backups.DEFAULT_ROOT,
                   help=f"where backups go (default: {backups.DEFAULT_ROOT})")
    p.add_argument("--no-gui", action="store_true", help="ask questions in the terminal instead of dialogs")
    p.add_argument("--classic", action="store_true", help="use simple dialogs instead of the MoveON window")
    p.add_argument("--ui", action="store_true", help="open the MoveON app in your web browser (Linux)")
    sub = p.add_subparsers(dest="command")

    sub.add_parser("list", help="show profiles and what MoveON can move")

    m = sub.add_parser("move", help="move FROM one profile TO another (folder name, email or name)")
    m.add_argument("source")
    m.add_argument("destination")
    m.add_argument("--only", help=f"comma-separated subset of: {','.join(STEP_KEYS)}")
    m.add_argument("--skip", help="comma-separated items to leave out")
    m.add_argument("--dry-run", action="store_true", help="show what would move without changing anything")
    m.add_argument("--no-open", action="store_true", help="don't reopen the browser afterwards")
    m.add_argument("-y", "--yes", action="store_true", help="close the browser without asking")

    u = sub.add_parser("undo", help="put the destination profile back as it was before the last move")
    u.add_argument("--list", action="store_true", help="list backups instead")
    u.add_argument("backup", nargs="?", help="a specific backup folder (default: the latest)")
    u.add_argument("--no-open", action="store_true")
    u.add_argument("-y", "--yes", action="store_true")
    return p


def _keys(only: str | None, skip: str | None) -> list[str]:
    def parse(s):
        ks = [k.strip() for k in s.split(",") if k.strip()]
        bad = [k for k in ks if k not in STEP_KEYS]
        if bad:
            raise SystemExit(f"Unknown item(s): {', '.join(bad)}. Choose from: {', '.join(STEP_KEYS)}")
        return ks
    keys = parse(only) if only else list(STEP_KEYS)
    if skip:
        keys = [k for k in keys if k not in parse(skip)]
    return keys


def _asker(browser: Browser, yes: bool):
    def ask():
        if not yes:
            TerminalDialogs().confirm(f"{browser.label} is open and has to close for a moment "
                                      f"(your tabs are kept).", ok="Close it")
    return ask


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    browser = Browser(args.browser, args.user_data_dir)

    try:
        if args.command is None:
            if (SYSTEM in ("Darwin", "Windows") or args.ui) and not (args.classic or args.no_gui):
                from moveon.ui import serve
                return serve(args.backup_dir, args.browser, window=SYSTEM in ("Darwin", "Windows"))
            return interactive(browser, get_dialogs(gui=not args.no_gui), args.backup_dir)

        if not browser.exists():
            print(f"{browser.label} data was not found at {browser.user_data_dir}", file=sys.stderr)
            return 1

        if args.command == "list":
            print(f"{browser.label} profiles in {browser.user_data_dir}:\n")
            for prof in browser.profiles():
                print(f"  {prof.dir_name:<12} {prof.label}")
            print("\nItems MoveON can move:\n")
            for s in STEPS:
                print(f"  {s.key:<11} {s.title} — {s.detail}")
            return 0

        if args.command == "move":
            src, dst = browser.find_profile(args.source), browser.find_profile(args.destination)
            result = perform_move(browser, src, dst, _keys(args.only, args.skip), dry_run=args.dry_run,
                                  open_after=not args.no_open, ask_to_close=_asker(browser, args.yes),
                                  backup_root=args.backup_dir)
            if args.dry_run:
                print("\nDry run: nothing was changed.")
            return 0 if result.ok else 2

        if args.command == "undo":
            pending = [b for b in backups.list_backups(args.backup_dir)
                       if b[1].get("user_data_dir") == str(browser.user_data_dir)]
            if args.list:
                for d, m in pending:
                    print(f"  {d.name}   {m['from_profile_dir']} → {m['profile_dir']}   ({m['created']})")
                if not pending:
                    print("No moves to undo.")
                return 0
            if args.backup:
                target = Path(args.backup)
                if not target.is_absolute():
                    target = args.backup_dir / target
            elif pending:
                target = pending[0][0]
            else:
                print("No moves to undo.")
                return 1
            perform_undo(browser, target, open_after=not args.no_open, ask_to_close=_asker(browser, args.yes))
            return 0
    except Cancelled:
        print("Cancelled. Nothing was changed.")
        return 1
    except (LookupError, ValueError, RuntimeError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0
