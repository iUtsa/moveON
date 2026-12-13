"""End-to-end tests against a synthetic browser profile folder built from real Chrome schemas.

Run: python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import sqlite3
import struct
import tempfile
import unittest
from pathlib import Path

from moveon import backup as backups
from moveon import snss
from moveon.app import perform_move
from moveon.browsers import Browser
from moveon.migrate import run

SCHEMAS = Path(__file__).parent / "schemas"
VERSIONS = {"Login Data": 43, "History": 70, "Web Data": 161, "Cookies": 24, "Shortcuts": 2}


@contextlib.contextmanager
def make_db(path: Path, name: str, version: int | None = None):
    """Commits and closes on exit: sqlite3's own `with con:` only commits, and Windows can't
    delete a database that is still open."""
    con = sqlite3.connect(path)
    try:
        con.executescript((SCHEMAS / f"{name.replace(' ', '_')}.sql").read_text(encoding="utf-8"))
        con.execute("INSERT INTO meta (key, value) VALUES ('version', ?)", (str(version or VERSIONS[name]),))
        with con:
            yield con
    finally:
        con.close()


def snss_file(tabs: list[tuple[int, int, str, str]]) -> bytes:
    """Build a session file: tabs = [(window_id, tab_id, url, title)]."""
    out = bytearray(b"SNSS" + struct.pack("<i", 3))

    def cmd(cid: int, payload: bytes):
        out.extend(struct.pack("<HB", len(payload) + 1, cid) + payload)

    for i, (window, tab, url, title) in enumerate(tabs):
        cmd(0, struct.pack("<ii", window, tab))
        cmd(2, struct.pack("<ii", tab, i))
        u = url.encode()
        t = title.encode("utf-16-le")
        body = struct.pack("<ii", tab, 0) + struct.pack("<i", len(u)) + u + b"\0" * (-len(u) % 4)
        body += struct.pack("<i", len(title)) + t + b"\0" * (-len(t) % 4)
        cmd(6, struct.pack("<I", len(body)) + body)
        cmd(7, struct.pack("<ii", tab, 0))
    return bytes(out)


def build_profile(root: Path, dir_name: str, *, rich: bool) -> Path:
    p = root / dir_name
    p.mkdir(parents=True)
    with make_db(p / "Login Data", "Login Data") as con:
        if rich:
            for i, site in enumerate(["https://github.com/", "https://canvas.example.edu/", "https://bank.example/"]):
                con.execute("INSERT INTO logins (origin_url, signon_realm, username_value, password_value, "
                            "date_created, blacklisted_by_user, scheme, username_element, password_element) "
                            "VALUES (?, ?, ?, ?, 1, 0, 0, 'u', 'p')", (site, site, f"user{i}", b"v10" + bytes(16)))
            con.execute("INSERT INTO password_notes (parent_id, key, value, date_created) VALUES (1, 'note', ?, 1)",
                        (b"v10secret",))
            con.execute("INSERT INTO sync_model_metadata (id, model_metadata) VALUES (1, 'school-account')")
        else:
            con.execute("INSERT INTO logins (origin_url, signon_realm, username_value, password_value, "
                        "date_created, blacklisted_by_user, scheme, username_element, password_element) "
                        "VALUES ('https://github.com/', 'https://github.com/', 'user0', ?, 1, 0, 0, 'u', 'p')",
                        (b"v10" + bytes(16),))
    if rich:
        with make_db(p / "Login Data For Account", "Login Data") as con:
            con.execute("INSERT INTO logins (origin_url, signon_realm, username_value, password_value, "
                        "date_created, blacklisted_by_user, scheme) VALUES ('https://jira.example/', "
                        "'https://jira.example/', 'me', ?, 1, 0, 0)", (b"v10" + bytes(16),))

    with make_db(p / "History", "History") as con:
        if rich:
            con.execute("INSERT INTO urls (id, url, title, visit_count, typed_count, last_visit_time) "
                        "VALUES (1, 'https://github.com/', 'GitHub', 2, 2, 200)")
            con.execute("INSERT INTO urls (id, url, title, visit_count, typed_count, last_visit_time) "
                        "VALUES (2, 'https://canvas.example.edu/', 'Canvas', 1, 0, 300)")
            con.execute("INSERT INTO urls (id, url, title, visit_count, typed_count, last_visit_time) "
                        "VALUES (3, 'https://www.google.com/search?q=moveon', 'moveon - Search', 1, 0, 50)")
            con.execute("INSERT INTO visits (id, url, visit_time, from_visit, transition, segment_id) VALUES (1, 1, 100, 0, 1, 1)")
            con.execute("INSERT INTO visits (id, url, visit_time, from_visit, transition, segment_id) VALUES (2, 1, 200, 0, 1, 1)")
            con.execute("INSERT INTO visits (id, url, visit_time, from_visit, transition) VALUES (3, 2, 300, 2, 0)")
            con.execute("INSERT INTO visits (id, url, visit_time, from_visit, transition) VALUES (4, 3, 50, 0, 0)")
            con.execute("INSERT INTO segments (id, name, url_id) VALUES (1, 'http://github.com/', 1)")
            con.execute("INSERT INTO segment_usage (segment_id, time_slot, visit_count) VALUES (1, 1000, 2)")
            con.execute("INSERT INTO keyword_search_terms (keyword_id, url_id, term, normalized_term) "
                        "VALUES (2, 3, 'moveon', 'moveon')")
        else:
            con.execute("INSERT INTO urls (id, url, title, visit_count, typed_count, last_visit_time) "
                        "VALUES (1, 'https://news.example/', 'News', 1, 0, 10)")
            con.execute("INSERT INTO visits (id, url, visit_time, from_visit, transition) VALUES (1, 1, 10, 0, 0)")

    with make_db(p / "Shortcuts", "Shortcuts") as con:
        if rich:
            con.execute("INSERT INTO omni_box_shortcuts (id, text, url, last_access_time, number_of_hits) "
                        "VALUES ('guid-1', 'gi', 'https://github.com/', 1, 9)")

    with make_db(p / "Web Data", "Web Data") as con:
        con.execute("INSERT INTO keywords (id, short_name, keyword, favicon_url, url, prepopulate_id) "
                    "VALUES (2, 'Google', 'google.com', '', 'https://www.google.com/search?q={searchTerms}', 1)")
        if rich:
            con.execute("INSERT INTO keywords (id, short_name, keyword, favicon_url, url) "
                        "VALUES (7, 'Canvas', 'cv', '', 'https://canvas.example.edu/search?q={searchTerms}')")
            con.execute("INSERT INTO autofill (name, value, value_lower) VALUES ('email', 'me@example.com', 'me@example.com')")
            con.execute("INSERT INTO addresses (guid, record_type) VALUES ('addr-1', 1)")
            con.execute("INSERT INTO address_type_tokens (guid, type, value) VALUES ('addr-1', 3, 'Jane')")
            con.execute("INSERT INTO credit_cards (guid, name_on_card, card_number_encrypted) VALUES ('card-1', 'J', ?)",
                        (b"v10card",))

    with make_db(p / "Cookies", "Cookies") as con:
        cols = ("creation_utc, host_key, top_frame_site_key, name, value, encrypted_value, path, expires_utc, "
                "is_secure, is_httponly, last_access_utc, has_expires, is_persistent, priority, samesite, "
                "source_scheme, source_port, last_update_utc, source_type, has_cross_site_ancestor")
        hosts = [".github.com", "canvas.example.edu", ".google.com", "accounts.google.com", ".youtube.com"] \
            if rich else [".google.com"]
        for h in hosts:
            con.execute(f"INSERT INTO cookies ({cols}) VALUES (1, ?, '', 'sid', '', ?, '/', 9, 1, 1, 1, 1, 1, 1, 0, 2, 443, 1, 0, 0)",
                        (h, f"v10{dir_name}".encode()))

    bookmarks = {"checksum": "x", "version": 1, "roots": {
        "bookmark_bar": {"type": "folder", "children": [{"type": "url", "url": "https://github.com/"}] * (3 if rich else 1)},
        "other": {"type": "folder", "children": []}, "synced": {"type": "folder", "children": []}}}
    (p / "Bookmarks").write_text(json.dumps(bookmarks))
    if rich:
        (p / "EncryptedBookmarks2").write_bytes(b"v10encrypted-bookmarks")

    (p / "Sessions").mkdir()
    tabs = [(1, 10, "https://github.com/", "GitHub"), (1, 11, "https://canvas.example.edu/", "Canvas")] if rich \
        else [(1, 10, "https://news.example/", "News")]
    (p / "Sessions" / "Session_1").write_bytes(snss_file(tabs))

    prefs = {"browser": {"theme": {"user_color": 123 if rich else 0}},
             "custom_links": {"initialized": True, "list": [{"title": "Canvas", "url": "https://canvas.example.edu/"}]}
             if rich else {}, "profile": {"name": dir_name}}
    (p / "Preferences").write_text(json.dumps(prefs))
    ext = {"extensions": {"settings": {
        "aaaabbbbccccddddeeeeffffgggghhhh": {"location": 1, "from_webstore": True, "manifest": {"name": "Grammar Helper"}},
        "mhjfbmdgcfjbbpaeojofohoefgiehjai": {"location": 5, "manifest": {"name": "Chrome PDF Viewer"}},
    } if rich else {}}}
    (p / "Secure Preferences").write_text(json.dumps(ext))
    return p


def fingerprint(folder: Path) -> dict:
    return {str(f.relative_to(folder)): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in sorted(folder.rglob("*")) if f.is_file()}


class MoveONTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.udd = self.root / "Chrome"
        build_profile(self.udd, "Default", rich=True)
        build_profile(self.udd, "Profile 2", rich=False)
        (self.udd / "Local State").write_text(json.dumps({"profile": {"info_cache": {
            "Default": {"name": "School", "user_name": "student@school.edu"},
            "Profile 2": {"name": "Personal", "user_name": "me@gmail.com"}}}}))
        self.browser = Browser("chrome", self.udd)
        self.src = self.browser.find_profile("student@school.edu")
        self.dst = self.browser.find_profile("Profile 2")
        self.backups = self.root / "backups"
        self.log = []

    def tearDown(self):
        self._tmp.cleanup()

    def move(self, **kw):
        return run(self.browser, self.src, self.dst, dry_run=kw.get("dry_run", False),
                   backup_root=self.backups, log=self.log.append)

    def q(self, name: str, sql: str):
        con = sqlite3.connect(self.dst.path / name)
        try:
            return con.execute(sql).fetchall()
        finally:
            con.close()

    def test_profiles_are_found(self):
        self.assertEqual([p.dir_name for p in self.browser.profiles()], ["Default", "Profile 2"])
        self.assertEqual(self.src.label, "School — student@school.edu")
        with self.assertRaises(LookupError):
            self.browser.find_profile("nobody@nowhere")

    def test_full_move(self):
        source_before = fingerprint(self.src.path)
        result = self.move()
        status = {r.step.key: (r.status, r.message) for r in result.results}
        self.assertTrue(result.ok, status)

        # Passwords: 3 + 1 from the account store, minus the duplicate github login; note follows its login
        self.assertEqual(self.q("Login Data", "SELECT COUNT(*) FROM logins")[0][0], 4)
        self.assertEqual(self.q("Login Data", "SELECT l.origin_url FROM password_notes n JOIN logins l ON l.id = n.parent_id"),
                         [("https://github.com/",)])
        self.assertIn("3 saved passwords", status["passwords"][1])

        # History: visits remapped onto the destination's url ids, chains preserved
        rows = self.q("History", "SELECT u.url, v.visit_time, v.from_visit FROM visits v JOIN urls u ON u.id = v.url ORDER BY v.visit_time")
        self.assertEqual([r[:2] for r in rows], [("https://news.example/", 10), ("https://www.google.com/search?q=moveon", 50),
                                                 ("https://github.com/", 100), ("https://github.com/", 200),
                                                 ("https://canvas.example.edu/", 300)])
        canvas_from = rows[-1][2]
        self.assertEqual(self.q("History", f"SELECT visit_time FROM visits WHERE id = {canvas_from}"), [(200,)])
        self.assertEqual(self.q("History", "SELECT term FROM keyword_search_terms"), [("moveon",)])
        self.assertEqual(self.q("History", "SELECT name FROM segments"), [("http://github.com/",)])
        self.assertEqual(self.q("Shortcuts", "SELECT text FROM omni_box_shortcuts"), [("gi",)])

        # Cookies: websites yes, Google no (destination keeps its own Google sign-in)
        hosts = {r[0]: r[1] for r in self.q("Cookies", "SELECT host_key, encrypted_value FROM cookies")}
        self.assertEqual(set(hosts), {".github.com", "canvas.example.edu", ".google.com"})
        self.assertEqual(hosts[".google.com"], b"v10Profile 2")

        # Autofill
        self.assertEqual(self.q("Web Data", "SELECT value FROM autofill"), [("me@example.com",)])
        self.assertEqual(self.q("Web Data", "SELECT record_type FROM addresses"), [(0,)])
        self.assertEqual(self.q("Web Data", "SELECT keyword FROM keywords ORDER BY id"), [("google.com",), ("cv",)])
        self.assertEqual(len(self.q("Web Data", "SELECT * FROM credit_cards")), 1)

        # Files
        self.assertEqual((self.dst.path / "EncryptedBookmarks2").read_bytes(), b"v10encrypted-bookmarks")
        self.assertEqual(snss.open_tabs(self.dst.path / "Sessions")[1]["url"], "https://canvas.example.edu/")
        self.assertTrue(result.restore_tabs)
        prefs = json.loads((self.dst.path / "Preferences").read_text())
        self.assertEqual(prefs["browser"]["theme"]["user_color"], 123)
        self.assertEqual(prefs["profile"]["name"], "Profile 2")  # untouched
        self.assertEqual([e["name"] for e in result.extensions], ["Grammar Helper"])
        self.assertTrue(result.welcome_page.exists())

        # The source is never modified
        self.assertEqual(fingerprint(self.src.path), source_before)

    def test_running_twice_adds_nothing(self):
        self.move()
        counts = [self.q("Login Data", "SELECT COUNT(*) FROM logins"), self.q("History", "SELECT COUNT(*), SUM(visit_count) FROM visits, urls"),
                  self.q("Web Data", "SELECT COUNT(*) FROM keywords"), self.q("Cookies", "SELECT COUNT(*) FROM cookies")]
        self.move()
        self.assertEqual(counts, [self.q("Login Data", "SELECT COUNT(*) FROM logins"),
                                  self.q("History", "SELECT COUNT(*), SUM(visit_count) FROM visits, urls"),
                                  self.q("Web Data", "SELECT COUNT(*) FROM keywords"), self.q("Cookies", "SELECT COUNT(*) FROM cookies")])

    def test_undo_restores_exactly(self):
        before = fingerprint(self.dst.path)
        result = self.move()
        self.assertNotEqual(fingerprint(self.dst.path), before)
        backups.restore(result.backup_dir)
        self.assertEqual(fingerprint(self.dst.path), before)
        self.assertEqual(backups.list_backups(self.backups), [])

    def test_dry_run_changes_nothing(self):
        before = fingerprint(self.dst.path)
        result = self.move(dry_run=True)
        self.assertTrue(result.ok)
        self.assertEqual(fingerprint(self.dst.path), before)
        self.assertFalse(self.backups.exists())
        self.assertIn("3 saved passwords", {r.step.key: r.message for r in result.results}["passwords"])

    def test_version_mismatch_is_skipped_safely(self):
        con = sqlite3.connect(self.dst.path / "Web Data")
        con.execute("UPDATE meta SET value = '150' WHERE key = 'version'")
        con.commit()
        con.close()
        status = {r.step.key: r.status for r in self.move().results}
        self.assertEqual(status["autofill"], "skipped")
        self.assertEqual(status["passwords"], "done")

    def test_new_profile_without_databases(self):
        (self.dst.path / "Login Data").unlink()
        result = self.move()
        self.assertTrue(result.ok)
        self.assertEqual(self.q("Login Data", "SELECT COUNT(*) FROM logins")[0][0], 4)
        self.assertEqual(self.q("Login Data", "SELECT COUNT(*) FROM sync_model_metadata")[0][0], 0)
        backups.restore(result.backup_dir)
        self.assertFalse((self.dst.path / "Login Data").exists())

    def test_perform_move_without_browser_running(self):
        result = perform_move(self.browser, self.src, self.dst, ["bookmarks"], open_after=False,
                              backup_root=self.backups, log=self.log.append)
        self.assertEqual([r.step.key for r in result.results], ["bookmarks"])


if __name__ == "__main__":
    unittest.main()
