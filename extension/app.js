import { ITEMS, ITEM, permissionsFor, plural, browserInfo } from "./lib/items.js";
import { PACKERS } from "./lib/pack.js";
import { UNPACKERS } from "./lib/unpack.js";
import { makeCode, seal, unseal, formatCode, normalizeCode, WrongCodeError } from "./lib/crypto.js";
import { ICONS } from "./lib/icons.js";
import { GOOGLE_STEPS, GOOGLE_NOTE } from "./lib/google.js";

// Opened as a plain web page (e.g. for screenshots), MoveON runs a harmless demo with sample data.
const api = globalThis.chrome;
const DEMO = !api?.runtime?.id;
const BROWSER = browserInfo();
const REPO = "https://github.com/iUtsa/moveON";
const $app = document.getElementById("app");

const supportsReadingList = () => {
  const v = Number((navigator.userAgentData?.brands ?? []).find((b) => b.brand === "Chromium")?.version ?? 0);
  return BROWSER.name === "Chrome" && v >= 120;
};
const AVAILABLE = ITEMS.filter((i) => i.key !== "readingList" || DEMO || supportsReadingList());

const state = {
  screen: "home",
  selected: new Set(AVAILABLE.map((i) => i.key)),
  progress: {},     // key -> { status: wait|work|done|error, msg }
  code: "",
  file: null,       // { name, text }
  fileUrl: "",
  fileName: "",
  pack: null,       // the opened pack
  results: {},      // unpack results
  error: "",
  busy: false,
};

// ======================================================================================
// helpers
// ======================================================================================

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const icon = (name) => ICONS[name] ?? "";

function go(screen, patch = {}) {
  Object.assign(state, patch, { screen });
  render();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

let toastTimer;
function toast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 2400);
}

async function copy(text, msg = "Copied") {
  try { await navigator.clipboard.writeText(text); toast(msg); return true; } catch { return false; }
}

function openTab(url) {
  if (!DEMO && api.tabs?.create) api.tabs.create({ url, active: true });
  else window.open(url, "_blank", "noopener");
}

function steps(list, current) {
  return `<div class="steps">${list.map((s, i) =>
    `${i ? "<i></i>" : ""}<span class="${i < current ? "did" : i === current ? "on" : ""}">${i < current ? "✓ " : ""}${esc(s)}</span>`).join("")}</div>`;
}

function codeHTML(code) {
  return code.split("-").map(esc).join('<span class="dash">-</span>');
}

function today() {
  return new Date().toISOString().slice(0, 10);
}

// ======================================================================================
// screens
// ======================================================================================

const SCREENS = {
  home: () => `
    <section class="screen">
      <h1>Make any profile feel<br>like <span class="grad">home</span>.</h1>
      <p class="lead">Pack up the browser profile that has everything, then move in anywhere: another profile,
        another computer, even another browser.</p>
      <div class="choices">
        <button class="choice" data-action="startPack">
          <div class="badge">${icon("box")}</div>
          <h2>Pack up this profile</h2>
          <p>Start here, in the profile that has all your stuff.</p>
          <span class="go">Pack up ${icon("arrow")}</span>
        </button>
        <button class="choice alt" data-action="startUnpack">
          <div class="badge">${icon("home")}</div>
          <h2>Move in here</h2>
          <p>Use this in your new profile, with your <code>.moveon</code> file.</p>
          <span class="go">Move in ${icon("arrow")}</span>
        </button>
      </div>
      <div class="how">
        <div><span class="n">1</span><b>Pack</b><span>Choose what comes along. You get a file and a code.</span></div>
        <div><span class="n">2</span><b>Switch</b><span>Open your new profile and install MoveON there too.</span></div>
        <div><span class="n">3</span><b>Move in</b><span>Pick the file, type the code. Welcome home.</span></div>
      </div>
      <div class="trust">
        <span>${icon("shield")} Stays on your computer</span>
        <span>${icon("lock")} Locked with a one-time code</span>
        <span>${icon("check")} Merges, never deletes</span>
        <span>${icon("github")} <a href="${REPO}" target="_blank" rel="noopener">Open source</a></span>
      </div>
    </section>`,

  // ---------------- pack ----------------

  packChoose: () => `
    <section class="screen">
      ${steps(["Choose", "Pack", "Move in"], 0)}
      <h1 class="small">What should come along?</h1>
      <p class="lead">Everything is selected. ${esc(BROWSER.name)} will ask you to allow MoveON to read what you choose.</p>
      <div class="grid">${AVAILABLE.map((i) => itemToggle(i)).join("")}</div>
      <div class="note"><div class="tile">${icon("lock")}</div><div>
        <b>Passwords</b> are locked away from every extension (that's a good thing).
        After packing, MoveON shows you the two clicks that move them.</div></div>
      <div class="bar">
        <button class="btn ghost" data-action="home">${icon("back")} Back</button>
        <button class="btn primary" data-action="pack" ${state.selected.size ? "" : "disabled"}>
          Pack ${plural(state.selected.size, "item")} ${icon("arrow")}</button>
      </div>
    </section>`,

  packing: () => `
    <section class="screen">
      ${steps(["Choose", "Pack", "Move in"], 1)}
      <h1 class="small">Packing up…</h1>
      <p class="lead">This takes a few seconds. Keep this tab open.</p>
      ${progressList()}
    </section>`,

  packed: () => `
    <section class="screen">
      ${steps(["Choose", "Pack", "Move in"], 2)}
      <div class="hero-check" style="margin-top:22px">${icon("check")}</div>
      <h1 class="small">Packed. Here's your code.</h1>
      <p class="lead">You'll type it in your new profile to open the file. Nobody can open it without this code.</p>
      <div class="codebox">
        <div><div class="eyebrow">Your one-time code</div><div class="code">${codeHTML(state.code)}</div>
          <div class="sub">Saved as <b>${esc(state.fileName)}</b> in your Downloads.</div></div>
        <div style="display:flex;gap:10px;flex-wrap:wrap">
          <button class="btn soft" data-action="saveAgain">${icon("download")} Save file again</button>
          <button class="btn primary" data-action="copyCode">${icon("copy")} Copy code</button>
        </div>
      </div>
      <div class="cards">
        <div class="card">
          <h2>Now, in your new profile</h2>
          <ol>
            <li>Switch to the new profile (or computer).</li>
            <li>Install <b>MoveON</b> there. <a href="${REPO}#-install" target="_blank" rel="noopener">How?</a></li>
            <li>Click MoveON → <b>Move in here</b>, pick the file, type the code.</li>
          </ol>
        </div>
        <div class="card">
          <h2>${icon("key")} Your passwords</h2>
          <ol>
            <li>Open ${esc(BROWSER.name)}'s Password Manager → <b>Export passwords</b>.</li>
            <li>In the new profile: Password Manager → <b>Import passwords</b>, pick that file.</li>
            <li><b>Delete the exported file</b> afterwards; it isn't encrypted.</li>
          </ol>
          <button class="btn soft sm" data-action="openPasswords">Open Password Manager ${icon("external")}</button>
        </div>
      </div>
      ${state.selected.has("cookies") ? `<div class="warnline">${icon("alert")}<div>
        Your pack includes website logins. Keep the file and the code apart, and delete the file once you've moved in.</div></div>` : ""}
      ${progressList(true)}
    </section>`,

  // ---------------- unpack ----------------

  unpackOpen: () => `
    <section class="screen">
      ${steps(["Open", "Choose", "Move in"], 0)}
      <h1 class="small">Let's move you in.</h1>
      <p class="lead">Pick the <code>.moveon</code> file you packed, then type its code.</p>
      <label class="drop ${state.file ? "has" : ""}" id="drop">
        <input type="file" id="file" accept=".moveon,application/json">
        <div class="tile">${icon(state.file ? "check" : "upload")}</div>
        <b>${state.file ? esc(state.file.name) : "Drop your .moveon file here"}</b>
        <span>${state.file ? "Click to choose a different file" : "or click to choose it (usually in Downloads)"}</span>
      </label>
      <div class="codefield">
        <label for="code">One-time code</label>
        <input id="code" autocomplete="off" spellcheck="false" placeholder="XXXX-XXXX-XXXX-XXXX" maxlength="19" value="${esc(state.code)}">
        <div class="err" id="err">${esc(state.error)}</div>
      </div>
      <div class="bar">
        <button class="btn ghost" data-action="home">${icon("back")} Back</button>
        <button class="btn primary" data-action="open" id="openBtn" ${canOpen() ? "" : "disabled"}>
          ${state.busy ? '<span class="spin"></span> Opening…' : `Open ${icon("arrow")}`}</button>
      </div>
    </section>`,

  unpackChoose: () => {
    const items = AVAILABLE.filter((i) => state.pack.items[i.key]);
    return `
    <section class="screen">
      ${steps(["Open", "Choose", "Move in"], 1)}
      <h1 class="small">Here's what's inside.</h1>
      <p class="lead">Everything merges with what's already here. Nothing in this profile gets deleted.</p>
      <div class="meta">
        <span class="chip">${icon("box")} Packed ${esc(new Date(state.pack.created).toLocaleString())}</span>
        <span class="chip">from ${esc(state.pack.browser)}</span>
      </div>
      <div class="grid">${items.map((i) => itemToggle(i, packCount(i.key))).join("")}</div>
      <div class="bar">
        <button class="btn ghost" data-action="startUnpack">${icon("back")} Back</button>
        <button class="btn primary" data-action="unpack" ${state.selected.size ? "" : "disabled"}>
          Move in ${icon("arrow")}</button>
      </div>
    </section>`;
  },

  unpacking: () => `
    <section class="screen">
      ${steps(["Open", "Choose", "Move in"], 2)}
      <h1 class="small">Moving in…</h1>
      <p class="lead">Windows may open in the background with your tabs. That's MoveON at work.</p>
      ${progressList()}
    </section>`,

  welcome: () => {
    const ext = state.results.extensions?.missing ?? [];
    return `
    <section class="screen">
      <div class="hero-check" style="margin-top:22px">${icon("home")}</div>
      <h1>Welcome <span class="grad">home</span>.</h1>
      <p class="lead">Your things are here. A couple of finishing touches and this profile is all yours.</p>
      ${progressList(true)}
      <div class="cards">
        ${ext.length ? `<div class="card ${ext.length > 4 ? "wide" : ""}">
          <h2>${icon("puzzle")} Add your extensions</h2>
          <p class="muted" style="margin:0 0 8px">Only you can install extensions. Click each, then <b>Add to ${esc(BROWSER.store)}</b>.</p>
          ${ext.map((x) => `<div class="ext" data-ext="${esc(x.id)}"><div class="tile">${icon("puzzle")}</div>
            <b title="${esc(x.name)}">${esc(x.name)}</b>
            <button class="btn soft sm" data-action="addExt" data-url="${esc(x.url)}" data-id="${esc(x.id)}">Add ${icon("external")}</button></div>`).join("")}
        </div>` : ""}
        <div class="card">
          <h2>${icon("key")} Bring your passwords</h2>
          <ol>
            <li>In your old profile: Password Manager → <b>Export passwords</b>.</li>
            <li>Here: Password Manager → <b>Import passwords</b>.</li>
            <li><b>Delete the exported file</b> afterwards.</li>
          </ol>
          <button class="btn soft sm" data-action="openPasswords">Open Password Manager ${icon("external")}</button>
        </div>
        <div class="card wide">
          <h2>${icon("doc")} Now bring your Google stuff</h2>
          <p class="muted" style="margin:0 0 6px">Docs, Drive, Gmail, Calendar and Contacts live in your Google account,
            not the browser. Google's own tools move them. Steps marked <b>old</b> need you signed in with your old account.</p>
          ${GOOGLE_STEPS.map((g) => `<div class="ext"><div class="tile">${icon(g.icon)}</div>
            <div style="flex:1;min-width:0"><b style="display:block">${esc(g.title)}</b><span class="muted" style="font-size:13.5px">${esc(g.sub)}</span></div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end">${g.actions.map((a) =>
              `<button class="btn ${a.primary ? "primary" : "soft"} sm" data-action="openUrl" data-url="${esc(a.url)}">${esc(a.label)}${a.where === "old" ? " (old)" : ""}</button>`).join("")}</div></div>`).join("")}
          <p class="muted" style="margin:10px 0 0;font-size:13px">${esc(GOOGLE_NOTE)}</p>
        </div>
        <div class="card">
          <h2>${icon("shield")} Tidy up</h2>
          <p class="muted" style="margin:0">Delete the <code>.moveon</code> file from your Downloads now that you've moved in.
          ${state.selected.has("cookies") ? "It contains your website logins." : ""}</p>
          <button class="btn soft sm" data-action="done">I'm done ${icon("check")}</button>
        </div>
      </div>
    </section>`;
  },
};

function itemToggle(item, count) {
  const on = state.selected.has(item.key);
  return `<label class="item ${on ? "on" : ""}">
    <input type="checkbox" data-toggle="${item.key}" ${on ? "checked" : ""}>
    <div class="tile">${icon(item.icon)}</div>
    <div class="txt"><b>${esc(item.title)}</b><span>${esc(item.blurb)}</span>
      ${count ? `<div class="count">${esc(count)}</div>` : ""}</div>
    <div class="switch"></div>
  </label>`;
}

function progressList(compact = false) {
  const keys = Object.keys(state.progress);
  if (!keys.length) return "";
  const finished = keys.filter((k) => ["done", "error"].includes(state.progress[k].status)).length;
  const meter = compact ? "" : `<div class="meter"><i style="width:${Math.max(4, (100 * finished) / keys.length)}%"></i></div>`;
  return `${meter}<div class="progress" ${compact ? 'style="margin-top:16px"' : ""}>${keys.map((k) => {
    const p = state.progress[k];
    const st = p.status === "work" ? '<span class="spin"></span>' : p.status === "done" ? icon("check")
      : p.status === "error" ? icon("alert") : "";
    return `<div class="prow ${p.status}"><div class="tile">${icon(ITEM[k].icon)}</div><b>${esc(ITEM[k].title)}</b>
      <span class="msg">${esc(p.msg ?? (p.status === "wait" ? "Waiting" : ""))}</span><span class="state">${st}</span></div>`;
  }).join("")}</div>`;
}

function packCount(key) {
  const d = state.pack.items[key];
  if (!d) return "";
  switch (key) {
    case "bookmarks": return plural(d.count, "bookmark");
    case "tabs": return `${plural(d.count, "tab")} in ${plural(d.windows.length, "window")}`;
    case "history": return plural(d.count, "page");
    case "cookies": return `${plural(d.sites, "website")}`;
    case "readingList": return plural(d.count, "page");
    case "extensions": return plural(d.count, "extension");
  }
  return "";
}

function packSummary(key, d) {
  switch (key) {
    case "bookmarks": return plural(d.count, "bookmark");
    case "tabs": return `${plural(d.count, "tab")} in ${plural(d.windows.length, "window")}`;
    case "history": return plural(d.count, "page");
    case "cookies": return `Logins for ${plural(d.sites, "website")}`;
    case "readingList": return plural(d.count, "page");
    case "extensions": return plural(d.count, "extension");
  }
  return "Done";
}

const canOpen = () => !!state.file && normalizeCode(state.code).length === 16 && !state.busy;

// ======================================================================================
// actions
// ======================================================================================

async function requestPermissions(keys) {
  if (DEMO) return true;
  const want = permissionsFor(keys);
  if (!want.permissions.length && !want.origins.length) return true;
  try {
    return await api.permissions.request(want);
  } catch (e) {
    toast(e.message || String(e));
    return false;
  }
}

function setProgress(key, status, msg) {
  state.progress[key] = { status, msg };
  render();
}

const ACTIONS = {
  home: () => go("home", { progress: {}, error: "" }),

  startPack: () => go("packChoose", { selected: new Set(AVAILABLE.map((i) => i.key)), progress: {} }),

  async pack() {
    const keys = AVAILABLE.map((i) => i.key).filter((k) => state.selected.has(k));
    if (!(await requestPermissions(keys))) {
      toast("MoveON needs your OK to read those. Nothing was packed.");
      return;
    }
    go("packing", { progress: Object.fromEntries(keys.map((k) => [k, { status: "wait" }])) });
    const items = {};
    const ctx = DEMO ? {} : { selfUrl: api.runtime.getURL(""), selfId: api.runtime.id };
    for (const k of keys) {
      setProgress(k, "work", "Packing…");
      try {
        items[k] = DEMO ? await demoPack(k) : await PACKERS[k](api, ctx);
        setProgress(k, "done", packSummary(k, items[k]));
      } catch (e) {
        setProgress(k, "error", e.message || "Couldn't read this");
      }
    }
    const code = makeCode();
    const text = await seal({ format: "moveon-pack", version: 1, created: new Date().toISOString(),
                              browser: BROWSER.name, items }, code);
    URL.revokeObjectURL(state.fileUrl);
    const fileUrl = URL.createObjectURL(new Blob([text], { type: "application/octet-stream" }));
    const fileName = `moveon-${today()}.moveon`;
    Object.assign(state, { code, fileUrl, fileName });
    if (!DEMO) download();
    go("packed");
    copy(code, "Code copied to your clipboard");
  },

  saveAgain: () => download(),
  openUrl: (el) => openTab(el.dataset.url),
  copyCode: () => copy(state.code, "Code copied"),
  openPasswords: () => openTab(BROWSER.passwords),

  startUnpack: () => go("unpackOpen", { progress: {}, error: "", code: state.screen === "unpackChoose" ? state.code : "" }),

  async open() {
    if (!canOpen()) return;
    state.busy = true;
    state.error = "";
    render();
    try {
      const pack = await unseal(state.file.text, state.code);
      if (pack?.format !== "moveon-pack") throw new Error("This file isn't a MoveON pack.");
      const present = AVAILABLE.map((i) => i.key).filter((k) => pack.items?.[k]);
      go("unpackChoose", { pack, selected: new Set(present), busy: false });
    } catch (e) {
      state.busy = false;
      state.error = e instanceof WrongCodeError ? e.message : (e.message || "Couldn't open this file.");
      render();
      document.getElementById("code")?.focus();
    }
  },

  async unpack() {
    const keys = AVAILABLE.map((i) => i.key).filter((k) => state.selected.has(k) && state.pack.items[k]);
    if (!(await requestPermissions(keys))) {
      toast("MoveON needs your OK to add those. Nothing was changed.");
      return;
    }
    go("unpacking", { progress: Object.fromEntries(keys.map((k) => [k, { status: "wait" }])), results: {} });
    const canCheck = DEMO ? false : await api.permissions.contains({ permissions: ["management"] });
    for (const k of keys) {
      setProgress(k, "work", "Moving in…");
      try {
        const r = DEMO ? await demoUnpack(k) : await UNPACKERS[k](api, state.pack.items[k], { canCheck });
        state.results[k] = r;
        setProgress(k, "done", r.summary);
      } catch (e) {
        setProgress(k, "error", e.message || "Couldn't add this");
      }
    }
    setTimeout(() => { go("welcome"); confetti(); }, 700);
  },

  addExt(el) {
    openTab(el.dataset.url);
    el.closest(".ext")?.classList.add("added");
    el.innerHTML = `${icon("check")} Opened`;
  },

  done: () => {
    state.pack = null;
    state.file = null;
    go("home", { progress: {}, code: "" });
    toast("Enjoy your new home ✨");
  },
};

function confetti() {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const c = document.getElementById("confetti");
  const ctx = c.getContext("2d");
  const dpr = devicePixelRatio || 1;
  c.width = innerWidth * dpr; c.height = innerHeight * dpr;
  ctx.scale(dpr, dpr);
  const colors = ["#5b5bf7", "#a35cf0", "#ff7a59", "#ffb347", "#13a46f", "#0ea5e9"];
  const parts = Array.from({ length: 160 }, (_, i) => ({
    x: innerWidth * (i % 2 ? 0.2 : 0.8), y: innerHeight * 0.3,
    vx: (Math.random() - 0.5) * 15 + (i % 2 ? 3 : -3), vy: -Math.random() * 15 - 5,
    w: 6 + Math.random() * 6, h: 8 + Math.random() * 8, r: Math.random() * 6, vr: (Math.random() - 0.5) * 0.4,
    color: colors[i % colors.length],
  }));
  const end = performance.now() + 3600;
  (function frame(now) {
    ctx.clearRect(0, 0, innerWidth, innerHeight);
    for (const p of parts) {
      p.vy += 0.38; p.vx *= 0.99; p.x += p.vx; p.y += p.vy; p.r += p.vr;
      ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.r);
      ctx.globalAlpha = Math.max(0, Math.min(1, (end - now) / 900));
      ctx.fillStyle = p.color; ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h);
      ctx.restore();
    }
    if (now < end) requestAnimationFrame(frame);
    else ctx.clearRect(0, 0, innerWidth, innerHeight);
  })(performance.now());
}

function download() {
  const a = document.createElement("a");
  a.href = state.fileUrl;
  a.download = state.fileName;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

async function readFile(file) {
  if (!file) return;
  if (file.size > 200 * 1024 * 1024) { toast("That file is too large to be a MoveON pack."); return; }
  state.file = { name: file.name, text: await file.text() };
  state.error = "";
  render();
  document.getElementById("code")?.focus();
}

// ======================================================================================
// events
// ======================================================================================

$app.addEventListener("click", (e) => {
  const el = e.target.closest("[data-action]");
  if (el && !el.disabled) ACTIONS[el.dataset.action]?.(el, e);
});

$app.addEventListener("change", (e) => {
  const key = e.target.dataset?.toggle;
  if (key) {
    e.target.checked ? state.selected.add(key) : state.selected.delete(key);
    render();
    $app.querySelector(`[data-toggle="${key}"]`)?.focus({ preventScroll: true });
  }
  if (e.target.id === "file") readFile(e.target.files[0]);
});

$app.addEventListener("input", (e) => {
  if (e.target.id !== "code") return;
  const raw = normalizeCode(e.target.value).slice(0, 16);
  const pretty = formatCode(raw);
  if (e.target.value !== pretty) e.target.value = pretty;
  state.code = pretty;
  state.error = "";
  document.getElementById("err").textContent = "";
  const btn = document.getElementById("openBtn");
  if (btn) btn.disabled = !canOpen();
});

$app.addEventListener("keydown", (e) => {
  if (e.target.id === "code" && e.key === "Enter") ACTIONS.open();
});

for (const type of ["dragenter", "dragover"]) {
  $app.addEventListener(type, (e) => {
    const drop = e.target.closest?.("#drop");
    if (!drop) return;
    e.preventDefault();
    drop.classList.add("over");
  });
}
$app.addEventListener("dragleave", (e) => e.target.closest?.("#drop")?.classList.remove("over"));
$app.addEventListener("drop", (e) => {
  const drop = e.target.closest?.("#drop");
  if (!drop) return;
  e.preventDefault();
  readFile(e.dataTransfer.files[0]);
});
// A file dropped anywhere else shouldn't navigate away from MoveON.
window.addEventListener("dragover", (e) => e.preventDefault());
window.addEventListener("drop", (e) => e.preventDefault());

function render() {
  $app.innerHTML = SCREENS[state.screen]();
}

// ======================================================================================
// demo mode (plain web page, no extension APIs)
// ======================================================================================

const DEMO_DATA = {
  bookmarks: { count: 214, roots: [] },
  tabs: { count: 23, windows: [{ tabs: [] }, { tabs: [] }] },
  history: { count: 18402, pages: [] },
  cookies: { count: 3120, sites: 412, cookies: [] },
  readingList: { count: 17, entries: [] },
  extensions: { count: 6, list: [
    { id: "a", name: "Grammarly: AI Writing Assistant" }, { id: "b", name: "uBlock Origin Lite" },
    { id: "c", name: "Dark Reader" }, { id: "d", name: "Zotero Connector" }] },
};
const DEMO_RESULTS = {
  bookmarks: { summary: "214 bookmarks added" },
  tabs: { summary: "23 tabs reopened in 2 windows" },
  history: { summary: "18,402 pages added to history" },
  cookies: { summary: "Signed in to 412 websites" },
  readingList: { summary: "17 pages added to your reading list" },
  extensions: { summary: "4 extensions to add",
                missing: DEMO_DATA.extensions.list.map((x) => ({ ...x, url: "https://chromewebstore.google.com/" })) },
};
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
async function demoPack(k) { await wait(350 + Math.random() * 400); return DEMO_DATA[k]; }
async function demoUnpack(k) { await wait(350 + Math.random() * 400); return DEMO_RESULTS[k]; }

function demoScreen(name) {
  const keys = AVAILABLE.map((i) => i.key);
  const done = (src) => Object.fromEntries(keys.map((k) => [k, { status: "done", msg: src(k) }]));
  const pack = { format: "moveon-pack", created: new Date().toISOString(), browser: "Chrome", items: DEMO_DATA };
  const presets = {
    choose: () => go("packChoose"),
    packed: () => go("packed", { code: "K7QF-9XME-2HPA-T4WZ", fileName: `moveon-${today()}.moveon`,
                                 progress: done((k) => packSummary(k, DEMO_DATA[k])) }),
    open: () => go("unpackOpen", { file: { name: `moveon-${today()}.moveon`, text: "" }, code: "K7QF-9XME-2HPA-T4WZ" }),
    inside: () => go("unpackChoose", { pack }),
    moving: () => go("unpacking", { pack, progress: { ...done((k) => DEMO_RESULTS[k].summary),
      cookies: { status: "work", msg: "Moving in…" }, readingList: { status: "wait" }, extensions: { status: "wait" } } }),
    welcome: () => go("welcome", { pack, results: DEMO_RESULTS, progress: done((k) => DEMO_RESULTS[k].summary) }),
  };
  (presets[name] ?? (() => go("home")))();
}

// ======================================================================================

document.getElementById("logo").innerHTML = ICONS.logo;
document.getElementById("topnote").innerHTML = `${ICONS.shield} Private: nothing leaves your computer`;
if (DEMO) demoScreen(new URLSearchParams(location.search).get("screen"));
else render();
