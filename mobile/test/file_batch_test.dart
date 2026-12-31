import 'package:flutter/gestures.dart' show kLongPressTimeout;
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:videl_mobile/shared/widgets/file_batch.dart';

/// Owns the list the way a tool page does; Replace swaps in "new.mp3".
class _Host extends StatefulWidget {
  const _Host();
  @override
  State<_Host> createState() => _HostState();
}

class _HostState extends State<_Host> {
  var files = ['/f/a.mp4', '/f/b.mp3', '/f/c.txt', '/f/d.mp4'];

  @override
  Widget build(BuildContext context) => MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(
            child: FileBatch(
              files: files,
              onMove: (f, t) => setState(() => files = moved(files, f, t)),
              onRemove: (i) => setState(() => files = List.of(files)..removeAt(i)),
              onReplace: (i) => setState(() => files = List.of(files)..[i] = '/f/new.mp3'),
            ),
          ),
        ),
      );
}

List<String> _files(WidgetTester t) => t.state<_HostState>(find.byType(_Host)).files;

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  test('moved puts the item at its final index', () {
    expect(moved([1, 2, 3, 4], 0, 2), [2, 3, 1, 4]);
    expect(moved([1, 2, 3, 4], 3, 0), [4, 1, 2, 3]);
    expect(moved([1, 2, 3, 4], 1, 1), [1, 2, 3, 4]);
  });

  testWidgets('grid: long-press drag a tile onto another reorders', (t) async {
    await t.pumpWidget(const _Host());
    await t.tap(find.byTooltip('Grid view'));
    await t.pumpAndSettle();
    final g = await t.startGesture(t.getCenter(find.text('a.mp4')) - const Offset(0, 40));
    await t.pump(kLongPressTimeout + const Duration(milliseconds: 100));
    await g.moveTo(t.getCenter(find.text('c.txt')) - const Offset(0, 40));
    await t.pump();
    await g.up();
    await t.pumpAndSettle();
    expect(_files(t), ['/f/b.mp3', '/f/c.txt', '/f/a.mp4', '/f/d.mp4']);
  });

  testWidgets('grid: Replace keeps the position, Remove drops the file', (t) async {
    await t.pumpWidget(const _Host());
    await t.tap(find.byTooltip('Grid view'));
    await t.pumpAndSettle();
    await t.tap(find.byTooltip('File options').at(1));
    await t.pumpAndSettle();
    await t.tap(find.text('Replace'));
    await t.pumpAndSettle();
    expect(_files(t), ['/f/a.mp4', '/f/new.mp3', '/f/c.txt', '/f/d.mp4']);
    await t.tap(find.byTooltip('File options').first);
    await t.pumpAndSettle();
    await t.tap(find.text('Remove'));
    await t.pumpAndSettle();
    expect(_files(t), ['/f/new.mp3', '/f/c.txt', '/f/d.mp4']);
  });

  testWidgets('list: drag handle reorders, Replace swaps in place', (t) async {
    await t.pumpWidget(const _Host());
    await t.tap(find.byTooltip('List view'));
    await t.pumpAndSettle();
    await t.tap(find.byTooltip('Replace').at(2));
    await t.pumpAndSettle();
    expect(_files(t), ['/f/a.mp4', '/f/b.mp3', '/f/new.mp3', '/f/d.mp4']);

    final handle = find.byIcon(Icons.drag_handle_rounded);
    final g = await t.startGesture(t.getCenter(handle.first));
    await t.pump(const Duration(milliseconds: 100));
    final rowH = t.getCenter(handle.at(1)).dy - t.getCenter(handle.first).dy;
    for (var k = 0; k < 10; k++) {
      await g.moveBy(Offset(0, rowH * 2.2 / 10));
      await t.pump(const Duration(milliseconds: 16));
    }
    await g.up();
    await t.pumpAndSettle();
    expect(_files(t), ['/f/b.mp3', '/f/new.mp3', '/f/a.mp4', '/f/d.mp4']);
  });

  testWidgets('the chosen view is remembered', (t) async {
    await t.pumpWidget(const _Host());
    await t.tap(find.byTooltip('List view'));
    await t.pumpAndSettle();
    expect((await SharedPreferences.getInstance()).getBool('file_batch_grid'), false);
    await t.pumpWidget(const SizedBox());
    await t.pumpWidget(const _Host());
    await t.pumpAndSettle();
    expect(find.byTooltip('Replace'), findsNWidgets(4)); // list rows, not grid menus
  });
}
