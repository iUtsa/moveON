"""Find Chromium-based browsers and their profiles, and start or stop them."""

from __future__ import annotations

import json
import os
import platform
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

SYSTEM = platform.system()  # "Darwin", "Windows" or "Linux"

# Keeps console programs (taskkill, …) from flashing a black window when MoveON runs windowless.
NO_WINDOW = {"creationflags": 0x08000000} if SYSTEM == "Windows" else {}

# key -> (label, {system: (user data dir, app name on macOS / executable elsewhere)})
KNOWN_BROWSERS = {
    "chrome": ("Google Chrome", {
        "Darwin": ("~/Library/Application Support/Google/Chrome", "Google Chrome"),
        "Windows": ("%LOCALAPPDATA%/Google/Chrome/User Data", "chrome.exe"),
        "Linux": ("~/.config/google-chrome", "google-chrome"),
    }),
    "brave": ("Brave", {
        "Darwin": ("~/Library/Application Support/BraveSoftware/Brave-Browser", "Brave Browser"),
        "Windows": ("%LOCALAPPDATA%/BraveSoftware/Brave-Browser/User Data", "brave.exe"),
        "Linux": ("~/.config/BraveSoftware/Brave-Browser", "brave-browser"),
    }),
    "edge": ("Microsoft Edge", {
        "Darwin": ("~/Library/Application Support/Microsoft Edge", "Microsoft Edge"),
        "Windows": ("%LOCALAPPDATA%/Microsoft/Edge/User Data", "msedge.exe"),
        "Linux": ("~/.config/microsoft-edge", "microsoft-edge"),
    }),
    "chromium": ("Chromium", {
        "Darwin": ("~/Library/Application Support/Chromium", "Chromium"),
        "Windows": ("%LOCALAPPDATA%/Chromium/User Data", "chrome.exe"),
        "Linux": ("~/.config/chromium", "chromium"),
    }),
}


INTERNAL_PROFILES = {"System Profile", "Guest Profile"}


@dataclass
class Profile:
    dir_name: str  # folder name, e.g. "Default" or "Profile 2"
    path: Path
    name: str
    email: str

    @property
    def label(self) -> str:
        if self.email:
            return f"{self.name} — {self.email}"
        return f"{self.name} ({self.dir_name})"

    def size_hint(self) -> int:
        """Rough measure of how much this profile holds (used to guess the source)."""
        total = 0
        for name in ("History", "Login Data", "Bookmarks", "EncryptedBookmarks2"):
            p = self.path / name
            if p.exists():
                total += p.stat().st_size
        return total


class Browser:
    def __init__(self, key: str = "chrome", user_data_dir: str | os.PathLike | None = None):
        if key not in KNOWN_BROWSERS:
            raise ValueError(f"Unknown browser '{key}'. Choose one of: {', '.join(KNOWN_BROWSERS)}")
        self.key = key
        self.label, per_os = KNOWN_BROWSERS[key]
        default_dir, self.app = per_os.get(SYSTEM, per_os["Linux"])
        self.custom_dir = user_data_dir is not None
        raw = str(user_data_dir) if user_data_dir is not None else default_dir
        self.user_data_dir = Path(os.path.expandvars(os.path.expanduser(raw)))

    # ---------- profiles ----------

    def exists(self) -> bool:
        return (self.user_data_dir / "Local State").exists()

    def profiles(self) -> list[Profile]:
        info = {}
        try:
            state = json.loads((self.user_data_dir / "Local State").read_text(encoding="utf-8"))
            info = state.get("profile", {}).get("info_cache", {}) or {}
        except (OSError, ValueError):
            pass
        found = []
        dirs = set(info)
        if self.user_data_dir.is_dir():
            for child in self.user_data_dir.iterdir():
                if (child / "Preferences").exists():
                    dirs.add(child.name)
        for d in dirs - INTERNAL_PROFILES:
            path = self.user_data_dir / d
            if not (path / "Preferences").exists():
                continue
            meta = info.get(d, {})
            found.append(Profile(d, path, meta.get("name") or d, meta.get("user_name") or ""))
        found.sort(key=lambda p: (p.dir_name != "Default", _natural(p.dir_name)))
        return found

    def find_profile(self, query: str) -> Profile:
        q = query.strip().lower()
        profiles = self.profiles()
        for attr in ("dir_name", "email", "name"):
            matches = [p for p in profiles if getattr(p, attr).lower() == q]
            if len(matches) == 1:
                return matches[0]
            if len(matches) > 1:
                options = ", ".join(f"'{m.dir_name}'" for m in matches)
                raise LookupError(f"'{query}' matches several profiles ({options}); use the folder name instead.")
        options = "\n".join(f"  {p.dir_name:<12} {p.label}" for p in profiles)
        raise LookupError(f"No profile matches '{query}'. Profiles found:\n{options}")

    # ---------- running state ----------

    def running_pid(self) -> int | None:
        """PID of the browser using this user data dir, -1 if running but PID unknown, else None."""
        if SYSTEM == "Windows":
            # Only the browser using *this* folder counts, so MoveON's own window (a separate
            # browser instance) and other browsers are never mistaken for it.
            pid = _win_singleton_pid(self.user_data_dir)
            if pid:
                return pid
            return -1 if _win_lockfile_held(self.user_data_dir) else None
        lock = self.user_data_dir / "SingletonLock"
        try:
            target = os.readlink(lock)
        except OSError:
            return None
        try:
            pid = int(target.rsplit("-", 1)[1])
        except (IndexError, ValueError):
            return -1
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return None  # stale lock left by a crash
        except PermissionError:
            pass
        return pid

    def is_running(self) -> bool:
        return self.running_pid() is not None

    def quit(self, timeout: float = 60) -> None:
        pid = self.running_pid()
        if pid is None:
            return
        if SYSTEM == "Darwin":
            subprocess.run(["osascript", "-e", f'tell application "{self.app}" to quit'],
                           capture_output=True, timeout=30)
        elif SYSTEM == "Windows":
            # Without /F, taskkill asks the browser's windows to close, like clicking ✕.
            target = ["/PID", str(pid)] if pid > 0 else ["/IM", self.app]
            subprocess.run(["taskkill", *target], capture_output=True, timeout=30, **NO_WINDOW)
        elif pid > 0:
            os.kill(pid, signal.SIGTERM)

        deadline = time.time() + timeout
        sent_term = False
        while self.is_running():
            if time.time() > deadline:
                raise RuntimeError(f"{self.label} did not close. Please quit it yourself and try again.")
            if SYSTEM == "Darwin" and not sent_term and time.time() > deadline - timeout / 2:
                pid = self.running_pid()
                if pid and pid > 0:
                    os.kill(pid, signal.SIGTERM)  # fallback if AppleScript was not allowed
                sent_term = True
            if SYSTEM == "Windows" and not sent_term and time.time() > deadline - timeout + 15:
                # Still open: it keeps running in the background (tray) after its windows close.
                pid = self.running_pid()
                target = ["/PID", str(pid)] if pid and pid > 0 else ["/IM", self.app]
                subprocess.run(["taskkill", "/F", "/T", *target], capture_output=True, timeout=30, **NO_WINDOW)
                sent_term = True
            time.sleep(0.5)
        time.sleep(1.5)  # let the last files flush to disk

    def launch(self, profile_dir: str, urls: list[str] | tuple = (), restore: bool = False) -> None:
        args = [f"--profile-directory={profile_dir}"]
        if self.custom_dir:
            args.append(f"--user-data-dir={self.user_data_dir}")
        if restore:
            args.append("--restore-last-session")
        args += list(urls)
        if SYSTEM == "Windows":
            exe = self.executable()
            if exe:
                subprocess.Popen([exe, *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **NO_WINDOW)
            else:  # let Windows find it ("App Paths"); never through cmd, which would mangle & in URLs
                try:
                    os.startfile(self.app, arguments=subprocess.list2cmdline(args))
                except TypeError:  # Python 3.9
                    subprocess.Popen(["cmd", "/c", "start", "", self.app, *args], **NO_WINDOW)
            return
        cmd = ["open", "-na", self.app, "--args", *args] if SYSTEM == "Darwin" else [self.app, *args]
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

    def executable(self) -> str | None:
        """Full path of the browser program on Windows (per-user or machine-wide install)."""
        return _win_executable(self.key, self.app)

    def warm_up(self, profile_dirs: list[str], wait: float = 10) -> None:
        """Open each profile briefly so the browser upgrades its databases, then quit."""
        for d in profile_dirs:
            self.launch(d)
            time.sleep(2)
        time.sleep(wait)
        self.quit()


# ---------- Windows helpers ----------

def _win_singleton_pid(user_data_dir: Path) -> int | None:
    """Every Chromium browser keeps a hidden message window titled with its user data folder
    (that's how a second launch finds the first). Its owner is the browser's main process."""
    if SYSTEM != "Windows":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.FindWindowExW.restype = wintypes.HWND
        user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        hwnd = user32.FindWindowExW(wintypes.HWND(-3), None, "Chrome_MessageWindow", str(user_data_dir))
        if not hwnd:
            return None
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value or None
    except (OSError, AttributeError, ValueError):
        return None


def _win_lockfile_held(user_data_dir: Path) -> bool:
    """A running browser holds "lockfile" open without write sharing; Windows deletes it on exit."""
    lock = Path(user_data_dir) / "lockfile"
    if not lock.exists():
        return False
    try:
        with open(lock, "a"):
            return False  # left over and not in use
    except PermissionError:
        return True
    except OSError:
        return lock.exists()


# Where each browser installs itself under %LOCALAPPDATA% / %ProgramFiles% / %ProgramFiles(x86)%.
WIN_INSTALL = {"chrome": "Google/Chrome", "brave": "BraveSoftware/Brave-Browser",
               "edge": "Microsoft/Edge", "chromium": "Chromium"}


def _win_executable(key: str, exe: str) -> str | None:
    bases = [os.environ.get(v) for v in ("LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432")]
    for base in filter(None, bases):
        path = Path(base) / WIN_INSTALL.get(key, "") / "Application" / exe
        if path.is_file():
            return str(path)
    if key == "chromium":
        return None  # its exe is also named chrome.exe, so "App Paths" would point at Chrome
    try:
        import winreg
    except ImportError:
        return None
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                path = str(winreg.QueryValue(k, None)).strip('"')
            if path and Path(path).is_file():
                return path
        except OSError:
            continue
    return None


def _natural(s: str):
    return [int(t) if t.isdigit() else t for t in s.replace("Profile ", "Profile|").split("|")]
