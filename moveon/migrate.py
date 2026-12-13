"""The migration steps. Each step moves one kind of data from the source profile to the destination.

Design rules:
  * The source profile is never modified (databases are read from temporary copies).
  * Every destination file is backed up before it is changed (see backup.py), so undo is exact.
  * Nothing is decrypted. Passwords, cookies and cards stay encrypted exactly as the browser stored
    them; this works because all profiles of one browser on one computer share the same key.
  * Data is merged where possible, so what the destination profile already had is kept.
"""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from moveon import db, snss
from moveon.backup import DEFAULT_ROOT, Backup
from moveon.browsers import Browser, Profile


class Skip(Exception):
    """A step that could not run; the message tells the user why."""


@dataclass
class Step:
    key: str
    title: str
    detail: str
    run: Callable[["Ctx"], str]


@dataclass
class StepResult:
    step: Step
    status: str  # "done", "skipped" or "error"
    message: str


@dataclass
class Result:
    results: list[StepResult]
    backup_dir: Path | None
    welcome_page: Path | None
    restore_tabs: bool
    extensions: list[dict] = field(default_factory=list)
    tabs: list[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(r.status != "error" for r in self.results)


# Databases that must be at the same schema version in both profiles before rows are merged.
VERSIONED_DBS = ("Login Data", "History", "Web Data", "Cookies", "Shortcuts")


class Ctx:
    def __init__(self, browser: Browser, src: Profile, dst: Profile, backup: Backup, tmp: Path, dry_run: bool):
        self.browser, self.src, self.dst, self.backup = browser, src, dst, backup
        self.tmp, self.dry_run = tmp, dry_run
        self.restore_tabs = False
        self.extensions: list[dict] = []
        self.tabs: list[dict] = []
        self._cons: list[sqlite3.Connection] = []
        self._n = 0

    # ----- database access -----

    def _scratch(self, kind: str, path: Path) -> Path:
        self._n += 1
        return self.tmp / kind / str(self._n) / path.name

    def read_db(self, path: Path) -> sqlite3.Connection:
        """Open a private copy of a database (the original is never touched)."""
        copy = self._scratch("read", path)
        db.copy_db(path, copy)
        con = db.connect(copy)
        self._cons.append(con)
        return con

    def write_db(self, path: Path) -> sqlite3.Connection:
        """Open a destination database for changes (after backing it up). In a dry run, a copy."""
        if self.dry_run:
            target = self._scratch("dry", path)
            db.copy_db(path, target)
        else:
            self.backup.protect(path)
            for s in db.SIDECARS:
                self.backup.protect(db.sidecar(path, s))
            target = path
        con = db.connect(target)
        self._cons.append(con)
        return con

    def check_versions(self, src_path: Path, dst_path: Path) -> None:
        sv, dv = db.meta_version(src_path), db.meta_version(dst_path)
        if sv != dv:
            raise Skip(f"'{dst_path.name}' is at a different {self.browser.label} version in the two profiles "
                       f"(v{sv} vs v{dv}). Open both profiles in {self.browser.label} once, then run MoveON again.")

    def pair(self, name: str, src_name: str | None = None):
        """(source copy, writable destination) for a database, or (None, None) if it was copied whole."""
        src_path, dst_path = self.src.path / (src_name or name), self.dst.path / name
        if not src_path.exists():
            raise Skip("nothing to move")
        if not dst_path.exists():
            self.copy_whole_db(src_path, dst_path)
            return None, None
        self.check_versions(src_path, dst_path)
        return self.read_db(src_path), self.write_db(dst_path)

    def copy_whole_db(self, src_path: Path, dst_path: Path) -> None:
        """Destination has no such database yet: copy the source's and detach it from the old sync account."""
        if self.dry_run:
            return
        self.backup.protect(dst_path)
        for s in db.SIDECARS:
            self.backup.protect(db.sidecar(dst_path, s))
        db.copy_db(src_path, dst_path)
        con = db.connect(dst_path)
        with con:
            db.clear_sync_metadata(con)
        con.close()

    # ----- plain files -----

    def replace(self, dst_path: Path, src_path: Path | None) -> None:
        """Make dst_path a copy of src_path (file or folder), or delete it if src_path is None."""
        if self.dry_run:
            return
        self.backup.protect(dst_path)
        if dst_path.is_dir() and not dst_path.is_symlink():
            shutil.rmtree(dst_path)
        elif dst_path.exists() or dst_path.is_symlink():
            dst_path.unlink()
        if src_path is not None and src_path.exists():
            if src_path.is_dir():
                shutil.copytree(src_path, dst_path)
            else:
                shutil.copy2(src_path, dst_path)

    def close(self) -> None:
        for con in self._cons:
            try:
                con.close()
            except sqlite3.Error:
                pass
        self._cons.clear()


def _plural(n: int, word: str, plural: str | None = None) -> str:
    return f"{n:,} {word if n == 1 else (plural or word + 's')}"


# ======================================================================================
# Bookmarks
# ======================================================================================

BOOKMARK_FILES = ("Bookmarks", "EncryptedBookmarks2", "BookmarkMergedSurfaceOrdering")


def _count_bookmarks(path: Path) -> int | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None

    def count(node):
        return (node.get("type") == "url") + sum(count(c) for c in node.get("children", []))

    return sum(count(v) for v in data.get("roots", {}).values() if isinstance(v, dict))


def step_bookmarks(ctx: Ctx) -> str:
    src = ctx.src.path
    if not any((src / n).exists() for n in BOOKMARK_FILES[:2]):
        raise Skip("no bookmarks found")
    # Newer browsers keep bookmarks in an encrypted file and may leave the plain one stale.
    # Copying both files as they are (no decryption) keeps them exactly as the source has them.
    for name in BOOKMARK_FILES:
        ctx.replace(ctx.dst.path / name, src / name if (src / name).exists() else None)
        ctx.replace(ctx.dst.path / (name + ".bak"), None)
    plain, enc = src / "Bookmarks", src / "EncryptedBookmarks2"
    n = _count_bookmarks(plain) if plain.exists() else None
    fresh = plain.exists() and (not enc.exists() or plain.stat().st_mtime >= enc.stat().st_mtime - 5)
    return f"{_plural(n, 'bookmark')} copied" if n is not None and fresh else "bookmarks copied"


# ======================================================================================
# Passwords
# ======================================================================================

def step_passwords(ctx: Ctx) -> str:
    dst_path = ctx.dst.path / "Login Data"
    sources = [ctx.src.path / n for n in ("Login Data", "Login Data For Account") if (ctx.src.path / n).exists()]
    if not sources:
        raise Skip("no saved passwords found")
    if not dst_path.exists():
        if ctx.dry_run:
            return "saved passwords will be copied"
        ctx.copy_whole_db(sources[0], dst_path)
        sources = sources[1:]
        if not sources:
            return "saved passwords copied"
    ctx.check_versions(sources[0], dst_path)
    dst = ctx.write_db(dst_path)
    added = notes = 0
    with dst:
        for path in sources:
            src = ctx.read_db(path)
            cols = db.common_columns(src, dst, "logins", drop=("id",))
            id_map = {}
            for row in db.rows(src, "logins", ["id"] + cols):
                old_id = row.pop("id")
                existing = _find_login(dst, row)
                if existing is not None:
                    id_map[old_id] = existing  # already saved here; still bring its notes along
                    continue
                id_map[old_id] = db.insert(dst, "logins", row, "INSERT")
                added += 1
            if id_map and db.has_table(src, "password_notes") and db.has_table(dst, "password_notes"):
                ncols = db.common_columns(src, dst, "password_notes", drop=("id",))
                for note in db.rows(src, "password_notes", ncols):
                    if note["parent_id"] in id_map:
                        note["parent_id"] = id_map[note["parent_id"]]
                        if db.insert(dst, "password_notes", note) is not None:
                            notes += 1
    msg = f"{_plural(added, 'saved password')} added"
    return msg + (f" (+{_plural(notes, 'note')})" if notes else "")


# The browser's own uniqueness rule for a saved login. Compared NULL-safely, because SQLite's
# UNIQUE constraint treats NULLs as all different and would let a second run add duplicates.
LOGIN_KEY = ("origin_url", "username_element", "username_value", "password_element", "signon_realm")


def _find_login(dst, row: dict):
    cols = [c for c in LOGIN_KEY if c in row]
    where = " AND ".join(f'IFNULL("{c}", \'\') = IFNULL(?, \'\')' for c in cols)
    hit = dst.execute(f"SELECT id FROM logins WHERE {where}", [row[c] for c in cols]).fetchone()
    return hit[0] if hit else None


# ======================================================================================
# History (+ omnibox shortcuts, search terms, most-visited tiles)
# ======================================================================================

def _keyword_map(ctx: Ctx) -> dict[int, int]:
    """Search engine id in source -> id in destination, matched by keyword."""
    s, d = ctx.src.path / "Web Data", ctx.dst.path / "Web Data"
    if not (s.exists() and d.exists()):
        return {}
    try:
        src = {i: k for i, k in ctx.read_db(s).execute("SELECT id, keyword FROM keywords")}
        dst = {k: i for i, k in ctx.read_db(d).execute("SELECT id, keyword FROM keywords")}
    except sqlite3.Error:
        return {}
    return {sid: dst[k] for sid, k in src.items() if k in dst}


def step_history(ctx: Ctx) -> str:
    src, dst = ctx.pair("History")
    if src is None:
        return "history copied"
    with dst:
        # URLs
        url_map: dict[int, int] = {}
        existing_urls: dict[int, tuple] = {}
        new_urls = 0
        for sid, url, title, vc, tc, lvt, hidden in src.execute(
                "SELECT id, url, title, visit_count, typed_count, last_visit_time, hidden FROM urls"):
            hit = dst.execute("SELECT id FROM urls WHERE url=?", (url,)).fetchone()
            if hit:
                url_map[sid] = hit[0]
                existing_urls[hit[0]] = (title, vc, tc, lvt)
            else:
                url_map[sid] = dst.execute(
                    "INSERT INTO urls (url, title, visit_count, typed_count, last_visit_time, hidden) "
                    "VALUES (?, ?, ?, ?, ?, ?)", (url, title, vc, tc, lvt, hidden)).lastrowid
                new_urls += 1

        # Most-visited tiles (segments)
        seg_map: dict[int, int] = {}
        if db.has_table(src, "segments") and db.has_table(dst, "segments"):
            for sid, name, url_id in src.execute("SELECT id, name, url_id FROM segments"):
                hit = dst.execute("SELECT id FROM segments WHERE name=?", (name,)).fetchone()
                if hit:
                    seg_map[sid] = hit[0]
                elif url_id in url_map:
                    seg_map[sid] = dst.execute("INSERT INTO segments (name, url_id) VALUES (?, ?)",
                                               (name, url_map[url_id])).lastrowid
            if db.has_table(src, "segment_usage") and db.has_table(dst, "segment_usage"):
                for seg, slot, count in src.execute("SELECT segment_id, time_slot, visit_count FROM segment_usage"):
                    if seg in seg_map and not dst.execute(
                            "SELECT 1 FROM segment_usage WHERE segment_id=? AND time_slot=?",
                            (seg_map[seg], slot)).fetchone():
                        dst.execute("INSERT INTO segment_usage (segment_id, time_slot, visit_count) VALUES (?, ?, ?)",
                                    (seg_map[seg], slot, count))

        # Visits
        cols = db.common_columns(src, dst, "visits", drop=("id",))
        seen = set(dst.execute("SELECT url, visit_time FROM visits"))
        visit_map: dict[int, int] = {}
        new_per_url: Counter = Counter()
        resets = {"originator_cache_guid": "", "originator_visit_id": 0, "originator_from_visit": 0,
                  "originator_opener_visit": 0, "is_known_to_sync": 0, "visited_link_id": 0}
        for row in db.rows(src, "visits", ["id"] + cols, "ORDER BY id"):
            old_id = row.pop("id")
            url_id = url_map.get(row["url"])
            if url_id is None or (url_id, row["visit_time"]) in seen:
                continue
            row["url"] = url_id
            for ref in ("from_visit", "opener_visit"):
                if ref in row:
                    row[ref] = visit_map.get(row[ref], 0)
            if "segment_id" in row:
                row["segment_id"] = seg_map.get(row["segment_id"], 0)
            for k, v in resets.items():
                if k in row:
                    row[k] = v
            visit_map[old_id] = db.insert(dst, "visits", row, "INSERT")
            new_per_url[url_id] += 1

        # Counts for pages both profiles had visited
        for url_id, (title, vc, tc, lvt) in existing_urls.items():
            if new_per_url[url_id]:
                dst.execute("UPDATE urls SET visit_count = visit_count + ?, typed_count = typed_count + ?, "
                            "last_visit_time = MAX(last_visit_time, ?), "
                            "title = CASE WHEN IFNULL(title, '') = '' THEN ? ELSE title END WHERE id = ?",
                            (vc, tc, lvt, title, url_id))

        # Searches typed in the address bar
        kw_map = _keyword_map(ctx)
        if kw_map and db.has_table(src, "keyword_search_terms"):
            kcols = db.common_columns(src, dst, "keyword_search_terms")
            for row in db.rows(src, "keyword_search_terms", kcols):
                kid, uid = kw_map.get(row["keyword_id"]), url_map.get(row["url_id"])
                if kid is None or uid is None:
                    continue
                row["keyword_id"], row["url_id"] = kid, uid
                if not dst.execute("SELECT 1 FROM keyword_search_terms WHERE keyword_id=? AND url_id=? AND term=?",
                                   (kid, uid, row["term"])).fetchone():
                    db.insert(dst, "keyword_search_terms", row, "INSERT")

    visits = sum(new_per_url.values())
    shortcuts = _merge_shortcuts(ctx)
    msg = f"{_plural(visits, 'visit')} across {_plural(new_urls, 'new page')}"
    return msg + (f", {_plural(shortcuts, 'address-bar shortcut')}" if shortcuts else "")


def _merge_shortcuts(ctx: Ctx) -> int:
    """The address bar's learned shortcuts (what makes typing 'gi' jump to GitHub)."""
    try:
        src, dst = ctx.pair("Shortcuts")
    except Skip:
        return 0
    if src is None:
        return 0
    with dst:
        return db.merge_table(src, dst, "omni_box_shortcuts")


# ======================================================================================
# Open tabs
# ======================================================================================

def step_tabs(ctx: Ctx) -> str:
    sessions = ctx.src.path / "Sessions"
    if not sessions.is_dir() or not any(sessions.glob("Session_*")):
        raise Skip("no saved session found")
    ctx.tabs = snss.open_tabs(sessions)
    ctx.replace(ctx.dst.path / "Sessions", sessions)
    ctx.restore_tabs = True
    windows = len({t["window"] for t in ctx.tabs})
    if not ctx.tabs:
        return "session copied"
    return f"{_plural(len(ctx.tabs), 'tab')} in {_plural(windows, 'window')}"


# ======================================================================================
# Autofill, addresses, payment cards, custom search engines
# ======================================================================================

def step_autofill(ctx: Ctx) -> str:
    src, dst = ctx.pair("Web Data")
    if src is None:
        return "autofill data copied"
    with dst:
        entries = db.merge_table(src, dst, "autofill")
        # Addresses saved in the old Google account become plain local addresses here.
        addresses = db.merge_table(src, dst, "addresses",
                                   transform=lambda r: {**r, "record_type": 0} if "record_type" in r else r)
        db.merge_table(src, dst, "address_type_tokens")
        cards = db.merge_table(src, dst, "credit_cards")
        db.merge_table(src, dst, "local_stored_cvc")
        cards += db.merge_table(src, dst, "local_ibans")
        engines = _merge_search_engines(src, dst)
    parts = [_plural(entries, "form entry", "form entries"), _plural(addresses, "address", "addresses"),
             _plural(cards, "card")]
    if engines:
        parts.append(_plural(engines, "search engine"))
    return ", ".join(parts)


def _merge_search_engines(src, dst) -> int:
    if not (db.has_table(src, "keywords") and db.has_table(dst, "keywords")):
        return 0
    have = {(k or "").lower() for (k,) in dst.execute("SELECT keyword FROM keywords")}
    have_urls = {u for (u,) in dst.execute("SELECT url FROM keywords")}
    cols = db.common_columns(src, dst, "keywords", drop=("id",))
    conds = [f"{c} = 0" for c in ("prepopulate_id", "starter_pack_id", "created_by_policy") if c in cols]
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    added = 0
    for row in db.rows(src, "keywords", cols, where):
        if (row["keyword"] or "").lower() in have or row["url"] in have_urls:
            continue
        db.insert(dst, "keywords", row, "INSERT")
        have.add((row["keyword"] or "").lower())
        added += 1
    return added


# ======================================================================================
# Cookies (staying signed in to websites)
# ======================================================================================

# The destination stays signed in to its *own* Google account, so Google's cookies are left alone.
GOOGLE_HOSTS = re.compile(
    r"(^|\.)(google(\.com|\.co)?(\.[a-z]{2})?|youtube\.com|gmail\.com|googleusercontent\.com|"
    r"googleapis\.com|gstatic\.com|withgoogle\.com|google\.dev|blogger\.com|android\.com)$")


def _cookies_name(profile: Profile) -> str | None:
    for name in ("Network/Cookies", "Cookies"):
        if (profile.path / name).exists():
            return name
    return None


def step_cookies(ctx: Ctx) -> str:
    src_name = _cookies_name(ctx.src)
    if src_name is None:
        raise Skip("no website logins found")
    dst_name = _cookies_name(ctx.dst) or src_name
    src, dst = ctx.pair(dst_name, src_name)
    if src is None:
        return "website logins copied"
    sites: set[str] = set()

    def keep(row):
        if GOOGLE_HOSTS.search(row["host_key"].lstrip(".")):
            return None
        sites.add(row["host_key"].lstrip("."))
        return row

    with dst:
        added = db.merge_table(src, dst, "cookies", verb="INSERT OR REPLACE", transform=keep)
    return f"{_plural(added, 'cookie')} for {_plural(len(sites), 'website')} (Google sign-in left as is)"


# ======================================================================================
# Look & feel
# ======================================================================================

PREF_PATHS = (
    "custom_links",                    # New Tab page shortcuts
    "browser.theme",                   # colour theme
    "ntp.custom_background_dict2",     # New Tab page background (online images)
    "bookmark_bar",                    # show bookmarks bar
    "extensions.pinned_extensions",    # pinned toolbar icons (apply once extensions are installed)
)


def _get(d: dict, path: str):
    for part in path.split("."):
        if not isinstance(d, dict) or part not in d:
            return None
        d = d[part]
    return d


def _set(d: dict, path: str, value) -> None:
    parts = path.split(".")
    for part in parts[:-1]:
        d = d.setdefault(part, {})
    d[parts[-1]] = value


def step_appearance(ctx: Ctx) -> str:
    src_file, dst_file = ctx.src.path / "Preferences", ctx.dst.path / "Preferences"
    src = json.loads(src_file.read_text(encoding="utf-8"))
    dst = json.loads(dst_file.read_text(encoding="utf-8"))
    moved = []
    for path in PREF_PATHS:
        value = _get(src, path)
        if value is None:
            continue
        if path == "ntp.custom_background_dict2" and _get(src, "ntp.custom_background_local_to_device"):
            continue  # an image file on the old profile's disk; not portable
        _set(dst, path, value)
        moved.append(path)
    if not moved:
        raise Skip("nothing customised")
    if not ctx.dry_run:
        ctx.backup.protect(dst_file)
        dst_file.write_text(json.dumps(dst, separators=(",", ":")), encoding="utf-8")
    labels = {"custom_links": "New Tab shortcuts", "browser.theme": "theme colours",
              "ntp.custom_background_dict2": "New Tab background", "bookmark_bar": "bookmarks bar",
              "extensions.pinned_extensions": "pinned icons"}
    return ", ".join(labels[p] for p in moved)


# ======================================================================================
# Extensions
# ======================================================================================

def _extension_settings(profile: Profile) -> dict:
    merged = {}
    for name in ("Preferences", "Secure Preferences"):
        try:
            data = json.loads((profile.path / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        merged.update(_get(data, "extensions.settings") or {})
    return merged


def _extension_name(profile: Profile, ext_id: str, info: dict) -> str:
    manifest = info.get("manifest") or {}
    rel = info.get("path")
    if not manifest and rel:
        try:
            manifest = json.loads((profile.path / "Extensions" / rel / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            manifest = {}
    name = manifest.get("name") or ext_id
    if name.startswith("__MSG_") and rel:
        key = name[6:-2].lower()
        for locale in (manifest.get("default_locale") or "en", "en", "en_US"):
            try:
                msgs = json.loads((profile.path / "Extensions" / rel / "_locales" / locale / "messages.json")
                                  .read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                continue
            for k, v in msgs.items():
                if k.lower() == key and isinstance(v, dict) and v.get("message"):
                    return v["message"]
    return name


def step_extensions(ctx: Ctx) -> str:
    src, dst = _extension_settings(ctx.src), _extension_settings(ctx.dst)
    missing = []
    for ext_id, info in src.items():
        user_installed = (info.get("location") == 1 and info.get("from_webstore")
                          and not info.get("was_installed_by_default"))
        if user_installed and ext_id not in dst:
            missing.append({"id": ext_id, "name": _extension_name(ctx.src, ext_id, info),
                            "url": f"https://chromewebstore.google.com/detail/{ext_id}"})
    missing.sort(key=lambda e: e["name"].lower())
    ctx.extensions = missing
    if not missing:
        return "all extensions already installed"
    return f"{_plural(len(missing), 'extension')} ready to add from the welcome page"


# ======================================================================================

STEPS = [
    Step("bookmarks", "Bookmarks", "replaces the destination's bookmarks (they are backed up)", step_bookmarks),
    Step("passwords", "Saved passwords", "added to the destination's passwords", step_passwords),
    Step("history", "History & address-bar suggestions", "merged with the destination's history", step_history),
    Step("tabs", "Open tabs & windows", "reopened in the destination profile", step_tabs),
    Step("autofill", "Autofill, addresses, cards & search engines", "merged", step_autofill),
    Step("cookies", "Website logins (cookies)", "stay signed in to websites; Google sign-in is left alone",
         step_cookies),
    Step("appearance", "Theme & New Tab shortcuts", "copied", step_appearance),
    Step("extensions", "Extensions", "one-click install links on the welcome page", step_extensions),
]
STEP_KEYS = [s.key for s in STEPS]


def version_mismatches(src: Profile, dst: Profile) -> list[str]:
    out = []
    for name in VERSIONED_DBS:
        s, d = src.path / name, dst.path / name
        if s.exists() and d.exists() and db.meta_version(s) != db.meta_version(d):
            out.append(name)
    return out


def _locked_by_browser(e: Exception) -> bool:
    return isinstance(e, PermissionError) or getattr(e, "winerror", None) in (32, 33)  # sharing/lock violation


def run(browser: Browser, src: Profile, dst: Profile, keys: list[str] | None = None, *, dry_run: bool = False,
        backup_root: Path = DEFAULT_ROOT, log: Callable[[str], None] = print,
        on_step: Callable[[str, str, str], None] | None = None) -> Result:
    """Move the chosen items. on_step(key, status, message) reports live progress
    (status: "work", then "done", "skipped" or "error")."""
    if src.path.resolve() == dst.path.resolve():
        raise ValueError("Source and destination are the same profile.")
    keys = keys or STEP_KEYS
    backup = Backup(backup_root, browser.key, browser.user_data_dir, dst.dir_name, src.dir_name,
                    enabled=not dry_run)
    results: list[StepResult] = []
    with tempfile.TemporaryDirectory(prefix="moveon-") as tmp:
        ctx = Ctx(browser, src, dst, backup, Path(tmp), dry_run)
        try:
            for step in STEPS:
                if step.key not in keys:
                    continue
                log(f"  • {step.title}…")
                if on_step:
                    on_step(step.key, "work", "")
                try:
                    res = StepResult(step, "done", step.run(ctx))
                except Skip as e:
                    res = StepResult(step, "skipped", str(e))
                except Exception as e:  # keep going; the backup makes every step undoable
                    if dry_run and _locked_by_browser(e):
                        # Windows locks some files while the browser runs; the move closes it first.
                        res = StepResult(step, "done", f"Ready to move (counted once {browser.label} closes)")
                    else:
                        res = StepResult(step, "error", f"{type(e).__name__}: {e}")
                results.append(res)
                if on_step:
                    on_step(step.key, res.status, res.message)
                mark = {"done": "✓", "skipped": "–", "error": "✗"}[res.status]
                log(f"      {mark} {res.message}")
        finally:
            ctx.close()

    result = Result(results, None if dry_run else backup.dir, None, ctx.restore_tabs, ctx.extensions, ctx.tabs)
    if not dry_run:
        backup.save()
        from moveon.welcome import write_welcome_page
        result.welcome_page = write_welcome_page(result, browser, src, dst)
    return result
