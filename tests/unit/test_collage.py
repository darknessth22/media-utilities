"""Collage: layouts, crops and real renders through ffmpeg."""
import json
import subprocess

import pytest
from PIL import Image

from core import collage
from core.collage import Item
from utils.ffmpeg import ffmpeg_path, ffprobe_path


@pytest.fixture(autouse=True)
def _as_pro(monkeypatch):
    """Renders here run as a Pro user whatever license this machine has; the free
    limits are tested in videl_pro/tests/test_license.py."""
    import core.edition

    monkeypatch.setattr(core.edition, "pro_gate", lambda *a, **k: None)
    monkeypatch.setattr(core.edition, "free_user", lambda: False)


def _make(tmp_path):
    vid = str(tmp_path / "v.mp4")
    subprocess.run([ffmpeg_path, "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=2",
                    "-f", "lavfi", "-i", "sine=d=2", "-shortest", vid], check=True)
    img = str(tmp_path / "p.jpg")
    Image.new("RGB", (200, 100), "red").save(img)
    return vid, img


def _streams(path):
    out = subprocess.run([ffprobe_path, "-v", "error", "-show_entries",
                          "stream=codec_type,width,height:format=duration", "-of", "json", path],
                         capture_output=True, text=True).stdout
    return json.loads(out)


def test_layout_cells_fill_the_canvas_with_gaps():
    cells = collage.layout_cells("2x2", 1080, 1920, 10)
    assert len(cells) == 4
    x, y, w, h = cells[3]
    assert round(x + w) == 1070 and round(y + h) == 1910
    assert len(collage.layout_cells("1+2", 1080, 1920, 0)) == 3
    assert collage.layout_cells("blank", 1080, 1920, 0) == []


def test_cover_crop_keeps_the_box_shape():
    x, y, w, h = collage.cover_crop(1920, 1080, 500, 500)  # wide source in a square
    assert h == 1.0 and abs(w - 1080 / 1920) < 1e-9 and abs(x - (1 - w) / 2) < 1e-9


def test_cover_crop_zoom_and_focus_stay_inside_the_source():
    x, y, w, h = collage.cover_crop(1920, 1080, 500, 500, focus=(0.0, 0.5))  # pushed to the left edge
    assert x == 0.0 and abs(w - 1080 / 1920) < 1e-9
    x, y, w, h = collage.cover_crop(1000, 1000, 100, 100, zoom=2.0, focus=(0.9, 0.1))
    assert (w, h) == (0.5, 0.5) and (x, y) == (0.5, 0.0)  # clamped at the right and top edges
    assert collage.cover_crop(1000, 1000, 100, 100, zoom=0.5)[2] == 1.0  # never wider than the source


def test_video_collage_with_rotation_audio_and_layers(tmp_path):
    vid, img = _make(tmp_path)
    info = collage.probe(vid)
    assert info["is_video"] and info["has_audio"] and 1.9 < info["duration"] < 2.2
    items = [Item(vid, 540, 500, 600, 340, is_video=True, duration=info["duration"], has_audio=True),
             Item(img, 540, 1400, 400, 200, angle=15),
             Item(img, -50, -50, 300, 150)]  # partly off the canvas: clipped, not an error
    dest = str(tmp_path / "out.mp4")
    seen = []
    collage.render(items, collage.CANVASES["9:16"], "#000000", dest, job_id="t1",
                   scale=2 / 3, audio="mix", progress_cb=seen.append)
    data = _streams(dest)
    v = next(s for s in data["streams"] if s["codec_type"] == "video")
    assert (v["width"], v["height"]) == (720, 1280)
    assert any(s["codec_type"] == "audio" for s in data["streams"])
    assert 1.8 < float(data["format"]["duration"]) < 2.3
    assert seen and seen[-1] > 0.5


def test_set_duration_loops_and_no_sound(tmp_path):
    vid, _ = _make(tmp_path)
    items = [Item(vid, 540, 540, 1080, 608, is_video=True, duration=2.0, has_audio=True)]
    dest = str(tmp_path / "loop.mp4")
    collage.render(items, collage.CANVASES["1:1"], "#ffffff", dest, job_id="t2",
                   scale=2 / 3, duration=3.0, loop=True, audio="none")
    data = _streams(dest)
    assert not any(s["codec_type"] == "audio" for s in data["streams"])
    assert 2.8 < float(data["format"]["duration"]) < 3.3


def test_photos_only_make_an_image_and_exif_turns_them_upright(tmp_path):
    side = str(tmp_path / "side.jpg")
    exif = Image.Exif()
    exif[0x0112] = 6  # stored sideways, shown turned 90 degrees
    Image.new("RGB", (200, 100), "blue").save(side, exif=exif)
    up = collage.upright_image(side)
    assert Image.open(up).size == (100, 200)
    dest = str(tmp_path / "still.png")
    collage.render([Item(side, 540, 540, 300, 600, crop=(0.0, 0.0, 1.0, 1.0))],
                   collage.CANVASES["1:1"], "#000000", dest, job_id="t3")
    out = Image.open(dest).convert("RGB")
    assert out.size == (1080, 1080)
    assert out.getpixel((540, 540))[2] > 200  # blue in the middle
    assert out.getpixel((10, 10)) == (0, 0, 0)  # background


def test_audio_from_one_video_and_crop_in_command(tmp_path):
    vid, img = _make(tmp_path)
    items = [Item(img, 100, 100, 100, 100, crop=collage.cover_crop(200, 100, 100, 100)),
             Item(vid, 500, 500, 320, 180, is_video=True, duration=2.0, has_audio=True)]
    cmd = collage.build_command(items, (1080, 1080), "#123456", "x.mp4", audio=1)
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "crop=iw*0.500000" in graph and "color=c=0x123456" in cmd[cmd.index("lavfi") + 2]
    assert cmd[cmd.index("-map", cmd.index("-map") + 1) + 1] == "2:a"


def test_free_mark_sits_bottom_right_above_everything(tmp_path, monkeypatch):
    import core.edition

    cmd = collage.build_command([Item("p.png", 540, 540, 200, 200)], (1080, 1080), "#000000", "x.png",
                                mark="mark.png")
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert cmd[cmd.index("mark.png") - 1] == "-i" and "[2:v]scale=238:-1" in graph
    assert graph.index("overlay=W-w-32:H-h-32") > graph.index("[1:v]")

    monkeypatch.setattr(core.edition, "free_user", lambda: True)
    dest = str(tmp_path / "marked.png")
    collage.render([], collage.CANVASES["1:1"], "#000000", dest, job_id="m", scale=2 / 3)
    out = Image.open(dest).convert("RGB")
    corner = out.crop((720 - 180, 720 - 80, 720 - 22, 720 - 22))
    assert max(corner.tobytes()) > 200   # the white "Videl" text
    assert out.getpixel((10, 10)) == (0, 0, 0)


def test_sequence_plays_videos_one_after_another_with_their_sound(tmp_path):
    vid, _ = _make(tmp_path)
    items = [Item(vid, 270, 540, 540, 304, is_video=True, duration=2.0, has_audio=True),
             Item(vid, 810, 540, 540, 304, is_video=True, duration=2.0, has_audio=True)]
    cmd = collage.build_command(items, (1080, 1080), "#000000", "x.mp4", audio="mix", sequence=True,
                                loop=True)
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "-stream_loop" not in cmd  # each video plays once in its turn
    assert "[2:v]tpad=start_duration=2.000:start_mode=clone" in graph and "[1:v]tpad" not in graph
    assert "[2:a]adelay=2000:all=1" in graph and "normalize=0" in graph
    assert cmd[cmd.index("-t") + 1] == "4.000"  # the two lengths added up

    dest = str(tmp_path / "seq.mp4")
    collage.render(items, collage.CANVASES["1:1"], "#000000", dest, job_id="s", scale=2 / 3,
                   audio=1, sequence=True)
    data = _streams(dest)
    assert 3.8 < float(data["format"]["duration"]) < 4.3
    assert any(s["codec_type"] == "audio" for s in data["streams"])
