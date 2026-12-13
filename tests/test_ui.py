"""The desktop app's local server, driven like the window drives it."""

from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from moveon.ui import STATIC, MoveONApp, _handler
import test_moveon

ROOT = Path(__file__).resolve().parent.parent


class UITest(unittest.TestCase):
    def setUp(self):
        fixture = test_moveon.MoveONTest("test_profiles_are_found")
        fixture.setUp()
        self.fixture = fixture
        self.app = MoveONApp(fixture.backups, "chrome", user_data_dir=fixture.udd, open_after=False)
        holder = {}
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(self.app, holder))
        holder["port"] = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{holder['port']}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.fixture.tearDown()

    def call(self, path, body=None, token=None):
        req = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"X-MoveON-Token": token or self.app.token})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_requires_the_session_token(self):
        self.assertEqual(self.call("/api/state", token="guess")[0], 403)
        self.assertEqual(self.call("/api/move", {}, token="guess")[0], 403)

    def test_only_serves_its_own_files(self):
        with urllib.request.urlopen(self.base + "/") as r:
            self.assertIn(b"MoveON", r.read())
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(self.base + "/../__init__.py")

    def test_only_https_links_open(self):
        self.assertEqual(self.call("/api/open", {"url": "file:///etc/passwd"})[0], 400)

    def test_state_preview_move_and_undo(self):
        code, state = self.call("/api/state")
        self.assertEqual(code, 200)
        self.assertEqual([p["dir"] for p in state["profiles"]], ["Default", "Profile 2"])
        self.assertTrue(state["profiles"][0]["suggested"])

        code, preview = self.call("/api/preview", {"from": "Default", "to": "Profile 2"})
        self.assertEqual(code, 200)
        self.assertEqual({i["key"]: i["status"] for i in preview["items"]}["passwords"], "done")

        before = {p: p.read_bytes() for p in (self.fixture.dst.path).rglob("*") if p.is_file()}
        self.assertEqual(self.call("/api/move", {"from": "Default", "to": "Profile 2",
                                                 "keys": ["passwords", "bookmarks"]})[0], 200)
        for _ in range(100):
            job = self.call("/api/job")[1]
            if job["done"]:
                break
            time.sleep(0.05)
        self.assertTrue(job["ok"], job)
        kinds = [(e["kind"], e.get("name") or e.get("key"), e.get("status")) for e in job["events"]]
        self.assertIn(("phase", "moving", None), kinds)
        self.assertIn(("step", "passwords", "done"), kinds)
        self.assertEqual(kinds[-1], ("phase", "done", None))

        backups = self.call("/api/state")[1]["backups"]
        self.assertEqual(len(backups), 1)
        self.assertEqual(self.call("/api/undo", {"id": backups[0]["id"]})[0], 200)
        after = {p: p.read_bytes() for p in (self.fixture.dst.path).rglob("*") if p.is_file()}
        self.assertEqual(after, before)

    def test_static_icons_match_the_extension(self):
        for name in ("icons.js", "google.js"):
            self.assertEqual((STATIC / name).read_text(encoding="utf-8"), (ROOT / "extension" / "lib" / name).read_text(encoding="utf-8"), name)

    # Closing the window/tab ends MoveON; a reload doesn't.

    def bye(self, token):
        req = urllib.request.Request(self.base + "/api/bye", data=json.dumps({"token": token}).encode())
        try:
            with urllib.request.urlopen(req) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_closing_the_page_ends_moveon(self):
        self.app.bye_grace = 0.3
        self.assertEqual(self.bye("guess"), 403)
        self.assertEqual(self.bye(self.app.token), 200)
        self.assertTrue(self.app.quit.wait(3))

    def test_a_reload_does_not(self):
        self.app.bye_grace = 0.6
        self.assertEqual(self.bye(self.app.token), 200)
        time.sleep(0.1)
        self.assertEqual(self.call("/api/state")[0], 200)  # the reloaded page checks in
        self.assertFalse(self.app.quit.wait(1.2))


if __name__ == "__main__":
    unittest.main()
