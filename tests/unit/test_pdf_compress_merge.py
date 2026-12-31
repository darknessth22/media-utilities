"""PDF compress keeps text as text and never grows a file; Merge takes images too."""
from __future__ import annotations

import io
import os

import pytest

fitz = pytest.importorskip("fitz")
np = pytest.importorskip("numpy")
Image = pytest.importorskip("PIL.Image")

from core import pdf_bridge  # noqa: E402
from core.pdf_toolkit import compress_pdf, merge_pdfs  # noqa: E402


def _photo_jpeg(w=2400, h=1800) -> bytes:
    """Noisy gradient: compresses like a real photo, not like a flat colour."""
    rng = np.random.default_rng(0)
    y, x = np.mgrid[0:h, 0:w]
    base = np.stack([x / w * 255, y / h * 255, (x + y) / (w + h) * 255], -1)
    img = np.clip(base + rng.normal(0, 25, base.shape), 0, 255).astype("uint8")
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, "JPEG", quality=95)
    return buf.getvalue()


def _pdf(path, photo: bool) -> str:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Quarterly report", fontsize=18)
    page.draw_rect(fitz.Rect(72, 90, 300, 110), color=(0, 0, 1), fill=(0.8, 0.8, 1))
    if photo:
        page.insert_image(fitz.Rect(72, 340, 520, 676), stream=_photo_jpeg())
    doc.save(str(path))
    doc.close()
    return str(path)


@pytest.mark.parametrize("dpi,quality", [(96, 50), (150, 70), (220, 85)])
def test_compress_shrinks_photos_and_keeps_text(tmp_path, dpi, quality):
    src = _pdf(tmp_path / "photo.pdf", photo=True)
    out = str(tmp_path / "out.pdf")
    ok, result = compress_pdf(src, out, image_dpi=dpi, quality=quality)
    assert ok, result
    assert os.path.getsize(out) < os.path.getsize(src) / 2
    with fitz.open(out) as doc:
        assert "Quarterly report" in doc[0].get_text()  # text, not a picture of text
        assert doc[0].get_drawings()  # vector shapes survive as vectors
        (img,) = doc[0].get_images(full=True)
        assert img[2] < 2400  # the photo was downsampled


def test_compress_never_grows_a_text_only_pdf(tmp_path):
    src = _pdf(tmp_path / "text.pdf", photo=False)
    out = str(tmp_path / "out.pdf")
    ok, result = compress_pdf(src, out, image_dpi=96, quality=50)
    assert ok, result
    assert os.path.getsize(out) <= os.path.getsize(src)
    with fitz.open(out) as doc:
        assert "Quarterly report" in doc[0].get_text()


def test_compress_through_helper(tmp_path):
    src = _pdf(tmp_path / "photo.pdf", photo=True)
    out = str(tmp_path / "out.pdf")
    ok, result = pdf_bridge.compress_pdf(src, out, image_dpi=150, quality=70)
    assert ok, result
    assert os.path.getsize(out) < os.path.getsize(src)


def test_merge_mixes_pdfs_and_images_in_order(tmp_path):
    pdf = _pdf(tmp_path / "doc.pdf", photo=False)
    paths = []
    for name, size in (("a.png", (300, 200)), ("b.webp", (120, 400)), ("c.jpg", (500, 500))):
        p = str(tmp_path / name)
        Image.new("RGB", size, (200, 40, 40)).save(p)
        paths.append(p)
    order = [paths[0], pdf, paths[1], paths[2]]
    out = str(tmp_path / "merged.pdf")
    ok, result = merge_pdfs(order, out)
    assert ok, result
    with fitz.open(out) as doc:
        assert len(doc) == 4
        assert "Quarterly report" in doc[1].get_text()
        # Each image fills its own page: the page has the image's shape.
        for page, (w, h) in zip((doc[0], doc[2], doc[3]), ((300, 200), (120, 400), (500, 500))):
            assert page.rect.width / page.rect.height == pytest.approx(w / h, rel=0.01)
            (img,) = page.get_images(full=True)
            assert (img[2], img[3]) == (w, h)


def test_render_thumbnail_through_helper(tmp_path):
    src = _pdf(tmp_path / "doc.pdf", photo=False)
    png = str(tmp_path / "t.png")
    pdf_bridge.call("render_thumbnail", src, png, 100)
    with Image.open(png) as im:
        assert max(im.size) == 100
