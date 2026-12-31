import io
import math
import re
import urllib.error

import pytest
from PIL import Image

from core import qr_code


def _decode(img: Image.Image) -> str:
    found = qr_code.decode(img)
    return found[0] if found else ""


LOGO = Image.open("assets/videl_logo.png")
LINEAR = qr_code.Gradient("linear", "#1E3A8A", "#7C3AED", 30)
RADIAL = qr_code.Gradient("radial", "#7C3AED", "#0F172A")


@pytest.mark.parametrize("text", ["hello", "https://videl.app/download", "x" * 300])
@pytest.mark.parametrize("size", qr_code.SIZES)
@pytest.mark.parametrize("rounded", [False, True])
def test_renders_readable_code(text, size, rounded):
    for lg, grad in ((None, None), (LOGO, None), (LOGO, LINEAR), (LOGO, RADIAL), (None, RADIAL)):
        img = qr_code.render(text, size=size, logo=lg, rounded=rounded, gradient=grad)
        assert img.size == (size, size)
        assert _decode(img) == text


def test_square_is_pixel_exact_and_rounded_is_antialiased():
    def colours(img):
        return {c for _n, c in img.getcolors(1 << 20)}
    assert colours(qr_code.render("hi", 512)) == {(0x25, 0x63, 0xEB), (255, 255, 255)}
    assert len(colours(qr_code.render("hi", 512, rounded=True))) > 2


def test_error_level_follows_logo_and_dots():
    text = "x" * 40
    sizes = [len(qr_code.matrix(text, lg, rd)) for lg, rd in ((False, False), (False, True), (True, False))]
    assert sizes[0] < sizes[1] < sizes[2]                  # M < Q < H


def test_decode_finds_every_code_and_none():
    a, b = qr_code.render("one", 400), qr_code.render("two", 400)
    both = Image.new("RGB", (800, 400), "white")
    both.paste(a, (0, 0))
    both.paste(b, (400, 0))
    assert sorted(qr_code.decode(both)) == ["one", "two"]
    assert qr_code.decode(Image.new("RGB", (200, 200), "white")) == []


# ── Payloads (must match the web and Android apps byte for byte) ────────────

def test_wifi_payload():
    assert qr_code.wifi_payload("My;Net", 'a:b"c', "WPA") == 'WIFI:T:WPA;S:My\\;Net;P:a\\:b\\"c;;'
    assert qr_code.wifi_payload("Home", "pw", "WEP", hidden=True) == "WIFI:T:WEP;S:Home;P:pw;H:true;;"
    assert qr_code.wifi_payload("Cafe", "ignored", "nopass") == "WIFI:T:nopass;S:Cafe;;"
    assert qr_code.wifi_payload("a\\b,c", "x") == "WIFI:T:WPA;S:a\\\\b\\,c;P:x;;"
    assert qr_code.wifi_payload("", "pw") == ""


def test_vcard_payload():
    v = qr_code.vcard_payload(first="Ann", last="Lee", phone="+1 555", email="a@b.c",
                              company="Acme, Inc; Ltd", title="Boss", website="https://x.y",
                              address="1 Main St\nFloor 2")
    assert v == ("BEGIN:VCARD\r\nVERSION:3.0\r\nN:Lee;Ann;;;\r\nFN:Ann Lee\r\n"
                 "ORG:Acme\\, Inc\\; Ltd\r\nTITLE:Boss\r\nTEL;TYPE=CELL:+1 555\r\nEMAIL:a@b.c\r\n"
                 "URL:https://x.y\r\nADR;TYPE=WORK:;;1 Main St\\nFloor 2;;;;\r\nEND:VCARD")
    assert qr_code.vcard_payload(phone="123") == (
        "BEGIN:VCARD\r\nVERSION:3.0\r\nN:;;;;\r\nFN:\r\nTEL;TYPE=CELL:123\r\nEND:VCARD")
    assert qr_code.vcard_payload(first="A\\B").split("\r\n")[2] == "N:;A\\\\B;;;"
    assert qr_code.vcard_payload(company="Only a company") == ""


def test_email_payload():
    assert qr_code.email_payload("a@b.c", "Hi there", "Line 1\n& more+") == (
        "mailto:a@b.c?subject=Hi%20there&body=Line%201%0A%26%20more%2B")
    assert qr_code.email_payload("a@b.c", body="x") == "mailto:a@b.c?body=x"
    assert qr_code.email_payload(" a@b.c ") == "mailto:a@b.c"
    assert qr_code.email_payload("") == ""


def test_sms_payload():
    assert qr_code.sms_payload("+1 (555) 123-4567", "Hi: there") == "SMSTO:+15551234567:Hi: there"
    assert qr_code.sms_payload("050 12+3") == "SMSTO:050123:"
    assert qr_code.sms_payload("+") == ""


def test_parse_payload():
    p = qr_code.parse_payload
    assert p("https://videl.app") == {"type": "url", "url": "https://videl.app"}
    assert p(qr_code.wifi_payload("My;Net", 'a:b"c\\', "WPA", hidden=True)) == {
        "type": "wifi", "ssid": "My;Net", "password": 'a:b"c\\', "security": "WPA", "hidden": True}
    assert p("WIFI:S:Open;T:nopass;;")["security"] == "nopass"
    assert p(qr_code.vcard_payload(first="Ann", last="Lee, Jr"))["name"] == "Ann Lee, Jr"
    assert p("BEGIN:VCARD\nVERSION:3.0\nN:Lee;Ann;;;\nEND:VCARD")["name"] == "Ann Lee"
    assert p("MECARD:N:Lee,Ann;TEL:123;;")["name"] == "Ann Lee"
    assert p("mailto:a%40b.c?subject=x") == {"type": "email", "address": "a@b.c"}
    assert p("SMSTO:+123:hi: you") == {"type": "sms", "number": "+123", "message": "hi: you"}
    assert p("sms:+123?body=hi%20you") == {"type": "sms", "number": "+123", "message": "hi you"}
    assert p("tel:+123") == {"type": "tel", "number": "+123"}
    assert p("just words") == {"type": "text"}


# ── SVG ─────────────────────────────────────────────────────────────────────

def _svg_to_pil(svg: str, size: int) -> Image.Image:
    QtSvg = pytest.importorskip("PySide6.QtSvg")
    from PySide6.QtCore import QBuffer, QByteArray
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])   # other tests need a QApplication
    renderer = QtSvg.QSvgRenderer(QByteArray(svg.encode()))
    assert renderer.isValid()
    out = QImage(size, size, QImage.Format.Format_RGB888)
    out.fill(0xFFFFFF)
    painter = QPainter(out)
    renderer.render(painter)
    painter.end()
    buf = QByteArray()
    qb = QBuffer(buf)
    qb.open(QBuffer.OpenModeFlag.WriteOnly)
    out.save(qb, "PNG")
    return Image.open(io.BytesIO(bytes(buf)))


@pytest.mark.parametrize("size", qr_code.SIZES)
@pytest.mark.parametrize("rounded", [False, True])
@pytest.mark.parametrize("with_logo,gradient", [(False, None), (True, None), (True, LINEAR),
                                                (True, RADIAL), (False, LINEAR)])
def test_svg(size, rounded, with_logo, gradient):
    logo = LOGO if with_logo else None
    text = "https://videl.app/download"
    svg = qr_code.to_svg(text, size, logo=logo, rounded=rounded, gradient=gradient)
    n = len(qr_code.matrix(text, with_logo, rounded))
    assert f'viewBox="0 0 {n + 8} {n + 8}"' in svg and f'width="{size}" height="{size}"' in svg
    assert svg.count("<path") == 1
    assert svg.count("<rect") == 1                          # the background only: no pad behind the logo
    assert ("crispEdges" in svg) != rounded
    assert ("<image" in svg) == with_logo
    assert ('fill="url(#qr-fill)"' in svg) == (gradient is not None)
    assert ("<defs>" in svg) == (gradient is not None)
    assert "<script" not in svg.lower() and "http://" not in svg.replace("http://www.w3.org/2000/svg", "")
    assert not re.search(r'href="(?!data:)', svg)
    assert _decode(_svg_to_pil(svg, size)) == text


def test_svg_gradient_defs_exact():
    text = "hello"                                          # 21 modules at level M
    n = len(qr_code.matrix(text, False))
    assert n == 21
    lin = qr_code.to_svg(text, 512, gradient=qr_code.Gradient("linear", "#2563EB", "#7C3AED", 0))
    # c = 4 + 21/2 = 14.5, d = 10.5 at 0 degrees: left edge to right edge of the code
    assert ('<defs><linearGradient id="qr-fill" gradientUnits="userSpaceOnUse" '
            'x1="4" y1="14.5" x2="25" y2="14.5"><stop offset="0" stop-color="#2563EB"/>'
            '<stop offset="1" stop-color="#7C3AED"/></linearGradient></defs>') in lin
    diag = qr_code.to_svg(text, 512, gradient=qr_code.Gradient("linear", "#000000", "#111111", 45))
    # d = 10.5 * (cos 45 + sin 45) = 14.849; start = c - d cos 45 = 4, the corner
    assert 'x1="4" y1="4" x2="25" y2="25"' in diag
    down = qr_code.to_svg(text, 512, gradient=qr_code.Gradient("linear", "#000000", "#111111", 90))
    assert 'x1="14.5" y1="4" x2="14.5" y2="25"' in down
    rad = qr_code.to_svg(text, 512, gradient=qr_code.Gradient("radial", "#2563EB", "#7C3AED"))
    assert ('<radialGradient id="qr-fill" gradientUnits="userSpaceOnUse" '
            'cx="14.5" cy="14.5" r="14.849">') in rad
    assert "<defs>" not in qr_code.to_svg(text, 512)


def test_png_gradient_follows_geometry():
    g = qr_code.Gradient("linear", "#FF0000", "#0000FF", 0)
    img = qr_code.render("hello", 290, gradient=g)          # 29 modules incl. quiet zone, 10 px each
    # Top-left finder (start side) is red, top-right finder (end side) is blue.
    r, _g, b = img.getpixel((45, 45))
    assert r > 200 and b < 60
    r, _g, b = img.getpixel((245, 45))
    assert b > 200 and r < 60
    shades = {c for _n, c in img.getcolors(1 << 20)}
    assert len(shades) > 50                                 # smooth, not a few bands
    assert (255, 255, 255) in shades                        # background stays solid


def _old_pad_modules(n: int) -> int:
    """How many modules the rounded square under the logo cleared before version 3."""
    pad = math.ceil(n * qr_code.LOGO_FRACTION) + 2
    pad = pad + 1 if (n - pad) % 2 else pad
    return pad * pad


@pytest.mark.parametrize("text", ["hi", "https://videl.app/download", "x" * 300])
def test_logo_mask_clears_less_than_the_old_pad(text):
    n = len(qr_code.matrix(text, True))
    cleared = qr_code.logo_cleared(n, LOGO)
    assert 0 < int(cleared.sum()) < _old_pad_modules(n)
    assert not cleared[:7, :7].any() and not cleared[0].any()   # nowhere near the edges
    for rounded in (False, True):
        assert _decode(qr_code.render(text, 512, logo=LOGO, rounded=rounded)) == text


def test_logo_has_no_square_behind_it():
    # Coloured background: every pixel around the logo is either background or logo, no white pad.
    img = qr_code.render("https://videl.app/download", 1024, light="#FDE68A", logo=LOGO)
    assert (255, 255, 255) not in {c for _n, c in img.getcolors(1 << 20)}


# ── Upload hardening ────────────────────────────────────────────────────────

def test_upload_strips_metadata_and_applies_orientation(tmp_path):
    src = Image.new("RGB", (40, 20), "white")
    src.paste((255, 0, 0), (0, 0, 10, 20))                 # red strip on the left
    exif = Image.Exif()
    exif[0x0112] = 6                                       # orientation: rotate 90 CW to view
    exif[0x8825] = {2: (25.0, 1.0, 0.0), 1: "N"}           # GPS
    path = tmp_path / "phone.jpg"
    src.save(path, "JPEG", exif=exif, comment=b"secret")
    assert Image.open(path).getexif()

    data, mime = qr_code._image_bytes(str(path))
    assert mime == "image/jpeg"
    out = Image.open(io.BytesIO(data))
    assert out.size == (20, 40)                            # rotated
    assert not out.getexif() and "exif" not in out.info and "comment" not in out.info
    assert b"Exif" not in data and b"secret" not in data
    r, g, b = out.getpixel((10, 2))                        # red strip is now on top
    assert r > 200 and g < 60


def test_upload_png_drops_text_chunks(tmp_path):
    from PIL import PngImagePlugin
    info = PngImagePlugin.PngInfo()
    info.add_text("Comment", "secret")
    path = tmp_path / "a.png"
    Image.new("RGBA", (8, 8), (1, 2, 3, 128)).save(path, pnginfo=info)
    data, mime = qr_code._image_bytes(str(path))
    assert mime == "image/png" and b"secret" not in data
    assert Image.open(io.BytesIO(data)).getpixel((0, 0)) == (1, 2, 3, 128)


def test_upload_gif_unchanged(tmp_path):
    path = tmp_path / "a.gif"
    frames = [Image.new("P", (8, 8), i) for i in range(3)]
    frames[0].save(path, save_all=True, append_images=frames[1:])
    data, mime = qr_code._image_bytes(str(path))
    assert mime == "image/gif" and data == path.read_bytes()


def test_delete_link():
    assert qr_code.delete_link({"id": "abcdEFGH", "delete_token": "tok"}) == "https://i.videl.app/d/abcdEFGH#tok"


def test_custom_colours_still_decode():
    img = qr_code.render("colours", size=512, dark="#7C3AED", light="#FEF3C7")
    assert _decode(img) == "colours"


def test_too_long():
    with pytest.raises(qr_code.QrTooLong):
        qr_code.matrix("x" * 5000, with_logo=True)


def test_normalize_link():
    assert qr_code.normalize_link(" videl.app ") == "https://videl.app"
    assert qr_code.normalize_link("http://a.b") == "http://a.b"
    assert qr_code.normalize_link("mailto:a@b.c") == "mailto:a@b.c"
    assert qr_code.normalize_link("") == ""


def test_hard_to_scan():
    assert not qr_code.hard_to_scan(qr_code.DEFAULT_DARK, qr_code.DEFAULT_LIGHT)
    assert qr_code.hard_to_scan("#FFFFFF", "#000000")        # inverted
    assert qr_code.hard_to_scan("#BBBBBB", "#FFFFFF")        # too pale
    ok = qr_code.Gradient("linear", qr_code.DEFAULT_START, qr_code.DEFAULT_END)
    assert not qr_code.hard_to_scan("#FFFFFF", "#FFFFFF", ok)  # dark is ignored with a gradient
    for start, end in (("#BBBBBB", "#2563EB"), ("#2563EB", "#BBBBBB")):
        assert qr_code.hard_to_scan(qr_code.DEFAULT_DARK, "#FFFFFF", qr_code.Gradient("radial", start, end))


def test_upload_reencodes_and_maps_errors(tmp_path, monkeypatch):
    bmp = tmp_path / "a.bmp"
    Image.new("RGB", (8, 8), "red").save(bmp)
    sent = {}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout):
        sent["type"] = req.headers["Content-type"]
        sent["data"] = req.data
        return Resp(b'{"url": "https://i.videl.app/abcdEFGH", "id": "abcdEFGH", "delete_token": "t"}')

    monkeypatch.setattr(qr_code.urllib.request, "urlopen", fake_urlopen)
    assert qr_code.upload_image(str(bmp))["id"] == "abcdEFGH"
    assert sent["type"] == "image/jpeg" and sent["data"][:3] == b"\xff\xd8\xff"

    def http(code):
        def f(req, timeout):
            raise urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO(b"{}"))
        return f

    for status, code in ((429, "rate_limited"), (413, "too_large"), (500, "failed")):
        monkeypatch.setattr(qr_code.urllib.request, "urlopen", http(status))
        with pytest.raises(qr_code.ShareError) as e:
            qr_code.upload_image(str(bmp))
        assert e.value.code == code
    monkeypatch.setattr(qr_code.urllib.request, "urlopen", http(404))
    qr_code.delete_image("abcdEFGH", "t")                    # already gone is fine

    def offline(req, timeout):
        raise urllib.error.URLError("no network")
    monkeypatch.setattr(qr_code.urllib.request, "urlopen", offline)
    with pytest.raises(qr_code.ShareError) as e:
        qr_code.upload_image(str(bmp))
    assert e.value.code == "offline"

    junk = tmp_path / "a.txt"
    junk.write_text("not an image")
    with pytest.raises(qr_code.ShareError) as e:
        qr_code.upload_image(str(junk))
    assert e.value.code == "unsupported"
