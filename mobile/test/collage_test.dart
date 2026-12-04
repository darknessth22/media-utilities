import 'package:flutter_test/flutter_test.dart';
import 'package:videl_mobile/features/tools/collage.dart';

CollageItem video(String path, {double duration = 4, bool audio = true}) => CollageItem(
    path: path, srcW: 1920, srcH: 1080, isVideo: true, duration: duration, hasAudio: audio,
    cx: 540, cy: 960, w: 1080, h: 1080);

CollageItem photo(String path) =>
    CollageItem(path: path, srcW: 1000, srcH: 1000, cx: 540, cy: 960, w: 500, h: 500);

void main() {
  final canvas = collageCanvases['9:16']!;

  test('layoutCells', () {
    expect(layoutCells('2h', 1080, 1920, 12), [(12.0, 12.0, 522.0, 1896.0), (546.0, 12.0, 522.0, 1896.0)]);
    expect(layoutCells('3x3', 1080, 1920, 0).length, 9);
    final big = layoutCells('1+2', 1080, 1920, 12);
    expect(big.length, 3);
    expect(big[0], (12.0, 12.0, 1056.0, (1920 - 36) * 0.6));
    expect(big[1].$2, 24 + (1920 - 36) * 0.6);
    expect(layoutCells('blank', 1080, 1920, 12), isEmpty);
  });

  test('coverCrop trims the wider side, clamps zoom and focus', () {
    expect(coverCrop(1920, 1080, 1080, 1080), (0.21875, 0.0, 0.5625, 1.0));
    expect(coverCrop(1920, 1080, 1080, 1080, zoom: 0.2), coverCrop(1920, 1080, 1080, 1080));
    expect(coverCrop(1000, 1000, 100, 100, zoom: 2, focus: (0, 0)), (0.0, 0.0, 0.5, 0.5));
    expect(coverCrop(1000, 1000, 100, 100, zoom: 2, focus: (1, 1)), (0.5, 0.5, 0.5, 0.5));
    final it = photo('a.png')..zoomCrop(100);
    expect(it.zoom, 8);
  });

  test('a video collage: crop, loop, one sound', () {
    final items = [video('/a.mp4'), photo('/b.png'), video('/c.mp4', duration: 9)];
    final args = buildCollageArgs(items, canvas, '#000000', '/out.mp4', loop: true, audio: 2);
    final graph = args[args.indexOf('-filter_complex') + 1];
    expect(args.sublist(0, 5), ['-y', '-f', 'lavfi', '-i', 'color=c=0x000000:s=1080x1920:r=30']);
    expect(graph, contains('[1:v]crop=iw*0.562500:ih*1.000000:iw*0.218750:ih*0.000000,scale=1080:1080,setsar=1[p1]'));
    expect(graph, contains('[2:v]scale=500:500,setsar=1[p2]')); // a full picture needs no crop
    expect(graph, contains('[0:v][p1]overlay=0:420[o1]'));
    expect(graph, endsWith('[o3]format=yuv420p[v]'));
    expect(args.where((a) => a == '-stream_loop').length, 2);
    expect(args.sublist(args.indexOf('/b.png') - 5, args.indexOf('/b.png')),
        ['-loop', '1', '-framerate', '30', '-i']);
    expect(args.sublist(args.indexOf('-map'), args.indexOf('-map') + 4), ['-map', '[v]', '-map', '3:a']);
    expect(args[args.indexOf('-t') + 1], '9.000');
    expect(args, containsAllInOrder(['-c:a', 'aac', '-b:a', '192k', '/out.mp4']));
  });

  test('two sounds mix; turned items get a rotate with the turned box', () {
    final items = [video('/a.mp4'), video('/b.mp4')..angle = 90];
    final args = buildCollageArgs(items, canvas, 'ffffff', '/out.mp4', audio: 'mix', duration: 3);
    final graph = args[args.indexOf('-filter_complex') + 1];
    expect(graph, contains('[1:a][2:a]amix=inputs=2:duration=longest:dropout_transition=0[a]'));
    expect(graph, contains('format=rgba,rotate=1.570796:c=none:ow=1080:oh=1080[p2]'));
    expect(args, containsAllInOrder(['-map', '[a]', '-t', '3.000']));
    expect(args, isNot(contains('-stream_loop')));
  });

  test('photos only render one PNG frame without sound', () {
    final args = buildCollageArgs([photo('/a.png')], canvas, '000000', '/out.png', scale: 2 / 3);
    expect(args, isNot(contains('-loop')));
    expect(args.sublist(args.length - 3), ['-frames:v', '1', '/out.png']);
    expect(args[4], 'color=c=0x000000:s=720x1280:r=30');
    expect(args[args.indexOf('-filter_complex') + 1], endsWith('[o1]null[v]'));
  });

  test('a free collage gets the Videl mark, bottom right, above everything', () {
    final args = buildCollageArgs([video('/a.mp4')], canvas, '000000', '/out.mp4', mark: '/mark.png');
    final graph = args[args.indexOf('-filter_complex') + 1];
    expect(args, containsAllInOrder(['-i', '/a.mp4', '-loop', '1', '-framerate', '30', '-i', '/mark.png']));
    expect(graph, contains('[2:v]scale=238:-1,format=rgba,colorchannelmixer=aa=0.85[mk]'));
    expect(graph, contains('[o1][mk]overlay=W-w-32:H-h-32[om];[om]format=yuv420p[v]'));
  });

  test('one after another: each video and its sound wait for their turn', () {
    final items = [video('/a.mp4', duration: 2), video('/b.mp4', duration: 3)];
    final args = buildCollageArgs(items, canvas, '000000', '/out.mp4',
        audio: 'mix', loop: true, sequence: true);
    final graph = args[args.indexOf('-filter_complex') + 1];
    expect(args, isNot(contains('-stream_loop')));
    expect(graph, contains('[2:v]tpad=start_duration=2.000:start_mode=clone,'));
    expect(graph, isNot(contains('[1:v]tpad')));
    expect(graph, contains('[1:a]adelay=0:all=1[d1];[2:a]adelay=2000:all=1[d2]'));
    expect(graph, contains('[d1][d2]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0[a]'));
    expect(args, containsAllInOrder(['-map', '[a]', '-t', '5.000']));

    final one = buildCollageArgs(items, canvas, '000000', '/out.mp4', audio: 1, sequence: true);
    expect(one[one.indexOf('-filter_complex') + 1], contains('[2:a]adelay=2000:all=1[d2];[d2]anull[a]'));
    expect(one, containsAllInOrder(['-map', '[a]']));
  });
}
