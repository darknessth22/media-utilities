"""PDF Toolkit: compress, merge, split, and image extraction using PyMuPDF."""
from __future__ import annotations

import io
import os
import shutil
from typing import Callable


def _log(msg: str) -> None:
    print(f"[PDFToolkit] {msg}", flush=True)


# ── Compress ──────────────────────────────────────────────────────────────────

def _rewrite_options(dpi: int, quality: int):
    """Image rewrite settings: JPEG at `quality`, resampled to exactly `dpi`.

    Doc.rewrite_images' own presets use averaging, which only shrinks by whole
    factors (a 386 dpi photo with a 220 target stays at 386, so "Light" did
    nothing). Bicubic hits the target. Images under 1.5x the target are left
    alone: re-encoding them costs quality for little gain.
    """
    from fitz import mupdf

    threshold = int(dpi * 1.5)
    opts = mupdf.PdfImageRewriterOptions()
    for kind in ("color_lossless", "color_lossy", "gray_lossless", "gray_lossy"):
        setattr(opts, f"{kind}_image_recompress_method", mupdf.FZ_RECOMPRESS_JPEG)
        setattr(opts, f"{kind}_image_recompress_quality", str(quality))
        setattr(opts, f"{kind}_image_subsample_method", mupdf.FZ_SUBSAMPLE_BICUBIC)
        setattr(opts, f"{kind}_image_subsample_to", dpi)
        setattr(opts, f"{kind}_image_subsample_threshold", threshold)
    opts.bitonal_image_recompress_method = mupdf.FZ_RECOMPRESS_FAX
    opts.bitonal_image_subsample_method = mupdf.FZ_SUBSAMPLE_AVERAGE
    opts.bitonal_image_subsample_to = dpi
    opts.bitonal_image_subsample_threshold = threshold
    return opts


def compress_pdf(
    input_path: str,
    output_path: str,
    image_dpi: int = 150,
    quality: int = 70,
    progress_cb: Callable[[int, int], None] | None = None,
) -> tuple[bool, str]:
    """Shrink a PDF the way iLovePDF does: text and vectors stay as they are.

    Only embedded images are touched: any image above ~1.5x image_dpi is
    downsampled to image_dpi and re-encoded as JPEG at `quality`. Then unused
    objects are dropped, streams deflated, objects packed into object streams
    and fonts subset. If that does not make the file smaller, the original
    bytes are written instead: the output is never bigger than the input.

    Returns (success, output_path_or_error_message).
    """
    try:
        import fitz

        orig_size = os.path.getsize(input_path)
        with fitz.open(input_path) as doc:
            if doc.needs_pass:
                return False, "The PDF is password protected."
            doc.rewrite_images(options=_rewrite_options(image_dpi, quality))
            try:
                doc.subset_fonts()
            except Exception as e:  # noqa: BLE001 — subsetting is a bonus, never fatal
                _log(f"subset_fonts skipped: {e}")
            data = doc.tobytes(garbage=4, deflate=True, deflate_images=True,
                               deflate_fonts=True, use_objstms=1, clean=True)
        if len(data) >= orig_size:
            shutil.copyfile(input_path, output_path)
            _log(f"Already compact ({orig_size // 1024} KB): kept the original")
        else:
            with open(output_path, "wb") as fh:
                fh.write(data)
            _log(f"Compressed: {orig_size // 1024} KB -> {len(data) // 1024} KB")
        return True, output_path
    except Exception as e:
        _log(f"compress_pdf failed: {e}")
        return False, str(e)


# ── Merge ─────────────────────────────────────────────────────────────────────

# Images Merge accepts besides PDFs. fitz reads most of them itself; WebP,
# HEIC and anything else it refuses go through Pillow first.
MERGE_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff",
                    ".gif", ".heic", ".heif"}


def _image_as_pdf(path: str):
    """One-page PDF document holding the image at its own size."""
    import fitz

    try:
        with fitz.open(path) as img:
            return fitz.open("pdf", img.convert_to_pdf())
    except Exception:  # noqa: BLE001 — fall back to Pillow below
        pass
    from PIL import Image, ImageOps

    try:
        import pillow_heif

        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        buf = io.BytesIO()
        im.save(buf, format="PNG")
    with fitz.open("png", buf.getvalue()) as img:
        return fitz.open("pdf", img.convert_to_pdf())


def merge_pdfs(
    input_paths: list[str],
    output_path: str,
    progress_cb: Callable[[int, int], None] | None = None,
) -> tuple[bool, str]:
    """Merge PDFs and images, in the given order, into one PDF.

    Each image becomes one page the size of the image.
    Returns (success, output_path_or_error_message).
    """
    if not input_paths:
        return False, "No input files provided."
    try:
        import fitz

        merged = fitz.open()
        total = len(input_paths)
        for i, path in enumerate(input_paths):
            if progress_cb:
                progress_cb(i + 1, total)
            if os.path.splitext(path)[1].lower() in MERGE_IMAGE_EXTS:
                src = _image_as_pdf(path)
            else:
                src = fitz.open(path)
            merged.insert_pdf(src)
            src.close()

        merged.save(output_path, garbage=4, deflate=True)
        merged.close()
        _log(f"Merged {total} files -> {output_path}")
        return True, output_path
    except Exception as e:
        _log(f"merge_pdfs failed: {e}")
        return False, str(e)


# ── Split ─────────────────────────────────────────────────────────────────────

def split_pdf(
    input_path: str,
    output_dir: str,
    page_ranges: list[tuple[int, int]] | None = None,
    progress_cb: Callable[[int, int], None] | None = None,
) -> tuple[bool, list[str], str]:
    """Split a PDF into individual pages (or custom ranges).

    page_ranges: list of (start, end) 1-based inclusive ranges.
    If None, splits every page into its own file.

    Returns (success, list_of_output_paths, error_message).
    """
    try:
        import fitz

        doc = fitz.open(input_path)
        total_pages = len(doc)
        base_name = os.path.splitext(os.path.basename(input_path))[0]

        if page_ranges is None:
            ranges = [(i + 1, i + 1) for i in range(total_pages)]
        else:
            ranges = page_ranges

        output_paths: list[str] = []
        total = len(ranges)

        for idx, (start, end) in enumerate(ranges):
            if progress_cb:
                progress_cb(idx + 1, total)

            start = max(1, min(start, total_pages))
            end = max(start, min(end, total_pages))

            out_doc = fitz.open()
            # insert_pdf uses 0-based pno
            out_doc.insert_pdf(doc, from_page=start - 1, to_page=end - 1)

            if start == end:
                out_name = f"{base_name}_page{start:04d}.pdf"
            else:
                out_name = f"{base_name}_pages{start}-{end}.pdf"

            out_path = os.path.join(output_dir, out_name)
            out_doc.save(out_path, garbage=4, deflate=True)
            out_doc.close()
            output_paths.append(out_path)

        doc.close()
        _log(f"Split into {len(output_paths)} files")
        return True, output_paths, ""
    except Exception as e:
        _log(f"split_pdf failed: {e}")
        return False, [], str(e)


# ── Image Extraction ──────────────────────────────────────────────────────────

def extract_images_from_pdf(
    input_path: str,
    output_dir: str,
    export_pages_as_jpeg: bool = False,
    jpeg_dpi: int = 150,
    progress_cb: Callable[[int, int], None] | None = None,
) -> tuple[bool, list[str], str]:
    """Extract embedded images from a PDF, or export each page as a JPEG.

    export_pages_as_jpeg=True renders every page at jpeg_dpi; otherwise
    embedded image xrefs are extracted directly (higher quality for photo PDFs).

    Returns (success, list_of_output_paths, error_message).
    """
    try:
        import fitz
        from PIL import Image

        doc = fitz.open(input_path)
        total_pages = len(doc)
        base_name = os.path.splitext(os.path.basename(input_path))[0]
        output_paths: list[str] = []

        if export_pages_as_jpeg:
            for page_num, page in enumerate(doc):
                if progress_cb:
                    progress_cb(page_num + 1, total_pages)
                mat = fitz.Matrix(jpeg_dpi / 72, jpeg_dpi / 72)
                pix = page.get_pixmap(matrix=mat, alpha=False)
                out_path = os.path.join(output_dir, f"{base_name}_page{page_num + 1:04d}.jpg")
                pix.save(out_path)
                output_paths.append(out_path)
        else:
            seen_xrefs: set[int] = set()
            img_index = 0
            for page_num, page in enumerate(doc):
                if progress_cb:
                    progress_cb(page_num + 1, total_pages)
                for img in page.get_images(full=True):
                    xref = img[0]
                    if xref in seen_xrefs:
                        continue
                    seen_xrefs.add(xref)
                    try:
                        pix = fitz.Pixmap(doc, xref)
                        if pix.width < 16 or pix.height < 16:
                            continue
                        if pix.n - pix.alpha >= 4:
                            pil_img = Image.frombytes("CMYK", (pix.width, pix.height), pix.samples)
                            pil_img = pil_img.convert("RGB")
                            buf = io.BytesIO()
                            pil_img.save(buf, format="JPEG", quality=92)
                            img_bytes = buf.getvalue()
                        else:
                            rgb_pix = fitz.Pixmap(fitz.csRGB, pix) if pix.alpha else pix
                            buf = io.BytesIO(rgb_pix.tobytes("jpeg"))
                            img_bytes = buf.getvalue()
                        img_index += 1
                        out_path = os.path.join(
                            output_dir, f"{base_name}_img{img_index:04d}_p{page_num + 1}.jpg"
                        )
                        with open(out_path, "wb") as fh:
                            fh.write(img_bytes)
                        output_paths.append(out_path)
                    except Exception as e:
                        _log(f"  Image xref {xref} failed: {e}")

        doc.close()
        _log(f"Extracted {len(output_paths)} images")
        return True, output_paths, ""
    except Exception as e:
        _log(f"extract_images_from_pdf failed: {e}")
        return False, [], str(e)


def get_pdf_page_count(path: str) -> int:
    """Return page count of a PDF, or -1 on error."""
    try:
        import fitz
        with fitz.open(path) as doc:
            return len(doc)
    except Exception:
        return -1


def render_thumbnail(input_path: str, out_png: str, max_px: int = 160) -> str:
    """Render page 1 to a PNG no larger than max_px on its long side."""
    import fitz

    with fitz.open(input_path) as doc:
        page = doc[0]
        zoom = max_px / max(page.rect.width, page.rect.height, 1)
        page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False).save(out_png)
    return out_png


# ── OCR support (the PyMuPDF half; core/ocr.py runs the OCR engines) ─────────

def render_pages_png(input_path: str, out_dir: str, dpi: int = 300) -> list[dict]:
    """Render every page to <out_dir>/page_<n>.png.

    Returns one dict per page: png path, page size in points, image size in pixels.
    """
    import fitz

    pages = []
    with fitz.open(input_path) as doc:
        mat = fitz.Matrix(dpi / 72, dpi / 72)
        for i, page in enumerate(doc):
            pix = page.get_pixmap(matrix=mat, alpha=False)
            png = os.path.join(out_dir, f"page_{i + 1:05d}.png")
            pix.save(png)
            pages.append({
                "png": png,
                "w_pt": page.rect.width, "h_pt": page.rect.height,
                "w_px": pix.width, "h_px": pix.height,
            })
    return pages


def write_searchable_pdf(pages: list[dict], output_path: str) -> str:
    """Build a PDF of page images with an invisible OCR text layer.

    pages: render_pages_png's dicts plus "boxes": [[[x, y] * 4, text], ...] in pixels.
    """
    import fitz

    out = fitz.open()
    try:
        for p in pages:
            w_pt, h_pt = p["w_pt"], p["h_pt"]
            new_page = out.new_page(width=w_pt, height=h_pt)
            new_page.insert_image(new_page.rect, filename=p["png"])
            sx, sy = w_pt / p["w_px"], h_pt / p["h_px"]
            for box, text in p.get("boxes", []):
                if not text:
                    continue
                xs = [pt[0] for pt in box]
                ys = [pt[1] for pt in box]
                x0, x1 = min(xs) * sx, max(xs) * sx
                y0, y1 = min(ys) * sy, max(ys) * sy
                rect = fitz.Rect(x0, y0, x1, y1)
                if rect.is_empty or rect.width <= 0 or rect.height <= 0:
                    continue
                # insert_textbox() silently writes nothing when the text does not
                # fit (it returns a negative number), which left every page
                # without a text layer. Place the words on the box's baseline
                # instead, sized to fit its width and height.
                # ponytail: Helvetica text layer, so Arabic/CJK words are not
                # searchable; needs an embedded Unicode font plus logical-order text.
                width_at_1pt = fitz.get_text_length(text, fontsize=1) or 1.0
                fontsize = max(1.0, min(rect.height * 0.8, rect.width / width_at_1pt))
                new_page.insert_text((x0, y1 - rect.height * 0.2), text,
                                     fontsize=fontsize, render_mode=3)  # invisible text
        out.save(output_path, garbage=4, deflate=True, clean=True)
    finally:
        out.close()
    return output_path
