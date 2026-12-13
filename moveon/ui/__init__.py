"""MoveON's desktop app: a small local web app, shown in a native window on macOS and in an
Edge app window (no tabs, no address bar) on Windows.

The page talks to this process over 127.0.0.1 only, with a random per-session token, so
no other website or program can drive it.
"""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from moveon import __version__
from moveon import backup as backups
from moveon.app import perform_move, perform_undo
from moveon.browsers import KNOWN_BROWSERS, NO_WINDOW, SYSTEM, Browser, Profile
from moveon.migrate import STEPS, run

HERE = Path(__file__).parent
STATIC = HERE / "static"
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".png": "image/png", ".svg": "image/svg+xml"}
COLORS = ["#5b5bf7", "#ff7a59", "#13a46f", "#a35cf0", "#e0457b", "#0ea5e9", "#f59e0b"]


def _color(seed: str) -> str:
    return COLORS[sum(map(ord, seed)) % len(COLORS)]


def _profile_json(p: Profile, suggested: bool = False) -> dict:
    return {"dir": p.dir_name, "name": p.name, "email": p.email, "label": p.label,
            "initial": (p.name or p.email or "?")[0].upper(), "color": _color(p.email or p.dir_name),
            "suggested": suggested}


class Job:
    def __init__(self):
        self.events: list[dict] = []
        self.done = False
        self.ok = False
        self.error = ""
        self.result: dict = {}
        self.thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def emit(self, kind: str, **data) -> None:
        with self._lock:
            self.events.append({"kind": kind, "t": time.time(), **data})

    def snapshot(self) -> dict:
        with self._lock:
            return {"events": list(self.events), "done": self.done, "ok": self.ok,
                    "error": self.error, "result": self.result}


class MoveONApp:
    def __init__(self, backup_root: Path = backups.DEFAULT_ROOT, default_browser: str = "chrome",
                 user_data_dir: Path | None = None, open_after: bool = True):
        self.user_data_dir = user_data_dir  # tests point this at a synthetic profile folder
        self.open_after = open_after
        self.token = secrets.token_urlsafe(24)
        self.backup_root = Path(backup_root)
        self.default_browser = default_browser
        self.job: Job | None = None
        self.quit = threading.Event()
        self.window: subprocess.Popen | None = None
        self.last_seen = time.time()
        self.bye_grace = 3.0  # seconds a reload has to come back before "page closed" ends MoveON

    # ----- data -----

    def browser(self, key: str | None) -> Browser:
        return Browser(key if key in KNOWN_BROWSERS else self.default_browser, self.user_data_dir)

    def state(self, key: str | None) -> dict:
        installed = [{"key": k, "label": KNOWN_BROWSERS[k][0]} for k in KNOWN_BROWSERS
                     if (self.user_data_dir is None or k == self.default_browser) and self.browser(k).exists()]
        browser = self.browser(key or (installed[0]["key"] if installed and not self.browser(None).exists()
                                       else self.default_browser))
        profiles = browser.profiles() if browser.exists() else []
        richest = max(profiles, key=lambda p: p.size_hint()).dir_name if profiles else None
        labels = {p.dir_name: p.label for p in profiles}
        pending = [{"id": d.name, "created": m["created"], "profile_dir": m["profile_dir"],
                    "profile_label": labels.get(m["profile_dir"], m["profile_dir"]),
                    "from_label": labels.get(m.get("from_profile_dir", ""), m.get("from_profile_dir", ""))}
                   for d, m in backups.list_backups(self.backup_root)
                   if m.get("user_data_dir") == str(browser.user_data_dir)]
        return {
            "version": __version__, "platform": SYSTEM,
            "browsers": installed, "browser": browser.key, "browserLabel": browser.label,
            "found": browser.exists(),
            "profiles": [_profile_json(p, p.dir_name == richest) for p in profiles],
            "backups": pending,
            "steps": [{"key": s.key, "title": s.title, "detail": s.detail} for s in STEPS],
            "running": browser.is_running(),
        }

    def preview(self, body: dict) -> dict:
        browser = self.browser(body.get("browser"))
        src, dst = browser.find_profile(body["from"]), browser.find_profile(body["to"])
        result = run(browser, src, dst, dry_run=True, backup_root=self.backup_root, log=lambda _m: None)
        return {"items": [{"key": r.step.key, "title": r.step.title, "status": r.status, "message": r.message}
                          for r in result.results],
                "extensions": len(result.extensions), "running": browser.is_running()}

    def start_move(self, body: dict) -> dict:
        if self.job and not self.job.done:
            raise RuntimeError("A move is already running.")
        browser = self.browser(body.get("browser"))
        src, dst = browser.find_profile(body["from"]), browser.find_profile(body["to"])
        keys = [k for k in body.get("keys", []) if k in {s.key for s in STEPS}]
        job = self.job = Job()

        def work():
            try:
                result = perform_move(browser, src, dst, keys, backup_root=self.backup_root, open_after=self.open_after,
                                      log=lambda _m: None, on_event=job.emit)
                job.result = {
                    "items": [{"key": r.step.key, "title": r.step.title, "status": r.status, "message": r.message}
                              for r in result.results],
                    "extensions": result.extensions, "tabs": len(result.tabs),
                    "backup": result.backup_dir.name if result.backup_dir else "",
                }
                job.ok = result.ok
            except Exception as e:  # shown in the window
                job.error = str(e) or type(e).__name__
            finally:
                job.done = True

        job.thread = threading.Thread(target=work, name="moveon-move", daemon=False)
        job.thread.start()
        return {"started": True}

    def undo(self, body: dict) -> dict:
        browser = self.browser(body.get("browser"))
        target = self.backup_root / Path(body["id"]).name  # a folder name, never a path
        if not (target / "manifest.json").exists():
            raise LookupError("That backup no longer exists.")
        manifest = perform_undo(browser, target, open_after=self.open_after, log=lambda _m: None)
        return {"profile_dir": manifest["profile_dir"]}

    def open_link(self, body: dict) -> dict:
        url = str(body.get("url", ""))
        if not url.startswith("https://"):
            raise ValueError("Only https links can be opened.")
        profile = body.get("profile")
        if profile:
            browser = self.browser(body.get("browser"))
            browser.launch(browser.find_profile(profile).dir_name, [url])
        else:
            webbrowser.open(url)
        return {"opened": True}

    def reveal_backup(self, body: dict) -> dict:
        target = self.backup_root / Path(str(body.get("id", ""))).name
        path = target if target.exists() else self.backup_root
        if SYSTEM == "Darwin":
            subprocess.run(["open", str(path)])
        elif SYSTEM == "Windows":
            subprocess.run(["explorer", str(path)])
        else:
            subprocess.run(["xdg-open", str(path)])
        return {"opened": True}

    def goodbye(self) -> dict:
        """The page went away. If it doesn't come back (a reload would), MoveON is done."""
        said = time.time()

        def check():
            time.sleep(self.bye_grace)
            if self.last_seen <= said:
                self.quit.set()
        threading.Thread(target=check, daemon=True).start()
        return {"bye": True}

    def stop(self) -> dict:
        self.quit.set()
        if self.window and self.window.poll() is None:
            self.window.terminate()
        return {"bye": True}


def _handler(app: MoveONApp, port_holder: dict):
    class Handler(BaseHTTPRequestHandler):
        server_version = "MoveON"

        def log_message(self, *_args):
            pass

        def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, data) -> None:
            self._send(code, json.dumps(data).encode())

        def _trusted(self) -> bool:
            host_ok = self.headers.get("Host") == f"127.0.0.1:{port_holder['port']}"  # no DNS rebinding
            return host_ok and secrets.compare_digest(self.headers.get("X-MoveON-Token", ""), app.token)

        def do_GET(self):
            url = urlparse(self.path)
            if url.path.startswith("/api/"):
                if not self._trusted():
                    return self._json(403, {"error": "forbidden"})
                app.last_seen = time.time()
                q = parse_qs(url.query)
                try:
                    if url.path == "/api/state":
                        return self._json(200, app.state((q.get("browser") or [None])[0]))
                    if url.path == "/api/job":
                        return self._json(200, app.job.snapshot() if app.job else {"events": [], "done": False})
                except Exception as e:
                    return self._json(400, {"error": str(e)})
                return self._json(404, {"error": "not found"})
            name = "index.html" if url.path in ("", "/") else url.path.lstrip("/")
            path = (STATIC / name).resolve()
            if STATIC.resolve() not in path.parents or not path.is_file():
                return self._send(404, b"not found", "text/plain")
            return self._send(200, path.read_bytes(), TYPES.get(path.suffix, "application/octet-stream"))

        def do_POST(self):
            path = urlparse(self.path).path
            try:
                length = min(int(self.headers.get("Content-Length") or 0), 1_000_000)
                body = json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, OSError):
                return self._json(400, {"error": "bad request"})
            if path == "/api/bye":  # sent by navigator.sendBeacon, which can't add headers
                host_ok = self.headers.get("Host") == f"127.0.0.1:{port_holder['port']}"
                if not (host_ok and isinstance(body, dict)
                        and secrets.compare_digest(str(body.get("token", "")), app.token)):
                    return self._json(403, {"error": "forbidden"})
                return self._json(200, app.goodbye())
            if not self._trusted():
                return self._json(403, {"error": "forbidden"})
            app.last_seen = time.time()
            try:
                routes = {"/api/preview": app.preview, "/api/move": app.start_move, "/api/undo": app.undo,
                          "/api/open": app.open_link, "/api/reveal": app.reveal_backup,
                          "/api/quit": lambda _b: app.stop()}
                fn = routes.get(path)
                if not fn:
                    return self._json(404, {"error": "not found"})
                return self._json(200, fn(body))
            except Exception as e:
                return self._json(400, {"error": str(e)})

    return Handler


def _dark_mode() -> bool:
    if SYSTEM != "Darwin":
        return False
    out = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"], capture_output=True, text=True)
    return "Dark" in out.stdout


def serve(backup_root: Path = backups.DEFAULT_ROOT, browser: str = "chrome", window: bool = True) -> int:
    """Start the local app, show it, and block until the window is closed."""
    app = MoveONApp(backup_root, browser)
    port_holder = {}
    server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(app, port_holder))
    port_holder["port"] = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port_holder['port']}/#t={app.token}"

    shown = False
    if window and SYSTEM == "Darwin":
        bg = "#0e0e13" if _dark_mode() else "#f7f6f3"
        started = time.time()
        app.window = subprocess.Popen(["osascript", "-l", "JavaScript", str(HERE / "window.js"), url, bg,
                                       "1040", "760", str(STATIC / "icon.png")],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        code = app.window.wait()
        shown = code == 0 or time.time() - started > 5
        if not shown:
            # No native window available: Safari is on every Mac and is never the browser being moved.
            subprocess.run(["open", "-a", "Safari", url])
    elif not (window and SYSTEM == "Windows" and _app_window(app, url)):
        webbrowser.open(url)
    if not shown:
        print(f"MoveON is open: {url}\nClose its window to finish, or press Ctrl+C here.")
        try:
            while not app.quit.wait(0.5):
                pass
        except KeyboardInterrupt:
            pass

    if app.job and app.job.thread and app.job.thread.is_alive():
        print("Finishing the move before closing…", file=sys.stderr)
        app.job.thread.join()  # never leave a profile half-written
    server.shutdown()
    return 0


def app_window_command(exe: str, url: str, data_dir: Path, screen: tuple[int, int] | None = None) -> list[str]:
    """Command that shows MoveON as an app window in a Chromium browser, in its own profile folder:
    a separate browser instance that moving any profile never closes, and that sees none of your data."""
    w, h = 1040, 760
    if screen:
        w, h = min(w, screen[0] - 40), min(h, screen[1] - 80)
    cmd = [exe, f"--app={url}", f"--user-data-dir={data_dir}", f"--window-size={w},{h}",
           "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-sync"]
    if screen:
        cmd.append(f"--window-position={max(0, (screen[0] - w) // 2)},{max(0, (screen[1] - h) // 2 - 20)}")
    return cmd


def _screen_size() -> tuple[int, int] | None:
    try:
        import ctypes
        m = ctypes.windll.user32.GetSystemMetrics
        return (m(0), m(1)) if m(0) and m(1) else None
    except (OSError, AttributeError):
        return None


def _app_window(app: MoveONApp, url: str) -> bool:
    """Windows: open the app window with Edge (on every Windows 10/11 PC), else Chrome or Brave."""
    exe = next(filter(None, (Browser(k).executable() for k in ("edge", "chrome", "brave"))), None)
    if not exe:
        return False
    data_dir = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "MoveON" / "Window"
    started = time.time()
    try:
        app.window = subprocess.Popen(app_window_command(exe, url, data_dir, _screen_size()),
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **NO_WINDOW)
    except OSError:
        return False

    def watch(proc: subprocess.Popen):
        proc.wait()
        if time.time() - started > 8:  # it was open and has been closed (a quick exit = handed to another window)
            app.quit.set()
    threading.Thread(target=watch, args=(app.window,), daemon=True).start()
    return True
