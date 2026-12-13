"""Read the open tabs out of Chromium's session files (Sessions/Session_*, SNSS format).

Used only to show a list of the moved tabs on the welcome page, as a fallback in case
the browser does not restore them. Best effort: unknown commands are skipped.
"""

from __future__ import annotations

import struct
from pathlib import Path

SET_TAB_WINDOW = 0
SET_TAB_INDEX_IN_WINDOW = 2
TAB_NAVIGATION_PRUNED_FROM_BACK = 5
UPDATE_TAB_NAVIGATION = 6
SET_SELECTED_NAVIGATION_INDEX = 7
TAB_CLOSED = 16
WINDOW_CLOSED = 17


def _align4(n: int) -> int:
    return (n + 3) & ~3


def _parse_navigation(payload: bytes):
    """Pickle: uint32 size | int32 tab_id | int32 index | string url | string16 title | ..."""
    tab_id, index, url_len = struct.unpack_from("<iii", payload, 4)
    pos = 16
    url = payload[pos:pos + url_len].decode("utf-8", "replace")
    pos += _align4(url_len)
    title = ""
    if pos + 4 <= len(payload):
        (title_len,) = struct.unpack_from("<i", payload, pos)
        pos += 4
        if 0 <= title_len and pos + title_len * 2 <= len(payload):
            title = payload[pos:pos + title_len * 2].decode("utf-16-le", "replace")
    return tab_id, index, url, title


def read_tabs(path: Path) -> list[dict]:
    """Return the tabs open in one session file: [{"url", "title", "window"}], in window order."""
    data = Path(path).read_bytes()
    if data[:4] != b"SNSS":
        return []
    pos = 8
    navs: dict[int, dict[int, tuple[str, str]]] = {}
    selected: dict[int, int] = {}
    tab_window: dict[int, int] = {}
    tab_index: dict[int, int] = {}
    closed_tabs: set[int] = set()
    closed_windows: set[int] = set()

    while pos + 2 <= len(data):
        (size,) = struct.unpack_from("<H", data, pos)
        pos += 2
        if size == 0 or pos + size > len(data):
            break
        cid, payload = data[pos], data[pos + 1:pos + size]
        pos += size
        try:
            if cid == UPDATE_TAB_NAVIGATION:
                tab_id, index, url, title = _parse_navigation(payload)
                navs.setdefault(tab_id, {})[index] = (url, title)
                closed_tabs.discard(tab_id)
            elif cid == SET_SELECTED_NAVIGATION_INDEX:
                tab_id, index = struct.unpack_from("<ii", payload)
                selected[tab_id] = index
            elif cid == SET_TAB_WINDOW:
                window_id, tab_id = struct.unpack_from("<ii", payload)
                tab_window[tab_id] = window_id
            elif cid == SET_TAB_INDEX_IN_WINDOW:
                tab_id, index = struct.unpack_from("<ii", payload)
                tab_index[tab_id] = index
            elif cid == TAB_NAVIGATION_PRUNED_FROM_BACK:
                tab_id, count = struct.unpack_from("<ii", payload)
                if tab_id in navs:
                    navs[tab_id] = {i: v for i, v in navs[tab_id].items() if i < count}
            elif cid == TAB_CLOSED:
                (tab_id,) = struct.unpack_from("<i", payload)
                closed_tabs.add(tab_id)
            elif cid == WINDOW_CLOSED:
                (window_id,) = struct.unpack_from("<i", payload)
                closed_windows.add(window_id)
        except struct.error:
            continue

    window_order: dict[int, int] = {}
    for tab_id in tab_window:
        window_order.setdefault(tab_window[tab_id], len(window_order))

    tabs = []
    for tab_id, entries in navs.items():
        if tab_id in closed_tabs or not entries:
            continue
        window = tab_window.get(tab_id, -1)
        if window in closed_windows:
            continue
        idx = selected.get(tab_id, max(entries))
        url, title = entries.get(idx) or entries[max(entries)]
        if not url or url.startswith(("chrome://newtab", "chrome-search://", "about:blank")):
            continue
        tabs.append({"url": url, "title": title or url, "window": window,
                     "_order": (window_order.get(window, 99), tab_index.get(tab_id, 0))})
    tabs.sort(key=lambda t: t.pop("_order"))
    return tabs


def latest_session_file(sessions_dir: Path) -> Path | None:
    files = sorted(Path(sessions_dir).glob("Session_*"), key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None


def open_tabs(sessions_dir: Path) -> list[dict]:
    f = latest_session_file(sessions_dir)
    if f is None:
        return []
    try:
        return read_tabs(f)
    except (OSError, struct.error):
        return []
