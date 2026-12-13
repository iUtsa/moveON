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
            try:
                out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {self.app}", "/NH"],
                                     capture_output=True, text=True, timeout=15).stdout
            except (OSError, subprocess.SubprocessError):
                return None
            return -1 if self.app.lower() in out.lower() else None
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
            subprocess.run(["taskkill", "/IM", self.app], capture_output=True, timeout=30)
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
            time.sleep(0.5)
        time.sleep(1.5)  # let the last files flush to disk

    def launch(self, profile_dir: str, urls: list[str] | tuple = (), restore: bool = False) -> None:
        args = [f"--profile-directory={profile_dir}"]
        if self.custom_dir:
            args.append(f"--user-data-dir={self.user_data_dir}")
        if restore:
            args.append("--restore-last-session")
        args += list(urls)
        if SYSTEM == "Darwin":
            cmd = ["open", "-na", self.app, "--args", *args]
        elif SYSTEM == "Windows":
            cmd = ["cmd", "/c", "start", "", self.app, *args]
        else:
            cmd = [self.app, *args]
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=(SYSTEM != "Windows"))

    def warm_up(self, profile_dirs: list[str], wait: float = 10) -> None:
        """Open each profile briefly so the browser upgrades its databases, then quit."""
        for d in profile_dirs:
            self.launch(d)
            time.sleep(2)
        time.sleep(wait)
        self.quit()


def _natural(s: str):
    return [int(t) if t.isdigit() else t for t in s.replace("Profile ", "Profile|").split("|")]
