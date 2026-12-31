// QR Generator: make a QR code (text, link, Wi-Fi, contact, email, SMS or an uploaded
// image) with the user's colours, dot style and a centre logo, drawn on a canvas; or
// read codes from a picture. The same design as the desktop and Android apps (one
// shared spec). It is free: it has its own page (render below), never goes through the
// workspace and never calls allowJob, so it doesn't use a daily job. Only the Image
// mode sends anything anywhere, after the user confirms. Reading happens on the device.
import qrcode from "../../vendor/qrcode-generator-2.0.4.mjs";
import { h, icon, saveBlob, fmtBytes, bindDrop } from "../ui.js";
import { loadBitmap } from "./image.js";

// The library turns each character into one byte (Latin-1). UTF-8 keeps Arabic
// and emoji readable; phone scanners read byte-mode codes as UTF-8.
qrcode.stringToBytes = (s) => Array.from(new TextEncoder().encode(s));

// The image server: Cloudflare Worker videl-qr-share (tools/qr_share/).
const SERVER = "https://i.videl.app";
const UPLOAD_TYPES = ["image/jpeg", "image/png", "image/webp", "image/gif"];
const MAX_BYTES = 10 * 1024 * 1024;
const SIZES = [512, 1024, 2048];
const VIDEL_LOGO = new URL("assets/videl-logo.png", document.baseURI).href;
// The reader-only ZXing-C++ build (zxing-wasm, MIT; ZXing-C++ Apache-2.0), self-hosted.
const ZXING = "../../vendor/zxing-wasm/zxing-reader-3.1.9.mjs";
const ZXING_WASM = new URL("../../vendor/zxing-wasm/zxing_reader-3.1.9.wasm", import.meta.url).href;

// The web app has no language switch yet, so this tool follows the browser's language.
const STRINGS = {
  en: {
    name: "QR Generator",
    blurb: "Make a QR code for text, a link, Wi-Fi, a contact or an image, or read one from a picture.",
    takesLabel: "Takes ", takes: "Text, links, Wi-Fi, contacts or a picture",
    givesLabel: "Gives ", gives: "QR code PNG or SVG",
    back: "All tools",
    area: "Create or read", create: "Create", read: "Read",
    content: "Content", text: "Text", link: "Link", wifi: "Wi-Fi", contact: "Contact", email: "Email", sms: "SMS", image: "Image",
    textPh: "Type or paste the text", linkPh: "example.com/page",
    ssid: "Network name", pass: "Password", sec: "Security", secNone: "None", hidden: "Hidden network",
    first: "First name", last: "Last name", phone: "Phone", mail: "Email", org: "Company", title: "Job title", url: "Website", adr: "Address",
    to: "Email address", subject: "Subject", body: "Message", num: "Phone number", msg: "Message",
    pickImage: "Choose an image",
    notice: "This image will be uploaded to Videl's server. Anyone with the code can open it. It is deleted automatically after 30 days.",
    upload: "Upload image", uploading: "Uploading…", uploaded: "Uploaded:",
    del: "Delete from server", deleted: "Deleted from the server.", delFail: "Couldn't delete it. Try again.",
    copyDel: "Copy delete link", delHint: "Keep this link to delete the image later, even after closing Videl.",
    badType: "Use a JPG, PNG, WebP or GIF image",
    tooLarge: "This image is over 10 MB. Use a smaller one.",
    rateLimited: "Too many uploads. Try again in a minute.",
    offline: "Couldn't reach Videl's server. Check your internet connection and try again.",
    tooLong: "Too much text for one QR code",
    emptyText: "Type something to make a code.", emptyImage: "Upload an image to make its code.",
    emptyWifi: "Type the network name to make a code.", emptyContact: "Add a name, phone number or email to make a code.",
    emptyEmail: "Type the email address to make a code.", emptySms: "Type the phone number to make a code.",
    dots: "Dots", square: "Square", round: "Rounded",
    logo: "Logo", logoVidel: "Videl logo", logoNone: "No logo",
    fg: "Code colour", bg: "Background",
    solid: "Solid", linear: "Linear", radial: "Radial", start: "Start", end: "End", angle: "Angle",
    emailHint: "Some phone cameras open only the address. Scanner apps and Google Lens usually fill the subject and message too.",
    warn: "Some phones may not read this code. Use a darker code colour on a light background.",
    size: "Size", px: (n) => `${n} px`,
    save: "Save PNG", saveSvg: "Save SVG", copy: "Copy image", copied: "Copied.", copyFail: "Couldn't copy. Use Save PNG instead.",
    copyTextFail: "Couldn't copy. Select the text and copy it instead.",
    preview: "QR code preview",
    readTitle: "Drop, paste or choose a picture of a QR code", readNote: "It is read on your device. Nothing is uploaded.",
    pickPicture: "Choose a picture", reading: "Reading…",
    none: "No QR code found. Try a sharper or larger picture.",
    openFail: "Couldn't open this picture. Use a JPG, PNG, WebP or GIF image.",
    loadFail: "Couldn't load the QR reader. Check your internet connection and try again.",
    found: (n) => (n === 1 ? "1 code found" : `${n} codes found`),
    kinds: { url: "Link", wifi: "Wi-Fi network", contact: "Contact", email: "Email", sms: "SMS", tel: "Phone number", text: "Text" },
    network: "Network", security: "Security", who: "Name", address: "Address", number: "Number", message: "Message",
    open: "Open link", copyBtn: "Copy", copyPass: "Copy password", copyText: "Copy text", openMail: "Open email app", saveVcf: "Save contact",
  },
  ar: {
    name: "مولّد رموز QR",
    blurb: "أنشئ رمز QR لنص أو رابط أو شبكة Wi-Fi أو جهة اتصال أو صورة، أو اقرأ رمزًا من صورة.",
    takesLabel: "يأخذ ", takes: "نصًا أو روابط أو Wi-Fi أو جهات اتصال أو صورة",
    givesLabel: "يعطي ", gives: "رمز QR بصيغة PNG أو SVG",
    back: "كل الأدوات",
    area: "إنشاء أو قراءة", create: "إنشاء", read: "قراءة",
    content: "المحتوى", text: "نص", link: "رابط", wifi: "Wi-Fi", contact: "جهة اتصال", email: "بريد", sms: "SMS", image: "صورة",
    textPh: "اكتب النص أو الصقه هنا", linkPh: "example.com/page",
    ssid: "اسم الشبكة", pass: "كلمة المرور", sec: "الحماية", secNone: "بدون", hidden: "شبكة مخفية",
    first: "الاسم الأول", last: "اسم العائلة", phone: "الهاتف", mail: "البريد الإلكتروني", org: "الشركة", title: "المسمّى الوظيفي", url: "الموقع الإلكتروني", adr: "العنوان",
    to: "عنوان البريد الإلكتروني", subject: "الموضوع", body: "الرسالة", num: "رقم الهاتف", msg: "الرسالة",
    pickImage: "اختر صورة",
    notice: "سيتم رفع هذه الصورة إلى خادم Videl. يمكن لأي شخص لديه الرمز فتحها. تُحذف تلقائيًا بعد 30 يومًا.",
    upload: "رفع الصورة", uploading: "جارٍ الرفع…", uploaded: "تم الرفع:",
    del: "حذف من الخادم", deleted: "تم الحذف من الخادم.", delFail: "تعذّر الحذف. حاول مرة أخرى.",
    copyDel: "نسخ رابط الحذف", delHint: "احتفظ بهذا الرابط لحذف الصورة لاحقًا، حتى بعد إغلاق Videl.",
    badType: "استخدم صورة JPG أو PNG أو WebP أو GIF",
    tooLarge: "حجم هذه الصورة أكبر من 10 ميغابايت. استخدم صورة أصغر.",
    rateLimited: "عمليات رفع كثيرة. حاول مرة أخرى بعد دقيقة.",
    offline: "تعذّر الوصول إلى خادم Videl. تحقّق من اتصالك بالإنترنت وحاول مرة أخرى.",
    tooLong: "النص أطول من أن يتّسع له رمز QR واحد",
    emptyText: "اكتب شيئًا لإنشاء رمز.", emptyImage: "ارفع صورة لإنشاء رمزها.",
    emptyWifi: "اكتب اسم الشبكة لإنشاء رمز.", emptyContact: "أضف اسمًا أو رقم هاتف أو بريدًا إلكترونيًا لإنشاء رمز.",
    emptyEmail: "اكتب عنوان البريد الإلكتروني لإنشاء رمز.", emptySms: "اكتب رقم الهاتف لإنشاء رمز.",
    dots: "النقاط", square: "مربّعة", round: "دائرية",
    logo: "الشعار", logoVidel: "شعار Videl", logoNone: "بدون شعار",
    fg: "لون الرمز", bg: "الخلفية",
    solid: "موحّد", linear: "خطّي", radial: "شعاعي", start: "البداية", end: "النهاية", angle: "الزاوية",
    emailHint: "بعض كاميرات الهواتف تفتح العنوان فقط. تطبيقات قراءة الرموز وGoogle Lens تملأ الموضوع والرسالة عادةً أيضًا.",
    warn: "قد لا تتمكّن بعض الهواتف من قراءة هذا الرمز. استخدم لونًا أغمق للرمز على خلفية فاتحة.",
    size: "الحجم", px: (n) => `${n} بكسل`,
    save: "حفظ PNG", saveSvg: "حفظ SVG", copy: "نسخ الصورة", copied: "تم النسخ.", copyFail: "تعذّر النسخ. استخدم حفظ PNG بدلًا من ذلك.",
    copyTextFail: "تعذّر النسخ. حدّد النص وانسخه يدويًا.",
    preview: "معاينة رمز QR",
    readTitle: "أفلت صورة رمز QR أو الصقها أو اخترها", readNote: "تتم القراءة على جهازك. لا يُرفع أي شيء.",
    pickPicture: "اختر صورة", reading: "جارٍ القراءة…",
    none: "لم يُعثر على رمز QR. جرّب صورة أوضح أو أكبر.",
    openFail: "تعذّر فتح هذه الصورة. استخدم صورة JPG أو PNG أو WebP أو GIF.",
    loadFail: "تعذّر تحميل قارئ الرموز. تحقّق من اتصالك بالإنترنت وحاول مرة أخرى.",
    found: (n) => `عدد الرموز: ${n}`,
    kinds: { url: "رابط", wifi: "شبكة Wi-Fi", contact: "جهة اتصال", email: "بريد إلكتروني", sms: "رسالة SMS", tel: "رقم هاتف", text: "نص" },
    network: "الشبكة", security: "الحماية", who: "الاسم", address: "العنوان", number: "الرقم", message: "الرسالة",
    open: "فتح الرابط", copyBtn: "نسخ", copyPass: "نسخ كلمة المرور", copyText: "نسخ النص", openMail: "فتح تطبيق البريد", saveVcf: "حفظ جهة الاتصال",
  },
};
const AR = /^ar\b/i.test(navigator.language || "");
const t = STRINGS[AR ? "ar" : "en"];

/** The link as typed, with https:// added when it has no scheme ("host:8080" is not one). */
export const withScheme = (s) => (/^[a-z][a-z\d+.-]*:(?!\d)/i.test(s) ? s : `https://${s}`);

// Payloads. Every platform must produce byte-identical text (shared spec, version 2).
// Each returns "" while a required field is empty.
const wifiEsc = (s) => s.replace(/[\\;,":]/g, "\\$&");
/** WIFI:T:<WPA|WEP|nopass>;S:<ssid>;P:<password>;H:true;; (P only with security, H only when hidden). */
export function wifiPayload({ ssid = "", pass = "", sec = "WPA", hidden = false }) {
  if (!ssid) return "";
  return `WIFI:T:${sec};S:${wifiEsc(ssid)};${sec === "nopass" ? "" : `P:${wifiEsc(pass)};`}${hidden ? "H:true;" : ""};`;
}

const vEsc = (s) => s.replace(/\\/g, "\\\\").replace(/,/g, "\\,").replace(/;/g, "\\;").replace(/\r\n|\r|\n/g, "\\n");
/** vCard 3.0, CRLF lines. N and FN always; the other lines only when filled. */
export function vcardPayload(fields) {
  // Every field trimmed (phone keyboards add a trailing space), as on desktop and Android.
  const { first = "", last = "", phone = "", email = "", org = "", title = "", url = "", adr = "" } =
    Object.fromEntries(Object.entries(fields).map(([k, v]) => [k, String(v ?? "").trim()]));
  if (!(first || last || phone || email)) return "";
  const line = (tag, v) => (v ? [`${tag}:${vEsc(v)}`] : []);
  return ["BEGIN:VCARD", "VERSION:3.0", `N:${vEsc(last)};${vEsc(first)};;;`, `FN:${vEsc(`${first} ${last}`.trim())}`,
    ...line("ORG", org), ...line("TITLE", title), ...line("TEL;TYPE=CELL", phone), ...line("EMAIL", email), ...line("URL", url),
    ...(adr ? [`ADR;TYPE=WORK:;;${vEsc(adr)};;;;`] : []), "END:VCARD"].join("\r\n");
}

// RFC 3986: encodeURIComponent leaves !'()* alone, which are reserved there.
const pct = (s) => encodeURIComponent(s).replace(/[!'()*]/g, (c) => `%${c.charCodeAt(0).toString(16).toUpperCase()}`);
/** mailto:<address>?subject=..&body=.. (empty parameters left out). */
export function emailPayload({ to = "", subject = "", body = "" }) {
  to = to.trim();
  if (!to) return "";
  const q = [subject && `subject=${pct(subject)}`, body && `body=${pct(body)}`].filter(Boolean).join("&");
  return `mailto:${to}${q ? `?${q}` : ""}`;
}

/** SMSTO:<number>:<message>; the number keeps only digits and one leading +. */
export function smsPayload({ num = "", msg = "" }) {
  const digits = num.replace(/\D/g, "");
  if (!digits) return "";
  return `SMSTO:${num.trim().startsWith("+") ? "+" : ""}${digits}:${msg}`;
}

// Reading: what a decoded text is, for the actions shown under it.
/** "K:v;K2:v2;" pairs as in WIFI: and MECARD:, with backslash escapes undone. */
function pairs(s) {
  const out = {};
  let key = "", val = "", inKey = true;
  for (let i = 0; i < s.length; i++) {
    let ch = s[i];
    if (ch === "\\" && i + 1 < s.length) ch = s[++i];
    else if (inKey && ch === ":") { inKey = false; continue; }
    else if (ch === ";") { if (key && !(key.toUpperCase() in out)) out[key.toUpperCase()] = val; key = val = ""; inKey = true; continue; }
    if (inKey) key += ch; else val += ch;
  }
  if (key && !(key.toUpperCase() in out)) out[key.toUpperCase()] = val;
  return out;
}

function vcardName(text) {
  const lines = text.replace(/\r?\n[ \t]/g, "").split(/\r?\n/);   // unfold, then split
  const get = (tag) => {
    const l = lines.find((x) => new RegExp(`^${tag}[;:]`, "i").test(x));
    return l ? l.slice(l.indexOf(":") + 1) : "";
  };
  const un = (s) => s.replace(/\\(.)/g, (_, c) => (c === "n" || c === "N" ? " " : c));
  const fn = un(get("FN")).trim();
  if (fn) return fn;
  const [last = "", first = ""] = get("N").split(/(?<!\\);/).map(un);
  return `${first} ${last}`.trim();
}

const decode = (s) => { try { return decodeURIComponent(s); } catch { return s; } };

/** { kind, ...facts } for a decoded text. kind: url, wifi, contact, email, sms, tel or text. */
export function describe(text) {
  const low = text.toLowerCase();
  if (/^https?:\/\/\S+$/i.test(text.trim())) return { kind: "url", url: text.trim() };
  if (low.startsWith("wifi:")) {
    const f = pairs(text.slice(5));
    return { kind: "wifi", ssid: f.S || "", security: f.T && f.T.toLowerCase() !== "nopass" ? f.T : "", password: f.P || "" };
  }
  if (low.startsWith("begin:vcard")) return { kind: "contact", name: vcardName(text), vcf: true };
  if (low.startsWith("mecard:")) return { kind: "contact", name: (pairs(text.slice(7)).N || "").split(",").reverse().join(" ").trim() };
  if (low.startsWith("mailto:")) return { kind: "email", address: decode(text.slice(7).split("?")[0]) };
  if (low.startsWith("smsto:")) {
    const [number, ...rest] = text.slice(6).split(":");
    return { kind: "sms", number, message: rest.join(":") };
  }
  if (low.startsWith("sms:")) {
    const [number, query = ""] = text.slice(4).split("?");
    return { kind: "sms", number: decode(number), message: new URLSearchParams(query).get("body") || "" };
  }
  if (low.startsWith("tel:")) return { kind: "tel", number: decode(text.slice(4)) };
  return { kind: "text" };
}

/** WCAG relative luminance of "#RRGGBB". */
function luminance(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
/** True when phones may struggle: under 3:1 contrast, or a code lighter than its background. */
export function weakContrast(fg, bg) {
  const a = luminance(fg), b = luminance(bg);
  return a > b || (b + 0.05) / (a + 0.05) < 3;
}

/** The QR code for `text` at error correction `level`, or null when it doesn't fit in one code. */
export function encode(text, level) {
  const qr = qrcode(0, level);
  qr.addData(text, "Byte");
  try { qr.make(); } catch { return null; }   // "code length overflow" past version 40
  return qr;
}

/** True for the modules of the three 7x7 finder patterns (always square). */
const isFinder = (n, r, c) => (r < 7 || r >= n - 7) && (c < 7 || c >= n - 7) && !(r >= n - 7 && c >= n - 7);

/** The Videl logo's box in code-area module units: 22% of the code wide, centred,
 *  fitted keeping its aspect ratio. [x, y, w, h] */
function logoBox(n, logo) {
  const lw = logo.naturalWidth || logo.width, lh = logo.naturalHeight || logo.height;
  const s = (0.22 * n) / Math.max(lw, lh), w = lw * s, hh = lh * s;
  return [(n - w) / 2, (n - hh) / 2, w, hh];
}

const masks = new WeakMap();   // logo -> Map(n -> mask)
/** n*n flags, 1 for each module left out under the logo: those whose cell, grown by half
 *  a module on each side, holds a logo pixel with alpha > 32. Sampled at 8 px a module
 *  (one pixel a module is too coarse), so the background shows around the logo's outline
 *  and no square is cleared. */
export function logoMask(n, logo) {
  let byN = masks.get(logo);
  if (!byN) masks.set(logo, (byN = new Map()));
  if (byN.has(n)) return byN.get(n);
  const P = 8, [x, y, w, hh] = logoBox(n, logo);
  const x0 = Math.floor(x * P), y0 = Math.floor(y * P), W = Math.ceil((x + w) * P) - x0, H = Math.ceil((y + hh) * P) - y0;
  const cv = document.createElement("canvas");
  cv.width = W;
  cv.height = H;
  const ctx = cv.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(logo, x * P - x0, y * P - y0, w * P, hh * P);
  const alpha = ctx.getImageData(0, 0, W, H).data, mask = new Uint8Array(n * n);
  for (let py = 0; py < H; py++) {
    for (let px = 0; px < W; px++) {
      if (alpha[(py * W + px) * 4 + 3] <= 32) continue;
      // The pixel's centre, in modules; module c's grown cell is [c - 0.5, c + 1.5).
      const mx = (x0 + px + 0.5) / P, my = (y0 + py + 0.5) / P;
      for (let r = Math.ceil(my - 1.5); r <= Math.floor(my + 0.5); r++)
        for (let c = Math.ceil(mx - 1.5); c <= Math.floor(mx + 0.5); c++)
          if (r >= 0 && c >= 0 && r < n && c < n) mask[r * n + c] = 1;
    }
  }
  byN.set(n, mask);
  return mask;
}

/** The code colour: "#RRGGBB" (solid) or { kind: "linear" | "radial", from, to, angle }. */
const isGradient = (fill) => typeof fill === "object";
/** Gradient geometry in module units with the quiet zone (shared spec, version 3):
 *  linear [x1, y1, x2, y2] (angle 0 = left to right, 90 = top to bottom), radial [cx, cy, r]. */
export function gradientGeometry(n, fill) {
  const c = 4 + n / 2;
  if (fill.kind === "radial") return [c, c, (n / 2) * Math.SQRT2];
  const a = (fill.angle * Math.PI) / 180, cos = Math.cos(a), sin = Math.sin(a);
  const d = (n / 2) * (Math.abs(cos) + Math.abs(sin));
  return [c - d * cos, c - d * sin, c + d * cos, c + d * sin];
}

/** Draw `qr` on `canvas` at size x size: a 4-module quiet zone, square modules on
 *  whole-pixel edges (no blur) or, when `round`, anti-aliased dots outside the finder
 *  patterns, in a solid colour or a gradient, and an optional centre logo 22% of the
 *  code wide with only the modules touching its shape left out. */
export function drawQR(canvas, qr, size, fill, bg, logo, round = false) {
  const n = qr.getModuleCount(), total = n + 8, m = size / total;
  const edge = (i) => Math.round((i * size) / total);
  const skip = logo ? logoMask(n, logo) : null;
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, size, size);
  if (isGradient(fill)) {
    const g = gradientGeometry(n, fill).map((v) => v * m);
    const grad = fill.kind === "radial" ? ctx.createRadialGradient(g[0], g[1], 0, g[0], g[1], g[2]) : ctx.createLinearGradient(...g);
    grad.addColorStop(0, fill.from);
    grad.addColorStop(1, fill.to);
    ctx.fillStyle = grad;
  } else ctx.fillStyle = fill;
  ctx.beginPath();
  for (let r = 0; r < n; r++) {
    for (let c = 0; c < n; c++) {
      if (!qr.isDark(r, c) || skip?.[r * n + c]) continue;
      if (round && !isFinder(n, r, c)) {
        const x = (c + 4.5) * m, y = (r + 4.5) * m;
        ctx.moveTo(x + m / 2, y);
        ctx.arc(x, y, m / 2, 0, 2 * Math.PI);
      } else ctx.fillRect(edge(c + 4), edge(r + 4), edge(c + 5) - edge(c + 4), edge(r + 5) - edge(r + 4));
    }
  }
  if (round) ctx.fill();
  if (!logo) return;
  const [x, y, w, hh] = logoBox(n, logo).map((v) => v * m);
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(logo, 4 * m + x, 4 * m + y, w, hh);
}

const num = (x) => +x.toFixed(3);
/** The same code as an SVG in module units: one background rect, every dark module in
 *  one path (row runs for squares, two-arc circles for rounded dots) filled with the
 *  colour or url(#qr-fill), then the logo (`logo` = { href, mask }) as a data: PNG over
 *  the modules its mask left out. No scripts, no external references. */
export function qrSVG(qr, size, fill, bg, logo, round = false) {
  const n = qr.getModuleCount(), W = n + 8, skip = logo?.mask;
  const dark = (r, c) => qr.isDark(r, c) && !skip?.[r * n + c];
  let d = "";
  for (let r = 0; r < n; r++) {
    for (let c = 0; c < n; c++) {
      if (!dark(r, c)) continue;
      const x = c + 4, y = r + 4;
      if (round && !isFinder(n, r, c)) { d += `M${x} ${y + 0.5}a.5 .5 0 1 0 1 0a.5 .5 0 1 0-1 0z`; continue; }
      let len = 1;
      while (c + len < n && dark(r, c + len) && (!round || isFinder(n, r, c + len))) len++;
      d += `M${x} ${y}h${len}v1h-${len}z`;
      c += len - 1;
    }
  }
  let defs = "", paint = fill;
  if (isGradient(fill)) {
    const g = gradientGeometry(n, fill).map(num);
    const stops = `<stop offset="0" stop-color="${fill.from}"/><stop offset="1" stop-color="${fill.to}"/>`;
    defs = fill.kind === "radial"
      ? `<defs><radialGradient id="qr-fill" gradientUnits="userSpaceOnUse" cx="${g[0]}" cy="${g[1]}" r="${g[2]}">${stops}</radialGradient></defs>`
      : `<defs><linearGradient id="qr-fill" gradientUnits="userSpaceOnUse" x1="${g[0]}" y1="${g[1]}" x2="${g[2]}" y2="${g[3]}">${stops}</linearGradient></defs>`;
    paint = "url(#qr-fill)";
  }
  let svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${W}" width="${size}" height="${size}">${defs}`
    + `<rect width="${W}" height="${W}" fill="${bg}"/>`
    + `<path fill="${paint}" d="${d}"${round ? "" : ' shape-rendering="crispEdges"'}/>`;
  if (logo) {
    const box = 0.22 * n, xy = num((W - box) / 2);
    svg += `<image href="${logo.href}" x="${xy}" y="${xy}" width="${num(box)}" height="${num(box)}" preserveAspectRatio="xMidYMid meet"/>`;
  }
  return `${svg}</svg>\n`;
}

/** The bytes to upload, with metadata (EXIF incl. GPS, XMP, comments) removed by
 *  redrawing the pixels: createImageBitmap applies the EXIF turn first, and the canvas
 *  writes none of it back. JPEG stays JPEG (92%), PNG stays PNG, WebP stays WebP where
 *  the browser can write it (else PNG); anything else (HEIC through libheif) becomes
 *  JPEG. GIF goes unchanged: it carries no EXIF, and redrawing would drop the
 *  animation. Null when the image can't be opened. */
async function uploadable(file) {
  if (file.type === "image/gif") return file;
  try {
    const bmp = await loadBitmap(file);
    const c = h("canvas", { width: bmp.width, height: bmp.height });
    c.getContext("2d").drawImage(bmp, 0, 0);
    bmp.close();
    const type = file.type === "image/png" || file.type === "image/webp" ? file.type : "image/jpeg";
    const blob = await new Promise((resolve) => c.toBlob(resolve, type, 0.92));
    return blob && UPLOAD_TYPES.includes(blob.type) ? blob : null;
  } catch { return null; }
}

// The reader loads only when Read is opened: module and wasm, both from this site.
let zxing = null;
function reader() {
  zxing ||= import(ZXING).then(async (m) => {
    await m.prepareZXingModule({
      overrides: { locateFile: (path, prefix) => (path.endsWith(".wasm") ? ZXING_WASM : prefix + path) },
      fireImmediately: true,
    });
    return m;
  }).catch((e) => { zxing = null; throw e; });   // let a later try load it again
  return zxing;
}

let logoData = null;   // the Videl logo as a data: URL, for SVG export
const logoHref = () => (logoData ||= fetch(VIDEL_LOGO).then((r) => r.blob()).then((b) => new Promise((resolve, reject) => {
  const fr = new FileReader();
  fr.onload = () => resolve(fr.result);
  fr.onerror = () => reject(fr.error);
  fr.readAsDataURL(b);
})).catch((e) => { logoData = null; throw e; }));

// The last upload lives for the page's lifetime (spec: the delete token is kept in
// memory for the session only), so leaving the tool and coming back keeps "Delete".
// ponytail: only the latest upload; an earlier one replaced by a new upload can't be
// deleted from here and simply expires after 30 days (unless its delete link was copied).
let upload = null;   // { url, id, token }

const BACK = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg>';
const MODES = ["text", "link", "wifi", "contact", "email", "sms", "image"];

function render(main, tool) {
  const state = {
    area: "create", mode: "text", text: "", link: "", dots: "square", logo: "videl", fg: "#2563EB", bg: "#FFFFFF", size: 1024,
    fill: "solid", from: "#2563EB", to: "#7C3AED", angle: 45,
    wifi: { ssid: "", pass: "", sec: "WPA", hidden: false },
    contact: { first: "", last: "", phone: "", email: "", org: "", title: "", url: "", adr: "" },
    email: { to: "", subject: "", body: "" },
    sms: { num: "", msg: "" },
    file: null, busy: false,
  };
  let frame = 0;     // pending preview redraw (schedule)
  let shown = null;  // { qr, mark } on the preview, for SVG export
  let shot = "";     // object URL of the picture being read
  let uid = 0;
  const videlLogo = new Image();
  videlLogo.src = VIDEL_LOGO;
  videlLogo.decode().then(schedule, () => {});

  // Real radio inputs, so arrow keys move the choice. `track` draws them as one
  // segmented switch ("wrap" lets a long one break into rows on narrow screens).
  const seg = (legend, name, options, value, onPick, track = "") => {
    const labels = options.map(([v, label]) => h("label", {},
      h("input", { type: "radio", name, value: String(v), checked: v === value, onchange: () => onPick(v) }), label));
    return h("fieldset", { class: track ? "seg qr-seg" : "seg" }, h("legend", {}, legend),
      track ? h("div", { class: track === "wrap" ? "qr-switch is-wrap" : "qr-switch" }, labels) : labels);
  };
  const picker = (accept, onFile) => {
    const input = h("input", { type: "file", accept, hidden: true,
      onchange: () => { if (input.files[0]) onFile(input.files[0]); input.value = ""; } });
    return input;
  };
  // One labelled text box bound to obj[key].
  const entry = (obj, key, label, attrs = {}) => {
    const id = `qr-in-${++uid}`;
    return h("div", { class: "field" }, h("label", { for: id }, label),
      h(attrs.rows ? "textarea" : "input", { id, type: attrs.rows ? null : "text", dir: "auto", autocomplete: "off", ...attrs,
        oninput: (e) => { obj[key] = e.target.value; schedule(); } }));
  };
  const ltr = { dir: "ltr", spellcheck: "false" };

  // Preview and export
  const canvas = h("canvas", { class: "qr-canvas", role: "img", "aria-label": t.preview });
  const empty = h("p", { class: "qr-empty" });
  const saveBtn = h("button", { class: "btn btn-primary", type: "button", onclick: save }, t.save);
  const svgBtn = h("button", { class: "btn", type: "button", onclick: saveSvg }, t.saveSvg);
  const canCopy = !!(window.ClipboardItem && navigator.clipboard?.write);
  const copyBtn = canCopy ? h("button", { class: "btn", type: "button", onclick: copy }, t.copy) : null;
  const exportMsg = h("p", { class: "qr-msg", role: "status" });

  // Content, one box per mode
  const textBox = h("div", { class: "field" },
    h("textarea", { rows: 5, dir: "auto", placeholder: t.textPh, "aria-label": t.text,
      oninput: (e) => { state.text = e.target.value; schedule(); } }));
  const linkBox = h("div", { class: "field" },
    h("input", { type: "text", inputmode: "url", dir: "ltr", autocomplete: "off", spellcheck: "false", placeholder: t.linkPh, "aria-label": t.link,
      oninput: (e) => { state.link = e.target.value; schedule(); } }));
  // The password is shown in clear: anyone who scans the code can read it anyway.
  const passField = entry(state.wifi, "pass", t.pass, ltr);
  const wifiBox = h("div", { class: "field qr-fields" },
    entry(state.wifi, "ssid", t.ssid, { spellcheck: "false" }),
    h("div", { class: "field" }, h("label", { for: "qr-sec" }, t.sec),
      h("select", { id: "qr-sec", onchange: (e) => { state.wifi.sec = e.target.value; passField.hidden = e.target.value === "nopass"; schedule(); } },
        [["WPA", "WPA/WPA2/WPA3"], ["WEP", "WEP"], ["nopass", t.secNone]].map(([v, label]) => h("option", { value: v }, label)))),
    passField,
    h("label", { class: "qr-check" },
      h("input", { type: "checkbox", onchange: (e) => { state.wifi.hidden = e.target.checked; schedule(); } }), t.hidden));
  const c = state.contact;
  const contactBox = h("div", { class: "field qr-fields" },
    h("div", { class: "qr-pair" }, entry(c, "first", t.first), entry(c, "last", t.last)),
    entry(c, "phone", t.phone, { ...ltr, inputmode: "tel" }),
    entry(c, "email", t.mail, { ...ltr, inputmode: "email" }),
    h("div", { class: "qr-pair" }, entry(c, "org", t.org), entry(c, "title", t.title)),
    entry(c, "url", t.url, { ...ltr, inputmode: "url" }),
    entry(c, "adr", t.adr));
  const emailBox = h("div", { class: "field qr-fields" },
    entry(state.email, "to", t.to, { ...ltr, inputmode: "email" }),
    entry(state.email, "subject", t.subject),
    entry(state.email, "body", t.body, { rows: 4 }),
    h("p", { class: "qr-hint" }, t.emailHint));
  const smsBox = h("div", { class: "field qr-fields" },
    entry(state.sms, "num", t.num, { ...ltr, inputmode: "tel" }),
    entry(state.sms, "msg", t.msg, { rows: 4 }));
  const imageInput = picker("image/*,.heic,.heif", pickImage);
  const imageBody = h("div", { class: "qr-image" });
  const imageMsg = h("p", { class: "qr-msg", role: "status" });
  const imageBox = h("div", { class: "field" }, imageInput, imageBody, imageMsg);
  const boxes = { text: textBox, link: linkBox, wifi: wifiBox, contact: contactBox, email: emailBox, sms: smsBox, image: imageBox };
  const EMPTY = { text: t.emptyText, link: t.emptyText, wifi: t.emptyWifi, contact: t.emptyContact, email: t.emptyEmail, sms: t.emptySms, image: t.emptyImage };

  // Colours
  const warn = h("p", { class: "qr-warn", role: "status" });
  // "input" fires while the picker is dragged, so the preview follows live.
  const colour = (key, label) => {
    const out = h("output", { class: "num", dir: "ltr" }, state[key]);
    return h("div", { class: "field" },
      label ? h("label", { for: `qr-${key}` }, label) : null,
      h("div", { class: "color-row" },
        h("input", { id: `qr-${key}`, type: "color", value: state[key], "aria-label": label ? null : t.fg,
          oninput: (e) => { state[key] = e.target.value.toUpperCase(); out.textContent = state[key]; schedule(); } }),
        out));
  };
  const setAngle = (v) => {
    if (Number.isNaN(v)) return;
    state.angle = Math.min(359, Math.max(0, Math.round(v)));
    angleRange.value = state.angle;
    if (+angleNum.value !== state.angle) angleNum.value = state.angle;
    schedule();
  };
  // Left to right in Arabic too: the angle turns clockwise on screen either way.
  const angleRange = h("input", { type: "range", min: 0, max: 359, value: state.angle, dir: "ltr", "aria-label": t.angle,
    oninput: (e) => setAngle(+e.target.value) });
  const angleNum = h("input", { id: "qr-angle", class: "range-num", type: "number", min: 0, max: 359, value: state.angle, dir: "ltr", inputmode: "numeric",
    oninput: (e) => setAngle(parseFloat(e.target.value)), onchange: () => { angleNum.value = state.angle; } });
  const solidBox = colour("fg", "");
  const gradientBox = h("div", { class: "qr-pair" }, colour("from", t.start), colour("to", t.end));
  const angleBox = h("div", { class: "field" }, h("label", { for: "qr-angle" }, t.angle),
    h("div", { class: "range-row" }, angleRange, angleNum, h("span", { class: "unit", "aria-hidden": "true" }, "°")));
  const setFill = (v) => {
    state.fill = v;
    solidBox.hidden = v !== "solid";
    gradientBox.hidden = v === "solid";
    angleBox.hidden = v !== "linear";
    schedule();
  };

  const createGrid = h("div", { class: "ws-grid" },
    h("section", { class: "panel qr-preview", "aria-label": t.preview },
      canvas, empty,
      h("div", { class: "qr-export" },
        seg(t.size, "qr-size", SIZES.map((n) => [n, t.px(n)]), state.size, (v) => { state.size = v; schedule(); }),
        h("div", { class: "qr-buttons" }, saveBtn, svgBtn, copyBtn)),
      exportMsg),
    h("section", { class: "panel" },
      h("div", { class: "field" }, seg(t.content, "qr-mode", MODES.map((m) => [m, t[m]]), state.mode, setMode, "wrap")),
      Object.values(boxes),
      h("div", { class: "field" }, seg(t.dots, "qr-dots", [["square", t.square], ["round", t.round]], state.dots,
        (v) => { state.dots = v; schedule(); }, "track")),
      h("div", { class: "field" }, seg(t.logo, "qr-logo", [["videl", t.logoVidel], ["none", t.logoNone]], state.logo,
        (v) => { state.logo = v; schedule(); }, "track")),
      h("div", { class: "field qr-fields" },
        seg(t.fg, "qr-fill", [["solid", t.solid], ["linear", t.linear], ["radial", t.radial]], state.fill, setFill, "track"),
        solidBox, gradientBox, angleBox),
      colour("bg", t.bg), warn));

  // Read: a picture in (pick, drop or paste), every code found out, decoded here.
  const readInput = picker("image/*,.heic,.heif", readFile);
  const readDrop = h("div", { class: "drop qr-drop" },
    h("strong", {}, t.readTitle), h("span", {}, t.readNote),
    h("button", { class: "btn btn-sm", type: "button", onclick: () => readInput.click() }, t.pickPicture), readInput);
  bindDrop(readDrop, (files) => readFile(files[0]));
  const readOut = h("div", { class: "qr-results", "aria-live": "polite" });
  const readPanel = h("section", { class: "panel qr-read", "aria-label": t.read }, readDrop, readOut);
  const onPaste = (e) => {
    const file = state.area === "read" && [...(e.clipboardData?.files || [])].find((f) => f.type.startsWith("image/"));
    if (file) { e.preventDefault(); readFile(file); }
  };
  document.addEventListener("paste", onPaste);

  main.replaceChildren(h("div", { class: "wrap ws qr", style: `--tool:${tool.color}`, dir: AR ? "rtl" : null, lang: AR ? "ar" : null },
    h("div", { class: "ws-head" },
      h("a", { class: "btn btn-icon btn-quiet back", href: "/#/tools", "aria-label": t.back, html: BACK }),
      icon(tool.icon),
      h("div", { class: "ws-title" },
        // The search page (/qr-code-generator) gives the English heading "QR code generator".
        h("h1", {}, (!AR && document.documentElement.dataset.tool === tool.id && document.documentElement.dataset.h1) || t.name),
        h("p", {}, t.blurb),
        h("p", { class: "ws-io" }, h("span", {}, h("em", {}, t.takesLabel), t.takes), h("span", {}, h("em", {}, t.givesLabel), t.gives)))),
    h("div", { class: "qr-area" }, seg(t.area, "qr-area", [["create", t.create], ["read", t.read]], state.area, setArea, "track")),
    createGrid, readPanel));

  setArea(state.area);
  setMode(state.mode);
  setFill(state.fill);
  renderImage();

  // Live preview: at most one redraw per frame while typing.
  function schedule() {
    if (!frame) frame = requestAnimationFrame(() => { frame = 0; paint(); });
  }

  function content() {
    switch (state.mode) {
      case "text": return state.text;
      case "link": return state.link.trim() && withScheme(state.link.trim());
      case "wifi": return wifiPayload(state.wifi);
      case "contact": return vcardPayload(state.contact);
      case "email": return emailPayload(state.email);
      case "sms": return smsPayload(state.sms);
      default: return upload?.url || "";
    }
  }

  function logo() {
    return state.logo === "videl" && videlLogo.naturalWidth ? videlLogo : null;
  }

  function paint() {
    const data = content(), mark = logo(), round = state.dots === "round";
    // H leaves room for the logo; Q gives rounded dots some margin; M otherwise.
    const qr = data ? encode(data, mark ? "H" : round ? "Q" : "M") : null;
    shown = qr && { qr, mark, round };
    canvas.hidden = !qr;
    empty.hidden = !!qr;
    empty.textContent = data ? t.tooLong : EMPTY[state.mode];
    empty.classList.toggle("is-error", !!data && !qr);
    saveBtn.disabled = svgBtn.disabled = !qr;
    if (copyBtn) copyBtn.disabled = !qr;
    const advice = colours().some((c) => weakContrast(c, state.bg)) ? t.warn : "";
    if (warn.textContent !== advice) warn.textContent = advice;   // announce only on change
    if (qr) drawQR(canvas, qr, state.size, fill(), state.bg, mark, round);
  }

  function fill() {
    return state.fill === "solid" ? state.fg : { kind: state.fill, from: state.from, to: state.to, angle: state.angle };
  }
  function colours() {
    return state.fill === "solid" ? [state.fg] : [state.from, state.to];
  }

  function setArea(area) {
    state.area = area;
    createGrid.hidden = area !== "create";
    readPanel.hidden = area !== "read";
    if (area === "read") reader().catch(() => {});   // start the download; readFile reports a failure
  }

  function setMode(mode) {
    state.mode = mode;
    for (const [key, box] of Object.entries(boxes)) box.hidden = key !== mode;
    exportMsg.textContent = "";
    schedule();
  }

  function message(el, text, error = false) {
    el.textContent = text;
    el.classList.toggle("is-error", error);
  }

  function copyText(value, el) {
    navigator.clipboard.writeText(value).then(() => message(el, t.copied), () => message(el, t.copyTextFail, true));
  }

  // Image mode: pick, then an explicit upload after the notice, never on pick.
  async function pickImage(file) {
    state.file = null;
    message(imageMsg, "");
    const blob = await uploadable(file);
    if (!blob) message(imageMsg, t.badType, true);
    else if (blob.size > MAX_BYTES) message(imageMsg, t.tooLarge, true);
    else state.file = { blob, name: file.name };
    renderImage();
  }

  function renderImage() {
    const busy = state.busy;
    imageBody.replaceChildren(...[
      h("button", { class: "btn btn-sm", type: "button", disabled: busy, onclick: () => imageInput.click() }, t.pickImage),
      state.file && [
        h("p", { class: "qr-file" }, h("bdi", {}, state.file.name), " (", h("bdi", { dir: "ltr" }, fmtBytes(state.file.blob.size)), ")"),
        h("p", { class: "qr-notice" }, t.notice),
        h("button", { class: "btn btn-primary", type: "button", disabled: busy, onclick: send }, t.upload)],
      upload && [
        h("p", { class: "qr-link" }, t.uploaded, " ", h("a", { href: upload.url, target: "_blank", rel: "noopener", dir: "ltr" }, upload.url)),
        h("div", { class: "qr-buttons" },
          h("button", { class: "btn btn-sm", type: "button", disabled: busy, onclick: remove }, t.del),
          // The token goes after "#", so it never reaches the server or its logs.
          h("button", { class: "btn btn-sm", type: "button", disabled: busy,
            onclick: () => copyText(`${SERVER}/d/${upload.id}#${upload.token}`, imageMsg) }, t.copyDel)),
        h("p", { class: "qr-hint" }, t.delHint)],
    ].flat().filter(Boolean));
  }

  async function send() {
    const { blob } = state.file;
    state.busy = true;
    renderImage();
    message(imageMsg, t.uploading);
    try {
      const r = await fetch(`${SERVER}/upload`, { method: "POST", headers: { "Content-Type": blob.type }, body: blob });
      const body = await r.json().catch(() => ({}));
      // Only a link on the image server goes into the code and onto the page.
      if (r.status === 201 && typeof body.url === "string" && body.url.startsWith(`${SERVER}/`) && body.id && body.delete_token) {
        upload = { url: body.url, id: String(body.id), token: String(body.delete_token) };
        state.file = null;
        message(imageMsg, "");
      } else {
        message(imageMsg, { 400: t.badType, 413: t.tooLarge, 429: t.rateLimited }[r.status] || t.offline, true);
      }
    } catch {
      message(imageMsg, t.offline, true);   // offline, DNS, CORS or the server down
    }
    state.busy = false;
    renderImage();
    schedule();
  }

  async function remove() {
    state.busy = true;
    renderImage();
    try {
      const r = await fetch(`${SERVER}/${encodeURIComponent(upload.id)}`, { method: "DELETE", headers: { "X-Delete-Token": upload.token } });
      if (r.status === 204 || r.status === 404) {   // 404: already gone
        upload = null;
        message(imageMsg, t.deleted);
      } else message(imageMsg, t.delFail, true);
    } catch {
      message(imageMsg, t.offline, true);
    }
    state.busy = false;
    renderImage();
    schedule();
  }

  // Export
  const png = () => new Promise((resolve) => canvas.toBlob(resolve, "image/png"));

  async function save() {
    saveBlob(await png(), "videl-qr.png");
  }

  async function saveSvg() {
    if (!shown) return;
    const { qr, mark, round } = shown;
    let logo = null;
    if (mark) {
      try { logo = { href: await logoHref(), mask: logoMask(qr.getModuleCount(), mark) }; } catch { message(exportMsg, t.offline, true); return; }
    }
    saveBlob(new Blob([qrSVG(qr, state.size, fill(), state.bg, logo, round)], { type: "image/svg+xml" }), "videl-qr.svg");
  }

  async function copy() {
    try {
      // A promise inside ClipboardItem keeps Safari's user-gesture check happy.
      await navigator.clipboard.write([new ClipboardItem({ "image/png": png() })]);
      message(exportMsg, t.copied);
    } catch {
      message(exportMsg, t.copyFail, true);
    }
  }

  // Read
  async function readFile(file) {
    const status = h("p", { class: "qr-msg", role: "status" }, t.reading);
    URL.revokeObjectURL(shot);
    shot = URL.createObjectURL(file);
    readOut.replaceChildren(h("img", { class: "qr-shot", src: shot, alt: "" }), status);
    let zx, data;
    try { zx = await reader(); } catch { return message(status, t.loadFail, true); }
    try {
      const bmp = await loadBitmap(file);   // any picture the browser opens, HEIC too
      const cv = h("canvas", { width: bmp.width, height: bmp.height });
      const ctx = cv.getContext("2d", { willReadFrequently: true });
      ctx.drawImage(bmp, 0, 0);
      bmp.close();
      data = ctx.getImageData(0, 0, cv.width, cv.height);
    } catch { return message(status, t.openFail, true); }
    const found = (await zx.readBarcodes(data, { formats: ["QRCode"], tryHarder: true }).catch(() => [])).filter((r) => r.isValid);
    if (!found.length) return message(status, t.none, true);
    message(status, t.found(found.length));
    readOut.append(...found.map((r) => resultCard(r.text)));
  }

  function resultCard(text) {
    const d = describe(text);
    const status = h("p", { class: "qr-msg", role: "status" });
    const copyBtn = (label, value = text) => h("button", { class: "btn btn-sm", type: "button", onclick: () => copyText(value, status) }, label);
    const linkBtn = (label, href) => h("a", { class: "btn btn-sm btn-primary", href, target: "_blank", rel: "noopener noreferrer" }, label);
    let facts = [], actions;
    if (d.kind === "url") actions = [linkBtn(t.open, d.url), copyBtn(t.copyBtn)];
    else if (d.kind === "wifi") {
      facts = [[t.network, d.ssid], [t.security, d.security || t.secNone]];
      actions = [d.password && copyBtn(t.copyPass, d.password), copyBtn(t.copyText)];
    } else if (d.kind === "contact") {
      facts = [[t.who, d.name]];
      actions = [copyBtn(t.copyText), d.vcf && h("button", { class: "btn btn-sm", type: "button",
        onclick: () => saveBlob(new Blob([text], { type: "text/vcard" }), "contact.vcf") }, t.saveVcf)];
    } else if (d.kind === "email") {
      facts = [[t.address, d.address]];
      actions = [linkBtn(t.openMail, text), copyBtn(t.copyBtn)];
    } else if (d.kind === "sms") {
      facts = [[t.number, d.number], [t.message, d.message]];
      actions = [copyBtn(t.copyBtn)];
    } else if (d.kind === "tel") {
      facts = [[t.number, d.number]];
      actions = [copyBtn(t.copyBtn)];
    } else actions = [copyBtn(t.copyText)];
    facts = facts.filter(([, v]) => v);
    return h("article", { class: "qr-result", "data-kind": d.kind },
      h("p", { class: "qr-kind" }, t.kinds[d.kind]),
      facts.length ? h("dl", { class: "qr-facts" }, facts.flatMap(([k, v]) => [h("dt", {}, k), h("dd", { dir: "auto" }, v)])) : null,
      h("pre", { class: "qr-text", dir: "auto" }, text),
      h("div", { class: "qr-buttons" }, actions, status));
  }

  return () => {
    cancelAnimationFrame(frame);
    document.removeEventListener("paste", onPaste);
    URL.revokeObjectURL(shot);
  };
}

export const qrTool = {
  id: "qr",
  group: "image",
  icon: "qr",
  name: STRINGS.en.name,
  blurb: STRINGS.en.blurb,
  render,
};
