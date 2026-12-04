"""Collage: photos and videos placed freely on a solid background, rendered in one
ffmpeg pass. Coordinates are canvas pixels at the 1080p size (CANVASES); a
720p export scales everything by 2/3.

Each item is a box centred on (cx, cy), w x h, turned `angle` degrees clockwise,
showing the `crop` part of its source (fractions x, y, w, h). The list order is
the layer order: the last item is on top.
"""
from __future__ import annotations

import math
import os
import subprocess
import sys
import tempfile
import uuid
from dataclasses import dataclass

from utils.ffmpeg import ffmpeg_path, ffprobe_path
from utils.process_registry import register, unregister

CANVASES = {  # Instagram's sizes, plus YouTube's
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
    "3:4": (1080, 1440),
    "1.91:1": (1080, 566),
    "16:9": (1920, 1080),
}
LAYOUTS = ("blank", "2h", "2v", "2x2", "3x3", "1+2")
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".wmv", ".m4v"}
FPS = 30
MARK = ("assets", "collage_mark.png")  # the Videl mark on free collages (core.edition.free_user)
_FLAGS = {"creationflags": 0x08000000} if sys.platform == "win32" else {}


@dataclass
class Item:
    path: str
    cx: float
    cy: float
    w: float
    h: float
    angle: float = 0.0
    crop: tuple = (0.0, 0.0, 1.0, 1.0)
    is_video: bool = False
    duration: float = 0.0
    has_audio: bool = False


def layout_cells(layout: str, width: int, height: int, gap: int) -> list[tuple]:
    """Cells (x, y, w, h) of a fixed layout, with `gap` pixels around and between."""
    def grid(cols, rows):
        cw = (width - gap * (cols + 1)) / cols
        ch = (height - gap * (rows + 1)) / rows
        return [(gap + c * (cw + gap), gap + r * (ch + gap), cw, ch)
                for r in range(rows) for c in range(cols)]

    if layout == "2h":
        return grid(2, 1)
    if layout == "2v":
        return grid(1, 2)
    if layout == "2x2":
        return grid(2, 2)
    if layout == "3x3":
        return grid(3, 3)
    if layout == "1+2":  # one big on top, two small below
        top_h = (height - gap * 3) * 0.6
        bottom = grid(2, 1)
        small_h = height - gap * 3 - top_h
        return [(gap, gap, width - 2 * gap, top_h)] + [
            (x, gap * 2 + top_h, w, small_h) for x, _y, w, _h in bottom]
    return []


def cover_crop(src_w: float, src_h: float, box_w: float, box_h: float,
               zoom: float = 1.0, focus: tuple = (0.5, 0.5)) -> tuple:
    """The part of a src_w x src_h source that fills a box_w x box_h box: the
    largest one, `zoom` times smaller, centred on `focus` (fractions of the
    source) as far as the source edges allow."""
    src, box = src_w / src_h, box_w / box_h
    w, h = (box / src, 1.0) if src > box else (1.0, src / box)  # wider source: trim the sides
    w, h = w / max(zoom, 1.0), h / max(zoom, 1.0)
    x = min(max(focus[0] - w / 2, 0.0), 1.0 - w)
    y = min(max(focus[1] - h / 2, 0.0), 1.0 - h)
    return (x, y, w, h)


def probe(path: str) -> dict:
    """is_video, duration (seconds) and has_audio, from ffprobe."""
    if os.path.splitext(path)[1].lower() in IMAGE_EXTS:
        return {"is_video": False, "duration": 0.0, "has_audio": False}
    out = subprocess.run(
        [ffprobe_path, "-v", "error", "-show_entries", "stream=codec_type:format=duration",
         "-of", "default=nw=1", path],
        capture_output=True, text=True, timeout=30, **_FLAGS).stdout
    duration = 0.0
    for line in out.splitlines():
        if line.startswith("duration="):
            try:
                duration = float(line.split("=", 1)[1])
            except ValueError:
                pass
    return {"is_video": True, "duration": duration, "has_audio": "codec_type=audio" in out}


def upright_image(path: str) -> str:
    """A copy of a photo turned the way its EXIF says (phones store portrait photos
    sideways with a tag; ffmpeg ignores the tag). The path itself if no turn is needed."""
    from PIL import Image, ImageOps

    with Image.open(path) as im:
        if im.getexif().get(0x0112, 1) == 1:
            return path
        fixed = ImageOps.exif_transpose(im)
        tmp = os.path.join(tempfile.gettempdir(), f"videl_collage_{uuid.uuid4().hex}.png")
        fixed.save(tmp)
        return tmp


def _even(v: float) -> int:
    return max(2, int(round(v / 2)) * 2)


def build_command(items: list[Item], canvas: tuple, background: str, dest: str, *,
                  scale: float = 1.0, duration: float | None = None, loop: bool = False,
                  audio="none", mark: str | None = None, sequence: bool = False) -> list[str]:
    """The ffmpeg command for the collage. An image file (`dest` .png/.jpg) renders
    one frame; anything else is an MP4 of `duration` seconds (default: the longest
    video). `audio`: "none", "mix" (every video with sound) or an item index.
    `mark`: an image put small in the bottom-right corner, above everything.
    `sequence`: the videos play one after another in list order instead of
    together; each shows its first frame until its turn and its last frame after,
    and its sound plays in its turn (the default length is then their sum)."""
    still = os.path.splitext(dest)[1].lower() in (".png", ".jpg", ".jpeg")
    width, height = _even(canvas[0] * scale), _even(canvas[1] * scale)
    starts, t = {}, 0.0
    for n, item in enumerate(items, start=1):
        if item.is_video:
            starts[n], t = (t if sequence else 0.0), t + item.duration
    if duration is None:
        longest = max((i.duration for i in items if i.is_video), default=5.0)
        duration = (t if sequence else longest) or 5.0

    cmd = [ffmpeg_path, "-y", "-v", "error",
           "-f", "lavfi", "-i", f"color=c=0x{background.lstrip('#')}:s={width}x{height}:r={FPS}"]
    filters, last = [], "0:v"
    for n, item in enumerate(items, start=1):
        if item.is_video:
            cmd += (["-stream_loop", "-1"] if loop and not sequence else []) + ["-i", item.path]
        else:
            cmd += ([] if still else ["-loop", "1", "-framerate", str(FPS)]) + ["-i", item.path]
        w, h = _even(item.w * scale), _even(item.h * scale)
        chain = [f"tpad=start_duration={starts[n]:.3f}:start_mode=clone"] if starts.get(n) else []
        if tuple(item.crop) != (0.0, 0.0, 1.0, 1.0):
            x, y, cw, ch = item.crop
            chain.append(f"crop=iw*{cw:.6f}:ih*{ch:.6f}:iw*{x:.6f}:ih*{y:.6f}")
        chain += [f"scale={w}:{h}", "setsar=1"]
        bw, bh = w, h
        if item.angle % 360:
            rad = math.radians(item.angle)
            bw = _even(abs(w * math.cos(rad)) + abs(h * math.sin(rad)))
            bh = _even(abs(w * math.sin(rad)) + abs(h * math.cos(rad)))
            chain += ["format=rgba", f"rotate={rad:.6f}:c=none:ow={bw}:oh={bh}"]
        filters.append(f"[{n}:v]{','.join(chain)}[p{n}]")
        x = round(item.cx * scale - bw / 2)
        y = round(item.cy * scale - bh / 2)
        # A video that ends keeps its last frame (overlay's eof_action=repeat).
        filters.append(f"[{last}][p{n}]overlay={x}:{y}[o{n}]")
        last = f"o{n}"
    if mark:
        n = len(items) + 1
        cmd += ([] if still else ["-loop", "1", "-framerate", str(FPS)]) + ["-i", mark]
        mw, margin = _even(min(width, height) * 0.22), round(min(width, height) * 0.03)
        filters.append(f"[{n}:v]scale={mw}:-1,format=rgba,colorchannelmixer=aa=0.85[mk]")
        filters.append(f"[{last}][mk]overlay=W-w-{margin}:H-h-{margin}[om]")
        last = "om"
    filters.append(f"[{last}]format=yuv420p[v]" if not still else f"[{last}]null[v]")

    sound = []
    if not still:
        if audio == "mix":
            sound = [n for n, i in enumerate(items, start=1) if i.is_video and i.has_audio]
        elif isinstance(audio, int) and 0 <= audio < len(items) and items[audio].has_audio:
            sound = [audio + 1]
    ins = "".join(f"[{n}:a]" for n in sound)
    if sequence and sound:  # each sound waits for its video's turn; they never overlap
        for n in sound:
            filters.append(f"[{n}:a]adelay={round(starts[n] * 1000)}:all=1[d{n}]")
        ins = "".join(f"[d{n}]" for n in sound)
        filters.append(f"{ins}amix=inputs={len(sound)}:duration=longest:dropout_transition=0:normalize=0[a]"
                       if len(sound) > 1 else f"{ins}anull[a]")
    elif len(sound) > 1:
        filters.append(f"{ins}amix=inputs={len(sound)}:duration=longest:dropout_transition=0[a]")

    cmd += ["-filter_complex", ";".join(filters), "-map", "[v]"]
    if still:
        return cmd + ["-frames:v", "1"] + (["-q:v", "2"] if not dest.lower().endswith(".png") else []) + [dest]
    if len(sound) > 1 or (sequence and sound):
        cmd += ["-map", "[a]"]
    elif sound:
        cmd += ["-map", f"{sound[0]}:a"]
    cmd += ["-t", f"{duration:.3f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    cmd += ["-c:a", "aac", "-b:a", "192k"] if sound else ["-an"]
    return cmd + [dest]


def render(items: list[Item], canvas: tuple, background: str, dest: str, *, job_id: str,
           progress_cb=None, layout: str | None = None, **opts) -> None:
    """Run build_command; `progress_cb(fraction)` while a video renders. Raises
    RuntimeError with ffmpeg's message on failure. Cancel with
    utils.process_registry.cancel_job(job_id).

    Free collages (core.edition): 720p, a few items, no 3x3 layout, and the Videl
    mark; Pro lifts all four. The gates raise videl_pro.quota.ProRequired before
    anything runs, and never count a free run."""
    from core.edition import free_user, pro_gate
    from core.paths import resource_path

    if opts.get("scale", 1.0) >= 1.0:
        pro_gate("collage_hd")
    if layout == "3x3":
        pro_gate("collage_3x3")
    pro_gate("collage", files=len(items))
    if free_user():
        opts["mark"] = resource_path(*MARK)
    temps = []
    try:
        ready = []
        for item in items:
            if not item.is_video:
                path = upright_image(item.path)
                if path != item.path:
                    temps.append(path)
                item = Item(**{**item.__dict__, "path": path})
            ready.append(item)
        cmd = build_command(ready, canvas, background, dest, **opts)
        total = float(cmd[cmd.index("-t") + 1]) if "-t" in cmd else 0.0
        cmd = cmd[:-1] + ["-progress", "pipe:1", "-nostats", cmd[-1]]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, **_FLAGS)
        register(job_id, proc)
        try:
            for line in proc.stdout:
                if progress_cb and total and line.startswith("out_time_us="):
                    try:
                        progress_cb(min(1.0, int(line.split("=")[1]) / 1e6 / total))
                    except ValueError:
                        pass
            err = proc.stderr.read()
            proc.wait()
        finally:
            unregister(job_id, proc)
        if proc.returncode != 0:
            raise RuntimeError(err.strip().splitlines()[-1] if err.strip() else "ffmpeg failed")
    finally:
        for t in temps:
            try:
                os.unlink(t)
            except OSError:
                pass
