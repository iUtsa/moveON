"""Windows behaviour, simulated (these run on any OS)."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from moveon import browsers, migrate
from moveon.browsers import Browser
from moveon.ui import app_window_command
import test_moveon


class WindowsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        patcher = mock.patch.object(browsers, "SYSTEM", "Windows")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_finds_the_browser_program(self):
        exe = self.root / "Google" / "Chrome" / "Application" / "chrome.exe"
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b"")
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.root), "PROGRAMFILES": "", "PROGRAMFILES(X86)": ""}):
            self.assertEqual(Browser("chrome").executable(), str(exe))
            self.assertIsNone(Browser("chromium").executable())  # never mistaken for Chrome's chrome.exe

    def test_launch_passes_links_untouched(self):
        url = "https://takeout.google.com/transfer?hl=en&x=1"
        with mock.patch.object(Browser, "executable", return_value=r"C:\Chrome\chrome.exe"), \
             mock.patch.object(browsers.subprocess, "Popen") as popen:
            Browser("chrome", self.root).launch("Profile 1", [url])
        cmd = popen.call_args[0][0]
        self.assertEqual(cmd[0], r"C:\Chrome\chrome.exe")  # started directly, never through cmd.exe
        self.assertIn("--profile-directory=Profile 1", cmd)
        self.assertIn(url, cmd)

    def test_running_means_this_folder_only(self):
        b = Browser("chrome", self.root)
        with mock.patch.object(browsers, "_win_singleton_pid", return_value=None):
            self.assertIsNone(b.running_pid())
            (self.root / "lockfile").write_text("")
            self.assertIsNone(b.running_pid())  # left over, not held
            with mock.patch("builtins.open", side_effect=PermissionError):
                self.assertEqual(b.running_pid(), -1)
        with mock.patch.object(browsers, "_win_singleton_pid", return_value=4242):
            self.assertEqual(b.running_pid(), 4242)

    def test_quit_closes_only_that_browser(self):
        b = Browser("edge", self.root)
        pids = iter([4242, 4242, None])
        with mock.patch.object(Browser, "running_pid", side_effect=lambda: next(pids, None)), \
             mock.patch.object(browsers.subprocess, "run") as run, mock.patch.object(browsers.time, "sleep"):
            b.quit()
        cmd = run.call_args_list[0][0][0]
        self.assertEqual(cmd, ["taskkill", "/PID", "4242"])  # not "/IM msedge.exe": MoveON's window is Edge too

    def test_quit_with_unknown_pid_spares_moveons_window(self):
        b = Browser("edge")  # the standard folder, as when moving real Edge profiles
        moveon_window = Path(os.environ.get("LOCALAPPDATA", "C:/x")) / "MoveON" / "Window"
        procs = [
            (100, r'"C:\Edge\msedge.exe" --profile-directory=Default'),                      # the browser to close
            (101, r'"C:\Edge\msedge.exe" --type=renderer --user-data-dir="C:\elsewhere"'),   # a helper
            (200, rf'"C:\Edge\msedge.exe" --app=http://127.0.0.1:1/ --user-data-dir={moveon_window}'),  # MoveON
        ]
        self.assertEqual(browsers.pick_main_pids(procs, b.user_data_dir, custom_dir=False), [100])
        self.assertEqual(browsers.pick_main_pids(procs, moveon_window, custom_dir=True), [200])
        with mock.patch.object(browsers, "_win_main_pids", return_value=[100]):
            self.assertEqual(b._win_targets(-1), ["/PID", "100"])
        with mock.patch.object(browsers, "_win_main_pids", return_value=None):
            self.assertEqual(b._win_targets(-1), ["/IM", "msedge.exe"])  # last resort only

    def test_app_window_is_its_own_browser_instance(self):
        cmd = app_window_command("msedge.exe", "http://127.0.0.1:5000/#t=x", Path("W"), screen=(1366, 768))
        self.assertIn("--app=http://127.0.0.1:5000/#t=x", cmd)
        self.assertIn(f"--user-data-dir={Path('W')}", cmd)
        self.assertIn("--window-size=1040,688", cmd)  # fits a small laptop screen

    def test_preview_while_browser_has_files_locked(self):
        fixture = test_moveon.MoveONTest("test_profiles_are_found")
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        b = Browser("chrome", fixture.udd)
        src, dst = b.find_profile("Default"), b.find_profile("Profile 2")
        cookies = next(s for s in migrate.STEPS if s.key == "cookies")

        def locked(_ctx):
            raise PermissionError(13, "The process cannot access the file")
        with mock.patch.object(cookies, "run", locked):
            result = migrate.run(b, src, dst, ["cookies"], dry_run=True, backup_root=fixture.backups, log=lambda _m: None)
        self.assertEqual(result.results[0].status, "done")
        self.assertIn("once Google Chrome closes", result.results[0].message)


if __name__ == "__main__":
    unittest.main()
