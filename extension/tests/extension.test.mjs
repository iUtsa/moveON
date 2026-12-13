// Run: node --test extension/tests
import { test } from "node:test";
import assert from "node:assert/strict";

import { makeCode, seal, unseal, normalizeCode, WrongCodeError } from "../lib/crypto.js";
import { isGoogleHost, permissionsFor } from "../lib/items.js";
import { packBookmarks, packCookies, packTabs, packExtensions } from "../lib/pack.js";
import { cookieDetails, unpackBookmarks, unpackCookies, unpackTabs, unpackHistory } from "../lib/unpack.js";

// ---------- a tiny fake browser ----------

function fakeBrowser({ bookmarks } = {}) {
  let nextId = 100;
  const tree = bookmarks ?? [{ id: "0", title: "", children: [
    { id: "1", title: "Bookmarks bar", children: [] },
    { id: "2", title: "Other bookmarks", children: [] },
    { id: "3", title: "Mobile bookmarks", children: [] },
  ] }];
  const find = (id, nodes = tree) => {
    for (const n of nodes) {
      if (n.id === id) return n;
      const hit = n.children && find(id, n.children);
      if (hit) return hit;
    }
  };
  const log = { cookies: [], history: [], windows: [], groups: [] };
  return {
    log, tree,
    bookmarks: {
      getTree: async () => tree,
      getChildren: async (id) => find(id).children ?? [],
      create: async ({ parentId, title, url }) => {
        const node = { id: String(nextId++), title, ...(url ? { url } : { children: [] }) };
        find(parentId).children.push(node);
        return node;
      },
    },
    cookies: {
      set: async (d) => { log.cookies.push(d); return d.name === "reject" ? null : d; },
      getAll: async (q) => (q.partitionKey ? [] : log.allCookies ?? []),
    },
    history: { addUrl: async ({ url }) => { log.history.push(url); } },
    windows: {
      create: async ({ url }) => {
        const w = { id: nextId++, tabs: [{ id: nextId++, url }] };
        log.windows.push(w);
        return w;
      },
      getAll: async () => log.allWindows ?? [],
    },
    tabs: {
      create: async ({ windowId, url, pinned }) => {
        const t = { id: nextId++, url, pinned };
        log.windows.find((w) => w.id === windowId).tabs.push(t);
        return t;
      },
      update: async () => {},
      discard: async () => {},
      group: async ({ tabIds }) => { log.groups.push({ tabIds }); return nextId++; },
    },
    tabGroups: {
      update: async (id, props) => { log.groups.at(-1).props = props; },
      query: async () => log.allGroups ?? [],
    },
    management: { getAll: async () => log.allExtensions ?? [] },
  };
}

// ---------- crypto ----------

test("codes are 16 unambiguous characters in groups of four", () => {
  const code = makeCode();
  assert.match(code, /^[2-9A-HJKMNP-TV-Z]{4}(-[2-9A-HJKMNP-TV-Z]{4}){3}$/);
  assert.notEqual(makeCode(), code);
  assert.equal(normalizeCode(" k7qf 9xme-2hpa t4wz "), "K7QF9XME2HPAT4WZ");
});

test("a pack opens with its code (typed loosely) and not with another", async () => {
  const data = { hello: "world", n: [1, 2, 3], text: "ü 🏠".repeat(1000) };
  const code = makeCode();
  const file = await seal(data, code);
  assert.ok(!file.includes("world"), "contents must not be readable");
  assert.deepEqual(await unseal(file, code.toLowerCase().replaceAll("-", " ")), data);
  await assert.rejects(unseal(file, makeCode()), WrongCodeError);
  await assert.rejects(unseal("not json", code), /isn't a MoveON file/);
});

// ---------- items ----------

test("Google sign-in cookies never travel; other sites do", () => {
  for (const h of [".google.com", "accounts.google.com", "google.co.uk", ".youtube.com", "mail.google.com", "www.google.de"]) {
    assert.ok(isGoogleHost(h), h);
  }
  for (const h of [".github.com", "canvas.example.edu", "notgoogle.com", "google.example.org"]) {
    assert.ok(!isGoogleHost(h), h);
  }
});

test("permissions are requested only for chosen items", () => {
  assert.deepEqual(permissionsFor(["bookmarks"]), { permissions: ["bookmarks"], origins: [] });
  assert.deepEqual(permissionsFor(["cookies", "tabs"]).origins, ["<all_urls>"]);
});

// ---------- bookmarks ----------

test("bookmarks merge into matching roots and folders, without duplicates, skipping managed ones", async () => {
  const src = fakeBrowser({ bookmarks: [{ id: "0", children: [
    { id: "1", title: "Bar", children: [
      { id: "10", title: "GitHub", url: "https://github.com/" },
      { id: "11", title: "School", children: [{ id: "12", title: "Canvas", url: "https://canvas.example.edu/" }] },
    ] },
    { id: "2", title: "Other", children: [{ id: "13", title: "Recipes", url: "https://food.example/" }] },
    { id: "9", title: "Managed", unmodifiable: "managed", children: [{ id: "14", title: "IT", url: "https://it.example/" }] },
  ] }] });
  const pack = await packBookmarks(src);
  assert.equal(pack.count, 3);

  const dst = fakeBrowser();
  dst.tree[0].children[0].children.push({ id: "50", title: "GitHub", url: "https://github.com/" });
  const first = await unpackBookmarks(dst, pack);
  assert.equal(first.added, 2);
  assert.equal(first.already, 1);
  const bar = dst.tree[0].children[0].children;
  assert.deepEqual(bar.map((n) => n.title), ["GitHub", "School"]);
  assert.equal(bar[1].children[0].url, "https://canvas.example.edu/");
  assert.equal(dst.tree[0].children[1].children[0].url, "https://food.example/");

  const again = await unpackBookmarks(dst, pack);
  assert.equal(again.added, 0, "unpacking twice adds nothing");
});

// ---------- cookies ----------

test("cookies keep their scope, security and expiry", () => {
  assert.deepEqual(cookieDetails({ domain: ".github.com", name: "sid", value: "v", path: "/", secure: true,
    httpOnly: true, sameSite: "lax", hostOnly: false, session: false, expirationDate: 2e9 }), {
    url: "https://github.com/", name: "sid", value: "v", path: "/", secure: true, httpOnly: true,
    sameSite: "lax", domain: ".github.com", expirationDate: 2e9 });
  const host = cookieDetails({ domain: "app.example", name: "__Host-x", value: "1", path: "/", secure: true,
    hostOnly: true, session: true });
  assert.equal(host.domain, undefined);
  assert.equal(host.expirationDate, undefined);
});

test("packing cookies drops Google and expired ones; unpacking counts sites", async () => {
  const b = fakeBrowser();
  const base = { path: "/", secure: true, httpOnly: false, sameSite: "lax", hostOnly: false, session: false, expirationDate: 2e9 };
  b.log.allCookies = [
    { ...base, domain: ".github.com", name: "a", value: "1" },
    { ...base, domain: ".github.com", name: "b", value: "2" },
    { ...base, domain: ".google.com", name: "SID", value: "x" },
    { ...base, domain: "old.example", name: "c", value: "3", expirationDate: 1 },
    { ...base, domain: "shop.example", name: "reject", value: "4" },
  ];
  const pack = await packCookies(b);
  assert.equal(pack.count, 3);
  assert.equal(pack.sites, 2);
  const dst = fakeBrowser();
  const r = await unpackCookies(dst, pack);
  assert.equal(r.added, 2);
  assert.equal(r.sites, 1);
});

// ---------- tabs ----------

test("tabs reopen per window with pins and groups; MoveON's own tab is left out", async () => {
  const src = fakeBrowser();
  src.log.allWindows = [{ id: 1, focused: true, tabs: [
    { url: "https://github.com/", pinned: true, groupId: -1 },
    { url: "https://canvas.example.edu/", groupId: 7, active: true },
    { url: "https://docs.example/", groupId: 7 },
    { url: "chrome-extension://self/app.html", groupId: -1 },
    { url: "chrome://settings", groupId: -1 },
  ] }];
  src.log.allGroups = [{ id: 7, windowId: 1, title: "School", color: "blue", collapsed: false }];
  const pack = await packTabs(src, "chrome-extension://self/");
  assert.equal(pack.count, 3);

  const dst = fakeBrowser();
  const r = await unpackTabs(dst, pack);
  assert.equal(r.opened, 3);
  assert.deepEqual(dst.log.windows[0].tabs.map((t) => t.url),
    ["https://github.com/", "https://canvas.example.edu/", "https://docs.example/"]);
  assert.equal(dst.log.groups[0].tabIds.length, 2);
  assert.equal(dst.log.groups[0].props.title, "School");
});

// ---------- history / extensions ----------

test("history is added oldest first so recent pages rank highest", async () => {
  const dst = fakeBrowser();
  await unpackHistory(dst, { pages: [{ url: "https://b/", lastVisitTime: 2 }, { url: "https://a/", lastVisitTime: 1 }] });
  assert.deepEqual(dst.log.history, ["https://a/", "https://b/"]);
});

test("only extensions the user installed from a store are listed", async () => {
  const b = fakeBrowser();
  b.log.allExtensions = [
    { id: "self", name: "MoveON", installType: "normal", type: "extension" },
    { id: "x", name: "Dark Reader", installType: "normal", type: "extension" },
    { id: "y", name: "School Policy", installType: "admin", type: "extension" },
    { id: "z", name: "My Unpacked Thing", installType: "development", type: "extension" },
  ];
  const r = await packExtensions(b, "self");
  assert.deepEqual(r.list.map((x) => x.name), ["Dark Reader"]);
});
