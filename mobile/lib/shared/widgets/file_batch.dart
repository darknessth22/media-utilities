import 'dart:io';
import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:path/path.dart' as p;
import 'package:shared_preferences/shared_preferences.dart';

import '../../core/native_bridges/python_runner.dart';

/// [list] with the item at [from] moved so it ends up at index [to].
List<T> moved<T>(List<T> list, int from, int to) {
  final l = List.of(list);
  l.insert(to, l.removeAt(from));
  return l;
}

/// One file from the system picker, or null.
Future<String?> pickOne(FileType type) async =>
    (await FilePicker.platform.pickFiles(type: type))?.files.single.path;

const _imageExts = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.gif'};
const _videoExts = {'.mp4', '.mkv', '.avi', '.mov', '.webm', '.flv', '.ts', '.m4v', '.3gp'};
const _audioExts = {'.mp3', '.wav', '.aac', '.flac', '.ogg', '.m4a', '.opus', '.wma'};

/// The files of a multi-file tool, in processing order: a reorderable list or a
/// grid of thumbnails (long-press and drag a tile onto another to move it), each
/// file with Replace and Remove. The parent owns the list; every change comes
/// back as a callback with final indices.
class FileBatch extends StatefulWidget {
  const FileBatch({
    super.key,
    required this.files,
    required this.onMove,
    required this.onReplace,
    required this.onRemove,
    this.enabled = true,
  });

  final List<String> files;
  /// The file at `from` now goes at index `to` (index in the new order).
  final void Function(int from, int to) onMove;
  /// Pick a file to take the place of the one at this index.
  final void Function(int index) onReplace;
  final void Function(int index) onRemove;
  final bool enabled;

  @override
  State<FileBatch> createState() => _FileBatchState();
}

class _FileBatchState extends State<FileBatch> {
  static const _prefKey = 'file_batch_grid';
  static bool? _gridCache; // the last choice, so the next tool opens the same way
  bool _grid = _gridCache ?? true;

  @override
  void initState() {
    super.initState();
    if (_gridCache == null) {
      SharedPreferences.getInstance().then((prefs) {
        final g = prefs.getBool(_prefKey);
        if (g != null && mounted) setState(() => _grid = _gridCache = g);
      });
    }
  }

  void _setGrid(bool g) {
    setState(() => _grid = _gridCache = g);
    SharedPreferences.getInstance().then((prefs) => prefs.setBool(_prefKey, g));
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final n = widget.files.length;
    return Container(
      padding: const EdgeInsets.fromLTRB(12, 6, 6, 12),
      decoration: BoxDecoration(
        color: cs.surface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: cs.outlineVariant),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Row(children: [
          Expanded(
            child: Text(
              n > 1 ? '$n files · long-press and drag to reorder' : '$n file',
              style: TextStyle(color: cs.onSurfaceVariant, fontSize: 12),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
          ),
          IconButton(
            tooltip: 'List view',
            visualDensity: VisualDensity.compact,
            isSelected: !_grid,
            color: cs.onSurfaceVariant,
            selectedIcon: Icon(Icons.view_list_rounded, color: cs.primary),
            icon: const Icon(Icons.view_list_rounded),
            onPressed: () => _setGrid(false),
          ),
          IconButton(
            tooltip: 'Grid view',
            visualDensity: VisualDensity.compact,
            isSelected: _grid,
            color: cs.onSurfaceVariant,
            selectedIcon: Icon(Icons.grid_view_rounded, color: cs.primary),
            icon: const Icon(Icons.grid_view_rounded),
            onPressed: () => _setGrid(true),
          ),
        ]),
        const SizedBox(height: 4),
        Padding(
          padding: const EdgeInsets.only(right: 6),
          child: _grid ? _gridView(cs) : _listView(cs),
        ),
      ]),
    );
  }

  // ── List ──────────────────────────────────────────────────────────────────

  Widget _listView(ColorScheme cs) {
    return ReorderableListView.builder(
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      buildDefaultDragHandles: false,
      itemCount: widget.files.length,
      // ignore: deprecated_member_use (onReorderItem is newer than CI's Flutter 3.27)
      onReorder: (from, to) => widget.onMove(from, to > from ? to - 1 : to),
      itemBuilder: (context, i) {
        final path = widget.files[i];
        final row = Padding(
          padding: const EdgeInsets.symmetric(vertical: 3),
          child: Row(children: [
            SizedBox(width: 44, height: 44, child: _Thumb(path: path, radius: 8)),
            const SizedBox(width: 10),
            Expanded(
              child: Text('${i + 1}. ${p.basename(path)}',
                  maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.w500)),
            ),
            IconButton(
              tooltip: 'Replace',
              visualDensity: VisualDensity.compact,
              icon: const Icon(Icons.swap_horiz_rounded, size: 20),
              onPressed: widget.enabled ? () => widget.onReplace(i) : null,
            ),
            IconButton(
              tooltip: 'Remove',
              visualDensity: VisualDensity.compact,
              icon: const Icon(Icons.close_rounded, size: 20),
              onPressed: widget.enabled ? () => widget.onRemove(i) : null,
            ),
            if (widget.enabled)
              ReorderableDragStartListener(
                index: i,
                child: Padding(
                  padding: const EdgeInsets.all(6),
                  child: Icon(Icons.drag_handle_rounded, color: cs.onSurfaceVariant),
                ),
              ),
          ]),
        );
        // ValueKey on index+path: the same file can be picked twice.
        return widget.enabled
            ? ReorderableDelayedDragStartListener(key: ValueKey('$i$path'), index: i, child: row)
            : KeyedSubtree(key: ValueKey('$i$path'), child: row);
      },
    );
  }

  // ── Grid ──────────────────────────────────────────────────────────────────

  Widget _gridView(ColorScheme cs) {
    return LayoutBuilder(builder: (context, bc) {
      const gap = 8.0;
      final cols = (bc.maxWidth / 84).floor().clamp(3, 8);
      final w = (bc.maxWidth - gap * (cols - 1)) / cols;
      return Wrap(spacing: gap, runSpacing: gap, children: [
        for (var i = 0; i < widget.files.length; i++)
          SizedBox(width: w, child: _gridTile(cs, i, w)),
      ]);
    });
  }

  Widget _gridTile(ColorScheme cs, int i, double w) {
    final path = widget.files[i];
    Widget tile({bool hovered = false}) => _Tile(
          path: path,
          index: i,
          size: w,
          hovered: hovered,
          menu: widget.enabled
              ? PopupMenuButton<bool>(
                  tooltip: 'File options',
                  padding: EdgeInsets.zero,
                  icon: const Icon(Icons.more_vert_rounded, size: 18, color: Colors.white),
                  style: IconButton.styleFrom(
                    backgroundColor: Colors.black54,
                    minimumSize: const Size(28, 28),
                    fixedSize: const Size(28, 28),
                  ),
                  onSelected: (replace) => replace ? widget.onReplace(i) : widget.onRemove(i),
                  itemBuilder: (_) => const [
                    PopupMenuItem(value: true, child: ListTile(leading: Icon(Icons.swap_horiz_rounded), title: Text('Replace'))),
                    PopupMenuItem(value: false, child: ListTile(leading: Icon(Icons.close_rounded), title: Text('Remove'))),
                  ],
                )
              : null,
        );
    if (!widget.enabled) return tile();
    return DragTarget<int>(
      onWillAcceptWithDetails: (d) => d.data != i,
      onAcceptWithDetails: (d) => widget.onMove(d.data, i),
      builder: (context, hovering, _) => LongPressDraggable<int>(
        data: i,
        feedback: Material(
          color: Colors.transparent,
          child: Transform.scale(
            scale: 1.08,
            child: Opacity(opacity: 0.9, child: SizedBox(width: w, child: _Tile(path: path, index: i, size: w, lifted: true))),
          ),
        ),
        childWhenDragging: Opacity(opacity: 0.3, child: tile()),
        child: tile(hovered: hovering.isNotEmpty),
      ),
    );
  }
}

class _Tile extends StatelessWidget {
  const _Tile({
    required this.path,
    required this.index,
    required this.size,
    this.hovered = false,
    this.lifted = false,
    this.menu,
  });
  final String path;
  final int index;
  final double size;
  final bool hovered, lifted;
  final Widget? menu;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Column(mainAxisSize: MainAxisSize.min, children: [
      AnimatedContainer(
        duration: const Duration(milliseconds: 120),
        width: size,
        height: size,
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(12),
          border: Border.all(
              color: hovered || lifted ? cs.primary : cs.outlineVariant, width: hovered || lifted ? 2 : 1),
          boxShadow: lifted ? const [BoxShadow(color: Colors.black54, blurRadius: 16, offset: Offset(0, 6))] : null,
        ),
        child: Stack(fit: StackFit.expand, children: [
          _Thumb(path: path, radius: 11),
          Positioned(
            left: 5,
            top: 5,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
              decoration: BoxDecoration(color: cs.primary, borderRadius: BorderRadius.circular(10)),
              child: Text('${index + 1}',
                  style: TextStyle(color: cs.onPrimary, fontSize: 11, fontWeight: FontWeight.w700)),
            ),
          ),
          if (menu != null) Positioned(right: 3, top: 3, child: menu!),
        ]),
      ),
      const SizedBox(height: 4),
      Text(p.basename(path),
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: TextStyle(fontSize: 11, color: cs.onSurfaceVariant)),
    ]);
  }
}

/// A small preview: the picture itself, a frame of a video, or a type icon.
class _Thumb extends StatelessWidget {
  const _Thumb({required this.path, required this.radius});
  final String path;
  final double radius;

  // ponytail: unbounded per-session cache of small JPEGs; fine for batches of tens.
  static final _videoFrames = <String, Future<Uint8List?>>{};

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final ext = p.extension(path).toLowerCase();
    final icon = Container(
      color: cs.surfaceContainerHighest,
      alignment: Alignment.center,
      child: Icon(
        _videoExts.contains(ext)
            ? Icons.movie_rounded
            : _audioExts.contains(ext)
                ? Icons.music_note_rounded
                : _imageExts.contains(ext)
                    ? Icons.image_rounded
                    : Icons.insert_drive_file_rounded,
        color: cs.onSurfaceVariant,
      ),
    );
    final Widget child;
    if (_imageExts.contains(ext)) {
      child = Image.file(File(path),
          fit: BoxFit.cover, cacheWidth: 240, gaplessPlayback: true, errorBuilder: (_, __, ___) => icon);
    } else if (_videoExts.contains(ext)) {
      child = FutureBuilder<Uint8List?>(
        future: _videoFrames.putIfAbsent(path, () => PythonRunner.videoThumb(path)),
        builder: (_, s) => s.data == null
            ? icon
            : Image.memory(s.data!, fit: BoxFit.cover, gaplessPlayback: true, errorBuilder: (_, __, ___) => icon),
      );
    } else {
      child = icon;
    }
    return ClipRRect(borderRadius: BorderRadius.circular(radius), child: child);
  }
}
