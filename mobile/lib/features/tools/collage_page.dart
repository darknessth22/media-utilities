import 'dart:async';
import 'dart:io';
import 'dart:math' as math;

import 'package:ffmpeg_kit_flutter_new/ffprobe_kit.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart' show rootBundle;
import 'package:flutter_colorpicker/flutter_colorpicker.dart';
import 'package:image/image.dart' as img;
import 'package:path/path.dart' as p;
import 'package:permission_handler/permission_handler.dart';
import 'package:video_player/video_player.dart';
import 'package:videl_pro_mobile/videl_pro_mobile.dart';

import '../../core/native_bridges/ffmpeg_runner.dart';
import '../../core/native_bridges/python_runner.dart';
import '../../core/recent_jobs.dart';
import '../../core/theme/videl_theme.dart';
import '../../shared/widgets/file_batch.dart';
import '../../shared/widgets/pro_prompt.dart';
import 'collage.dart';

const _imageExts = {'.jpg', '.jpeg', '.png', '.webp', '.bmp'};
const _layouts = [
  ('2h', 'Side by side'),
  ('2v', 'Stacked'),
  ('2x2', '2 x 2'),
  ('3x3', '3 x 3'),
  ('1+2', '1 big + 2 small'),
];
const _handleReach = 22.0; // screen px: a 44 px touch target around each handle

/// A photo turned the way its EXIF says (ffmpeg ignores the tag): the path
/// itself, or an upright PNG copy. Runs in an isolate (compute).
Future<(String, double, double)> _uprightPhoto(String path) async {
  final bytes = await File(path).readAsBytes();
  final turn = img.decodeJpgExif(bytes)?.imageIfd.orientation ?? 1;
  if (turn == 1) {
    final info = img.findDecoderForData(bytes)?.startDecode(bytes);
    if (info == null) throw Exception('not a picture');
    return (path, info.width.toDouble(), info.height.toDouble());
  }
  final decoded = img.decodeImage(bytes);
  if (decoded == null) throw Exception('not a picture');
  final up = img.bakeOrientation(decoded);
  final out = p.join(Directory.systemTemp.path,
      'videl_collage_${DateTime.now().microsecondsSinceEpoch}.png');
  await File(out).writeAsBytes(img.encodePng(up, level: 1));
  return (out, up.width.toDouble(), up.height.toDouble());
}

/// Rotate `v` by `deg` degrees clockwise (screen axes, y down).
Offset _rot(Offset v, double deg) {
  final r = deg * math.pi / 180, c = math.cos(r), s = math.sin(r);
  return Offset(v.dx * c - v.dy * s, v.dx * s + v.dy * c);
}

class _Drag {
  _Drag(this.mode, this.item, this.focal0, {this.sx = 0, this.sy = 0})
      : cx0 = item.cx,
        cy0 = item.cy,
        w0 = item.w,
        h0 = item.h,
        a0 = item.angle,
        lastFocal = focal0;
  final String mode; // move, pinch, resize, crop
  final CollageItem item;
  final Offset focal0;
  final int sx, sy; // the grabbed handle (resize)
  final double cx0, cy0, w0, h0, a0;
  Offset lastFocal;
  double lastScale = 1;
}

class CollagePage extends StatefulWidget {
  const CollagePage({super.key});
  @override
  State<CollagePage> createState() => _CollagePageState();
}

class _CollagePageState extends State<CollagePage> {
  final _items = <CollageItem>[]; // layer order: last on top
  final _players = <CollageItem, VideoPlayerController>{};
  final _temps = <String>[];
  CollageItem? _sel;
  bool _cropping = false;
  String _shape = '9:16';
  Color _bg = Colors.black;
  String? _layout;
  double _gap = 12;
  // Export
  bool _longest = true;
  double _seconds = 10;
  bool _loop = false;
  bool _sequence = false; // the videos play one after another instead of together
  final _started = <CollageItem>{}; // videos the preview has started since the last restart
  Object _sound = 'none'; // 'none', 'mix' or a CollageItem
  bool _soundChosen = false;
  bool _hd = false; // 1080p is Pro
  // Preview
  bool _playing = false;
  Timer? _tick;
  final _clock = Stopwatch();
  // Run
  bool _loading = false, _busy = false;
  double _pct = 0;
  String _status = 'Add photos and videos to begin';
  // View: the canvas's top-left on screen and screen px per canvas px.
  Offset _o = Offset.zero;
  double _s = 1;
  // The view: the size that fits the screen (_fit), zoomed and moved by the user.
  double _fit = 1, _zoom = 1;
  Offset _pan = Offset.zero;
  Size _viewSize = Size.zero;
  ({Offset focal0, double zoom0, Offset o0, double s0})? _viewDrag;
  bool _full = false; // the canvas takes the screen; the settings tabs are hidden
  _Drag? _drag;
  Offset? _doubleTapAt;

  CollageCanvas get _canvas => collageCanvases[_shape]!;
  bool get _hasVideo => _items.any((i) => i.isVideo);

  @override
  void dispose() {
    _tick?.cancel();
    for (final c in _players.values) {
      c.dispose();
    }
    for (final t in _temps) {
      File(t).delete().ignore();
    }
    super.dispose();
  }

  // ── Items ─────────────────────────────────────────────────────────────────

  Future<void> _pick() async {
    final r = await FilePicker.platform.pickFiles(type: FileType.media, allowMultiple: true);
    if (r == null || !mounted) return;
    _stopPreview();
    setState(() {
      _loading = true;
      _status = 'Opening...';
    });
    final failed = <String>[];
    for (final f in r.files) {
      if (f.path == null) continue;
      CollageItem? it;
      try {
        it = await _load(f.path!);
      } catch (_) {}
      if (!mounted) return;
      if (it == null) {
        failed.add(f.name);
        continue;
      }
      _placeFree(it);
      _items.add(it);
    }
    if (_layout != null) _applyLayout(_layout!);
    _refreshSound();
    setState(() {
      _loading = false;
      _status = failed.isEmpty
          ? '${_items.length} item${_items.length == 1 ? '' : 's'}'
          : 'Could not open: ${failed.join(', ')}';
    });
  }

  Future<CollageItem?> _load(String path) async {
    if (_imageExts.contains(p.extension(path).toLowerCase())) {
      final (file, w, h) = await compute(_uprightPhoto, path);
      if (file != path) _temps.add(file);
      return CollageItem(path: file, source: path, srcW: w, srcH: h);
    }
    // mixWithOthers: without it each player takes Android's audio focus on
    // play, which pauses the one before, so only one video ever plays.
    final c = VideoPlayerController.file(File(path),
        videoPlayerOptions: VideoPlayerOptions(mixWithOthers: true));
    try {
      await c.initialize();
      await c.seekTo(Duration.zero); // show the first frame
    } catch (_) {
      await c.dispose();
      return null;
    }
    final v = c.value;
    final turned = v.rotationCorrection % 180 == 90;
    final probe = await FFprobeKit.getMediaInformation(path);
    final hasAudio = probe.getMediaInformation()?.getStreams().any((s) => s.getType() == 'audio') ?? false;
    final it = CollageItem(
      path: path,
      srcW: turned ? v.size.height : v.size.width,
      srcH: turned ? v.size.width : v.size.height,
      isVideo: true,
      duration: v.duration.inMilliseconds / 1000,
      hasAudio: hasAudio,
    );
    _players[it] = c;
    return it;
  }

  void _placeFree(CollageItem it) {
    final cv = _canvas;
    final s = math.min(cv.width * 0.6 / it.srcW, cv.height * 0.6 / it.srcH);
    final k = _items.length % 6;
    it
      ..w = it.srcW * s
      ..h = it.srcH * s
      ..cx = cv.width / 2 + k * 40
      ..cy = cv.height / 2 + k * 40;
  }

  void _applyLayout(String id) {
    final cv = _canvas;
    final cells = layoutCells(id, cv.width, cv.height, _gap);
    for (var n = 0; n < math.min(cells.length, _items.length); n++) {
      final (x, y, w, h) = cells[n];
      _items[n] // the box fills its cell; its crop follows (CollageItem.crop)
        ..angle = 0
        ..w = w
        ..h = h
        ..cx = x + w / 2
        ..cy = y + h / 2;
    }
    _layout = id;
  }

  void _setShape(String shape) {
    final old = _canvas;
    _shape = shape;
    final cv = _canvas;
    if (_layout != null) {
      _applyLayout(_layout!);
    } else {
      for (final it in _items) {
        it
          ..cx = it.cx * cv.width / old.width
          ..cy = it.cy * cv.height / old.height;
      }
    }
  }

  void _remove(CollageItem it) {
    _stopPreview();
    _items.remove(it);
    _players.remove(it)?.dispose();
    if (_sel == it) {
      _sel = null;
      _cropping = false;
    }
    _refreshSound();
  }

  void _move(int from, int to) {
    _stopPreview();
    final order = moved(_items, from, to);
    _items
      ..clear()
      ..addAll(order);
    if (_layout != null) _applyLayout(_layout!);
  }

  /// Another file in the same box and place in the order.
  Future<void> _replace(int i) async {
    final path = await pickOne(FileType.media);
    if (path == null || !mounted) return;
    _stopPreview();
    setState(() => _loading = true);
    CollageItem? it;
    try {
      it = await _load(path);
    } catch (_) {}
    if (!mounted) return;
    final old = i < _items.length ? _items[i] : null;
    if (it != null && old != null) {
      it
        ..cx = old.cx
        ..cy = old.cy
        ..w = old.w
        ..h = old.h
        ..angle = old.angle;
      _items[i] = it;
      _players.remove(old)?.dispose();
      if (_sel == old) _sel = it;
      if (_sound == old) _sound = it;
      _refreshSound();
    } else if (it != null) {
      _players.remove(it)?.dispose(); // the item went away meanwhile
    }
    setState(() {
      _loading = false;
      if (it == null) _status = 'Could not open: ${p.basename(path)}';
    });
  }

  void _clear() {
    for (final it in List.of(_items)) {
      _remove(it);
    }
    _layout = null;
    _status = 'Add photos and videos to begin';
  }

  void _restack(bool front) {
    final it = _sel;
    if (it == null) return;
    _items.remove(it);
    front ? _items.add(it) : _items.insert(0, it);
  }

  /// A new collage takes the first video's sound; a pick that is no longer there falls back too.
  void _refreshSound() {
    final withAudio = _items.where((i) => i.isVideo && i.hasAudio).toList();
    final valid = _sound == 'none' ||
        (_sound == 'mix' && withAudio.length > 1) ||
        withAudio.contains(_sound);
    if (!valid || !_soundChosen) {
      _sound = withAudio.isEmpty ? 'none' : withAudio.first;
    }
  }

  // ── Preview ───────────────────────────────────────────────────────────────
  // Every video plays in its box the way the export will: all start together,
  // shorter ones loop or hold their last frame, and only the chosen sound is heard.

  double get _length {
    if (!_longest) return _seconds;
    final lengths = _items.where((i) => i.isVideo).map((i) => i.duration);
    final d = _sequence ? lengths.fold(0.0, (a, b) => a + b) : lengths.fold(0.0, math.max);
    return d > 0 ? d : 5.0;
  }

  bool _hears(CollageItem it) =>
      _sound == it || (_sound == 'mix' && it.isVideo && it.hasAudio);

  void _applyPlayback() {
    for (final e in _players.entries) {
      e.value.setLooping(_loop && !_sequence);
      e.value.setVolume(_hears(e.key) ? 1 : 0);
    }
  }

  Future<void> _restartAll() async {
    for (final c in _players.values) {
      c.pause();
    }
    await Future.wait(_players.values.map((c) => c.seekTo(Duration.zero)));
    _started.clear();
    _clock
      ..reset()
      ..start();
    _startDue();
  }

  /// Starts each video when its turn comes: all at once, or one after another
  /// in layer order, as the export does.
  void _startDue() {
    final now = _clock.elapsedMilliseconds / 1000;
    var start = 0.0;
    for (final it in _items.where((i) => i.isVideo)) {
      final c = _players[it];
      if (c != null && start <= now && _started.add(it)) c.play();
      if (_sequence) start += it.duration;
    }
  }

  Future<void> _play() async {
    setState(() => _playing = true);
    _applyPlayback();
    await _restartAll();
    _tick = Timer.periodic(const Duration(milliseconds: 100), (_) {
      _clock.elapsedMilliseconds / 1000 >= _length ? _restartAll() : _startDue();
    });
  }

  void _stopPreview() {
    _tick?.cancel();
    _tick = null;
    _clock.stop();
    for (final c in _players.values) {
      c.pause();
    }
    _playing = false;
  }

  // ── Canvas geometry and gestures ──────────────────────────────────────────

  Offset _toCanvas(Offset screen) => (screen - _o) / _s;
  Offset _toScreen(Offset canvas) => _o + canvas * _s;

  bool _contains(CollageItem it, Offset pt) {
    final l = _rot(pt - Offset(it.cx, it.cy), -it.angle);
    return l.dx.abs() <= it.w / 2 && l.dy.abs() <= it.h / 2;
  }

  CollageItem? _hit(Offset screen) {
    final pt = _toCanvas(screen);
    for (final it in _items.reversed) {
      if (_contains(it, pt)) return it;
    }
    return null;
  }

  Offset _handlePos(CollageItem it, int sx, int sy) =>
      Offset(it.cx, it.cy) + _rot(Offset(sx * it.w / 2, sy * it.h / 2), it.angle);

  static const _handles = [(-1, -1), (1, -1), (1, 1), (-1, 1), (0, -1), (1, 0), (0, 1), (-1, 0)];

  (int, int)? _handleAt(CollageItem it, Offset screen) {
    (int, int)? best;
    var bestD = _handleReach;
    for (final (sx, sy) in _handles) {
      final d = (_toScreen(_handlePos(it, sx, sy)) - screen).distance;
      if (d <= bestD) {
        best = (sx, sy);
        bestD = d;
      }
    }
    return best;
  }

  /// Pull a dragged item's centre or edges to the canvas centre lines and edges.
  Offset _snap(CollageItem it, double x, double y) {
    final cv = _canvas;
    final r = it.angle * math.pi / 180;
    final hw = ((it.w * math.cos(r)).abs() + (it.h * math.sin(r)).abs()) / 2;
    final hh = ((it.w * math.sin(r)).abs() + (it.h * math.cos(r)).abs()) / 2;
    final t = cv.width * 0.012;
    for (final (target, off) in [(cv.width / 2, 0.0), (0.0, hw), (cv.width.toDouble(), -hw)]) {
      if ((x - off - target).abs() < t) {
        x = target + off;
        break;
      }
    }
    for (final (target, off) in [(cv.height / 2, 0.0), (0.0, hh), (cv.height.toDouble(), -hh)]) {
      if ((y - off - target).abs() < t) {
        y = target + off;
        break;
      }
    }
    return Offset(x, y);
  }

  void _onTapUp(TapUpDetails d) {
    final hit = _hit(d.localPosition);
    setState(() {
      if (hit != _sel) _cropping = false;
      _sel = hit;
    });
  }

  void _onDoubleTap() {
    final at = _doubleTapAt;
    if (at == null) return;
    final hit = _hit(at);
    setState(() {
      _sel = hit;
      _cropping = hit != null;
      if (hit == null) _fitView();
    });
  }

  void _fitView() {
    _zoom = 1;
    _pan = Offset.zero;
  }

  Offset _centered(double s) =>
      Offset((_viewSize.width - _canvas.width * s) / 2, (_viewSize.height - _canvas.height * s) / 2);

  /// Keeps the canvas on screen: it can move as far as it overflows, plus the margin.
  Offset _clampPan(Offset p, double s) {
    final ox = math.max(0.0, _canvas.width * s - _viewSize.width) / 2 + 28;
    final oy = math.max(0.0, _canvas.height * s - _viewSize.height) / 2 + 28;
    return Offset(p.dx.clamp(-ox, ox), p.dy.clamp(-oy, oy));
  }

  /// Pinch with nothing selected zooms the view; a drag on empty space moves it.
  void _startView(Offset at) {
    _drag = null;
    _viewDrag = (focal0: at, zoom0: _zoom, o0: _o, s0: _s);
  }

  void _onScaleStart(ScaleStartDetails d) {
    final at = d.localFocalPoint;
    _viewDrag = null;
    final sel = _sel;
    if (sel != null && _cropping) {
      _drag = _Drag('crop', sel, at);
      return;
    }
    if (sel != null && d.pointerCount == 1) {
      final h = _handleAt(sel, at);
      if (h != null) {
        _drag = _Drag('resize', sel, at, sx: h.$1, sy: h.$2);
        return;
      }
    }
    if (sel != null && d.pointerCount > 1) {
      _drag = _Drag('pinch', sel, at);
      return;
    }
    final hit = d.pointerCount > 1 ? null : _hit(at);
    if (hit == null) {
      _startView(at);
      return;
    }
    setState(() => _sel = hit);
    _drag = _Drag('move', hit, at);
  }

  void _onScaleUpdate(ScaleUpdateDetails d) {
    final v = _viewDrag;
    if (v != null) {
      final z = (v.zoom0 * d.scale).clamp(1.0, 6.0);
      final s = _fit * z;
      // The canvas point under the fingers at the start stays under them.
      final o = d.localFocalPoint - (v.focal0 - v.o0) / v.s0 * s;
      setState(() {
        _zoom = z;
        _pan = o - _centered(s);
      });
      return;
    }
    final dr = _drag;
    if (dr == null) return;
    final it = dr.item;
    final delta = (d.localFocalPoint - dr.focal0) / _s; // canvas px
    switch (dr.mode) {
      case 'crop': // slide the picture, pinch zooms; the box stays put
        final step = _rot((d.localFocalPoint - dr.lastFocal) / _s, -it.angle);
        dr.lastFocal = d.localFocalPoint;
        it.panCrop(step.dx, step.dy);
        if (d.pointerCount > 1) {
          it.zoomCrop(d.scale / dr.lastScale);
          dr.lastScale = d.scale;
        }
      case 'move':
        final c = _snap(it, dr.cx0 + delta.dx, dr.cy0 + delta.dy);
        it
          ..cx = c.dx
          ..cy = c.dy;
      case 'pinch': // resize keeping the shape, turn, and move with the fingers
        final k = math.max(d.scale, 40 / math.min(dr.w0, dr.h0));
        final a = dr.a0 + d.rotation * 180 / math.pi;
        it
          ..w = dr.w0 * k
          ..h = dr.h0 * k
          ..angle = ((a + 180) % 360) - 180
          ..cx = dr.cx0 + delta.dx
          ..cy = dr.cy0 + delta.dy;
      case 'resize': // the opposite corner or side stays put
        final c0 = Offset(dr.cx0, dr.cy0);
        final (sx, sy) = (dr.sx, dr.sy);
        final grab = c0 + _rot(Offset(sx * dr.w0 / 2, sy * dr.h0 / 2), dr.a0) + delta;
        final l = _rot(grab - c0, -dr.a0);
        final ax = -sx * dr.w0 / 2, ay = -sy * dr.h0 / 2;
        double w, h;
        if (sx != 0 && sy != 0) {
          final k = [
            (l.dx - ax).abs() / dr.w0,
            (l.dy - ay).abs() / dr.h0,
            40 / math.min(dr.w0, dr.h0),
          ].reduce(math.max);
          w = dr.w0 * k;
          h = dr.h0 * k;
        } else {
          w = sx != 0 ? math.max((l.dx - ax).abs(), 40.0) : dr.w0;
          h = sy != 0 ? math.max((l.dy - ay).abs(), 40.0) : dr.h0;
        }
        final c = c0 + _rot(Offset(ax + sx * w / 2, ay + sy * h / 2), dr.a0);
        it
          ..w = w
          ..h = h
          ..cx = c.dx
          ..cy = c.dy;
    }
    setState(() {
      if (dr.mode != 'crop') _layout = null; // moving by hand ends the layout
    });
  }

  // ── Export ────────────────────────────────────────────────────────────────

  Future<bool> _ensureStorage() async {
    if (await Permission.manageExternalStorage.isGranted) return true;
    final r = await Permission.manageExternalStorage.request();
    if (r.isGranted) return true;
    if (r.isPermanentlyDenied) await openAppSettings();
    return false;
  }

  Future<void> _export() async {
    if (_items.isEmpty) return;
    setState(_stopPreview);
    if (!await _ensureStorage()) {
      setState(() => _status = 'Storage permission required');
      return;
    }
    // Pro extras first: a refused export never uses one of the free jobs.
    final layout = _layout, items = _items.length, hd = _hd;
    if (!mounted ||
        !await proAllows(context, () async {
          if (hd) await Pro.gate('collage_hd');
          if (layout == '3x3') await Pro.gate('collage_3x3');
          await Pro.gate('collage', files: items);
        })) {
      return;
    }
    if (!mounted || !await jobAllowed(context)) return;
    final mark = await Pro.isFree() ? await _markFile() : null;
    final still = !_hasVideo;
    final outDir = '/storage/emulated/0/${still ? 'Pictures' : 'Movies'}/Videl';
    await Directory(outDir).create(recursive: true);
    final t = DateTime.now();
    String two(int v) => v.toString().padLeft(2, '0');
    final stamp = '${t.year}${two(t.month)}${two(t.day)}_${two(t.hour)}${two(t.minute)}${two(t.second)}';
    final out = p.join(outDir, 'collage_$stamp.${still ? 'png' : 'mp4'}');
    final sound = _sound;
    final args = buildCollageArgs(
      _items,
      _canvas,
      [_bg.r, _bg.g, _bg.b].map((c) => (c * 255).round().toRadixString(16).padLeft(2, '0')).join(),
      out,
      scale: _hd ? 1.0 : 2 / 3,
      duration: _longest ? null : _seconds,
      loop: _loop,
      sequence: _sequence,
      audio: sound is CollageItem ? _items.indexOf(sound) : sound,
      mark: mark,
    );
    setState(() {
      _busy = true;
      _pct = 0;
      _status = 'Exporting...';
    });
    await PythonRunner.fgStart();
    var ok = false;
    try {
      await FfmpegRunner.runArgs(args, durationSec: still ? 0 : _length, onProgress: (pct) {
        if (!mounted) return;
        setState(() => _pct = pct);
        PythonRunner.fgUpdate(title: 'Collage', text: 'Exporting', pct: pct.toInt());
      });
      await PythonRunner.mediaScan(out);
      ok = true;
      if (mounted) setState(() => _status = 'Saved · ${p.basename(out)}');
    } catch (e) {
      if (mounted) setState(() => _status = 'Failed: $e');
    } finally {
      await PythonRunner.fgStop();
      await RecentJobs.add(RecentJob(
          tool: 'collage',
          input: _items.map((i) => i.source).join(' | '),
          output: ok ? out : '',
          status: ok ? 'success' : 'failed'));
      if (mounted) setState(() => _busy = false);
    }
  }

  // ── UI ────────────────────────────────────────────────────────────────────

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 5,
      child: Scaffold(
        appBar: AppBar(title: const Text('Collage'), actions: [
          if (_players.isNotEmpty)
            IconButton(
              tooltip: _playing ? 'Pause' : 'Play',
              icon: Icon(_playing ? Icons.pause_rounded : Icons.play_arrow_rounded),
              onPressed: () => _playing ? setState(_stopPreview) : _play(),
            ),
          IconButton(
            tooltip: _full ? 'Show the settings' : 'Full screen',
            icon: Icon(_full ? Icons.fullscreen_exit_rounded : Icons.fullscreen_rounded),
            onPressed: () => setState(() => _full = !_full),
          ),
          IconButton(
            tooltip: 'Add photos and videos',
            icon: const Icon(Icons.add_photo_alternate_outlined),
            onPressed: (_loading || _busy) ? null : _pick,
          ),
        ]),
        body: Column(children: [
          Expanded(child: _canvasView()),
          if (_cropping)
            Padding(
              padding: const EdgeInsets.only(bottom: 4),
              child: ActionChip(
                avatar: const Icon(Icons.check_rounded, size: 18),
                label: const Text('Done'),
                onPressed: () => setState(() => _cropping = false),
              ),
            ),
          if (!_full) ...[
            const TabBar(isScrollable: true, tabAlignment: TabAlignment.start, tabs: [
              Tab(text: 'Files'),
              Tab(text: 'Canvas'),
              Tab(text: 'Layout'),
              Tab(text: 'Item'),
              Tab(text: 'Export'),
            ]),
            SizedBox(
              height: 190,
              child: TabBarView(children: [
                _pane(_filesTab()),
                _pane(_canvasTab()),
                _pane(_layoutTab()),
                _pane(_itemTab()),
                _pane(_exportTab()),
              ]),
            ),
          ],
          _runBar(),
        ]),
      ),
    );
  }

  Widget _pane(Widget child) => SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(16, 10, 16, 10),
        child: child,
      );

  Widget _canvasView() {
    return LayoutBuilder(builder: (context, bc) {
      final cv = _canvas;
      const m = 28.0; // room for handles and parts off the canvas
      _viewSize = bc.biggest;
      _fit = math.min((bc.maxWidth - 2 * m) / cv.width, (bc.maxHeight - 2 * m) / cv.height);
      _s = _fit * _zoom;
      _pan = _clampPan(_pan, _s);
      _o = _centered(_s) + _pan;
      final canvasRect = _o & Size(cv.width * _s, cv.height * _s);
      final sel = _sel;
      return GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTapUp: _onTapUp,
        onDoubleTapDown: (d) => _doubleTapAt = d.localPosition,
        onDoubleTap: _onDoubleTap,
        onScaleStart: _onScaleStart,
        onScaleUpdate: _onScaleUpdate,
        onScaleEnd: (_) {
          _drag = null;
          _viewDrag = null;
        },
        child: ClipRect(
          child: Stack(children: [
            Positioned.fromRect(rect: canvasRect, child: ColoredBox(color: _bg)),
            for (final it in _items) _itemView(it),
            Positioned.fill(
              child: IgnorePointer(
                child: CustomPaint(
                  painter: _OverlayPainter(
                    canvas: canvasRect,
                    outline: sel == null
                        ? const []
                        : [for (final (sx, sy) in _handles.take(4)) _toScreen(_handlePos(sel, sx, sy))],
                    handles: sel == null || _cropping
                        ? const []
                        : [for (final (sx, sy) in _handles) _toScreen(_handlePos(sel, sx, sy))],
                    cropping: _cropping,
                  ),
                ),
              ),
            ),
            if (_items.isEmpty)
              Center(
                child: Text(_loading ? 'Opening...' : 'Tap + to add photos and videos',
                    style: const TextStyle(color: VidelColors.textSecondary)),
              ),
            if (_zoom > 1.01)
              Positioned(
                right: 8,
                top: 8,
                child: IconButton.filledTonal(
                  tooltip: 'Fit the canvas',
                  icon: const Icon(Icons.fit_screen),
                  onPressed: () => setState(_fitView),
                ),
              ),
          ]),
        ),
      );
    });
  }

  Widget _itemView(CollageItem it) {
    final (x, y, cw, ch) = it.crop;
    final bw = it.w * _s, bh = it.h * _s;
    final fw = bw / cw, fh = bh / ch; // the whole picture, sized so the crop fills the box
    final player = _players[it];
    final Widget media = player != null
        ? VideoPlayer(player)
        : Image.file(File(it.path),
            fit: BoxFit.fill,
            gaplessPlayback: true,
            cacheWidth: math.min(it.srcW, 1600).round());
    Widget full(Widget child) => Positioned(left: -x * fw, top: -y * fh, width: fw, height: fh, child: child);
    return Positioned(
      left: _o.dx + (it.cx - it.w / 2) * _s,
      top: _o.dy + (it.cy - it.h / 2) * _s,
      width: bw,
      height: bh,
      child: Transform.rotate(
        angle: it.angle * math.pi / 180,
        child: Stack(fit: StackFit.expand, clipBehavior: Clip.none, children: [
          if (_cropping && it == _sel) full(Opacity(opacity: 0.35, child: media)),
          ClipRect(child: Stack(clipBehavior: Clip.none, children: [full(media)])),
        ]),
      ),
    );
  }

  Widget _label(String text) => Padding(
        padding: const EdgeInsets.only(bottom: 6),
        child: Text(text, style: const TextStyle(color: VidelColors.textSecondary, fontSize: 12)),
      );

  Widget _filesTab() {
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Row(children: [
        Expanded(
          child: ElevatedButton.icon(
            onPressed: (_loading || _busy) ? null : _pick,
            icon: const Icon(Icons.add_photo_alternate_outlined),
            label: const Text('Add'),
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: OutlinedButton.icon(
            onPressed: (_items.isEmpty || _busy) ? null : () => setState(_clear),
            icon: const Icon(Icons.clear_all_rounded),
            label: const Text('Clear all'),
          ),
        ),
      ]),
      if (_items.isNotEmpty) ...[
        const SizedBox(height: 10),
        FileBatch(
          files: [for (final it in _items) it.source],
          enabled: !_loading && !_busy,
          onMove: (from, to) => setState(() => _move(from, to)),
          onRemove: (i) => setState(() => _remove(_items[i])),
          onReplace: _replace,
        ),
        const SizedBox(height: 6),
        _label('The order above is the layout order; later files sit on top, '
            'and in a sequence the videos play in this order.'),
      ],
      const SizedBox(height: 10),
      _label('Tap to select, drag to move, pinch to resize, twist to turn. '
          'Double-tap an item to choose the part it shows. '
          'With nothing selected, pinch to zoom the view and drag empty space to move around; '
          'the full-screen button at the top gives the canvas the whole screen.'),
    ]);
  }

  Widget _canvasTab() {
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Wrap(spacing: 6, runSpacing: 6, children: [
        for (final k in collageCanvases.keys)
          ChoiceChip(
            label: Text(k),
            selected: _shape == k,
            onSelected: (_) => setState(() => _setShape(k)),
          ),
      ]),
      const SizedBox(height: 6),
      _label(_canvas.label),
      InkWell(
        onTap: _pickColor,
        borderRadius: BorderRadius.circular(10),
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 6),
          child: Row(children: [
            Container(
              width: 32,
              height: 32,
              decoration: BoxDecoration(
                color: _bg,
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: VidelColors.border),
              ),
            ),
            const SizedBox(width: 12),
            const Text('Background colour'),
          ]),
        ),
      ),
    ]);
  }

  Future<void> _pickColor() async {
    var picked = _bg;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: VidelColors.surface,
        title: const Text('Background colour'),
        content: SingleChildScrollView(
          child: ColorPicker(
            pickerColor: _bg,
            onColorChanged: (c) => picked = c,
            paletteType: PaletteType.hueWheel,
            enableAlpha: false,
            labelTypes: const [],
            displayThumbColor: true,
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('OK')),
        ],
      ),
    );
    if (ok == true && mounted) setState(() => _bg = picked);
  }

  Widget _layoutTab() {
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Wrap(spacing: 6, runSpacing: 6, children: [
        for (final (id, name) in _layouts)
          ChoiceChip(
            label: Text(id == '3x3' && hasPro ? '$name (Pro)' : name),
            selected: _layout == id,
            onSelected: (_) => setState(() => _applyLayout(id)),
          ),
      ]),
      const SizedBox(height: 8),
      Row(children: [
        Text('Gap ${_gap.round()} px', style: const TextStyle(fontSize: 13)),
        Expanded(
          child: Slider(
            value: _gap,
            min: 0,
            max: 120,
            divisions: 120,
            onChanged: (v) => setState(() {
              _gap = v;
              if (_layout != null) _applyLayout(_layout!);
            }),
          ),
        ),
      ]),
      _label('A layout fills its cells in order. Moving an item by hand ends it.'),
    ]);
  }

  Widget _itemTab() {
    final it = _sel;
    if (it == null) return _label('Tap an item on the canvas to select it.');
    Widget btn(IconData icon, String text, VoidCallback onTap) => TextButton.icon(
          onPressed: () => setState(onTap),
          icon: Icon(icon, size: 18),
          label: Text(text),
        );
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(p.basename(it.source), maxLines: 1, overflow: TextOverflow.ellipsis,
          style: const TextStyle(fontWeight: FontWeight.w600)),
      Row(children: [
        Text('Angle ${it.angle.round()}°', style: const TextStyle(fontSize: 13)),
        Expanded(
          child: Slider(
            value: it.angle.clamp(-180, 180).toDouble(),
            min: -180,
            max: 180,
            divisions: 360,
            onChanged: (v) => setState(() {
              it.angle = v;
              _layout = null;
            }),
          ),
        ),
      ]),
      Wrap(spacing: 2, children: [
        btn(Icons.flip_to_front_rounded, 'Front', () => _restack(true)),
        btn(Icons.flip_to_back_rounded, 'Back', () => _restack(false)),
        btn(Icons.crop_rounded, _cropping ? 'Done' : 'Crop', () => _cropping = !_cropping),
        btn(Icons.restart_alt_rounded, 'Reset crop', it.resetCrop),
        btn(Icons.delete_outline_rounded, 'Delete', () => _remove(it)),
      ]),
    ]);
  }

  Widget _exportTab() {
    if (_items.isNotEmpty && !_hasVideo) {
      return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        _label('Photos only: the collage is saved as a PNG picture.'),
        _qualityRow(),
      ]);
    }
    final withAudio = _items.where((i) => i.isVideo && i.hasAudio).toList();
    void order(bool sequence) => setState(() {
          _stopPreview();
          _sequence = sequence;
        });
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      if (_items.where((i) => i.isVideo).length > 1)
        Wrap(spacing: 6, children: [
          ChoiceChip(
              label: const Text('Play together'), selected: !_sequence, onSelected: (_) => order(false)),
          ChoiceChip(
              label: const Text('One after another'), selected: _sequence, onSelected: (_) => order(true)),
        ]),
      Wrap(spacing: 6, crossAxisAlignment: WrapCrossAlignment.center, children: [
        ChoiceChip(
          label: Text(_sequence ? 'All the videos' : 'Longest video'),
          selected: _longest,
          onSelected: (_) => setState(() => _longest = true),
        ),
        ChoiceChip(
          label: Text(_longest ? 'Set length' : '${_seconds.round()} s'),
          selected: !_longest,
          onSelected: (_) => setState(() => _longest = false),
        ),
      ]),
      if (!_longest)
        Slider(
          value: _seconds,
          min: 1,
          max: 120,
          divisions: 119,
          label: '${_seconds.round()} s',
          onChanged: (v) => setState(() => _seconds = v),
        ),
      if (!_sequence) // one after another, each video plays once in its turn
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          dense: true,
          title: const Text('Loop shorter videos'),
          value: _loop,
          onChanged: (v) => setState(() {
            _loop = v;
            _applyPlayback();
          }),
        ),
      Row(children: [
        const Text('Sound  ', style: TextStyle(fontSize: 13)),
        Expanded(
          child: DropdownButton<Object>(
            isExpanded: true,
            value: _sound,
            items: [
              const DropdownMenuItem(value: 'none', child: Text('No sound')),
              if (withAudio.length > 1)
                const DropdownMenuItem(value: 'mix', child: Text('All videos with sound')),
              for (final v in withAudio)
                DropdownMenuItem(
                  value: v,
                  child: Text('Sound from ${p.basename(v.source)}', overflow: TextOverflow.ellipsis),
                ),
            ],
            onChanged: (v) => setState(() {
              _sound = v ?? 'none';
              _soundChosen = true;
              _applyPlayback();
            }),
          ),
        ),
      ]),
      _qualityRow(),
    ]);
  }

  Widget _qualityRow() => Wrap(spacing: 6, children: [
        ChoiceChip(label: const Text('720p'), selected: !_hd, onSelected: (_) => setState(() => _hd = false)),
        ChoiceChip(label: const Text(hasPro ? '1080p (Pro)' : '1080p'), selected: _hd,
            onSelected: (_) => setState(() => _hd = true)),
        FutureBuilder<bool>(
          future: Pro.isFree(),
          builder: (_, snap) => snap.data == true
              ? const Padding(
                  padding: EdgeInsets.only(top: 6),
                  child: Text('Free collages carry a small Videl mark in the corner. Videl Pro removes it.',
                      style: TextStyle(color: VidelColors.textSecondary, fontSize: 12)),
                )
              : const SizedBox.shrink(),
        ),
      ]);

  /// The Videl mark as a file ffmpeg can read (copied from the app's assets once).
  Future<String> _markFile() async {
    final f = File(p.join(Directory.systemTemp.path, 'videl_collage_mark.png'));
    if (!f.existsSync()) {
      final data = await rootBundle.load('assets/collage_mark.png');
      await f.writeAsBytes(data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes));
    }
    return f.path;
  }

  Widget _runBar() {
    return SafeArea(
      top: false,
      child: Container(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
        decoration: const BoxDecoration(
          color: VidelColors.surface,
          border: Border(top: BorderSide(color: VidelColors.border)),
        ),
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          if (_busy)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: ClipRRect(
                borderRadius: BorderRadius.circular(4),
                child: LinearProgressIndicator(minHeight: 6, value: _pct == 0 ? null : _pct / 100),
              ),
            ),
          Row(children: [
            Expanded(
              child: Text(_status,
                  maxLines: 3,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(color: VidelColors.textSecondary, fontSize: 12)),
            ),
            const SizedBox(width: 10),
            ElevatedButton.icon(
              onPressed: (_busy || _loading || _items.isEmpty) ? null : _export,
              icon: const Icon(Icons.save_alt_rounded),
              label: const Text('Export'),
            ),
          ]),
          const FreeRunsHint(),
        ]),
      ),
    );
  }
}

/// Dims what lies off the canvas and draws the selected item's outline and handles.
class _OverlayPainter extends CustomPainter {
  _OverlayPainter({required this.canvas, required this.outline, required this.handles, required this.cropping});
  final Rect canvas;
  final List<Offset> outline; // four corners, in order
  final List<Offset> handles;
  final bool cropping;

  @override
  void paint(Canvas c, Size size) {
    c.drawPath(
      Path()
        ..fillType = PathFillType.evenOdd
        ..addRect(Offset.zero & size)
        ..addRect(canvas),
      Paint()..color = VidelColors.bg.withValues(alpha: 0.75),
    );
    c.drawRect(canvas, Paint()
      ..style = PaintingStyle.stroke
      ..color = VidelColors.border);
    if (outline.isNotEmpty) {
      c.drawPath(
        Path()..addPolygon(outline, true),
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2
          ..color = cropping ? VidelColors.warning : VidelColors.accent,
      );
    }
    for (final h in handles) {
      c.drawCircle(h, 7, Paint()..color = Colors.white);
      c.drawCircle(h, 7, Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2
        ..color = VidelColors.accent);
    }
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => true;
}
