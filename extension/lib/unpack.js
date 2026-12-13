// Put packed data into the current profile. Everything merges: nothing already here is removed,
// and unpacking the same file twice adds nothing new.

import { isGoogleHost, isOpenable, plural } from "./items.js";

async function inBatches(items, size, fn) {
  let ok = 0, failed = 0;
  for (let i = 0; i < items.length; i += size) {
    const results = await Promise.allSettled(items.slice(i, i + size).map(fn));
    for (const r of results) r.status === "fulfilled" && r.value !== false ? ok++ : failed++;
  }
  return { ok, failed };
}

// ---------- bookmarks ----------

async function mergeBookmarks(api, parentId, nodes, stats) {
  const existing = await api.bookmarks.getChildren(parentId);
  const folders = new Map(existing.filter((n) => !n.url).map((n) => [n.title, n.id]));
  const urls = new Set(existing.filter((n) => n.url).map((n) => n.url));
  for (const node of nodes) {
    try {
      if (node.url) {
        if (urls.has(node.url)) { stats.already++; continue; }
        await api.bookmarks.create({ parentId, title: node.title, url: node.url });
        urls.add(node.url);
        stats.added++;
      } else {
        let id = folders.get(node.title);
        if (!id) {
          id = (await api.bookmarks.create({ parentId, title: node.title })).id;
          folders.set(node.title, id);
        }
        await mergeBookmarks(api, id, node.children ?? [], stats);
      }
    } catch {
      stats.failed++;
    }
  }
}

export async function unpackBookmarks(api, data) {
  const [root] = await api.bookmarks.getTree();
  const targets = (root.children ?? []).filter((r) => !r.unmodifiable);
  const stats = { added: 0, already: 0, failed: 0 };
  for (const [i, srcRoot] of data.roots.entries()) {
    const target = targets[i] ?? targets[1] ?? targets[0]; // bookmarks bar, other, mobile: matched by position
    await mergeBookmarks(api, target.id, srcRoot.children ?? [], stats);
  }
  return { ...stats, summary: `${plural(stats.added, "bookmark")} added` +
    (stats.already ? `, ${stats.already.toLocaleString("en-US")} already here` : "") };
}

// ---------- tabs ----------

export async function unpackTabs(api, data) {
  let opened = 0;
  for (const w of data.windows) {
    const tabs = w.tabs.filter((t) => isOpenable(t.url));
    if (!tabs.length) continue;
    const win = await api.windows.create({ url: tabs[0].url, focused: false });
    const created = [win.tabs[0]];
    for (const t of tabs.slice(1)) {
      created.push(await api.tabs.create({ windowId: win.id, url: t.url, active: false, pinned: t.pinned }));
    }
    if (tabs[0].pinned) await api.tabs.update(created[0].id, { pinned: true });
    if (api.tabGroups) {
      for (const g of w.groups ?? []) {
        const tabIds = created.filter((_, i) => tabs[i].group === g.id).map((t) => t.id);
        if (!tabIds.length) continue;
        try {
          const groupId = await api.tabs.group({ tabIds, createProperties: { windowId: win.id } });
          await api.tabGroups.update(groupId, { title: g.title, color: g.color, collapsed: g.collapsed });
        } catch { /* groups are a nicety */ }
      }
    }
    const activeIndex = Math.max(0, tabs.findIndex((t) => t.active));
    await api.tabs.update(created[activeIndex].id, { active: true });
    // Background tabs wait until you click them instead of all loading at once.
    created.forEach((t, i) => { if (i !== activeIndex) api.tabs.discard?.(t.id)?.catch?.(() => {}); });
    opened += created.length;
  }
  const windows = data.windows.filter((w) => w.tabs.some((t) => isOpenable(t.url))).length;
  return { opened, summary: `${plural(opened, "tab")} reopened in ${plural(windows, "window")}` };
}

// ---------- history ----------

export async function unpackHistory(api, data) {
  const pages = [...data.pages].sort((a, b) => (a.lastVisitTime ?? 0) - (b.lastVisitTime ?? 0));
  const { ok } = await inBatches(pages, 40, (p) => api.history.addUrl({ url: p.url }));
  return { added: ok, summary: `${plural(ok, "page")} added to history` };
}

// ---------- reading list ----------

export async function unpackReadingList(api, data) {
  const { ok } = await inBatches(data.entries, 10,
    (e) => api.readingList.addEntry({ url: e.url, title: e.title || e.url, hasBeenRead: e.hasBeenRead }));
  return { added: ok, summary: `${plural(ok, "page")} added to your reading list` };
}

// ---------- cookies ----------

export function cookieDetails(c) {
  const host = c.domain.replace(/^\./, "");
  const path = c.path || "/";
  const details = {
    url: `${c.secure ? "https" : "http"}://${host}${path}`,
    name: c.name, value: c.value, path, secure: !!c.secure, httpOnly: !!c.httpOnly,
  };
  if (c.sameSite) details.sameSite = c.sameSite;
  if (!c.hostOnly && !c.name.startsWith("__Host-")) details.domain = c.domain;
  if (!c.session && c.expirationDate) details.expirationDate = c.expirationDate;
  if (c.partitionKey) details.partitionKey = c.partitionKey;
  return details;
}

export async function unpackCookies(api, data, now = Date.now() / 1000) {
  const usable = data.cookies.filter((c) => !isGoogleHost(c.domain) && (c.session || !c.expirationDate || c.expirationDate > now));
  const sites = new Set();
  const { ok } = await inBatches(usable, 50, async (c) => {
    const set = await api.cookies.set(cookieDetails(c));
    if (set) sites.add(c.domain.replace(/^\./, ""));
    return !!set;
  });
  return { added: ok, sites: sites.size, summary: `Signed in to ${plural(sites.size, "website")}` };
}

// ---------- extensions ----------

export async function unpackExtensions(api, data, { canCheck = false } = {}) {
  let installed = new Set();
  if (canCheck) {
    try { installed = new Set((await api.management.getAll()).map((x) => x.id)); } catch { /* list them all */ }
  }
  const missing = data.list.filter((x) => !installed.has(x.id))
    .map((x) => ({ ...x, url: `https://chromewebstore.google.com/detail/${x.id}` }));
  return {
    missing,
    summary: missing.length ? `${plural(missing.length, "extension")} to add` : "All your extensions are already here",
  };
}

export const UNPACKERS = {
  bookmarks: unpackBookmarks,
  tabs: unpackTabs,
  history: unpackHistory,
  readingList: unpackReadingList,
  cookies: unpackCookies,
  extensions: unpackExtensions,
};
