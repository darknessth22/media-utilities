// Videl QR image share (Cloudflare Worker + R2), live at https://i.videl.app.
//
// The QR Generator's Image mode uploads one photo here and encodes the short
// link it gets back. Images are public to anyone with the link and are deleted
// after 30 days (an R2 lifecycle rule on the bucket; GET also refuses older
// objects, because the rule runs up to a day late). The uploader gets a delete
// token; only its SHA-256 is stored. The apps also offer a delete link,
// /d/<id>#<token>: the token sits after "#", so it never reaches this server
// or its logs; the page's script reads it and sends the DELETE.
//
// Deploy:  npx wrangler deploy -c tools/qr_share/wrangler.toml   (from the repo root)
// One-time: npx wrangler r2 bucket create videl-qr-images
//           npx wrangler r2 bucket lifecycle add videl-qr-images expire-30d --expire-days 30

const MAX_BYTES = 10 * 1024 * 1024;
const KEEP_DAYS = 30;
const BASE = "https://i.videl.app";
// No 0/O, 1/l/I: links get read aloud and typed. 57^8 is about 1e14.
const ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
const ID_RE = /^[2-9A-HJ-NP-Za-km-z]{8}$/;
const WEB_ORIGINS = new Set(["https://app.videl.app", "https://videl-web.mostafafares080.workers.dev", "http://127.0.0.1:8765"]);

// The declared type must match the file's first bytes, so nothing but these
// four image formats is ever served from this domain.
export function sniffType(bytes) {
  const b = bytes;
  if (b.length >= 3 && b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) return "image/jpeg";
  if (b.length >= 8 && b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47) return "image/png";
  if (b.length >= 6 && b[0] === 0x47 && b[1] === 0x49 && b[2] === 0x46 && b[3] === 0x38) return "image/gif";
  if (b.length >= 12 && String.fromCharCode(...b.slice(0, 4)) === "RIFF"
      && String.fromCharCode(...b.slice(8, 12)) === "WEBP") return "image/webp";
  return null;
}

export function newId() {
  const r = crypto.getRandomValues(new Uint8Array(8));
  return Array.from(r, (x) => ALPHABET[x % ALPHABET.length]).join("");
}

// The delete page. Strings in English and Arabic, picked from the browser.
const DELETE_PAGE = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>Delete image - Videl</title>
<style>
body{margin:0;min-height:100vh;display:grid;place-items:center;font:16px/1.5 system-ui,sans-serif;background:#0f172a;color:#e2e8f0}
main{max-width:420px;padding:24px;text-align:center}
img{max-width:100%;max-height:50vh;border-radius:12px;background:#1e293b}
button{margin-top:16px;font:inherit;font-weight:600;padding:10px 22px;border:0;border-radius:999px;background:#dc2626;color:#fff;cursor:pointer}
button:disabled{opacity:.5;cursor:default}
p{color:#94a3b8}
</style></head>
<body><main><img id="pic" alt=""><h1 id="title"></h1><p id="msg"></p><button id="go" hidden></button></main>
<script src="/d.js"></script></body></html>`;

const DELETE_SCRIPT = `(() => {
  const ar = (navigator.language || "").toLowerCase().startsWith("ar");
  const t = ar ? {
    title: "حذف هذه الصورة؟", msg: "سيتوقف رمز QR الذي يشير إليها عن العمل.", go: "حذف الصورة",
    done: "تم حذف الصورة.", bad: "رابط الحذف هذا غير صالح.", gone: "الصورة محذوفة أو انتهت صلاحيتها.",
    nokey: "هذا الرابط ينقصه مفتاح الحذف.", fail: "تعذر الحذف. حاول مرة أخرى."
  } : {
    title: "Delete this image?", msg: "The QR code that points to it will stop working.", go: "Delete image",
    done: "The image was deleted.", bad: "This delete link is not valid.", gone: "This image was already deleted or has expired.",
    nokey: "This link is missing its delete key.", fail: "Could not delete. Try again."
  };
  if (ar) { document.documentElement.lang = "ar"; document.documentElement.dir = "rtl"; }
  const id = location.pathname.split("/")[2];
  const token = location.hash.slice(1);
  const $ = (k) => document.getElementById(k);
  const end = (title) => { $("title").textContent = title; $("msg").textContent = ""; $("go").hidden = true; $("pic").remove(); };
  if (!token) return end(t.nokey);
  $("title").textContent = t.title; $("msg").textContent = t.msg;
  $("pic").src = "/" + id;
  $("pic").onerror = () => end(t.gone);
  const go = $("go"); go.textContent = t.go; go.hidden = false;
  go.onclick = async () => {
    go.disabled = true;
    try {
      const r = await fetch("/" + id, { method: "DELETE", headers: { "X-Delete-Token": token } });
      if (r.status === 204) { history.replaceState(null, "", location.pathname); return end(t.done); }
      if (r.status === 403) return end(t.bad);
      if (r.status === 404) return end(t.gone);
    } catch {}
    go.disabled = false; $("msg").textContent = t.fail;
  };
})();`;

const PAGE_HEADERS = {
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "X-Frame-Options": "DENY",
  "Cache-Control": "no-store",
};

async function sha256(text) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(d), (x) => x.toString(16).padStart(2, "0")).join("");
}

export default {
  async fetch(request, env) {
    const origin = request.headers.get("Origin");
    const cors = WEB_ORIGINS.has(origin)
      ? { "Access-Control-Allow-Origin": origin, "Access-Control-Allow-Methods": "POST, DELETE",
          "Access-Control-Allow-Headers": "Content-Type, X-Delete-Token", "Access-Control-Max-Age": "86400", Vary: "Origin" }
      : {};
    const json = (status, obj) => new Response(obj ? JSON.stringify(obj) : null,
      { status, headers: { ...cors, ...(obj ? { "Content-Type": "application/json" } : {}) } });
    const path = new URL(request.url).pathname;
    const id = path.slice(1);

    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });

    if (request.method === "POST" && path === "/upload") {
      if (env.LIMITER) {
        const { success } = await env.LIMITER.limit({ key: request.headers.get("cf-connecting-ip") || "unknown" });
        if (!success) return json(429, { error: "rate_limited" });
      }
      if (Number(request.headers.get("Content-Length") || 0) > MAX_BYTES) return json(413, { error: "too_large" });
      const bytes = new Uint8Array(await request.arrayBuffer());
      if (!bytes.length) return json(400, { error: "empty" });
      if (bytes.length > MAX_BYTES) return json(413, { error: "too_large" });
      const type = sniffType(bytes);
      const declared = (request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase();
      if (!type || declared !== type) return json(400, { error: "unsupported" });

      let key = newId();
      while (await env.IMAGES.head(key)) key = newId();
      const token = Array.from(crypto.getRandomValues(new Uint8Array(16)), (x) => x.toString(16).padStart(2, "0")).join("");
      await env.IMAGES.put(key, bytes, {
        httpMetadata: { contentType: type },
        customMetadata: { token: await sha256(token) },
      });
      const expires = new Date(Date.now() + KEEP_DAYS * 86400_000).toISOString();
      return json(201, { url: `${BASE}/${key}`, id: key, delete_token: token, expires_at: expires });
    }

    if (request.method === "DELETE" && ID_RE.test(id)) {
      const obj = await env.IMAGES.head(id);
      if (!obj) return json(404, { error: "not_found" });
      if (obj.customMetadata?.token !== await sha256(request.headers.get("X-Delete-Token") || "")) {
        return json(403, { error: "forbidden" });
      }
      await env.IMAGES.delete(id);
      return json(204);
    }

    if (request.method === "GET" && path === "/") return Response.redirect("https://videl.app", 302);

    if (request.method === "GET" && path === "/d.js") {
      return new Response(DELETE_SCRIPT, { headers: { ...PAGE_HEADERS, "Content-Type": "text/javascript; charset=utf-8" } });
    }
    if (request.method === "GET" && path.startsWith("/d/") && ID_RE.test(path.slice(3))) {
      return new Response(DELETE_PAGE, { headers: { ...PAGE_HEADERS,
        "Content-Type": "text/html; charset=utf-8",
        "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; img-src 'self'; "
          + "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
      } });
    }

    if ((request.method === "GET" || request.method === "HEAD") && ID_RE.test(id)) {
      const obj = await env.IMAGES.get(id);
      if (obj && Date.now() - obj.uploaded.getTime() < KEEP_DAYS * 86400_000) {
        return new Response(request.method === "HEAD" ? null : obj.body, {
          headers: {
            "Content-Type": obj.httpMetadata.contentType,
            "Content-Length": String(obj.size),
            "Cache-Control": "public, max-age=3600",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Content-Disposition": "inline",
          },
        });
      }
    }
    return new Response("This image has expired or was deleted.", {
      status: 404, headers: { "Content-Type": "text/plain; charset=utf-8" } });
  },
};
