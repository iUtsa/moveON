// Seal a pack with a one-time code: gzip -> AES-256-GCM, key from PBKDF2-SHA256 (600k rounds).
// Works in the browser and in Node 18+ (both have Web Crypto and CompressionStream).

const ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"; // no 0/O, 1/I/L, U: easy to read aloud
const ITERATIONS = 600_000;

export class WrongCodeError extends Error {
  constructor() {
    super("That code doesn't open this file. Check it and try again.");
    this.name = "WrongCodeError";
  }
}

export function makeCode(length = 16) {
  let out = "";
  while (out.length < length) {
    for (const b of crypto.getRandomValues(new Uint8Array(length * 2))) {
      if (b < 240 && out.length < length) out += ALPHABET[b % 30]; // 240 = 8 * 30, so no bias
    }
  }
  return formatCode(out);
}

export function normalizeCode(code) {
  return String(code).toUpperCase().replace(/[^0-9A-Z]/g, "");
}

export function formatCode(code) {
  return normalizeCode(code).match(/.{1,4}/g)?.join("-") ?? "";
}

async function pipe(bytes, transform) {
  const stream = new Blob([bytes]).stream().pipeThrough(transform);
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

export function toBase64(bytes) {
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

export function fromBase64(b64) {
  const s = atob(b64);
  const out = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
  return out;
}

async function deriveKey(code, salt, iterations) {
  const material = await crypto.subtle.importKey(
    "raw", new TextEncoder().encode(normalizeCode(code)), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey(
    { name: "PBKDF2", hash: "SHA-256", salt, iterations },
    material, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
}

/** Returns the text of a .moveon file. */
export async function seal(data, code) {
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const packed = await pipe(new TextEncoder().encode(JSON.stringify(data)), new CompressionStream("gzip"));
  const key = await deriveKey(code, salt, ITERATIONS);
  const cipher = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, packed));
  return JSON.stringify({
    moveon: 1,
    note: "A MoveON pack. Open it with the MoveON extension and its code: https://github.com/iUtsa/moveON",
    kdf: { name: "PBKDF2-SHA256", iterations: ITERATIONS, salt: toBase64(salt) },
    cipher: { name: "AES-256-GCM", iv: toBase64(iv) },
    data: toBase64(cipher),
  });
}

/** Opens the text of a .moveon file. Throws WrongCodeError if the code is wrong. */
export async function unseal(text, code) {
  let env;
  try {
    env = JSON.parse(text);
  } catch {
    throw new Error("This isn't a MoveON file.");
  }
  if (env?.moveon !== 1 || !env.data) throw new Error("This isn't a MoveON file (or it's from a newer version).");
  const key = await deriveKey(code, fromBase64(env.kdf.salt), env.kdf.iterations);
  let packed;
  try {
    packed = await crypto.subtle.decrypt({ name: "AES-GCM", iv: fromBase64(env.cipher.iv) }, key, fromBase64(env.data));
  } catch {
    throw new WrongCodeError();
  }
  const json = await pipe(new Uint8Array(packed), new DecompressionStream("gzip"));
  return JSON.parse(new TextDecoder().decode(json));
}
