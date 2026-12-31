import 'dart:async';
import 'dart:convert';

import 'package:flutter/services.dart';

// MethodChannel bridge to Kotlin side that wraps Chaquopy + yt-dlp.
// Kotlin counterpart lives at android/app/src/main/kotlin/com/videl/mobile/PythonBridge.kt
class PythonRunner {
  static const _ch = MethodChannel('videl/python');
  static const _events = EventChannel('videl/python/events');

  // Returns {title, duration, formats: [...]}.
  static Future<Map<String, dynamic>> ytdlpFormats(String url) async {
    final raw = await _ch.invokeMethod<String>('ytdlp_formats', {'url': url});
    if (raw == null || raw.isEmpty) return {'title': '', 'formats': []};
    return jsonDecode(raw) as Map<String, dynamic>;
  }

  // Returns final output path on success.
  static Future<String> ytdlpDownload({
    required String url,
    required String outDir,
    String? format,
  }) async {
    final res = await _ch.invokeMethod<String>('ytdlp_download', {
      'url': url,
      'out_dir': outDir,
      'format': format ?? 'b',
    });
    return res ?? '';
  }

  // Stream of progress events: {'job_id': ..., 'pct': 0.0-100.0, 'speed': '...'}.
  static Stream<Map<String, dynamic>> progress() => _events
      .receiveBroadcastStream()
      .map((e) => Map<String, dynamic>.from(e as Map));

  // Notify MediaStore so file appears in Photos/Gallery.
  // Instagram sign-in (InstagramLoginActivity.kt): stories need a signed-in
  // session, which the downloads then pass to yt-dlp.
  static Future<bool> igSignedIn() async =>
      await _ch.invokeMethod<bool>('ig_signed_in') ?? false;
  static Future<bool> igSignIn() async =>
      await _ch.invokeMethod<bool>('ig_sign_in') ?? false;
  static Future<void> igSignOut() => _ch.invokeMethod('ig_sign_out').then((_) {});

  // HEIC/HEIF -> JPG or PNG by Android's own decoder (MainActivity.kt).
  static Future<void> imageConvert(String src, String out, String format) =>
      _ch.invokeMethod('image_convert', {'src': src, 'out': out, 'format': format});

  // A small JPEG frame of a video for file lists (MainActivity.kt), or null.
  static Future<Uint8List?> videoThumb(String path, {int size = 240}) =>
      _ch.invokeMethod<Uint8List>('video_thumb', {'path': path, 'size': size}).catchError((_) => null);

  // QR modules from segno (videl_qr.py): rows of '0'/'1', no quiet zone.
  // Null when the text is too long for one QR code. [level] is 'm', 'q' or 'h'.
  static Future<List<String>?> qrMatrix(String text, String level) async {
    final raw = await _ch.invokeMethod<String>('qr_matrix', {'text': text, 'level': level});
    return (raw == null || raw.isEmpty) ? null : raw.split('\n');
  }

  // QR Read: the text of every QR code in a picture (zxing, MainActivity.kt).
  static Future<List<String>> qrDecode(String path) async =>
      (await _ch.invokeListMethod<String>('qr_decode', {'path': path})) ?? const [];

  // A copy of a JPEG/PNG/WebP with the EXIF rotation applied and no metadata.
  static Future<void> stripMetadata(String src, String out, String format) =>
      _ch.invokeMethod('strip_metadata', {'src': src, 'out': out, 'format': format});

  // Android share sheet for a file inside the app's cache directory.
  static Future<void> shareFile(String path, String mime) =>
      _ch.invokeMethod('share_file', {'path': path, 'mime': mime}).then((_) {});

  static Future<void> mediaScan(String path) async {
    await _ch.invokeMethod('media_scan', {'path': path});
  }

  // Foreground service controls — keeps process alive during downloads.
  static Future<void> fgStart() => _ch.invokeMethod('fg_start').then((_) {});
  static Future<void> fgStop() => _ch.invokeMethod('fg_stop').then((_) {});
  static Future<void> fgUpdate(
          {required String title, required String text, int pct = -1}) =>
      _ch.invokeMethod('fg_update',
          {'title': title, 'text': text, 'pct': pct}).then((_) {});
}

class ShareBridge {
  static const _ch = MethodChannel('videl/share');

  // URL pending from a SEND/VIEW intent (one-shot).
  static Future<String?> pending() async =>
      _ch.invokeMethod<String>('get_pending');

  // Stream of URLs shared while app is already running.
  static Stream<String> incoming() {
    final ctrl = StreamController<String>.broadcast();
    _ch.setMethodCallHandler((call) async {
      if (call.method == 'shared' && call.arguments is String) {
        ctrl.add(call.arguments as String);
      }
    });
    return ctrl.stream;
  }
}
