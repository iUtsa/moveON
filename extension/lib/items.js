// What MoveON can carry, and what each item needs permission for.

export const ITEMS = [
  {
    key: "bookmarks", icon: "bookmark", title: "Bookmarks",
    blurb: "Every folder, merged into the new bookmarks bar.",
    permissions: ["bookmarks"],
  },
  {
    key: "tabs", icon: "tabs", title: "Open tabs & groups",
    blurb: "Your windows, pinned tabs and tab groups, reopened as they were.",
    permissions: ["tabs", "tabGroups"],
  },
  {
    key: "history", icon: "clock", title: "History",
    blurb: "So the address bar knows where you're going.",
    permissions: ["history"],
  },
  {
    key: "cookies", icon: "key", title: "Website logins",
    blurb: "Stay signed in to your sites. Your Google sign-in is left alone.",
    permissions: ["cookies"], origins: ["<all_urls>"],
  },
  {
    key: "readingList", icon: "book", title: "Reading list",
    blurb: "Pages you saved for later.",
    permissions: ["readingList"], optional: true,
  },
  {
    key: "extensions", icon: "puzzle", title: "Extensions",
    blurb: "A list with one-click Add buttons in the new profile.",
    permissions: ["management"],
  },
];

export const ITEM = Object.fromEntries(ITEMS.map((i) => [i.key, i]));

export function permissionsFor(keys) {
  const permissions = new Set();
  const origins = new Set();
  for (const k of keys) {
    for (const p of ITEM[k]?.permissions ?? []) permissions.add(p);
    for (const o of ITEM[k]?.origins ?? []) origins.add(o);
  }
  return { permissions: [...permissions], origins: [...origins] };
}

// The new profile keeps its own Google sign-in, so Google's account cookies never travel.
const GOOGLE_HOSTS =
  /(^|\.)(google(\.com|\.co)?(\.[a-z]{2})?|youtube\.com|gmail\.com|googleusercontent\.com|googleapis\.com|gstatic\.com|withgoogle\.com|google\.dev|blogger\.com|android\.com)$/;

export function isGoogleHost(domain) {
  return GOOGLE_HOSTS.test(String(domain).replace(/^\./, "").toLowerCase());
}

export function isOpenable(url) {
  return /^https?:\/\//i.test(url || "");
}

export function plural(n, word, many = word + "s") {
  return `${Number(n).toLocaleString("en-US")} ${n === 1 ? word : many}`;
}

export function browserInfo(nav = globalThis.navigator) {
  const brands = (nav?.userAgentData?.brands ?? []).map((b) => b.brand).join(" ");
  const ua = nav?.userAgent ?? "";
  if (/Edge/.test(brands) || /Edg\//.test(ua)) {
    return { name: "Microsoft Edge", passwords: "edge://wallet/passwords", store: "Edge" };
  }
  if (nav?.brave || /Brave/.test(brands)) {
    return { name: "Brave", passwords: "brave://password-manager/settings", store: "Brave" };
  }
  if (/Opera|OPR\//.test(brands + ua)) {
    return { name: "Opera", passwords: "opera://settings/passwords", store: "Opera" };
  }
  return { name: "Chrome", passwords: "chrome://password-manager/settings", store: "Chrome" };
}
