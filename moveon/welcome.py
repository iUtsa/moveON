"""The page that opens in the destination profile after a move."""

from __future__ import annotations

import html
from pathlib import Path

from moveon.browsers import Browser, Profile

_CSS = """
:root{--bg:#f7f7f5;--card:#fff;--ink:#1d1d1f;--muted:#6e6e73;--line:#e5e5e0;--accent:#1a73e8;--ok:#188038;--warn:#b06000}
@media (prefers-color-scheme:dark){:root{--bg:#161617;--card:#1f1f21;--ink:#f2f2f2;--muted:#a1a1a6;--line:#333336;--accent:#8ab4f8;--ok:#81c995;--warn:#fdd663}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
main{max-width:760px;margin:0 auto;padding:48px 24px 80px}
h1{font-size:30px;margin:0 0 4px;letter-spacing:-.02em}h2{font-size:17px;margin:0 0 12px}
.sub{color:var(--muted);margin:0 0 32px}
section{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px 22px;margin:0 0 16px}
ul{list-style:none;margin:0;padding:0}li{display:flex;gap:12px;align-items:baseline;padding:7px 0;border-top:1px solid var(--line)}
li:first-child{border-top:0}.mark{width:18px;flex:none;font-weight:700}.done{color:var(--ok)}.skipped{color:var(--muted)}.error{color:var(--warn)}
.what{font-weight:600;min-width:250px}.msg{color:var(--muted)}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
.btn{flex:none;margin-left:auto;border:1px solid var(--line);border-radius:8px;padding:3px 12px;font-size:13px;font-weight:600}
.tab{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
code{background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:1px 6px;font-size:13px}
details summary{cursor:pointer;color:var(--accent)}
.foot{color:var(--muted);font-size:13px}
"""


def write_welcome_page(result, browser: Browser, src: Profile, dst: Profile) -> Path:
    e = html.escape
    rows = []
    for r in result.results:
        mark = {"done": "✓", "skipped": "–", "error": "!"}[r.status]
        rows.append(f'<li><span class="mark {r.status}">{mark}</span><span class="what">{e(r.step.title)}</span>'
                    f'<span class="msg">{e(r.message)}</span></li>')

    ext_html = ""
    if result.extensions:
        items = "".join(
            f'<li><span class="what">{e(x["name"])}</span>'
            f'<a class="btn" href="{e(x["url"])}" target="_blank" rel="noopener">Add to {e(browser.label)}</a></li>'
            for x in result.extensions)
        ext_html = (f'<section><h2>Add your extensions</h2><p class="msg">Extensions have to be installed by you. '
                    f'Click each one, then <b>Add to {e(browser.label)}</b>.</p><ul>{items}</ul></section>')

    tabs_html = ""
    if result.tabs:
        items = "".join(f'<li class="tab"><a href="{e(t["url"])}" target="_blank" rel="noopener">{e(t["title"])}</a></li>'
                        for t in result.tabs)
        tabs_html = (f'<section><details><summary>Your {len(result.tabs)} tabs from {e(src.label)} '
                     f'(in case any did not reopen)</summary><ul style="margin-top:10px">{items}</ul></details></section>')

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Welcome home — MoveON</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>{_CSS}</style></head>
<body><main>
<h1>Welcome home.</h1>
<p class="sub">MoveON moved your things from <b>{e(src.label)}</b> into <b>{e(dst.label)}</b>.</p>
<section><h2>What moved</h2><ul>{''.join(rows)}</ul></section>
{ext_html}
{tabs_html}
<section class="foot"><h2>Changed your mind?</h2>
Everything this profile had before is saved in <code>{e(str(result.backup_dir))}</code>.
To put it back, open MoveON and choose <b>Undo my last move</b>, or run <code>python3 -m moveon undo</code>.</section>
</main></body></html>"""
    path = Path(result.backup_dir) / "welcome.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8")
    return path
