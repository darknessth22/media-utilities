"""QR Generator: make a QR code for text, a link or an image.

Text, links, Wi-Fi logins, contacts, email and SMS are encoded directly (the
payload builders below must match the web and Android apps byte for byte).
An image can't fit in a QR code (about 3 KB at most), so Image mode uploads it
to Videl's image server (tools/qr_share, https://i.videl.app) after the user
agrees, with its metadata stripped, and encodes the short link it returns.
Uploads are deleted after 30 days.

Read mode decodes codes offline with zxing-cpp, imported lazily.

The code is drawn here with Pillow, not by segno, so colours and the centre
logo look the same as on the web app and the phone (one spec for all three).
"""
from __future__ import annotations

import base64
import io
import json
import math
import re
import urllib.error
import urllib.parse
import urllib.request

import segno
from PIL import Image, ImageDraw, ImageOps

DEFAULT_DARK = "#2563EB"
DEFAULT_LIGHT = "#FFFFFF"
SIZES = (512, 1024, 2048)
QUIET = 4                 # modules of empty border on each side
LOGO_FRACTION = 0.22      # logo box width / code width (quiet zone excluded)
SHARE_BASE = "https://i.videl.app"
UPLOAD_URL = f"{SHARE_BASE}/upload"
MAX_UPLOAD = 10 * 1024 * 1024
_UPLOAD_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp", "GIF": "image/gif"}


class QrTooLong(ValueError):
    """The text doesn't fit in one QR code."""


class ShareError(RuntimeError):
    """Upload/delete failed. `code` is too_large, unsupported, rate_limited, offline or failed."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def normalize_link(text: str) -> str:
    t = text.strip()
    if t and not re.match(r"^[a-z][a-z0-9+.\-]*:", t, re.I):
        t = "https://" + t
    return t


def _luminance(hex_colour: str) -> float:
    h = hex_colour.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast_ratio(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def hard_to_scan(dark: str, light: str) -> bool:
    """Low contrast, or light modules on a dark background (many scanners fail)."""
    return contrast_ratio(dark, light) < 3 or _luminance(dark) > _luminance(light)


# ── Payloads (keep byte-identical with web/ and mobile/) ─────────────────────

def _wifi_escape(s: str) -> str:
    return re.sub(r'([\\;,":])', r"\\\1", s)


def wifi_payload(ssid: str, password: str = "", security: str = "WPA", hidden: bool = False) -> str:
    """security is WPA, WEP or nopass. Empty when there is no network name."""
    if not ssid:
        return ""
    out = f"WIFI:T:{security};S:{_wifi_escape(ssid)};"
    if security != "nopass":
        out += f"P:{_wifi_escape(password)};"
    if hidden:
        out += "H:true;"
    return out + ";"


def _vcard_escape(s: str) -> str:
    s = s.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")
    return s.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n")


def vcard_payload(first: str = "", last: str = "", phone: str = "", email: str = "",
                  company: str = "", title: str = "", website: str = "", address: str = "") -> str:
    """vCard 3.0, CRLF lines. Empty unless there is a name, phone or email.
    Every field is trimmed (phone keyboards add a trailing space), as on web and Android."""
    first, last, phone, email, company, title, website, address = (
        v.strip() for v in (first, last, phone, email, company, title, website, address))
    if not (first or last or phone or email):
        return ""
    e = _vcard_escape
    lines = ["BEGIN:VCARD", "VERSION:3.0", f"N:{e(last)};{e(first)};;;",
             f"FN:{e(f'{first} {last}'.strip())}"]
    for prefix, value in (("ORG:", company), ("TITLE:", title), ("TEL;TYPE=CELL:", phone),
                          ("EMAIL:", email), ("URL:", website)):
        if value:
            lines.append(prefix + e(value))
    if address:
        lines.append(f"ADR;TYPE=WORK:;;{e(address)};;;;")
    lines.append("END:VCARD")
    return "\r\n".join(lines)


def email_payload(address: str, subject: str = "", body: str = "") -> str:
    """mailto: with RFC 3986 percent-encoding (space is %20, never +)."""
    address = address.strip()
    if not address:
        return ""
    params = [f"{k}={urllib.parse.quote(v, safe='')}" for k, v in (("subject", subject), ("body", body)) if v]
    return f"mailto:{address}" + ("?" + "&".join(params) if params else "")


def sms_payload(number: str, message: str = "") -> str:
    """SMSTO:<number>:<message>; the number keeps digits and one leading +."""
    digits = re.sub(r"\D", "", number)
    if not digits:
        return ""
    plus = "+" if number.lstrip().startswith("+") else ""
    return f"SMSTO:{plus}{digits}:{message}"


# ── Drawing ──────────────────────────────────────────────────────────────────

def matrix(text: str, with_logo: bool, rounded: bool = False) -> list[list[bool]]:
    """Module grid without the quiet zone. H leaves room for a logo; Q for round dots."""
    error = "h" if with_logo else "q" if rounded else "m"
    try:
        qr = segno.make(text, error=error, micro=False)
    except segno.DataOverflowError as exc:
        raise QrTooLong(str(exc)) from exc
    return [[bool(v) for v in row] for row in qr.matrix]


def _is_finder(x: int, y: int, n: int) -> bool:
    """Inside one of the three 7x7 corner patterns (top-left, top-right, bottom-left)."""
    return (x < 7 and y < 7) or (x >= n - 7 and y < 7) or (x < 7 and y >= n - 7)


def _logo_pad(n: int) -> int:
    """Side, in modules, of the cleared square under the logo (logo box + 1 each side)."""
    pad = math.ceil(n * LOGO_FRACTION) + 2
    return pad + 1 if (n - pad) % 2 else pad        # same parity as n, so it centres


def render(text: str, size: int = 1024, dark: str = DEFAULT_DARK,
           light: str = DEFAULT_LIGHT, logo: Image.Image | None = None,
           rounded: bool = False) -> Image.Image:
    """A size x size RGB image. Square modules are pixel-exact; round dots anti-aliased."""
    grid = matrix(text, logo is not None, rounded)
    n = len(grid)
    mp = max(1, size // (n + 2 * QUIET))            # pixels per module
    off = (size - n * mp) // 2                      # leftover pixels widen the quiet zone
    k = min(4, max(2, 4096 // size)) if rounded else 1   # supersample, at most 4096 px a side
    img = Image.new("RGB", (size * k, size * k), light)
    draw = ImageDraw.Draw(img)
    for y, row in enumerate(grid):
        for x, on in enumerate(row):
            if on:
                box = ((off + x * mp) * k, (off + y * mp) * k,
                       (off + (x + 1) * mp) * k - 1, (off + (y + 1) * mp) * k - 1)
                if rounded and not _is_finder(x, y, n):
                    draw.ellipse(box, fill=dark)
                else:
                    draw.rectangle(box, fill=dark)
    if k > 1:
        img = img.resize((size, size), Image.Resampling.BOX)
        draw = ImageDraw.Draw(img)
    if logo is not None:
        pad = _logo_pad(n)
        p0 = off + (n - pad) // 2 * mp
        draw.rounded_rectangle((p0, p0, p0 + pad * mp - 1, p0 + pad * mp - 1),
                               radius=mp, fill=light)
        inner = (pad - 2) * mp
        mark = logo.convert("RGBA")
        mark.thumbnail((inner, inner), Image.Resampling.LANCZOS)
        img.paste(mark, (p0 + mp + (inner - mark.width) // 2,
                         p0 + mp + (inner - mark.height) // 2), mark)
    return img


def to_svg(text: str, size: int = 1024, dark: str = DEFAULT_DARK,
           light: str = DEFAULT_LIGHT, logo: Image.Image | None = None,
           rounded: bool = False) -> str:
    """The same code as one SVG: a background rect and ONE path for all dark modules."""
    grid = matrix(text, logo is not None, rounded)
    n = len(grid)
    w = n + 2 * QUIET
    d = []
    for y, row in enumerate(grid):
        x = 0
        while x < n:
            if row[x] and rounded and not _is_finder(x, y, n):
                d.append(f"M{x + QUIET} {y + QUIET}.5a.5 .5 0 1 0 1 0a.5 .5 0 1 0 -1 0z")
                x += 1
                continue
            square = (lambda i: row[i] and _is_finder(i, y, n)) if rounded else (lambda i: row[i])
            if not square(x):
                x += 1
                continue
            start = x
            while x < n and square(x):
                x += 1
            d.append(f"M{start + QUIET} {y + QUIET}h{x - start}v1h-{x - start}z")
    crisp = "" if rounded else ' shape-rendering="crispEdges"'
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {w}" width="{size}" height="{size}">',
             f'<rect width="{w}" height="{w}" fill="{light}"/>',
             f'<path fill="{dark}"{crisp} d="{"".join(d)}"/>']
    if logo is not None:
        pad = _logo_pad(n)
        p0 = QUIET + (n - pad) // 2
        mark = logo.convert("RGBA")
        mark.thumbnail((512, 512), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        mark.save(buf, "PNG", optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        parts.append(f'<rect x="{p0}" y="{p0}" width="{pad}" height="{pad}" rx="1" fill="{light}"/>')
        parts.append(f'<image x="{p0 + 1}" y="{p0 + 1}" width="{pad - 2}" height="{pad - 2}" '
                     f'preserveAspectRatio="xMidYMid meet" href="data:image/png;base64,{b64}"/>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


# ── Read ─────────────────────────────────────────────────────────────────────

def decode(image: Image.Image) -> list[str]:
    """Every QR code in the picture, in reading order, without duplicates."""
    import zxingcpp  # lazy: only Read mode needs it

    formats = (zxingcpp.BarcodeFormat.QRCode, zxingcpp.BarcodeFormat.MicroQRCode)
    found = zxingcpp.read_barcodes(image.convert("L"), formats=formats)
    return list(dict.fromkeys(r.text for r in found if r.valid and r.text))


def _split_unescaped(s: str, sep: str) -> list[str]:
    """Split on sep, but not on a backslash-escaped one (escapes are kept)."""
    parts, cur, i = [], [], 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            cur.append(s[i:i + 2])
            i += 2
            continue
        if s[i] == sep:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(s[i])
        i += 1
    parts.append("".join(cur))
    return parts


def _unescape(s: str, newlines: bool = False) -> str:
    """Drop backslash escapes; vCard also reads \\n as a newline (Wi-Fi does not)."""
    return re.sub(r"\\(.)", lambda m: "\n" if newlines and m.group(1) in "nN" else m.group(1),
                  s, flags=re.S)


def _fields(body: str) -> dict[str, str]:
    """KEY:value;KEY:value fields of a WIFI: or MECARD: payload, unescaped."""
    out: dict[str, str] = {}
    for part in _split_unescaped(body, ";"):
        if ":" in part:
            key, value = part.split(":", 1)
            out.setdefault(key.strip().upper(), _unescape(value))
    return out


def parse_payload(text: str) -> dict:
    """What a decoded code holds: {"type": url|wifi|contact|email|sms|tel|text, ...}."""
    t = text.strip()
    low = t.lower()
    if re.match(r"https?://", low):
        return {"type": "url", "url": t}
    if low.startswith("wifi:"):
        f = _fields(t[5:])
        return {"type": "wifi", "ssid": f.get("S", ""), "password": f.get("P", ""),
                "security": f.get("T", "") or "nopass", "hidden": f.get("H", "").lower() == "true"}
    if low.startswith("begin:vcard"):
        name = ""
        for line in re.split(r"\r?\n", t):
            key, _, value = line.partition(":")
            key = key.split(";")[0].upper()
            if key == "FN" and value:
                name = _unescape(value, newlines=True)
                break
            if key == "N" and not name:
                bits = [_unescape(b, newlines=True) for b in _split_unescaped(value, ";")]
                name = " ".join(b for b in (bits[1:2] + bits[:1]) if b)
        return {"type": "contact", "name": name}
    if low.startswith("mecard:"):
        last, _, first = _fields(t[7:]).get("N", "").partition(",")
        return {"type": "contact", "name": f"{first} {last}".strip()}
    if low.startswith("mailto:"):
        return {"type": "email", "address": urllib.parse.unquote(t[7:].split("?", 1)[0])}
    if low.startswith("smsto:"):
        number, _, message = t[6:].partition(":")
        return {"type": "sms", "number": number, "message": message}
    if low.startswith("sms:"):
        number, _, query = t[4:].partition("?")
        body = urllib.parse.parse_qs(query).get("body", [""])[0]
        return {"type": "sms", "number": number, "message": body}
    if low.startswith("tel:"):
        return {"type": "tel", "number": t[4:]}
    return {"type": "text"}


# ── Image share ──────────────────────────────────────────────────────────────

def _image_bytes(path: str) -> tuple[bytes, str]:
    """The image ready to upload: EXIF/XMP/comments removed, orientation applied.

    JPEG, PNG and WebP keep their format; GIF goes as is (it carries no EXIF);
    anything else (HEIC, BMP, TIFF...) becomes JPEG.
    """
    try:
        with open(path, "rb") as f:
            data = f.read()
        with Image.open(io.BytesIO(data)) as im:
            fmt = im.format
            if fmt != "GIF":
                animated = getattr(im, "is_animated", False)
                # ponytail: animated WebP/APNG keep their frames but skip the orientation fix
                clean = im if animated else ImageOps.exif_transpose(im)
                keep = {k: clean.info[k] for k in ("icc_profile", "transparency") if k in clean.info}
                clean.info = keep              # drops exif, xmp, comment, text chunks
                if fmt not in ("JPEG", "PNG", "WEBP"):
                    fmt = "JPEG"
                opts: dict = {"icc_profile": keep.get("icc_profile")} if "icc_profile" in keep else {}
                if fmt == "JPEG":
                    if clean.mode not in ("RGB", "L"):
                        clean = clean.convert("RGB")
                    opts["quality"] = 92
                elif fmt == "WEBP":
                    opts.update(quality=92, save_all=animated)
                else:
                    opts["save_all"] = animated
                buf = io.BytesIO()
                clean.save(buf, fmt, **opts)
                data = buf.getvalue()
    except Exception as exc:
        raise ShareError("unsupported") from exc
    if len(data) > MAX_UPLOAD:
        raise ShareError("too_large")
    return data, _UPLOAD_TYPES[fmt]


def delete_link(reply: dict) -> str:
    """A link that deletes the upload later. The token sits after # so it never reaches the server."""
    return f"{SHARE_BASE}/d/{reply['id']}#{reply['delete_token']}"


def _user_agent() -> str:
    from core.version import VERSION
    return f"Videl/{VERSION}"


def _call(req: urllib.request.Request) -> bytes:
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        code = {400: "unsupported", 413: "too_large", 429: "rate_limited"}.get(exc.code, "failed")
        raise ShareError(code) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ShareError("offline") from exc


def upload_image(path: str) -> dict:
    """Upload one image. Returns the server's {url, id, delete_token, expires_at}."""
    data, mime = _image_bytes(path)
    req = urllib.request.Request(UPLOAD_URL, data=data, method="POST",
                                 headers={"Content-Type": mime, "User-Agent": _user_agent()})
    return json.loads(_call(req))


def delete_image(image_id: str, token: str) -> None:
    req = urllib.request.Request(f"{SHARE_BASE}/{image_id}", method="DELETE",
                                 headers={"X-Delete-Token": token, "User-Agent": _user_agent()})
    try:
        _call(req)
    except ShareError as exc:
        # Already gone (expired or deleted elsewhere) is what the user wanted.
        if not isinstance(exc.__cause__, urllib.error.HTTPError) or exc.__cause__.code != 404:
            raise
