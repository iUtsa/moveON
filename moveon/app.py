"""The one-click flow: pick profiles, close the browser, move, reopen in the new profile."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from moveon import backup as backups
from moveon.browsers import Browser, Profile
from moveon.dialogs import Cancelled
from moveon.migrate import STEPS, Result, run, version_mismatches

UNDO_ITEM = "↩  Undo my last move"


def perform_move(browser: Browser, src: Profile, dst: Profile, keys: list[str], *, dry_run: bool = False,
                 open_after: bool = True, ask_to_close: Callable[[], None] = lambda: None,
                 backup_root: Path = backups.DEFAULT_ROOT, log: Callable[[str], None] = print,
                 on_event: Callable[..., None] | None = None) -> Result:
    """on_event(kind, **data) reports progress for a live UI:
    ("phase", name=closing|updating|moving|opening|done) and ("step", key=, status=, message=)."""
    emit = on_event or (lambda *a, **k: None)
    if not dry_run:
        if browser.is_running():
            ask_to_close()
            emit("phase", name="closing")
            log(f"Closing {browser.label} (your tabs are saved)…")
            browser.quit()
        if version_mismatches(src, dst):
            emit("phase", name="updating")
            log(f"Letting {browser.label} update both profiles first…")
            browser.warm_up([src.dir_name, dst.dir_name])
    elif browser.is_running():
        log(f"(Dry run: {browser.label} is open, so the numbers are approximate.)")

    log(f"Moving {src.label}  →  {dst.label}")
    emit("phase", name="moving")
    result = run(browser, src, dst, keys, dry_run=dry_run, backup_root=backup_root, log=log,
                 on_step=lambda key, status, message: emit("step", key=key, status=status, message=message))

    if not dry_run:
        log(f"Backup of what {dst.label} had before: {result.backup_dir}")
        if open_after:
            emit("phase", name="opening")
            log(f"Opening {browser.label} with {dst.label}…")
            browser.launch(dst.dir_name, [result.welcome_page.as_uri()], restore=result.restore_tabs)
    emit("phase", name="done")
    return result


def perform_undo(browser: Browser, backup_dir: Path, *, open_after: bool = True,
                 ask_to_close: Callable[[], None] = lambda: None, log: Callable[[str], None] = print) -> dict:
    if browser.is_running():
        ask_to_close()
        log(f"Closing {browser.label}…")
        browser.quit()
    manifest = backups.restore(backup_dir)
    log(f"Restored profile '{manifest['profile_dir']}' from {backup_dir}")
    if open_after:
        browser.launch(manifest["profile_dir"])
    return manifest


def interactive(browser: Browser, dialogs, backup_root: Path = backups.DEFAULT_ROOT) -> int:
    """Everything a non-technical user needs, as a few dialogs."""
    try:
        if not browser.exists():
            dialogs.info(f"{browser.label} was not found on this computer.", error=True)
            return 1
        profiles = browser.profiles()
        if len(profiles) < 2:
            dialogs.info(f"MoveON needs two {browser.label} profiles.\n\nIn {browser.label}, click your profile "
                         f"picture → Add, sign in with your other account, then open MoveON again.")
            return 1
        by_label = {p.label: p for p in profiles}

        # 1. From
        labels = list(by_label)
        pending = [b for b in backups.list_backups(backup_root)
                   if b[1].get("user_data_dir") == str(browser.user_data_dir)]
        choices = labels + ([UNDO_ITEM] if pending else [])
        richest = max(profiles, key=lambda p: p.size_hint()).label
        pick = dialogs.choose("Which profile has everything you need?\n(Nothing in it will be changed.)",
                              choices, default=[richest])[0]
        if pick == UNDO_ITEM:
            return _interactive_undo(browser, dialogs, pending)
        src = by_label[pick]

        # 2. To
        dst = by_label[dialogs.choose(f"Move everything from\n{src.label}\ninto which profile?",
                                      [l for l in labels if l != pick])[0]]

        # 3. What
        titles = {s.title: s.key for s in STEPS}
        picked = dialogs.choose("What should come along? (⌘-click to change)", list(titles),
                                default=list(titles), multiple=True, ok="Next")
        keys = [titles[t] for t in picked]

        # 4. Confirm
        lines = "\n".join(f"• {s.title}: {s.detail}" for s in STEPS if s.key in keys)
        dialogs.confirm(
            f"From: {src.label}\nTo:     {dst.label}\n\n{lines}\n\n"
            f"MoveON will close {browser.label} for a moment (your open tabs are kept), copy everything, "
            f"and reopen it in your new profile.\n\nEverything the new profile has now is backed up first, "
            f"so you can undo.", ok="Move everything")

        print()
        result = perform_move(browser, src, dst, keys)
        done = sum(r.status == "done" for r in result.results)
        problems = [f"• {r.step.title}: {r.message}" for r in result.results if r.status == "error"]
        msg = f"Done. {done} of {len(result.results)} items moved into {dst.label}."
        if problems:
            msg += "\n\nSome items had a problem:\n" + "\n".join(problems)
        if result.extensions:
            msg += f"\n\nTo finish, add your {len(result.extensions)} extensions from the welcome page."
        dialogs.info(msg, error=bool(problems))
        return 0 if result.ok else 2
    except Cancelled:
        print("Cancelled. Nothing was changed.")
        return 1
    except Exception as e:  # show the problem in a dialog rather than a vanished terminal window
        dialogs.info(f"Something went wrong:\n\n{e}", error=True)
        raise


def _interactive_undo(browser: Browser, dialogs, pending) -> int:
    def label(entry):
        d, m = entry
        dst = next((p for p in browser.profiles() if p.dir_name == m["profile_dir"]), None)
        return f"{m['created']}  —  {dst.label if dst else m['profile_dir']}"

    by_label = {label(b): b for b in pending}
    pick = dialogs.choose("Which move should be undone?", list(by_label), default=[next(iter(by_label))])[0]
    backup_dir, manifest = by_label[pick]
    dialogs.confirm(f"Put the profile back exactly as it was before the move on {manifest['created']}?\n\n"
                    f"{browser.label} will be closed for a moment.", ok="Undo")
    perform_undo(browser, backup_dir)
    dialogs.info("Undone. The profile is back the way it was.")
    return 0
