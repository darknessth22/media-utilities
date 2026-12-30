"""#@file lines in AI manifests: model weights that pip doesn't install."""
import os

from core import ai_components
from utils.wheel_prefetch import files_complete, parse_file_directives


def test_flashvsr_manifest_lists_its_weights():
    files = parse_file_directives(ai_components.get("flashvsr").manifest_cuda)
    names = [rel for rel, _size, _url in files]
    assert "weights/turbo/dit.safetensors" in names
    assert "weights/posi_prompt.pth" in names
    assert all(size > 0 and url.startswith("https://") for _rel, size, url in files)


def test_files_complete_checks_exact_size(tmp_path):
    manifest = tmp_path / "m.txt"
    manifest.write_text("einops==0.8.2\n#@file w/a.bin 4 https://example.com/a.bin\n",
                        encoding="utf-8")
    assert files_complete(str(manifest), str(tmp_path)) is False
    os.makedirs(tmp_path / "w")
    (tmp_path / "w" / "a.bin").write_bytes(b"abc")      # truncated
    assert files_complete(str(manifest), str(tmp_path)) is False
    (tmp_path / "w" / "a.bin").write_bytes(b"abcd")
    assert files_complete(str(manifest), str(tmp_path)) is True


def test_flashvsr_stays_off_the_gui_path():
    # FlashVSR ships top-level packages named "inference" and "models".
    assert ai_components.get("flashvsr").on_gui_path is False
    assert ai_components.get("upscaler").on_gui_path is True
