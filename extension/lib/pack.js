// Collect data from the current profile. `api` is the `chrome` object (injected so tests can fake it).

import { isGoogleHost, isOpenable } from "./items.js";

function stripBookmark(node) {
  if (node.url) return { title: node.title, url: node.url };
  return { title: node.title, children: (node.children ?? []).map(stripBookmark) };
}

function countBookmarks(nodes) {
  return nodes.reduce((n, b) => n + (b.url ? 1 : countBookmarks(b.children ?? [])), 0);
}

export async function packBookmarks(api) {
  const [root] = await api.bookmarks.getTree();
  // Skip roots the browser manages itself (e.g. a school's managed bookmarks).
  const roots = (root.children ?? []).filter((r) => !r.unmodifiable).map(stripBookmark);
  return { roots, count: countBookmarks(roots) };
}

export async function packTabs(api, selfUrl = "") {
  const windows = await api.windows.getAll({ populate: true, windowTypes: ["normal"] });
  const groups = api.tabGroups ? await api.tabGroups.query({}) : [];
  const out = [];
  for (const w of windows) {
    if (w.incognito) continue;
    const tabs = (w.tabs ?? [])
      .map((t) => ({ url: t.url || t.pendingUrl, title: t.title, pinned: !!t.pinned, active: !!t.active,
                     group: t.groupId >= 0 ? t.groupId : null }))
      .filter((t) => isOpenable(t.url) && !(selfUrl && t.url.startsWith(selfUrl)));
    if (!tabs.length) continue;
    out.push({
      focused: !!w.focused, state: w.state,
      tabs,
      groups: groups.filter((g) => g.windowId === w.id)
        .map((g) => ({ id: g.id, title: g.title, color: g.color, collapsed: !!g.collapsed })),
    });
  }
  return { windows: out, count: out.reduce((n, w) => n + w.tabs.length, 0) };
}

export async function packHistory(api, maxResults = 100_000) {
  const items = await api.history.search({ text: "", startTime: 0, maxResults });
  const pages = items
    .filter((h) => isOpenable(h.url))
    .map((h) => ({ url: h.url, title: h.title, lastVisitTime: h.lastVisitTime,
                   visitCount: h.visitCount, typedCount: h.typedCount }));
  return { pages, count: pages.length };
}

export async function packReadingList(api) {
  const entries = (await api.readingList.query({})).map((e) => ({ url: e.url, title: e.title, hasBeenRead: !!e.hasBeenRead }));
  return { entries, count: entries.length };
}

export async function packCookies(api, now = Date.now() / 1000) {
  const seen = new Map();
  const add = (list) => {
    for (const c of list ?? []) {
      const key = [c.domain, c.name, c.path, c.partitionKey?.topLevelSite ?? ""].join("\u0000");
      seen.set(key, c);
    }
  };
  add(await api.cookies.getAll({}));
  try {
    add(await api.cookies.getAll({ partitionKey: {} })); // partitioned cookies (Chrome 119+)
  } catch { /* older browsers */ }

  const cookies = [];
  const sites = new Set();
  for (const c of seen.values()) {
    if (isGoogleHost(c.domain)) continue;
    if (!c.session && c.expirationDate && c.expirationDate < now) continue;
    const { domain, name, value, path, secure, httpOnly, sameSite, hostOnly, session, expirationDate, partitionKey } = c;
    cookies.push({ domain, name, value, path, secure, httpOnly, sameSite, hostOnly, session, expirationDate,
                   ...(partitionKey ? { partitionKey } : {}) });
    sites.add(domain.replace(/^\./, ""));
  }
  return { cookies, count: cookies.length, sites: sites.size };
}

export async function packExtensions(api, selfId = "") {
  const all = await api.management.getAll();
  const list = all
    .filter((x) => x.id !== selfId && x.installType === "normal" && (x.type === "extension" || x.type === "theme"))
    .map((x) => ({ id: x.id, name: x.name, type: x.type, enabled: x.enabled, description: x.shortName || x.description || "" }))
    .sort((a, b) => a.name.localeCompare(b.name));
  return { list, count: list.length };
}

export const PACKERS = {
  bookmarks: (api) => packBookmarks(api),
  tabs: (api, ctx) => packTabs(api, ctx.selfUrl),
  history: (api) => packHistory(api),
  readingList: (api) => packReadingList(api),
  cookies: (api) => packCookies(api),
  extensions: (api, ctx) => packExtensions(api, ctx.selfId),
};
