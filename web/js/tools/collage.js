// Collage: photos and videos on one canvas, rendered by FFmpeg in the tab.
// The same design as the desktop app (core/collage.py and gui/tabs/collage_section.py):
// coordinates are canvas pixels at the 1080p size; each item is a box centred on
// (cx, cy), w x h, turned `angle` degrees, showing the part of its picture given
// by its zoom and focus (the crop is always worked out, never stored, so layouts
// and reshaping keep the part the user chose). The list order is the layer order.
import { runFFmpeg } from "../engines.js";
import { h } from "../ui.js";
import { isPro, limitSheet } from "../account.js";

export const CANVASES = {
  "9:16": [1080, 1920], "1:1": [1080, 1080], "4:5": [1080, 1350],
  "3:4": [1080, 1440], "1.91:1": [1080, 566], "16:9": [1920, 1080],
};
const LAYOUTS = [["2h", "Side by side"], ["2v", "Stacked"], ["2x2", "2 × 2"], ["3x3", "3 × 3 (Pro)"], ["1+2", "1 big + 2 small"]];
// Free collages (business/free-vs-pro.md): 720p, up to 4 items, no 3x3, and the
// Videl mark. Videl Pro lifts all four.
const FREE_ITEMS = 4;
const FPS = 30;
const ACCENT = "#3B82F6";

/** Cells [x, y, w, h] of a fixed layout, with `gap` pixels around and between. */
export function layoutCells(layout, width, height, gap) {
  const grid = (cols, rows) => {
    const cw = (width - gap * (cols + 1)) / cols, ch = (height - gap * (rows + 1)) / rows;
    const out = [];
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) out.push([gap + c * (cw + gap), gap + r * (ch + gap), cw, ch]);
    return out;
  };
  if (layout === "2h") return grid(2, 1);
  if (layout === "2v") return grid(1, 2);
  if (layout === "2x2") return grid(2, 2);
  if (layout === "3x3") return grid(3, 3);
  if (layout === "1+2") {
    const topH = (height - gap * 3) * 0.6, smallH = height - gap * 3 - topH;
    return [[gap, gap, width - 2 * gap, topH], ...grid(2, 1).map(([x, , w]) => [x, gap * 2 + topH, w, smallH])];
  }
  return [];
}

/** The part [x, y, w, h] (fractions) of a source that fills a box: the largest one,
 *  `zoom` times smaller, centred on `focus` as far as the source edges allow. */
export function coverCrop(srcW, srcH, boxW, boxH, zoom = 1, focus = [0.5, 0.5]) {
  const src = srcW / srcH, box = boxW / boxH;
  let [w, hh] = src > box ? [box / src, 1] : [1, src / box];
  const z = Math.max(zoom, 1);
  w /= z; hh /= z;
  const x = Math.min(Math.max(focus[0] - w / 2, 0), 1 - w);
  const y = Math.min(Math.max(focus[1] - hh / 2, 0), 1 - hh);
  return [x, y, w, hh];
}

const even = (v) => Math.max(2, Math.round(v / 2) * 2);

/** FFmpeg arguments for the collage, the same graph as the desktop app's
 *  build_command. items: [{ name, isVideo, duration, hasAudio, cx, cy, w, h, angle, crop }]. */
export function buildArgs(items, canvas, background, output, { scale = 1, duration = null, loop = false, audio = "none", mark = null, sequence = false } = {}) {
  const still = /\.(png|jpe?g)$/i.test(output);
  const width = even(canvas[0] * scale), height = even(canvas[1] * scale);
  // sequence: the videos play one after another in list order, each on its first
  // frame until its turn and its last frame after, with its sound in its turn.
  const starts = {};
  let total = 0;
  items.forEach((i, k) => { if (i.isVideo) { starts[k + 1] = sequence ? total : 0; total += i.duration; } });
  if (duration == null) duration = (sequence ? total : Math.max(0, ...items.filter((i) => i.isVideo).map((i) => i.duration))) || 5;
  const args = ["-f", "lavfi", "-i", `color=c=0x${background.replace("#", "")}:s=${width}x${height}:r=${FPS}`];
  const filters = [];
  let last = "0:v";
  items.forEach((item, k) => {
    const n = k + 1;
    if (item.isVideo) args.push(...(loop && !sequence ? ["-stream_loop", "-1"] : []), "-i", item.name);
    else args.push(...(still ? [] : ["-loop", "1", "-framerate", String(FPS)]), "-i", item.name);
    const w = even(item.w * scale), hh = even(item.h * scale);
    const chain = starts[n] ? [`tpad=start_duration=${starts[n].toFixed(3)}:start_mode=clone`] : [];
    const [x, y, cw, ch] = item.crop;
    if (x || y || cw < 1 || ch < 1) chain.push(`crop=iw*${cw.toFixed(6)}:ih*${ch.toFixed(6)}:iw*${x.toFixed(6)}:ih*${y.toFixed(6)}`);
    chain.push(`scale=${w}:${hh}`, "setsar=1");
    let bw = w, bh = hh;
    if (item.angle % 360) {
      const rad = (item.angle * Math.PI) / 180;
      bw = even(Math.abs(w * Math.cos(rad)) + Math.abs(hh * Math.sin(rad)));
      bh = even(Math.abs(w * Math.sin(rad)) + Math.abs(hh * Math.cos(rad)));
      chain.push("format=rgba", `rotate=${rad.toFixed(6)}:c=none:ow=${bw}:oh=${bh}`);
    }
    filters.push(`[${n}:v]${chain.join(",")}[p${n}]`);
    // A video that ends keeps its last frame (overlay's eof_action=repeat).
    filters.push(`[${last}][p${n}]overlay=${Math.round(item.cx * scale - bw / 2)}:${Math.round(item.cy * scale - bh / 2)}[o${n}]`);
    last = `o${n}`;
  });
  if (mark) {
    // The Videl mark on a free collage: small, bottom right, above everything.
    const n = items.length + 1, side = Math.min(width, height);
    args.push(...(still ? [] : ["-loop", "1", "-framerate", String(FPS)]), "-i", mark);
    filters.push(`[${n}:v]scale=${even(side * 0.22)}:-1,format=rgba,colorchannelmixer=aa=0.85[mk]`);
    filters.push(`[${last}][mk]overlay=W-w-${Math.round(side * 0.03)}:H-h-${Math.round(side * 0.03)}[om]`);
    last = "om";
  }
  filters.push(still ? `[${last}]null[v]` : `[${last}]format=yuv420p[v]`);

  let sound = [];
  if (!still) {
    if (audio === "mix") sound = items.map((i, k) => (i.isVideo && i.hasAudio ? k + 1 : 0)).filter(Boolean);
    else if (Number.isInteger(audio) && items[audio]?.hasAudio) sound = [audio + 1];
  }
  const soundGraph = sound.length > 1 || (sequence && sound.length > 0);
  if (sequence && sound.length) {
    // Each sound waits for its video's turn; they never overlap, so no normalising.
    for (const n of sound) filters.push(`[${n}:a]adelay=${Math.round(starts[n] * 1000)}:all=1[d${n}]`);
    const ins = sound.map((n) => `[d${n}]`).join("");
    filters.push(sound.length > 1 ? `${ins}amix=inputs=${sound.length}:duration=longest:dropout_transition=0:normalize=0[a]` : `${ins}anull[a]`);
  } else if (sound.length > 1) filters.push(`${sound.map((n) => `[${n}:a]`).join("")}amix=inputs=${sound.length}:duration=longest:dropout_transition=0[a]`);
  args.push("-filter_complex", filters.join(";"), "-map", "[v]");
  if (still) return [...args, "-frames:v", "1", output];
  if (soundGraph) args.push("-map", "[a]");
  else if (sound.length) args.push("-map", `${sound[0]}:a`);
  args.push("-t", duration.toFixed(3), "-r", String(FPS), "-c:v", "libx264", "-preset", "veryfast",
    "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart");
  args.push(...(sound.length ? ["-c:a", "aac", "-b:a", "192k"] : ["-an"]));
  return [...args, output];
}

const isVideoFile = (f) => f.type.startsWith("video/") || /\.(mkv|mov|avi|flv|wmv|m4v)$/i.test(f.name);

/** An upright PNG of a photo (createImageBitmap applies the EXIF turn; FFmpeg
 *  doesn't), at most 2160 px on its longest side. */
async function uprightPng(bitmap) {
  const s = Math.min(1, 2160 / Math.max(bitmap.width, bitmap.height));
  const c = new OffscreenCanvas(Math.round(bitmap.width * s), Math.round(bitmap.height * s));
  c.getContext("2d").drawImage(bitmap, 0, 0, c.width, c.height);
  return c.convertToBlob({ type: "image/png" });
}

// The editor -----------------------------------------------------------------------

/** The interactive canvas. The workspace calls sync() when files change and
 *  setValues() when settings change; snapshot() gives the items for a run. */
function createEditor() {
  let values = {};
  let shape = "9:16";
  let items = [];             // { file, src, sw, sh, isVideo, duration, cx, cy, w, h, angle, zoom, focus }
  let selected = null;
  let cropping = null;
  let layout = null;          // the layout in force until an item is moved by hand
  let playing = false, playStart = 0, raf = 0, playingSequence = false;
  let drag = null;            // { kind: "move" | "resize" | "pan", ... }
  const pointers = new Map(); // touch pinch

  const canvas = h("canvas", { class: "collage-canvas", tabindex: "0", role: "application",
    "aria-label": "Collage canvas. Click an item to select it. Arrow keys move it, plus and minus resize it, Enter chooses which part shows." });
  const ctx = canvas.getContext("2d");
  const layoutBtns = LAYOUTS.map(([id, label]) => h("button", { class: "btn btn-sm", type: "button", onclick: () => applyLayout(id) }, label));
  const playBtn = h("button", { class: "btn btn-sm btn-primary", type: "button", onclick: () => (playing ? pause() : play()) }, "Play");
  const angle = h("input", { type: "range", min: -180, max: 180, step: 1, value: 0, "aria-label": "Angle",
    oninput: (e) => { if (selected) { selected.angle = Number(e.target.value); angleOut.textContent = `${e.target.value}°`; layout = null; draw(); } } });
  const angleOut = h("output", { class: "num" }, "0°");
  const cropBtn = h("button", { class: "btn btn-sm", type: "button", "aria-pressed": "false", onclick: () => setCropping(cropping ? null : selected) }, "Adjust crop");
  const selBar = h("div", { class: "collage-bar collage-sel", hidden: true },
    h("label", { class: "collage-angle" }, "Angle ", angle, angleOut),
    cropBtn,
    h("button", { class: "btn btn-sm", type: "button", onclick: () => { if (selected) { selected.zoom = 1; selected.focus = [0.5, 0.5]; draw(); } } }, "Reset crop"),
    h("button", { class: "btn btn-sm", type: "button", onclick: () => restack(true) }, "Bring to front"),
    h("button", { class: "btn btn-sm", type: "button", onclick: () => restack(false) }, "Send to back"));
  const el = h("div", { class: "collage" },
    h("div", { class: "collage-bar" }, h("span", { class: "collage-label" }, "Layout"), layoutBtns, playBtn),
    h("div", { class: "collage-stage" }, canvas),
    selBar,
    h("p", { class: "preview-note" }, "Drag to move. Pull a corner to resize, or a side to change the shape. Double-click an item to choose which part shows: drag the picture, scroll or pinch to zoom."));

  // Geometry ---------------------------------------------------------------------------
  const size = () => CANVASES[shape];
  const margin = () => size()[0] * 0.06;
  let scale = 1;              // screen pixels per canvas pixel
  const crop = (it) => coverCrop(it.sw, it.sh, it.w, it.h, it.zoom, it.focus);
  const handle = () => 22 / scale;    // handle reach, about 22 screen pixels (44 px targets on touch)

  function resize() {
    const [w, hh] = size(), m = margin();
    const avail = canvas.parentElement?.clientWidth || 600;
    const maxH = Math.min(window.innerHeight * 0.64, 760);
    scale = Math.min(avail / (w + 2 * m), maxH / (hh + 2 * m));
    const dpr = window.devicePixelRatio || 1;
    canvas.style.width = `${Math.round((w + 2 * m) * scale)}px`;
    canvas.style.height = `${Math.round((hh + 2 * m) * scale)}px`;
    canvas.width = Math.round((w + 2 * m) * scale * dpr);
    canvas.height = Math.round((hh + 2 * m) * scale * dpr);
    draw();
  }
  const ro = new ResizeObserver(() => resize());

  /** Canvas coordinates of a pointer event. */
  function at(e) {
    const r = canvas.getBoundingClientRect();
    return [(e.clientX - r.left) / scale - margin(), (e.clientY - r.top) / scale - margin()];
  }
  /** A canvas point in an item's own (unturned, centred) frame. */
  function local(it, [x, y]) {
    const a = (-it.angle * Math.PI) / 180, dx = x - it.cx, dy = y - it.cy;
    return [dx * Math.cos(a) - dy * Math.sin(a), dx * Math.sin(a) + dy * Math.cos(a)];
  }
  function toCanvas(it, [lx, ly]) {
    const a = (it.angle * Math.PI) / 180;
    return [it.cx + lx * Math.cos(a) - ly * Math.sin(a), it.cy + lx * Math.sin(a) + ly * Math.cos(a)];
  }
  const inside = (it, p) => { const [lx, ly] = local(it, p); return Math.abs(lx) <= it.w / 2 && Math.abs(ly) <= it.h / 2; };
  /** Handles: corners first (they win on a small item), then the middle of each side. */
  const HANDLES = [[-1, -1], [1, -1], [-1, 1], [1, 1], [-1, 0], [1, 0], [0, -1], [0, 1]];
  function handleAt(it, p) {
    const [lx, ly] = local(it, p), r = handle();
    return HANDLES.find(([sx, sy]) => Math.abs(lx - (sx * it.w) / 2) <= r && Math.abs(ly - (sy * it.h) / 2) <= r) || null;
  }
  /** The whole picture behind the box, in the item's frame, given its crop. */
  function fullRect(it) {
    const [x, y, cw, ch] = crop(it);
    return [-it.w / 2 - (x * it.w) / cw, -it.h / 2 - (y * it.h) / ch, it.w / cw, it.h / ch];
  }

  // Drawing ------------------------------------------------------------------------------
  function draw() {
    const [W, H] = size(), m = margin(), dpr = window.devicePixelRatio || 1;
    ctx.setTransform(dpr * scale, 0, 0, dpr * scale, dpr * scale * m, dpr * scale * m);
    ctx.clearRect(-m, -m, W + 2 * m, H + 2 * m);
    ctx.fillStyle = values.background || "#000000";
    ctx.fillRect(0, 0, W, H);
    for (const it of items) {
      const [x, y, cw, ch] = crop(it);
      ctx.save();
      ctx.translate(it.cx, it.cy);
      ctx.rotate((it.angle * Math.PI) / 180);
      if (it.ready) ctx.drawImage(it.src, x * it.sw, y * it.sh, cw * it.sw, ch * it.sh, -it.w / 2, -it.h / 2, it.w, it.h);
      else { ctx.fillStyle = "#334155"; ctx.fillRect(-it.w / 2, -it.h / 2, it.w, it.h); }
      ctx.restore();
    }
    // Anything outside the canvas is cut off in the export: dim it.
    ctx.fillStyle = "rgba(110,110,110,.7)";
    ctx.beginPath();
    ctx.rect(-m, -m, W + 2 * m, H + 2 * m);
    ctx.rect(0, 0, W, H);
    ctx.fill("evenodd");
    ctx.strokeStyle = "rgba(128,128,128,.8)";
    ctx.lineWidth = 1 / scale;
    ctx.strokeRect(0, 0, W, H);
    if (!items.length) {
      ctx.fillStyle = "#94A3B8";
      ctx.font = `${Math.round(W * 0.045)}px system-ui, sans-serif`;
      ctx.textAlign = "center";
      ctx.fillText("Add photos or videos", W / 2, H / 2);
    }
    if (selected) drawSelection(selected);
  }

  function drawSelection(it) {
    const r = 6 / scale;
    ctx.save();
    ctx.translate(it.cx, it.cy);
    ctx.rotate((it.angle * Math.PI) / 180);
    if (cropping === it && it.ready) {
      // Crop mode: the rest of the picture shows faintly around the box.
      const [fx, fy, fw, fh] = fullRect(it);
      ctx.save();
      ctx.beginPath();
      ctx.rect(fx, fy, fw, fh);
      ctx.rect(-it.w / 2, -it.h / 2, it.w, it.h);
      ctx.clip("evenodd");
      ctx.globalAlpha = 0.4;
      ctx.drawImage(it.src, fx, fy, fw, fh);
      ctx.restore();
      ctx.setLineDash([6 / scale, 4 / scale]);
      ctx.strokeStyle = ACCENT;
      ctx.lineWidth = 1.5 / scale;
      ctx.strokeRect(fx, fy, fw, fh);
      ctx.setLineDash([]);
      ctx.lineWidth = 3 / scale;
      ctx.strokeRect(-it.w / 2, -it.h / 2, it.w, it.h);
    } else {
      ctx.strokeStyle = ACCENT;
      ctx.lineWidth = 2 / scale;
      ctx.strokeRect(-it.w / 2, -it.h / 2, it.w, it.h);
      ctx.fillStyle = "#fff";
      for (const [sx, sy] of HANDLES) {
        ctx.fillRect((sx * it.w) / 2 - r, (sy * it.h) / 2 - r, 2 * r, 2 * r);
        ctx.strokeRect((sx * it.w) / 2 - r, (sy * it.h) / 2 - r, 2 * r, 2 * r);
      }
    }
    ctx.restore();
  }

  // Items ---------------------------------------------------------------------------------
  async function load(file, probe) {
    const it = { file, isVideo: isVideoFile(file), duration: probe?.duration || 0, zoom: 1, focus: [0.5, 0.5], angle: 0, ready: false };
    if (it.isVideo) {
      const v = h("video", { muted: true, playsinline: true, preload: "auto" });
      v.muted = true;
      v.src = URL.createObjectURL(file);
      await new Promise((res, rej) => { v.onloadeddata = res; v.onerror = () => rej(new Error(`${file.name} can't be played in this browser.`)); });
      v.currentTime = Math.min(1, (v.duration || 0) / 2);
      await new Promise((res) => { v.onseeked = res; setTimeout(res, 1500); });
      Object.assign(it, { src: v, sw: v.videoWidth, sh: v.videoHeight, duration: v.duration || it.duration });
    } else {
      const bmp = await createImageBitmap(file);
      Object.assign(it, { src: bmp, sw: bmp.width, sh: bmp.height });
    }
    it.ready = true;
    return it;
  }

  function placeFree(it) {
    const [W, H] = size();
    const s = Math.min((W * 0.6) / it.sw, (H * 0.6) / it.sh);
    const k = items.length % 6;
    Object.assign(it, { w: it.sw * s, h: it.sh * s, cx: W / 2 + k * 40, cy: H / 2 + k * 40 });
  }

  let syncToken = 0;
  async function sync(files, probes) {
    const token = ++syncToken;
    for (const it of items.filter((i) => !files.includes(i.file))) dispose(it);
    items = items.filter((i) => files.includes(i.file));
    if (selected && !items.includes(selected)) select(null);
    const fresh = files.filter((f) => !items.some((i) => i.file === f));
    const failed = [];
    for (const file of fresh) {
      try {
        const it = await load(file, probes[files.indexOf(file)]);
        if (token !== syncToken && !files.includes(file)) { dispose(it); continue; }
        placeFree(it);
        items.push(it);
      } catch (err) { failed.push(err.message); }
    }
    stop();
    if (layout) applyLayout(layout);
    draw();
    return failed;
  }

  function dispose(it) {
    if (it.isVideo) { it.src.pause(); URL.revokeObjectURL(it.src.src); it.src.removeAttribute("src"); it.src.load(); }
    else it.src.close?.();
  }

  function applyLayout(id) {
    const [W, H] = size();
    layoutCells(id, W, H, Number(values.gap ?? 12)).forEach(([x, y, w, hh], i) => {
      const it = items[i];
      if (it) Object.assign(it, { angle: 0, w, h: hh, cx: x + w / 2, cy: y + hh / 2 });
    });
    layout = id;
    for (const [n, [lid]] of LAYOUTS.entries()) layoutBtns[n].setAttribute("aria-pressed", String(lid === id));
    refreshSel();
    draw();
  }
  function manual() {
    layout = null;
    for (const b of layoutBtns) b.setAttribute("aria-pressed", "false");
  }

  function select(it) {
    if (cropping && cropping !== it) setCropping(null);
    selected = it;
    refreshSel();
    draw();
  }
  function refreshSel() {
    selBar.hidden = !selected;
    if (selected) {
      const a = Math.round((((selected.angle + 180) % 360) + 360) % 360 - 180);
      angle.value = a;
      angleOut.textContent = `${a}°`;
    }
  }
  function setCropping(it) {
    cropping = it;
    if (it && selected !== it) { selected = it; refreshSel(); }
    cropBtn.setAttribute("aria-pressed", String(!!it));
    canvas.focus({ preventScroll: true });
    draw();
  }
  function restack(front) {
    if (!selected || items.length < 2) return;
    items = items.filter((i) => i !== selected);
    if (front) items.push(selected); else items.unshift(selected);
    draw();
  }

  function snap(it, cx, cy) {
    const [W, H] = size(), t = W * 0.012;
    // Half the turned box's width and height.
    const a = (it.angle * Math.PI) / 180;
    const hw = (Math.abs(it.w * Math.cos(a)) + Math.abs(it.h * Math.sin(a))) / 2;
    const hh = (Math.abs(it.w * Math.sin(a)) + Math.abs(it.h * Math.cos(a))) / 2;
    for (const [target, off] of [[W / 2, 0], [0, hw], [W, -hw]]) if (Math.abs(cx - off - target) < t) { cx = target + off; break; }
    for (const [target, off] of [[H / 2, 0], [0, hh], [H, -hh]]) if (Math.abs(cy - off - target) < t) { cy = target + off; break; }
    return [cx, cy];
  }

  function panCrop(it, dx, dy) {
    const [x, y, cw, ch] = crop(it);
    const f = [x + cw / 2 - (dx * cw) / it.w, y + ch / 2 - (dy * ch) / it.h];
    const [nx, ny, nw, nh] = coverCrop(it.sw, it.sh, it.w, it.h, it.zoom, f);
    it.focus = [nx + nw / 2, ny + nh / 2];   // stored clamped, so dragging back responds at once
  }
  function zoomCrop(it, factor) {
    const [x, y, cw, ch] = crop(it);
    it.focus = [x + cw / 2, y + ch / 2];
    it.zoom = Math.min(Math.max(it.zoom * factor, 1), 8);
  }
  /** Resize from a handle: corners keep the shape, sides stretch one way; the
   *  opposite corner or side stays put. */
  function resizeTo(d, p) {
    const it = d.item, [lx, ly] = local(d.start, p);
    const [sx, sy] = d.handle, ax = (-sx * d.start.w) / 2, ay = (-sy * d.start.h) / 2;
    let w = d.start.w, hh = d.start.h;
    if (sx && sy) {
      const s = Math.max(Math.abs(lx - ax) / w, Math.abs(ly - ay) / hh, 40 / Math.min(w, hh));
      w *= s; hh *= s;
    } else {
      if (sx) w = Math.max(Math.abs(lx - ax), 40);
      if (sy) hh = Math.max(Math.abs(ly - ay), 40);
    }
    const [cx, cy] = toCanvas(d.start, [ax + (sx * w) / 2, ay + (sy * hh) / 2]);
    Object.assign(it, { w, h: hh, cx, cy });
  }

  // Pointer, wheel and keys ------------------------------------------------------------------
  canvas.addEventListener("pointerdown", (e) => {
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, at(e));
    if (pointers.size === 2 && selected) {   // pinch: resize (or zoom the picture in crop mode)
      const [a, b] = [...pointers.values()];
      drag = { kind: "pinch", item: selected, dist: Math.hypot(a[0] - b[0], a[1] - b[1]), w: selected.w, h: selected.h, zoom: selected.zoom };
      return;
    }
    const p = at(e);
    if (cropping) {
      const [lx, ly] = local(cropping, p), [fx, fy, fw, fh] = fullRect(cropping);
      if (lx >= fx && lx <= fx + fw && ly >= fy && ly <= fy + fh) { drag = { kind: "pan", item: cropping, last: [lx, ly] }; return; }
      setCropping(null);
    }
    const hd = selected && handleAt(selected, p);
    if (hd) { drag = { kind: "resize", item: selected, handle: hd, start: { ...selected } }; return; }
    const hit = [...items].reverse().find((it) => inside(it, p)) || null;
    select(hit);
    if (hit) drag = { kind: "move", item: hit, off: [hit.cx - p[0], hit.cy - p[1]] };
  });
  canvas.addEventListener("pointermove", (e) => {
    if (pointers.has(e.pointerId)) pointers.set(e.pointerId, at(e));
    const p = at(e);
    if (!drag) {
      const hd = selected && !cropping && handleAt(selected, p);
      canvas.style.cursor = hd ? (hd[0] && hd[1] ? "nwse-resize" : hd[0] ? "ew-resize" : "ns-resize")
        : cropping ? "grab" : items.some((it) => inside(it, p)) ? "move" : "default";
      return;
    }
    const it = drag.item;
    if (drag.kind === "pinch" && pointers.size === 2) {
      const [a, b] = [...pointers.values()];
      const k = Math.hypot(a[0] - b[0], a[1] - b[1]) / (drag.dist || 1);
      if (cropping === it) { it.zoom = Math.min(Math.max(drag.zoom * k, 1), 8); }
      else { const s = Math.max(k, 40 / Math.min(drag.w, drag.h)); it.w = drag.w * s; it.h = drag.h * s; manual(); }
    } else if (drag.kind === "move") {
      [it.cx, it.cy] = snap(it, p[0] + drag.off[0], p[1] + drag.off[1]);
      manual();
    } else if (drag.kind === "resize") {
      resizeTo(drag, p);
      manual();
    } else if (drag.kind === "pan") {
      const l = local(it, p);
      panCrop(it, l[0] - drag.last[0], l[1] - drag.last[1]);
      drag.last = l;
    }
    draw();
  });
  const end = (e) => { pointers.delete(e.pointerId); if (!pointers.size || drag?.kind === "pinch") drag = null; };
  canvas.addEventListener("pointerup", end);
  canvas.addEventListener("pointercancel", end);
  canvas.addEventListener("dblclick", (e) => {
    const hit = [...items].reverse().find((it) => inside(it, at(e)));
    setCropping(cropping ? null : hit || null);
  });
  canvas.addEventListener("wheel", (e) => {
    if (!cropping) return;            // otherwise the page scrolls as usual
    e.preventDefault();
    zoomCrop(cropping, 1.15 ** (-e.deltaY / 100));
    draw();
  }, { passive: false });
  canvas.addEventListener("keydown", (e) => {
    const it = cropping || selected;
    if (!it) return;
    const step = e.shiftKey ? 50 : 10;
    const moves = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] };
    if (moves[e.key]) {
      if (cropping) panCrop(it, ...moves[e.key]);
      else { it.cx += moves[e.key][0]; it.cy += moves[e.key][1]; manual(); }
    } else if (e.key === "+" || e.key === "=" || e.key === "-") {
      const f = e.key === "-" ? 1 / 1.1 : 1.1;
      if (cropping) zoomCrop(it, f);
      else { it.w *= f; it.h *= f; manual(); }
    } else if (e.key === "Enter") setCropping(cropping ? null : it);
    else if (e.key === "Escape" && cropping) setCropping(null);
    else return;
    e.preventDefault();
    draw();
  });

  // Preview playback: every video plays in its box, as the export will: all start
  // together (shorter ones loop or hold their last frame) or one after another,
  // and only the chosen sound plays.
  const videos = () => items.filter((i) => i.isVideo);
  const sequence = () => values.order === "sequence";
  const length = () => (values.length === "longest" || !values.length
    ? (sequence() ? videos().reduce((a, v) => a + v.duration, 0) : Math.max(0, ...videos().map((v) => v.duration))) || 5
    : Number(values.length));
  const started = new Set();
  function startDue() {   // each video starts when its turn comes, once per round
    const now = (performance.now() - playStart) / 1000;
    let start = 0;
    for (const it of videos()) {
      if (start <= now && !started.has(it)) { started.add(it); it.src.play().catch(() => {}); }
      if (sequence()) start += it.duration;
    }
  }
  function restart() {
    started.clear();
    playStart = performance.now();
    for (const it of videos()) { it.src.pause(); it.src.currentTime = 0; }
    startDue();
  }
  function soundOf(it) {
    if (values.sound === "mix") return true;
    if (values.sound === "first") return it === videos()[0];
    return false;
  }
  function play() {
    if (!videos().length) return;
    for (const it of videos()) {
      it.src.loop = values.loop === "yes" && !sequence();
      it.src.muted = !soundOf(it);
    }
    playing = true;
    playBtn.textContent = "Pause";
    restart();
    const tick = () => {
      if (!playing) return;
      if ((performance.now() - playStart) / 1000 >= length()) restart();
      else startDue();
      draw();
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
  }
  function pause() {
    playing = false;
    cancelAnimationFrame(raf);
    for (const it of videos()) it.src.pause();
    playBtn.textContent = "Play";
  }
  function stop() {
    pause();
    playBtn.hidden = !videos().length;
  }

  return {
    el,
    sync,
    mount() { ro.observe(el); resize(); },
    setValues(v) {
      values = v;
      if (v.shape && v.shape !== shape) {
        const [ow, oh] = size();
        shape = v.shape;
        const [nw, nh] = size();
        if (!layout) for (const it of items) { it.cx *= nw / ow; it.cy *= nh / oh; }
        resize();
      }
      if (layout) applyLayout(layout);
      if (playing && (v.order === "sequence") !== playingSequence) pause();   // the turns changed: start again with Play
      if (playing) for (const it of videos()) { it.src.loop = values.loop === "yes" && !sequence(); it.src.muted = !soundOf(it); }
      playingSequence = v.order === "sequence";
      draw();
    },
    snapshot: () => items.map((it) => ({ ...it, crop: crop(it) })),
    layout: () => layout,
    canvas: () => size(),
    destroy() { stop(); ro.disconnect(); for (const it of items) dispose(it); items = []; },
  };
}

export const collageTool = {
  id: "collage",
  group: "video",
  icon: "collage",
  name: "Collage",
  blurb: "Put photos and videos together on one canvas, for Instagram posts, Reels or YouTube.",
  accept: "image/*,video/*,.mkv,.mov,.avi,.m4v",
  preview: "collage",
  editor: createEditor,
  action: "Make collage",
  multiple: true,
  fields: [
    { key: "shape", type: "select", label: "Canvas", value: "9:16",
      options: [["9:16", "9:16  Instagram Reels and Stories, TikTok"], ["1:1", "1:1  Instagram square post"],
        ["4:5", "4:5  Instagram portrait post"], ["3:4", "3:4  Instagram post (profile grid)"],
        ["1.91:1", "1.91:1  Instagram landscape post"], ["16:9", "16:9  YouTube"]] },
    { key: "background", type: "color", label: "Background", value: "#000000" },
    { key: "gap", type: "range", label: "Gap between cells", value: 12, min: 0, max: 120, step: 1, unit: "px" },
    { key: "length", type: "seg", label: "Length", value: "longest",
      options: [["longest", "As long as the videos"]], custom: { value: "10", min: 1, max: 300, unit: "s" },
      hint: "Photos only? The collage is saved as a PNG image instead." },
    { key: "order", type: "seg", label: "Videos", value: "together", options: [["together", "Play together"], ["sequence", "One after another"]],
      hint: "One after another: each video plays once in its turn, with its own sound." },
    { key: "loop", type: "seg", label: "Shorter videos", value: "yes", options: [["yes", "Loop"], ["no", "Hold the last frame"]] },
    { key: "sound", type: "seg", label: "Sound", value: "mix", options: [["mix", "All videos"], ["first", "First video only"], ["none", "No sound"]] },
    { key: "quality", type: "seg", label: "Quality", value: "720", options: [["720", "720p"], ["1080", "1080p (Pro)"]],
      hint: "Free collages are 720p with up to 4 photos and videos, and carry a small Videl mark in the corner. Videl Pro adds 1080p, any number of items and the 3 × 3 layout, without the mark." },
  ],
  /** Pro-only settings, checked before the job is counted. */
  async proCheck({ values, files, editor }) {
    const wants = values.quality === "1080" ? "1080p collages are part of Videl Pro. Choose 720p, or get Pro."
      : editor?.layout() === "3x3" ? "The 3 × 3 layout is part of Videl Pro. Pick another layout, or get Pro."
      : files.length > FREE_ITEMS ? `A free collage takes up to ${FREE_ITEMS} photos and videos. Remove some, or get Pro for any number.`
      : null;
    if (!wants || (await isPro())) return true;
    limitSheet(wants);
    return false;
  },
  async run({ values, meta, progress, status }) {
    const items = meta.collage;
    if (!items?.length) throw new Error("Add at least one photo or video first.");
    const still = !items.some((i) => i.isVideo);
    const inputs = [];
    const jobs = [];
    for (const [k, it] of items.entries()) {
      const name = it.isVideo ? `v${k}.${(it.file.name.split(".").pop() || "mp4").toLowerCase()}` : `p${k}.png`;
      inputs.push({ name, file: it.isVideo ? it.file : await uprightPng(it.src) });
      jobs.push({ ...it, name });
    }
    const output = still ? "collage.png" : "collage.mp4";
    // Free collages carry the Videl mark (web/assets/collage-mark.png).
    const extraFiles = [];
    if (!(await isPro())) {
      const res = await fetch(new URL("../../assets/collage-mark.png", import.meta.url));
      if (res.ok) extraFiles.push({ name: "mark.png", data: new Uint8Array(await res.arrayBuffer()) });
    }
    const opts = {
      scale: values.quality === "1080" ? 1 : 2 / 3,
      duration: values.length === "longest" ? null : Number(values.length),
      loop: values.loop === "yes",
      sequence: values.order === "sequence",
    };
    const blob = await runFFmpeg({
      inputs, extraFiles,
      // Which videos have sound comes from FFmpeg's own reading of the inputs.
      args: (probe) => {
        for (const [k, j] of jobs.entries()) j.hasAudio = j.isVideo && new RegExp(`Stream #${k}:\\d+.*: Audio:`).test(probe);
        const firstWithSound = jobs.findIndex((j) => j.hasAudio);
        const audio = values.sound === "mix" ? "mix" : values.sound === "first" && firstWithSound >= 0 ? firstWithSound : "none";
        return buildArgs(jobs, meta.canvas, values.background, output, { ...opts, audio, mark: extraFiles.length ? "mark.png" : null });
      },
      output, type: still ? "image/png" : "video/mp4",
      duration: still ? 0 : opts.duration ?? ((opts.sequence ? jobs.reduce((a, j) => a + (j.isVideo ? j.duration : 0), 0)
        : Math.max(0, ...jobs.filter((j) => j.isVideo).map((j) => j.duration))) || 5),
      onProgress: progress, onStatus: status,
    });
    const d = new Date(), two = (n) => String(n).padStart(2, "0");   // local time, as the desktop names it
    const stamp = `${d.getFullYear()}${two(d.getMonth() + 1)}${two(d.getDate())}_${two(d.getHours())}${two(d.getMinutes())}${two(d.getSeconds())}`;
    return [{ blob, name: `collage_${stamp}.${still ? "png" : "mp4"}` }];
  },
};
