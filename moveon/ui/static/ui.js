import { ICONS } from "./icons.js";
import { GOOGLE_STEPS, GOOGLE_NOTE } from "./google.js";

// The window opens with #t=<token>. Without one (e.g. a screenshot), MoveON runs a demo with sample data.
const TOKEN = new URLSearchParams(location.hash.slice(1)).get("t");
const DEMO = !TOKEN;
// Closing the window (or the browser tab, on Windows/Linux) ends MoveON. A reload comes back within
// a second, which cancels it.
if (TOKEN) addEventListener("pagehide", () => navigator.sendBeacon("/api/bye", JSON.stringify({ token: TOKEN })));
// ?still=1 (demo only) renders the final frame without entrance animations, for screenshots.
const STILL = DEMO && new URLSearchParams(location.search).has("still");
if (STILL) document.documentElement.classList.add("still");
const $app = document.getElementById("app");
const icon = (n) => ICONS[n] ?? "";
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const ITEM_ICON = { bookmarks: "bookmark", passwords: "key", history: "clock", tabs: "tabs", autofill: "doc",
                    cookies: "lock", appearance: "sparkle", extensions: "puzzle" };
const SHORT = { bookmarks: "Bookmarks", passwords: "Passwords", history: "History", tabs: "Tabs", autofill: "Autofill",
                cookies: "Site logins", appearance: "Look & feel", extensions: "Extensions" };

const S = {
  screen: "loading", data: null, browser: null, from: null, to: null,
  preview: null, selected: new Set(), progress: {}, phase: "", seen: 0, result: null, error: "", undoId: null,
};

// ======================================================================================
// server
// ======================================================================================

async function api(path, body) {
  if (DEMO) return demoApi(path, body);
  const res = await fetch(path, {
    method: body ? "POST" : "GET",
    headers: { "X-MoveON-Token": TOKEN, "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}

const profile = (dir) => S.data?.profiles.find((p) => p.dir === dir);
const avatar = (p, cls = "") => `<div class="avatar ${cls}" style="background:${p.color};color:${p.color}"><i class="ini">${esc(p.initial)}</i></div>`;
const firstName = (p) => (p.name || p.email || "").split(/[\s@]/)[0];
const browserName = () => S.data?.browserLabel ?? "Chrome";

// ======================================================================================
// rendering
// ======================================================================================

function go(screen, patch = {}) {
  Object.assign(S, patch, { screen });
  render();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function render() {
  $app.innerHTML = (SCREENS[S.screen] ?? SCREENS.loading)();
  AFTER[S.screen]?.();
}

function steps(current) {
  const names = ["Choose home", "Choose new home", "Review", "Move in"];
  return `<div class="steps">${names.map((n, i) => `${i ? "<i></i>" : ""}<span class="${i < current ? "did" : i === current ? "on" : ""}">${i < current ? "✓ " : ""}${n}</span>`).join("")}</div>`;
}

function profileCards(list, action) {
  return `<div class="profiles stagger">${list.map((p) => `
    <button class="profile" data-action="${action}" data-dir="${esc(p.dir)}">
      ${p.suggested && action === "pickFrom" ? '<span class="tag">Most at home</span>' : ""}
      ${avatar(p)}
      <div class="who"><b>${esc(p.name)}</b><span>${esc(p.email || p.dir)}</span></div>
      <span class="go">${icon("arrow")}</span>
    </button>`).join("")}</div>`;
}

const SCREENS = {
  loading: () => `<div class="empty"><div class="spin" style="margin:80px auto"></div></div>`,

  error: () => `
    <section class="screen empty">
      <div class="hero-icon" style="background:var(--warn)">${icon("alert")}</div>
      <h1>Something went wrong.</h1>
      <p class="lead" style="margin:0 auto 24px">${esc(S.error)}</p>
      <button class="btn soft" data-action="restart">${icon("back")} Start over</button>
    </section>`,

  nobrowser: () => `
    <section class="screen empty">
      <div class="hero-icon">${icon("alert")}</div>
      <h1>No browser profiles found.</h1>
      <p class="lead" style="margin:0 auto">MoveON works with Chrome, Edge, Brave and Chromium. Open one of them once, then try again.</p>
    </section>`,

  oneprofile: () => `
    <section class="screen empty">
      <div class="hero-icon">${icon("people")}</div>
      <h1>You need a second profile.</h1>
      <p class="lead" style="margin:0 auto 24px">In ${esc(browserName())}, click your profile picture → <b>Add</b>, sign in with the
        account you're moving to, then come back here.</p>
      <button class="btn primary" data-action="restart">I've added it ${icon("arrow")}</button>
    </section>`,

  from: () => `
    <section class="screen">
      ${steps(0)}
      <h1>Which profile has <span class="grad">everything</span>?</h1>
      <p class="lead">Pick the one that feels like home. MoveON only reads it, so nothing in it will change.</p>
      ${S.data.browsers.length > 1 ? `<div class="top-right" style="margin:-8px 0 20px">${S.data.browsers.map((b) =>
        `<button class="pill ${b.key === S.data.browser ? "on" : ""}" data-action="browser" data-key="${b.key}">${esc(b.label)}</button>`).join("")}</div>` : ""}
      ${profileCards(S.data.profiles, "pickFrom")}
      ${S.data.backups.length ? `<div class="bar"><span></span><button class="btn ghost" data-action="undoList">${icon("undo")} Undo a previous move</button></div>` : ""}
    </section>`,

  to: () => {
    const from = profile(S.from);
    return `
    <section class="screen">
      ${steps(1)}
      <h1>Where are you <span class="grad">moving in</span>?</h1>
      <p class="lead">Everything from ${esc(firstName(from))}'s profile will be waiting there.</p>
      <div class="chosen" style="margin:-10px 0 22px">${avatar(from)}<span>From <b>${esc(from.email || from.name)}</b></span>
        <button class="link" data-action="restart" style="margin-left:6px">Change</button></div>
      ${profileCards(S.data.profiles.filter((p) => p.dir !== S.from), "pickTo")}
    </section>`;
  },

  review: () => {
    const from = profile(S.from), to = profile(S.to);
    const items = S.data.steps.map((st) => {
      const pv = S.preview?.items.find((i) => i.key === st.key);
      const nothing = pv?.status === "skipped" && /nothing|no .* found|nothing customised/i.test(pv.message);
      const updating = pv?.status === "skipped" && /version/i.test(pv.message);
      const on = S.selected.has(st.key) && !nothing;
      const sub = !S.preview ? '<span class="skeleton"></span>'
        : nothing ? "Nothing to move" : updating ? "Will update, then move"
        : pv?.status === "error" ? "Couldn't read this one" : `<span class="num">${esc(pv?.message ?? "")}</span>`;
      return `<label class="item ${nothing ? "na" : on ? "on" : "off"}">
        <input type="checkbox" data-toggle="${st.key}" ${on ? "checked" : ""} ${nothing ? "disabled" : ""}>
        <div class="tile">${icon(ITEM_ICON[st.key])}</div>
        <div class="txt"><b>${esc(st.title)}</b><span class="sub">${sub}</span></div>
        <div class="switch"></div></label>`;
    }).join("");
    const n = [...S.selected].filter((k) => !isEmpty(k)).length;
    return `
    <section class="screen">
      ${steps(2)}
      <h1>Here's what's <span class="grad">coming along</span>.</h1>
      <div class="route">
        <div class="end">${avatar(from)}<div><b>${esc(from.name)}</b><span>${esc(from.email || from.dir)}</span></div></div>
        <div class="path"></div>
        <div class="end">${avatar(to)}<div><b>${esc(to.name)}</b><span>${esc(to.email || to.dir)}</span></div></div>
      </div>
      <div class="items stagger">${items}</div>
      <div class="info"><div class="tile">${icon("doc")}</div><div><b>Google Docs, Drive, Gmail, Calendar &amp; Contacts</b> live in your
        Google account, not the browser. Right after the move, MoveON walks you through Google's own transfer.</div></div>
      <div class="bar">
        <button class="btn ghost" data-action="pickFrom" data-dir="${esc(S.from)}">${icon("back")} Back</button>
        <div style="display:flex;align-items:center;gap:16px">
          ${S.data.running ? `<span class="hint">${icon("shield")} ${esc(browserName())} closes for a moment. Your tabs are kept.</span>` : ""}
          <button class="btn primary big" data-action="move" ${n && S.preview ? "" : "disabled"}>Move ${n === S.data.steps.length ? "everything" : `${n} item${n === 1 ? "" : "s"}`} ${icon("arrow")}</button>
        </div>
      </div>
    </section>`;
  },

  moving: () => {
    const from = profile(S.from), to = profile(S.to);
    const flyers = ["bookmark", "key", "clock", "tabs", "lock", "puzzle"]
      .map((n, i) => `<div class="flyer" style="animation-delay:${(i * 0.43).toFixed(2)}s">${icon(n)}</div>`).join("");
    return `
    <section class="screen">
      ${steps(3)}
      <h1 style="margin-bottom:22px">Moving you <span class="grad">in</span>…</h1>
      <div class="stage" id="stage">
        <div class="end">${avatar(from, "xl")}<b>${esc(from.name)}</b><span>${esc(from.email)}</span></div>
        <div class="lane">${flyers}</div>
        <div class="end dst">${avatar(to, "xl")}<b>${esc(to.name)}</b><span>${esc(to.email)}</span></div>
      </div>
      <div class="phase" id="phase"></div>
      <div class="phase-sub" id="phasesub"></div>
      <div class="meter"><i id="meter"></i></div>
      <div class="rows" id="rows">${[...S.selected].map((k) => `
        <div class="row wait" id="row-${k}"><div class="tile">${icon(ITEM_ICON[k])}</div><b>${esc(stepTitle(k))}</b>
          <span class="msg">Waiting</span><span class="state"></span></div>`).join("")}</div>
    </section>`;
  },

  done: () => {
    const from = profile(S.from), to = profile(S.to);
    const items = S.result?.items ?? [];
    const exts = S.result?.extensions ?? [];
    const tiles = items.map((r) => {
      const m = String(r.message).match(/^([\d,]+)\s+(.*)$/);
      const ok = r.status === "done";
      return `<div class="stat ${r.status}"><div class="tile">${icon(ok ? ITEM_ICON[r.key] : "alert")}</div>
        <div class="n" ${ok && m ? `data-count="${m[1].replace(/,/g, "")}"` : ""}>${ok ? (m ? "0" : "✓") : "–"}</div>
        <div class="l">${ok && m ? esc(shorten(m[2])) : esc(SHORT[r.key])}${ok ? "" : ` · ${r.status === "skipped" ? "skipped" : "had a problem"}`}</div></div>`;
    }).join("");
    return `
    <section class="screen">
      <div class="hero-icon">${icon("home")}</div>
      <h1>Welcome <span class="grad">home</span>, ${esc(firstName(to))}.</h1>
      <p class="lead">${esc(to.email || to.name)} now has everything from ${esc(from.email || from.name)}.
        ${esc(browserName())} is opening with your tabs.</p>
      <div class="tiles stagger">${tiles}</div>
      <div class="cards stagger">
        <div class="card wide"><h2>${icon("doc")} Now bring your Google stuff</h2>
          <p>Docs, Drive, Gmail, Calendar and Contacts live in your Google account. Each button opens Google's own tool in the right profile.</p>
          ${GOOGLE_STEPS.map((g) => `<div class="grow"><div class="tile">${icon(g.icon)}</div>
            <div class="txt"><b>${esc(g.title)}</b><span>${esc(g.sub)}</span></div>
            <div class="acts">${g.actions.map((a) => `<button class="btn ${a.primary ? "primary" : "soft"} sm" data-action="openLink"
              data-url="${esc(a.url)}" data-where="${a.where}">${esc(a.label)}</button>`).join("")}</div></div>`).join("")}
          <p style="margin:12px 0 0;font-size:13px">${esc(GOOGLE_NOTE)}</p>
        </div>
        ${exts.length ? `<div class="card"><h2>${icon("puzzle")} Add your extensions</h2>
          <p>${esc(browserName())} only lets you install them yourself. One click each.</p>
          ${exts.map((x) => `<div class="grow ext"><div class="tile">${icon("puzzle")}</div><div class="txt"><b title="${esc(x.name)}">${esc(x.name)}</b></div>
            <button class="btn soft sm" data-action="openLink" data-url="${esc(x.url)}" data-where="new">Add ${icon("external")}</button></div>`).join("")}
        </div>` : ""}
        <div class="card"><h2>${icon("undo")} Changed your mind?</h2>
          <p>Everything ${esc(firstName(to))}'s profile had before is backed up. Undo puts it back exactly as it was.</p>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <button class="btn soft sm" data-action="undoThis">${icon("undo")} Undo this move</button>
            <button class="btn ghost sm" data-action="reveal">${icon("folder")} Show backup</button>
          </div>
        </div>
      </div>
      <div class="bar"><span class="hint">${icon("shield")} Nothing left your computer.</span>
        <button class="btn primary" data-action="quit">I'm home ${icon("check")}</button></div>
    </section>`;
  },

  undoList: () => `
    <section class="screen">
      <h1>Undo a <span class="grad">move</span>.</h1>
      <p class="lead">Pick a move to reverse. That profile goes back exactly as it was before. Nothing else changes.</p>
      <div class="profiles stagger">${S.data.backups.map((b) => {
        const p = profile(b.profile_dir) ?? { initial: "?", color: "#999", name: b.profile_label };
        return `<button class="profile" data-action="undoPick" data-id="${esc(b.id)}">${avatar(p)}
          <div class="who"><b>${esc(b.profile_label)}</b><span>Moved in ${esc(b.created)}${b.from_label ? ` from ${esc(b.from_label)}` : ""}</span></div>
          <span class="go">${icon("undo")}</span></button>`;
      }).join("")}</div>
      <div class="bar"><button class="btn ghost" data-action="restart">${icon("back")} Back</button></div>
    </section>`,

  undoConfirm: () => {
    const b = S.data.backups.find((x) => x.id === S.undoId);
    return `
    <section class="screen empty">
      <div class="hero-icon">${icon("undo")}</div>
      <h1>Put it back?</h1>
      <p class="lead" style="margin:0 auto 26px"><b>${esc(b?.profile_label)}</b> goes back exactly as it was before ${esc(b?.created)}.
        ${esc(browserName())} closes for a moment.</p>
      <div style="display:flex;gap:10px;justify-content:center">
        <button class="btn soft" data-action="restart">Keep everything</button>
        <button class="btn primary" data-action="undoGo" id="undoGo">${icon("undo")} Undo the move</button>
      </div>
    </section>`;
  },

  undone: () => `
    <section class="screen empty">
      <div class="hero-icon" style="background:var(--ok)">${icon("check")}</div>
      <h1>Undone.</h1>
      <p class="lead" style="margin:0 auto 26px">The profile is back exactly the way it was.</p>
      <button class="btn primary" data-action="quit">Close MoveON</button>
    </section>`,
};

const AFTER = {
  done() {
    if (STILL) return document.querySelectorAll("[data-count]").forEach((el) => { el.textContent = Number(el.dataset.count).toLocaleString("en-US"); });
    document.querySelectorAll("[data-count]").forEach((el, i) => setTimeout(() => countUp(el, Number(el.dataset.count)), 250 + i * 90));
  },
};

const stepTitle = (k) => S.data.steps.find((s) => s.key === k)?.title ?? k;
const shorten = (s) => {
  const t = s.replace(/ (added|copied|ready to add from the welcome page)$/, "").replace(/\(.*\)/, "").split(", ")[0].trim();
  return t.charAt(0).toUpperCase() + t.slice(1);
};
const isEmpty = (k) => {
  const pv = S.preview?.items.find((i) => i.key === k);
  return pv?.status === "skipped" && /nothing|no .* found|nothing customised/i.test(pv.message);
};

// ======================================================================================
// the move, live
// ======================================================================================

const PHASES = {
  closing: ["Closing " + "{b}" + " for a moment…", "Your tabs are saved. It reopens in your new profile."],
  updating: ["Letting {b} update both profiles…", "A few seconds. This keeps everything compatible."],
  moving: ["Carrying your things over…", "Everything is backed up first, so it can all be undone."],
  opening: ["Opening your new home…", "{b} is starting with your tabs."],
  done: ["All moved in!", ""],
};

function setPhase(name) {
  const [a, b] = (PHASES[name] ?? ["", ""]).map((t) => t.replaceAll("{b}", browserName()));
  const el = document.getElementById("phase");
  if (el && el.textContent !== a) {
    el.textContent = a;
    el.animate([{ opacity: 0, transform: "translateY(6px)" }, { opacity: 1, transform: "none" }], { duration: 350, easing: "ease-out" });
  }
  const sub = document.getElementById("phasesub");
  if (sub) sub.textContent = b;
}

function updateMoving() {
  const keys = [...S.selected];
  let done = 0;
  for (const k of keys) {
    const p = S.progress[k];
    const row = document.getElementById(`row-${k}`);
    if (!row || !p) continue;
    const cls = `row ${p.status}`;
    if (row.className === cls) { if (p.status !== "work") done++; continue; }
    row.className = cls;
    row.querySelector(".msg").textContent = p.status === "work" ? "Moving…" : p.message;
    row.querySelector(".state").innerHTML = p.status === "work" ? '<span class="spin"></span>'
      : p.status === "done" ? icon("check") : p.status === "error" ? icon("alert") : "–";
    if (p.status !== "work") done++;
  }
  const base = { closing: 4, updating: 10, moving: 14, opening: 96, done: 100 }[S.phase] ?? 2;
  const pct = S.phase === "opening" || S.phase === "done" ? base : base + (82 * done) / Math.max(1, keys.length);
  const meter = document.getElementById("meter");
  if (meter) meter.style.width = `${pct}%`;
  setPhase(S.phase);
}

async function poll() {
  let job;
  try {
    job = await api("/api/job");
  } catch (e) {
    return go("error", { error: e.message });
  }
  for (const ev of job.events.slice(S.seen)) {
    if (ev.kind === "phase") S.phase = ev.name;
    if (ev.kind === "step") S.progress[ev.key] = { status: ev.status, message: ev.message };
  }
  S.seen = job.events.length;
  updateMoving();
  if (!job.done) return setTimeout(poll, 300);
  if (job.error) return go("error", { error: job.error });
  S.phase = "done";
  updateMoving();
  document.getElementById("stage")?.classList.add("finished");
  setTimeout(() => { go("done", { result: job.result }); confetti(); }, 1100);
}

// ======================================================================================
// actions
// ======================================================================================

async function load(browser) {
  try {
    S.data = await api(`/api/state${browser ? `?browser=${browser}` : ""}`);
  } catch (e) {
    return go("error", { error: e.message });
  }
  if (!S.data.found || !S.data.profiles.length) return go("nobrowser");
  if (S.data.profiles.length < 2) return go("oneprofile");
  go("from");
}

async function loadPreview() {
  const want = `${S.from}>${S.to}`;
  try {
    const pv = await api("/api/preview", { browser: S.data.browser, from: S.from, to: S.to });
    if (`${S.from}>${S.to}` !== want || S.screen !== "review") return;
    S.preview = pv;
    S.selected = new Set(S.data.steps.map((s) => s.key).filter((k) => !isEmpty(k)));
    render();
  } catch (e) {
    go("error", { error: e.message });
  }
}

let toastTimer;
function toast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 2600);
}

const ACTIONS = {
  restart: () => load(S.data?.browser),
  browser: (el) => load(el.dataset.key),
  pickFrom: (el) => go("to", { from: el.dataset.dir }),
  pickTo: (el) => { go("review", { to: el.dataset.dir, preview: null, selected: new Set(S.data.steps.map((s) => s.key)) }); loadPreview(); },
  async move() {
    const keys = [...S.selected].filter((k) => !isEmpty(k));
    S.selected = new Set(keys);
    go("moving", { progress: {}, phase: "closing", seen: 0 });
    updateMoving();
    try {
      await api("/api/move", { browser: S.data.browser, from: S.from, to: S.to, keys });
      poll();
    } catch (e) {
      go("error", { error: e.message });
    }
  },
  async openLink(el) {
    const dir = el.dataset.where === "old" ? S.from : el.dataset.where === "new" ? S.to : null;
    try {
      await api("/api/open", { browser: S.data.browser, url: el.dataset.url, profile: dir });
      const p = profile(dir);
      toast(p ? `Opened in ${p.email || p.name}` : "Opened");
    } catch (e) {
      toast(e.message);
    }
  },
  undoList: () => go("undoList"),
  undoPick: (el) => go("undoConfirm", { undoId: el.dataset.id }),
  undoThis: async () => {
    S.data = await api(`/api/state?browser=${S.data.browser}`);
    const id = S.result?.backup || S.data.backups[0]?.id;
    if (id) go("undoConfirm", { undoId: id });
  },
  async undoGo() {
    const btn = document.getElementById("undoGo");
    btn.disabled = true;
    btn.innerHTML = '<span class="spin"></span> Putting it back…';
    try {
      await api("/api/undo", { browser: S.data.browser, id: S.undoId });
      go("undone");
    } catch (e) {
      go("error", { error: e.message });
    }
  },
  reveal: () => api("/api/reveal", { id: S.result?.backup }).catch((e) => toast(e.message)),
  async quit() {
    if (DEMO) return toast("This is a demo.");
    document.body.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 250, fill: "forwards" });
    setTimeout(() => api("/api/quit", {}).catch(() => {}), 200);
  },
};

$app.addEventListener("click", (e) => {
  const el = e.target.closest("[data-action]");
  if (el && !el.disabled) ACTIONS[el.dataset.action]?.(el, e);
});
$app.addEventListener("change", (e) => {
  const k = e.target.dataset?.toggle;
  if (!k) return;
  e.target.checked ? S.selected.add(k) : S.selected.delete(k);
  render();
});

// ======================================================================================
// delight
// ======================================================================================

function countUp(el, to, ms = 1300) {
  const start = performance.now();
  const tick = (now) => {
    const t = Math.min(1, (now - start) / ms);
    el.textContent = Math.round(to * (1 - Math.pow(1 - t, 4))).toLocaleString("en-US");
    if (t < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

function confetti() {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const c = document.getElementById("confetti");
  const ctx = c.getContext("2d");
  const dpr = devicePixelRatio || 1;
  c.width = innerWidth * dpr; c.height = innerHeight * dpr;
  ctx.scale(dpr, dpr);
  const colors = ["#5b5bf7", "#a35cf0", "#ff7a59", "#ffb347", "#13a46f", "#0ea5e9"];
  const parts = Array.from({ length: 170 }, (_, i) => ({
    x: innerWidth * (i % 2 ? 0.2 : 0.8), y: innerHeight * 0.32,
    vx: (Math.random() - 0.5) * 15 + (i % 2 ? 3 : -3), vy: -Math.random() * 15 - 5,
    w: 6 + Math.random() * 6, h: 8 + Math.random() * 8, r: Math.random() * 6, vr: (Math.random() - 0.5) * 0.4,
    color: colors[i % colors.length],
  }));
  const end = performance.now() + 3800;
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

// ======================================================================================
// demo mode (sample data, no server)
// ======================================================================================

const DEMO_STATE = {
  version: "demo", platform: "Darwin", browser: "chrome", browserLabel: "Chrome", found: true, running: true,
  browsers: [{ key: "chrome", label: "Google Chrome" }, { key: "brave", label: "Brave" }],
  profiles: [
    { dir: "Default", name: "School", email: "student@university.edu", initial: "S", color: "#5b5bf7", suggested: true },
    { dir: "Profile 1", name: "Personal", email: "alex.rivera@gmail.com", initial: "P", color: "#ff7a59" },
    { dir: "Profile 2", name: "Work", email: "alex@startup.io", initial: "W", color: "#13a46f" },
  ],
  backups: [{ id: "demo", created: "2026-12-01 18:04", profile_dir: "Profile 2", profile_label: "Work — alex@startup.io", from_label: "School" }],
  steps: [
    { key: "bookmarks", title: "Bookmarks" }, { key: "passwords", title: "Saved passwords" },
    { key: "history", title: "History & address-bar suggestions" }, { key: "tabs", title: "Open tabs & windows" },
    { key: "autofill", title: "Autofill, addresses, cards & search engines" }, { key: "cookies", title: "Website logins (cookies)" },
    { key: "appearance", title: "Theme & New Tab shortcuts" }, { key: "extensions", title: "Extensions" },
  ],
};
const DEMO_MSG = {
  bookmarks: "214 bookmarks copied", passwords: "271 saved passwords added",
  history: "9,602 visits across 3,999 new pages, 131 address-bar shortcuts", tabs: "23 tabs in 2 windows",
  autofill: "48 form entries, 2 addresses, 1 card", cookies: "3,983 cookies for 818 websites (Google sign-in left as is)",
  appearance: "New Tab shortcuts, theme colours", extensions: "6 extensions ready to add from the welcome page",
};
const DEMO_EXTS = ["Grammarly: AI Writing Assistant", "Zotero Connector", "Dark Reader", "uBlock Origin Lite"]
  .map((name, i) => ({ id: String(i), name, url: "https://chromewebstore.google.com/" }));
let demoJob = null;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function demoApi(path, body) {
  await sleep(120);
  if (path.startsWith("/api/state")) return DEMO_STATE;
  if (path === "/api/preview") { await sleep(900); return { items: DEMO_STATE.steps.map((s) => ({ key: s.key, status: "done", message: DEMO_MSG[s.key] })) }; }
  if (path === "/api/move") {
    demoJob = { events: [], done: false, result: null };
    (async () => {
      const push = (e) => demoJob.events.push(e);
      push({ kind: "phase", name: "closing" }); await sleep(1400);
      push({ kind: "phase", name: "moving" });
      for (const k of body.keys) {
        push({ kind: "step", key: k, status: "work", message: "" }); await sleep(650);
        push({ kind: "step", key: k, status: "done", message: DEMO_MSG[k] });
      }
      push({ kind: "phase", name: "opening" }); await sleep(900);
      demoJob.result = { items: body.keys.map((k) => ({ key: k, status: "done", message: DEMO_MSG[k] })), extensions: DEMO_EXTS, backup: "demo" };
      demoJob.done = true;
    })();
    return { started: true };
  }
  if (path === "/api/job") return demoJob ?? { events: [], done: false };
  return {};
}

async function demoScreen(name) {
  S.data = DEMO_STATE;
  const allKeys = new Set(DEMO_STATE.steps.map((s) => s.key));
  const preview = { items: DEMO_STATE.steps.map((s) => ({ key: s.key, status: "done", message: DEMO_MSG[s.key] })) };
  const result = { items: [...allKeys].map((k) => ({ key: k, status: "done", message: DEMO_MSG[k] })), extensions: DEMO_EXTS };
  const at = { from: "Default", to: "Profile 1" };
  switch (name) {
    case "to": return go("to", at);
    case "review": return go("review", { ...at, preview, selected: allKeys });
    case "moving": {
      go("moving", { ...at, selected: allKeys, phase: "moving", progress: {
        bookmarks: { status: "done", message: DEMO_MSG.bookmarks }, passwords: { status: "done", message: DEMO_MSG.passwords },
        history: { status: "done", message: DEMO_MSG.history }, tabs: { status: "work", message: "" } } });
      return updateMoving();
    }
    case "done": go("done", { ...at, result }); return;
    case "confetti": go("done", { ...at, result }); return confetti();
    case "undo": return go("undoList");
    default: return load();
  }
}

// ======================================================================================

document.getElementById("logo").innerHTML = ICONS.logo;
document.getElementById("topright").innerHTML =
  `<span class="pill safe" style="cursor:default">${ICONS.shield} Nothing leaves your computer</span>`;
if (DEMO) demoScreen(new URLSearchParams(location.search).get("screen"));
else load();
