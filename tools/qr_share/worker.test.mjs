// Run: node tools/qr_share/worker.test.mjs
import assert from "node:assert/strict";
import worker, { newId, sniffType } from "./worker.js";

const MAX_BYTES = 10 * 1024 * 1024;  // same as the worker (constants can't be exported: workerd rejects them)

const PNG = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 1, 2, 3]);
const JPG = new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0, 0]);
const WEBP = new TextEncoder().encode("RIFF\0\0\0\0WEBPVP8 ");
assert.equal(sniffType(PNG), "image/png");
assert.equal(sniffType(JPG), "image/jpeg");
assert.equal(sniffType(WEBP), "image/webp");
assert.equal(sniffType(new TextEncoder().encode("GIF89a")), "image/gif");
assert.equal(sniffType(new TextEncoder().encode("<svg onload=x>")), null);
assert.match(newId(), /^[2-9A-HJ-NP-Za-km-z]{8}$/);

// In-memory stand-in for the R2 binding.
const store = new Map();
const IMAGES = {
  async head(k) { return store.get(k) || null; },
  async get(k) { const o = store.get(k); return o && { ...o, body: o.bytes }; },
  async put(k, bytes, opts) { store.set(k, { bytes, size: bytes.length, uploaded: new Date(), ...opts }); },
  async delete(k) { store.delete(k); },
};
const env = { IMAGES };
const call = (method, path, body, headers = {}) =>
  worker.fetch(new Request(`https://i.videl.app${path}`, { method, body, headers }), env);

let r = await call("POST", "/upload", PNG, { "Content-Type": "image/png" });
assert.equal(r.status, 201);
const up = await r.json();
assert.match(up.url, /^https:\/\/i\.videl\.app\/[2-9A-HJ-NP-Za-km-z]{8}$/);
assert.equal(up.url.slice(-8), up.id);
assert.ok(Date.parse(up.expires_at) > Date.now() + 29 * 86400_000);
assert.notEqual(store.get(up.id).customMetadata.token, up.delete_token);   // only the hash is kept

r = await call("GET", `/${up.id}`);
assert.equal(r.status, 200);
assert.equal(r.headers.get("Content-Type"), "image/png");
assert.equal(r.headers.get("X-Content-Type-Options"), "nosniff");
assert.deepEqual(new Uint8Array(await r.arrayBuffer()), PNG);

// Wrong declared type, disguised HTML, empty, too large.
assert.equal((await call("POST", "/upload", PNG, { "Content-Type": "image/jpeg" })).status, 400);
assert.equal((await call("POST", "/upload", new TextEncoder().encode("<html>"), { "Content-Type": "image/png" })).status, 400);
assert.equal((await call("POST", "/upload", new Uint8Array(0), { "Content-Type": "image/png" })).status, 400);
const big = new Uint8Array(MAX_BYTES + 1); big.set(PNG);
assert.equal((await call("POST", "/upload", big, { "Content-Type": "image/png" })).status, 413);

// Older than 30 days: gone even if the lifecycle rule hasn't run yet.
store.get(up.id).uploaded = new Date(Date.now() - 31 * 86400_000);
assert.equal((await call("GET", `/${up.id}`)).status, 404);
store.get(up.id).uploaded = new Date();

// Delete needs the token.
assert.equal((await call("DELETE", `/${up.id}`, null, { "X-Delete-Token": "nope" })).status, 403);
assert.equal((await call("DELETE", `/${up.id}`, null, { "X-Delete-Token": up.delete_token })).status, 204);
assert.equal((await call("GET", `/${up.id}`)).status, 404);
assert.equal((await call("DELETE", `/${up.id}`, null, { "X-Delete-Token": up.delete_token })).status, 404);

// CORS only for the web app.
r = await worker.fetch(new Request("https://i.videl.app/upload", { method: "OPTIONS", headers: { Origin: "https://app.videl.app" } }), env);
assert.equal(r.headers.get("Access-Control-Allow-Origin"), "https://app.videl.app");
r = await worker.fetch(new Request("https://i.videl.app/upload", { method: "OPTIONS", headers: { Origin: "https://evil.example" } }), env);
assert.equal(r.headers.get("Access-Control-Allow-Origin"), null);

// Rate limit.
const limited = { IMAGES, LIMITER: { limit: async () => ({ success: false }) } };
r = await worker.fetch(new Request("https://i.videl.app/upload", { method: "POST", body: PNG, headers: { "Content-Type": "image/png" } }), limited);
assert.equal(r.status, 429);

// Images are sandboxed; the delete page and its script are served with a tight CSP.
r = await call("POST", "/upload", PNG, { "Content-Type": "image/png" });
const up2 = await r.json();
assert.match((await call("GET", `/${up2.id}`)).headers.get("Content-Security-Policy"), /sandbox/);
r = await call("GET", `/d/${up2.id}`);
assert.equal(r.status, 200);
assert.match(r.headers.get("Content-Type"), /text\/html/);
assert.match(r.headers.get("Content-Security-Policy"), /script-src 'self'/);
assert.equal(r.headers.get("Referrer-Policy"), "no-referrer");
assert.match(await r.text(), /<script src="\/d.js">/);
r = await call("GET", "/d.js");
assert.match(r.headers.get("Content-Type"), /javascript/);
new Function(await r.text());  // parses
assert.equal((await call("GET", "/d/not-an-id")).status, 404);

console.log("qr_share: all tests passed");
