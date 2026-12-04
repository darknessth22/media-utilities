// Collage: photos and videos placed freely on a solid background, rendered in one
// ffmpeg pass. A port of the desktop core/collage.py; keep the two in step.
//
// Coordinates are canvas pixels at the 1080p size (collageCanvases); a 720p
// export scales everything by 2/3. Each item is a box centred on (cx, cy),
// w x h, turned `angle` degrees clockwise, showing the `crop` part of its
// source (fractions x, y, w, h). The list order is the layer order: the last
// item is on top.
import 'dart:math' as math;

/// (x, y, w, h)
typedef Box = (double, double, double, double);

class CollageCanvas {
  const CollageCanvas(this.width, this.height, this.label);
  final int width;
  final int height;
  final String label;
}

const collageCanvases = <String, CollageCanvas>{ // Instagram's sizes, plus YouTube's
  '9:16': CollageCanvas(1080, 1920, 'Instagram Reels and Stories, TikTok'),
  '1:1': CollageCanvas(1080, 1080, 'Instagram square post'),
  '4:5': CollageCanvas(1080, 1350, 'Instagram portrait post'),
  '3:4': CollageCanvas(1080, 1440, 'Instagram post (profile grid)'),
  '1.91:1': CollageCanvas(1080, 566, 'Instagram landscape post'),
  '16:9': CollageCanvas(1920, 1080, 'YouTube'),
};

const collageFps = 30;

/// Cells (x, y, w, h) of a fixed layout, with `gap` pixels around and between.
List<Box> layoutCells(String layout, int width, int height, num gap) {
  final g = gap.toDouble();
  List<Box> grid(int cols, int rows) {
    final cw = (width - g * (cols + 1)) / cols;
    final ch = (height - g * (rows + 1)) / rows;
    return [
      for (var r = 0; r < rows; r++)
        for (var c = 0; c < cols; c++) (g + c * (cw + g), g + r * (ch + g), cw, ch),
    ];
  }

  switch (layout) {
    case '2h':
      return grid(2, 1);
    case '2v':
      return grid(1, 2);
    case '2x2':
      return grid(2, 2);
    case '3x3':
      return grid(3, 3);
    case '1+2': // one big on top, two small below
      final topH = (height - g * 3) * 0.6;
      final smallH = height - g * 3 - topH;
      return [
        (g, g, width - 2 * g, topH),
        for (final (x, _, w, _) in grid(2, 1)) (x, g * 2 + topH, w, smallH),
      ];
  }
  return [];
}

/// The part of a srcW x srcH source that fills a boxW x boxH box: the largest
/// one, `zoom` times smaller, centred on `focus` (fractions of the source) as
/// far as the source edges allow.
Box coverCrop(double srcW, double srcH, double boxW, double boxH,
    {double zoom = 1.0, (double, double) focus = (0.5, 0.5)}) {
  final src = srcW / srcH, box = boxW / boxH;
  var (w, h) = src > box ? (box / src, 1.0) : (1.0, src / box); // wider source: trim the sides
  final z = math.max(zoom, 1.0);
  w /= z;
  h /= z;
  final x = math.min(math.max(focus.$1 - w / 2, 0.0), 1.0 - w);
  final y = math.min(math.max(focus.$2 - h / 2, 0.0), 1.0 - h);
  return (x, y, w, h);
}

class CollageItem {
  CollageItem({
    required this.path,
    String? source,
    required this.srcW,
    required this.srcH,
    this.isVideo = false,
    this.duration = 0,
    this.hasAudio = false,
    this.cx = 0,
    this.cy = 0,
    this.w = 100,
    this.h = 100,
    this.angle = 0,
  }) : source = source ?? path;

  /// The file shown and rendered (an upright copy for a photo with an EXIF turn).
  final String path;
  /// The file the user picked.
  final String source;
  final double srcW, srcH; // upright size
  final bool isVideo;
  final double duration; // seconds
  final bool hasAudio;
  double cx, cy, w, h, angle;
  double zoom = 1.0; // how far into the picture the box looks (crop mode)
  (double, double) focus = (0.5, 0.5); // the picture point the box is centred on

  /// The part of the picture the box shows; it always fills the box. Derived,
  /// never stored, so layouts and reshapes keep the chosen part.
  Box get crop => coverCrop(srcW, srcH, w, h, zoom: zoom, focus: focus);

  /// Slide the picture by dx, dy box pixels inside its box.
  void panCrop(double dx, double dy) {
    final (x, y, cw, ch) = crop;
    final f = (x + cw / 2 - dx * cw / w, y + ch / 2 - dy * ch / h);
    final (nx, ny, nw, nh) = coverCrop(srcW, srcH, w, h, zoom: zoom, focus: f);
    focus = (nx + nw / 2, ny + nh / 2); // stored clamped, so dragging back responds at once
  }

  void zoomCrop(double factor) {
    final (x, y, cw, ch) = crop;
    focus = (x + cw / 2, y + ch / 2);
    zoom = (zoom * factor).clamp(1.0, 8.0);
  }

  void resetCrop() {
    zoom = 1.0;
    focus = (0.5, 0.5);
  }
}

// Python's round() rounds halves to even; match it so the graph is the desktop's.
int _pyRound(double v) {
  final f = v.floor();
  final d = v - f;
  if (d > 0.5) return f + 1;
  if (d < 0.5) return f;
  return f.isEven ? f : f + 1;
}

int _even(double v) => math.max(2, _pyRound(v / 2) * 2);

/// The ffmpeg arguments (without the program name) for the collage. An image
/// `dest` (.png/.jpg) renders one frame; anything else is an MP4 of `duration`
/// seconds (default: the longest video). `audio`: 'none', 'mix' (every video
/// with sound) or an item index. `mark`: an image put small in the bottom-right
/// corner, above everything (the Videl mark on a free collage).
List<String> buildCollageArgs(
  List<CollageItem> items,
  CollageCanvas canvas,
  String background,
  String dest, {
  double scale = 1.0,
  double? duration,
  bool loop = false,
  Object audio = 'none',
  String? mark,
  bool sequence = false,
}) {
  final lower = dest.toLowerCase();
  final still = lower.endsWith('.png') || lower.endsWith('.jpg') || lower.endsWith('.jpeg');
  final width = _even(canvas.width * scale), height = _even(canvas.height * scale);
  // sequence: the videos play one after another in list order, each on its
  // first frame until its turn and its last frame after, with its sound in its turn.
  final starts = <int, double>{};
  var total = 0.0;
  for (var n = 1; n <= items.length; n++) {
    if (items[n - 1].isVideo) {
      starts[n] = sequence ? total : 0.0;
      total += items[n - 1].duration;
    }
  }
  if (duration == null) {
    final longest = items.where((i) => i.isVideo).map((i) => i.duration).fold(0.0, math.max);
    final length = sequence ? total : longest;
    duration = length > 0 ? length : 5.0;
  }
  final bg = background.startsWith('#') ? background.substring(1) : background;

  final args = <String>['-y', '-f', 'lavfi', '-i', 'color=c=0x$bg:s=${width}x$height:r=$collageFps'];
  final filters = <String>[];
  var last = '0:v';
  for (var n = 1; n <= items.length; n++) {
    final item = items[n - 1];
    if (item.isVideo) {
      args.addAll([if (loop && !sequence) ...['-stream_loop', '-1'], '-i', item.path]);
    } else {
      args.addAll([if (!still) ...['-loop', '1', '-framerate', '$collageFps'], '-i', item.path]);
    }
    final w = _even(item.w * scale), h = _even(item.h * scale);
    final start = starts[n] ?? 0.0;
    final chain = <String>[if (start > 0) 'tpad=start_duration=${start.toStringAsFixed(3)}:start_mode=clone'];
    final (x, y, cw, ch) = item.crop;
    if ((x, y, cw, ch) != (0.0, 0.0, 1.0, 1.0)) {
      String f(double v) => v.toStringAsFixed(6);
      chain.add('crop=iw*${f(cw)}:ih*${f(ch)}:iw*${f(x)}:ih*${f(y)}');
    }
    chain.addAll(['scale=$w:$h', 'setsar=1']);
    var bw = w, bh = h;
    if (item.angle % 360 != 0) {
      final rad = item.angle * math.pi / 180;
      bw = _even((w * math.cos(rad)).abs() + (h * math.sin(rad)).abs());
      bh = _even((w * math.sin(rad)).abs() + (h * math.cos(rad)).abs());
      chain.addAll(['format=rgba', 'rotate=${rad.toStringAsFixed(6)}:c=none:ow=$bw:oh=$bh']);
    }
    filters.add('[$n:v]${chain.join(',')}[p$n]');
    final ox = _pyRound(item.cx * scale - bw / 2);
    final oy = _pyRound(item.cy * scale - bh / 2);
    // A video that ends keeps its last frame (overlay's eof_action=repeat).
    filters.add('[$last][p$n]overlay=$ox:$oy[o$n]');
    last = 'o$n';
  }
  if (mark != null) {
    // The Videl mark on a free collage: small, bottom right, above everything.
    final n = items.length + 1;
    args.addAll([if (!still) ...['-loop', '1', '-framerate', '$collageFps'], '-i', mark]);
    final side = math.min(width, height);
    final mw = _even(side * 0.22), margin = _pyRound(side * 0.03);
    filters.add('[$n:v]scale=$mw:-1,format=rgba,colorchannelmixer=aa=0.85[mk]');
    filters.add('[$last][mk]overlay=W-w-$margin:H-h-$margin[om]');
    last = 'om';
  }
  filters.add(still ? '[$last]null[v]' : '[$last]format=yuv420p[v]');

  var sound = <int>[];
  if (!still) {
    if (audio == 'mix') {
      sound = [
        for (var n = 1; n <= items.length; n++)
          if (items[n - 1].isVideo && items[n - 1].hasAudio) n,
      ];
    } else if (audio is int && audio >= 0 && audio < items.length && items[audio].hasAudio) {
      sound = [audio + 1];
    }
  }
  final soundGraph = sound.length > 1 || (sequence && sound.isNotEmpty);
  if (sequence && sound.isNotEmpty) {
    // Each sound waits for its video's turn; they never overlap, so no normalising.
    for (final n in sound) {
      filters.add('[$n:a]adelay=${(starts[n]! * 1000).round()}:all=1[d$n]');
    }
    final ins = sound.map((n) => '[d$n]').join();
    filters.add(sound.length > 1
        ? '${ins}amix=inputs=${sound.length}:duration=longest:dropout_transition=0:normalize=0[a]'
        : '${ins}anull[a]');
  } else if (sound.length > 1) {
    final ins = sound.map((n) => '[$n:a]').join();
    filters.add('${ins}amix=inputs=${sound.length}:duration=longest:dropout_transition=0[a]');
  }

  args.addAll(['-filter_complex', filters.join(';'), '-map', '[v]']);
  if (still) {
    return [...args, '-frames:v', '1', if (!lower.endsWith('.png')) ...['-q:v', '2'], dest];
  }
  if (soundGraph) {
    args.addAll(['-map', '[a]']);
  } else if (sound.isNotEmpty) {
    args.addAll(['-map', '${sound.first}:a']);
  }
  args.addAll(['-t', duration.toStringAsFixed(3), '-r', '$collageFps', '-c:v', 'libx264',
      '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', '-movflags', '+faststart']);
  args.addAll(sound.isNotEmpty ? ['-c:a', 'aac', '-b:a', '192k'] : ['-an']);
  return [...args, dest];
}
