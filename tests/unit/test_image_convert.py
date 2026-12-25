"""Image conversion: HEIC photos convert, and the file gets the name the
Convert screen reports (the Settings name template)."""
import pillow_heif
from PIL import Image

from core.converter import convert_images


def test_heic_converts_to_jpg_named_by_the_template(tmp_path):
    pillow_heif.register_heif_opener()
    src = tmp_path / "IMG_0001.heic"
    Image.new("RGB", (64, 48), (200, 30, 30)).save(src, format="HEIF")

    assert convert_images([str(src)], "jpg", str(tmp_path), "{name}_converted")

    out = tmp_path / "IMG_0001_converted.jpg"
    with Image.open(out) as im:
        assert (im.format, im.size) == ("JPEG", (64, 48))


def test_without_a_template_the_name_is_kept(tmp_path):
    src = tmp_path / "photo.png"
    Image.new("RGB", (8, 8)).save(src)
    assert convert_images([str(src)], "webp", str(tmp_path))
    assert (tmp_path / "photo.webp").exists()
