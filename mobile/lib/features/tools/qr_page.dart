// QR Generator: a free tool (no jobAllowed, like the Downloader). Shared spec
// with the desktop and web apps. Create: segno (Chaquopy, videl_qr.py) makes the
// modules; QrPainter draws them for the preview and the PNG, qrSvg for the SVG.
// Read: zxing (MainActivity qr_decode) decodes a picked image, offline.
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;
import 'dart:ui' as ui;

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_colorpicker/flutter_colorpicker.dart';
import 'package:http/http.dart' as http;
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/native_bridges/python_runner.dart';
import '../../core/recent_jobs.dart';
import '../../core/theme/videl_theme.dart';

// ── Pure logic (tested in test/qr_test.dart) ─────────────────────────────────

const qrServer = 'https://i.videl.app';
const qrMaxUpload = 10 * 1024 * 1024;

const msgTooLong = 'Too much text for one QR code';
const msgWrongType = 'Use a JPG, PNG, WebP or GIF image';
const msgTooLarge = 'This image is too big. The limit is 10 MB.';
const msgRateLimited = 'Too many uploads. Try again in a minute.';
const msgUnreachable = "Can't reach Videl's server. Check your internet connection and try again.";
const msgLowContrast = 'Some phones may not read this code. Use a darker code colour on a light background.';
const msgNoCode = 'No QR code found. Try a sharper or larger picture.';
const msgDeleteLinkHint = 'Keep this link to delete the image later, even after closing Videl.';
const msgEmailHint =
    'Some phone cameras open only the address. Scanner apps and Google Lens usually fill the subject and message too.';

final _scheme = RegExp(r'^([a-z][a-z0-9+\-]*):(.*)$', caseSensitive: false, dotAll: true);

/// A link with no scheme gets `https://`. "host:8080/x" is a port, not a scheme.
String normalizeLink(String s) {
  final t = s.trim();
  if (t.isEmpty) return t;
  final m = _scheme.firstMatch(t);
  final port = m != null && m[1]!.toLowerCase() != 'tel' && RegExp(r'^\d+(/|$)').hasMatch(m[2]!);
  return m != null && !port ? t : 'https://$t';
}

/// WCAG contrast ratio, 1 to 21.
double contrastRatio(Color a, Color b) {
  final la = a.computeLuminance(), lb = b.computeLuminance();
  return (math.max(la, lb) + 0.05) / (math.min(la, lb) + 0.05);
}

/// Warn (never block): under 3:1, or modules lighter than the background.
bool lowContrast(Color dark, Color light) =>
    contrastRatio(dark, light) < 3 || dark.computeLuminance() > light.computeLuminance();

/// The upload Content-Type from the file's first bytes, or null if not allowed.
String? imageMime(List<int> b) {
  bool at(int i, List<int> sig) {
    if (b.length < i + sig.length) return false;
    for (var k = 0; k < sig.length; k++) {
      if (b[i + k] != sig[k]) return false;
    }
    return true;
  }

  if (at(0, [0xFF, 0xD8, 0xFF])) return 'image/jpeg';
  if (at(0, [0x89, 0x50, 0x4E, 0x47])) return 'image/png';
  if (at(0, ascii.encode('GIF8'))) return 'image/gif';
  if (at(0, ascii.encode('RIFF')) && at(8, ascii.encode('WEBP'))) return 'image/webp';
  return null;
}

// ── Version 2 payloads: byte-identical text on every platform ────────────────

/// Error level: H with a logo, else Q when Rounded, else M.
String qrLevel({required bool logo, required bool rounded}) => logo ? 'h' : (rounded ? 'q' : 'm');

enum WifiSecurity { wpa, wep, none }

String _wifiEsc(String s) => s.replaceAllMapped(RegExp(r'[\\;,":]'), (m) => '\\${m[0]}');

/// `WIFI:T:..;S:..;P:..;H:true;;`, or '' without a network name.
String wifiPayload(String ssid, String password, WifiSecurity sec, bool hidden) {
  if (ssid.isEmpty) return '';
  final t = switch (sec) { WifiSecurity.wpa => 'WPA', WifiSecurity.wep => 'WEP', WifiSecurity.none => 'nopass' };
  final pw = sec == WifiSecurity.none ? '' : 'P:${_wifiEsc(password)};';
  return 'WIFI:T:$t;S:${_wifiEsc(ssid)};$pw${hidden ? 'H:true;' : ''};';
}

String _vEsc(String s) => s
    .replaceAll('\\', '\\\\')
    .replaceAll(',', '\\,')
    .replaceAll(';', '\\;')
    .replaceAll(RegExp(r'\r\n|\r|\n'), '\\n');

/// vCard 3.0, CRLF lines, no CRLF after END; '' unless there is a name, phone or email.
/// Fields are trimmed (phone keyboards add a trailing space after a suggestion).
String vcardPayload({
  String first = '',
  String last = '',
  String phone = '',
  String email = '',
  String company = '',
  String title = '',
  String website = '',
  String address = '',
}) {
  final f = first.trim(), l = last.trim(), tel = phone.trim(), em = email.trim();
  final org = company.trim(), job = title.trim(), url = website.trim(), adr = address.trim();
  if (f.isEmpty && l.isEmpty && tel.isEmpty && em.isEmpty) return '';
  return [
    'BEGIN:VCARD',
    'VERSION:3.0',
    'N:${_vEsc(l)};${_vEsc(f)};;;',
    'FN:${_vEsc('$f $l'.trim())}',
    if (org.isNotEmpty) 'ORG:${_vEsc(org)}',
    if (job.isNotEmpty) 'TITLE:${_vEsc(job)}',
    if (tel.isNotEmpty) 'TEL;TYPE=CELL:${_vEsc(tel)}',
    if (em.isNotEmpty) 'EMAIL:${_vEsc(em)}',
    if (url.isNotEmpty) 'URL:${_vEsc(url)}',
    if (adr.isNotEmpty) 'ADR;TYPE=WORK:;;${_vEsc(adr)};;;;',
    'END:VCARD',
  ].join('\r\n');
}

/// RFC 3986 percent-encoding: only A-Z a-z 0-9 - . _ ~ stay; space is %20.
String _pct(String s) {
  final b = StringBuffer();
  for (final c in utf8.encode(s)) {
    final keep = (c >= 0x30 && c <= 0x39) || (c >= 0x41 && c <= 0x5A) || (c >= 0x61 && c <= 0x7A) ||
        c == 0x2D || c == 0x2E || c == 0x5F || c == 0x7E;
    b.write(keep ? String.fromCharCode(c) : '%${c.toRadixString(16).toUpperCase().padLeft(2, '0')}');
  }
  return b.toString();
}

/// `mailto:<address>?subject=..&body=..`, empty parameters left out; '' without an address.
String mailtoPayload(String address, String subject, String body) {
  final a = address.trim();
  if (a.isEmpty) return '';
  final q = [if (subject.isNotEmpty) 'subject=${_pct(subject)}', if (body.isNotEmpty) 'body=${_pct(body)}'];
  return q.isEmpty ? 'mailto:$a' : 'mailto:$a?${q.join('&')}';
}

/// `SMSTO:<number>:<message>`; the number keeps digits and one leading +. '' without digits.
String smsPayload(String number, String message) {
  final t = number.trim(), digits = t.replaceAll(RegExp(r'\D'), '');
  if (digits.isEmpty) return '';
  return 'SMSTO:${t.startsWith('+') ? '+' : ''}$digits:$message';
}

String qrDeleteLink(QrUpload u) => '$qrServer/d/${u.id}#${u.deleteToken}';

// ── Read: what a decoded payload is ──────────────────────────────────────────

enum QrKind { url, wifi, contact, email, sms, tel, text }

class QrInfo {
  QrInfo(this.kind, [this.fields = const {}]);
  final QrKind kind;
  final Map<String, String> fields;
}

/// `K:value;K:value;` with backslash escapes (WIFI: and MECARD: bodies).
Map<String, String> _keyValues(String s) {
  final out = <String, String>{};
  var i = 0;
  while (i < s.length) {
    final colon = s.indexOf(':', i);
    if (colon < 0) break;
    final v = StringBuffer();
    var j = colon + 1;
    for (; j < s.length && s[j] != ';'; j++) {
      if (s[j] == '\\' && j + 1 < s.length) j++;
      v.write(s[j]);
    }
    out.putIfAbsent(s.substring(i, colon).trim().toUpperCase(), () => v.toString());
    i = j + 1;
  }
  return out;
}

String _vUnesc(String s) => s.replaceAllMapped(RegExp(r'\\(.)'), (m) => 'nN'.contains(m[1]!) ? '\n' : m[1]!);

String _decode(String s) {
  try {
    return Uri.decodeComponent(s);
  } catch (_) {
    return s;
  }
}

QrInfo parseQrPayload(String text) {
  final t = text.trim(), up = t.toUpperCase();
  String after(String prefix) => t.substring(prefix.length);
  if (RegExp(r'^https?://', caseSensitive: false).hasMatch(t)) return QrInfo(QrKind.url);
  if (up.startsWith('WIFI:')) {
    final kv = _keyValues(after('WIFI:'));
    final sec = (kv['T'] ?? '').toUpperCase();
    return QrInfo(QrKind.wifi, {
      'ssid': kv['S'] ?? '',
      'security': sec.isEmpty || sec == 'NOPASS' ? 'None' : sec,
      'password': kv['P'] ?? '',
    });
  }
  if (up.startsWith('BEGIN:VCARD')) {
    String? line(String key) => RegExp('^$key(;[^:\r\n]*)?:(.*)\$', multiLine: true, caseSensitive: false)
        .firstMatch(t)?[2]
        ?.trim();
    var name = _vUnesc(line('FN') ?? '');
    if (name.isEmpty) {
      final n = (line('N') ?? '').split(';');
      name = _vUnesc('${n.length > 1 ? n[1] : ''} ${n[0]}'.trim());
    }
    return QrInfo(QrKind.contact, {'name': name});
  }
  if (up.startsWith('MECARD:')) {
    final n = (_keyValues(after('MECARD:'))['N'] ?? '').split(',');
    return QrInfo(QrKind.contact, {'name': n.reversed.join(' ').trim()});
  }
  if (up.startsWith('MAILTO:')) return QrInfo(QrKind.email, {'address': _decode(after('mailto:').split('?').first)});
  if (up.startsWith('SMSTO:')) {
    final rest = after('SMSTO:'), c = rest.indexOf(':');
    return QrInfo(QrKind.sms, {
      'number': c < 0 ? rest : rest.substring(0, c),
      'message': c < 0 ? '' : rest.substring(c + 1),
    });
  }
  if (up.startsWith('SMS:')) {
    final rest = after('sms:'), q = rest.indexOf('?');
    var msg = '';
    if (q >= 0) {
      try {
        msg = Uri.splitQueryString(rest.substring(q + 1))['body'] ?? '';
      } catch (_) {}
    }
    return QrInfo(QrKind.sms, {'number': _decode(q < 0 ? rest : rest.substring(0, q)), 'message': msg});
  }
  if (up.startsWith('TEL:')) return QrInfo(QrKind.tel, {'number': _decode(after('tel:'))});
  return QrInfo(QrKind.text);
}

class QrUploadError implements Exception {
  QrUploadError(this.status, [this.code = '']);
  final int status;
  final String code;
  @override
  String toString() => 'QrUploadError($status, $code)';
}

/// A plain message for anything an upload or delete can throw.
String qrUploadMessage(Object e) {
  if (e is QrUploadError) {
    if (e.status == 413 || e.code == 'too_large') return msgTooLarge;
    if (e.status == 400 || e.code == 'unsupported' || e.code == 'empty') return msgWrongType;
    if (e.status == 429 || e.code == 'rate_limited') return msgRateLimited;
  }
  return msgUnreachable; // no internet, timeout, 5xx, a reply we can't read
}

class QrUpload {
  QrUpload(this.url, this.id, this.deleteToken);
  final String url, id, deleteToken;
}

Future<QrUpload> uploadQrImage(Uint8List bytes, String mime, {http.Client? client}) async {
  final c = client ?? http.Client();
  try {
    final r = await c
        .post(Uri.parse('$qrServer/upload'), headers: {'Content-Type': mime}, body: bytes)
        .timeout(const Duration(seconds: 90));
    Map<String, dynamic> j = const {};
    try {
      j = jsonDecode(r.body) as Map<String, dynamic>;
    } catch (_) {}
    if (r.statusCode != 201) throw QrUploadError(r.statusCode, '${j['error'] ?? ''}');
    final url = '${j['url'] ?? ''}', id = '${j['id'] ?? ''}', tok = '${j['delete_token'] ?? ''}';
    if (!url.startsWith('https://') || id.isEmpty || tok.isEmpty) throw QrUploadError(r.statusCode, 'bad_reply');
    return QrUpload(url, id, tok);
  } finally {
    if (client == null) c.close();
  }
}

/// Throws unless the image is gone (deleted now: 204, or already gone: 404).
Future<void> deleteQrImage(QrUpload u, {http.Client? client}) async {
  final c = client ?? http.Client();
  try {
    final r = await c
        .delete(Uri.parse('$qrServer/${Uri.encodeComponent(u.id)}'), headers: {'X-Delete-Token': u.deleteToken})
        .timeout(const Duration(seconds: 30));
    if (r.statusCode != 204 && r.statusCode != 404) throw QrUploadError(r.statusCode);
  } finally {
    if (client == null) c.close();
  }
}

// ── Drawing ──────────────────────────────────────────────────────────────────

/// The three 7x7 finder patterns stay square in the Rounded style.
bool _finder(int x, int y, int n) => (x < 7 || x >= n - 7) && y < 7 || x < 7 && y >= n - 7;

enum QrFillKind { solid, linear, radial }

/// The code colour: one colour, or a gradient from [start] to [end].
class QrFill {
  const QrFill(this.start, [this.kind = QrFillKind.solid, this.end = const Color(0xFF7C3AED), this.angle = 45]);
  final Color start, end;
  final QrFillKind kind;
  final int angle; // linear only, degrees clockwise from left-to-right

  @override
  bool operator ==(Object other) =>
      other is QrFill && other.start == start && other.end == end && other.kind == kind && other.angle == angle;
  @override
  int get hashCode => Object.hash(start, end, kind, angle);
}

/// Gradient geometry in module units, quiet zone included (spec v3):
/// linear [x1, y1, x2, y2], radial [cx, cy, r].
List<double> qrGradientGeometry(QrFill f, int n) {
  final c = 4 + n / 2;
  if (f.kind == QrFillKind.radial) return [c, c, n / 2 * math.sqrt2];
  final a = f.angle * math.pi / 180, cs = math.cos(a), sn = math.sin(a), d = n / 2 * (cs.abs() + sn.abs());
  return [c - d * cs, c - d * sn, c + d * cs, c + d * sn];
}

/// The contrast warning for the code colour: either gradient colour can fail it.
bool fillLowContrast(QrFill f, Color light) =>
    lowContrast(f.start, light) || (f.kind != QrFillKind.solid && lowContrast(f.end, light));

/// Modules that touch the logo's shape, as y * n + x: a logo pixel with alpha
/// > 32 overlaps the module's cell grown by 0.5 module each side. [rgba] is the
/// logo bitmap (w x h), drawn fitted in the centred box of 22% of the code.
Set<int> logoMask(int n, Uint8List rgba, int w, int h) {
  final k = 0.22 * n / math.max(w, h); // modules per logo pixel
  final left = (n + 8) / 2 - w * k / 2, top = (n + 8) / 2 - h * k / 2;
  final out = <int>{};
  for (var y = 0; y < n; y++) {
    final py0 = math.max(0, ((y + 3.5 - top) / k).floor()), py1 = math.min(h, ((y + 5.5 - top) / k).ceil());
    if (py0 >= py1) continue;
    for (var x = 0; x < n; x++) {
      final px0 = math.max(0, ((x + 3.5 - left) / k).floor()), px1 = math.min(w, ((x + 5.5 - left) / k).ceil());
      search:
      for (var py = py0; py < py1; py++) {
        for (var px = px0; px < px1; px++) {
          if (rgba[(py * w + px) * 4 + 3] > 32) {
            out.add(y * n + x);
            break search;
          }
        }
      }
    }
  }
  return out;
}

/// [rows] are segno's modules ('0'/'1'), without the 4-module quiet zone.
/// [clear]: modules left out around the logo (see [logoMask]).
class QrPainter extends CustomPainter {
  QrPainter(this.rows, this.fill, this.light, this.logo, {this.rounded = false, this.clear = const {}});
  final List<String> rows;
  final QrFill fill;
  final Color light;
  final ui.Image? logo;
  final bool rounded;
  final Set<int> clear;

  @override
  void paint(Canvas canvas, Size size) {
    final n = rows.length, t = n + 8, s = size.width;
    // Module edges on whole pixels, no anti-aliasing: sharp at any export size.
    double e(int k) => (k * s / t).roundToDouble();
    final paint = Paint()..isAntiAlias = false;
    canvas.drawRect(Offset.zero & size, paint..color = light);
    // Rounded dots: anti-aliased circles (the PNG export is a canvas too).
    final dot = Paint();
    final md = s / t;
    final g = qrGradientGeometry(fill, n).map((v) => v * md).toList();
    for (final p in [paint, dot]) {
      p.color = fill.start;
      if (fill.kind == QrFillKind.linear) {
        p.shader = ui.Gradient.linear(Offset(g[0], g[1]), Offset(g[2], g[3]), [fill.start, fill.end]);
      } else if (fill.kind == QrFillKind.radial) {
        p.shader = ui.Gradient.radial(Offset(g[0], g[1]), g[2], [fill.start, fill.end]);
      }
    }
    final noLogo = logo == null;
    for (var y = 0; y < n; y++) {
      final row = rows[y];
      bool on(int x) => row.codeUnitAt(x) == 0x31 && (noLogo || !clear.contains(y * n + x));
      for (var x = 0; x < n; x++) {
        if (!on(x)) continue;
        if (rounded && !_finder(x, y, n)) {
          canvas.drawOval(Rect.fromLTWH((x + 4) * md, (y + 4) * md, md, md), dot);
          continue;
        }
        var end = x;
        while (end + 1 < n && on(end + 1) && (!rounded || _finder(end + 1, y, n))) {
          end++;
        }
        canvas.drawRect(Rect.fromLTRB(e(x + 4), e(y + 4), e(end + 5), e(y + 5)), paint);
        x = end;
      }
    }
    final img = logo;
    if (img == null) return;
    // No pad: the background shows through around the logo's outline.
    final box = 0.22 * n * md, c = Offset(s / 2, s / 2);
    final k = box / math.max(img.width, img.height);
    canvas.drawImageRect(
        img,
        Rect.fromLTWH(0, 0, img.width.toDouble(), img.height.toDouble()),
        Rect.fromCenter(center: c, width: img.width * k, height: img.height * k),
        Paint()..filterQuality = FilterQuality.high);
  }

  @override
  bool shouldRepaint(QrPainter o) =>
      o.rows != rows || o.fill != fill || o.light != light || o.logo != logo || o.rounded != rounded || o.clear != clear;
}

String _hex(Color c) =>
    '#${[c.r, c.g, c.b].map((v) => (v * 255).round().toRadixString(16).padLeft(2, '0')).join()}';

String _num(double v) => v.toStringAsFixed(3).replaceFirst(RegExp(r'\.?0+$'), '');

/// SVG per the shared spec: viewBox in modules (quiet zone included), one
/// background rect, every dark module in ONE path (a gradient via <defs>), then
/// the logo image; the modules in [clear] are left out around it (no pad).
String qrSvg(List<String> rows, QrFill fill, Color light, int size,
    {bool rounded = false, Uint8List? logoPng, Set<int> clear = const {}}) {
  final n = rows.length, w = n + 8, d = StringBuffer();
  for (var y = 0; y < n; y++) {
    final row = rows[y];
    bool on(int x) => row.codeUnitAt(x) == 0x31 && (logoPng == null || !clear.contains(y * n + x));
    for (var x = 0; x < n; x++) {
      if (!on(x)) continue;
      if (rounded && !_finder(x, y, n)) {
        d.write('M${x + 4} ${_num(y + 4.5)} a .5 .5 0 1 0 1 0 a .5 .5 0 1 0 -1 0 z');
        continue;
      }
      var end = x;
      while (end + 1 < n && on(end + 1) && (!rounded || _finder(end + 1, y, n))) {
        end++;
      }
      d.write('M${x + 4} ${y + 4} h ${end - x + 1} v 1 h -${end - x + 1} z');
      x = end;
    }
  }
  final out = StringBuffer('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 $w $w" width="$size" height="$size">')
    ..write('<rect width="$w" height="$w" fill="${_hex(light)}"/>');
  if (fill.kind != QrFillKind.solid) {
    final g = qrGradientGeometry(fill, n).map(_num).toList();
    final (tag, at) = fill.kind == QrFillKind.linear
        ? ('linearGradient', 'x1="${g[0]}" y1="${g[1]}" x2="${g[2]}" y2="${g[3]}"')
        : ('radialGradient', 'cx="${g[0]}" cy="${g[1]}" r="${g[2]}"');
    out.write('<defs><$tag id="qr-fill" gradientUnits="userSpaceOnUse" $at>'
        '<stop offset="0" stop-color="${_hex(fill.start)}"/><stop offset="1" stop-color="${_hex(fill.end)}"/>'
        '</$tag></defs>');
  }
  final paint = fill.kind == QrFillKind.solid ? _hex(fill.start) : 'url(#qr-fill)';
  out.write('<path fill="$paint"${rounded ? '' : ' shape-rendering="crispEdges"'} d="$d"/>');
  if (logoPng != null) {
    final box = 0.22 * n, c = w / 2;
    out.write('<image href="data:image/png;base64,${base64Encode(logoPng)}" x="${_num(c - box / 2)}" '
        'y="${_num(c - box / 2)}" width="${_num(box)}" height="${_num(box)}" '
        'preserveAspectRatio="xMidYMid meet"/>');
  }
  return (out..write('</svg>')).toString();
}

Future<Uint8List> qrPng(QrPainter painter, int size) async {
  final rec = ui.PictureRecorder();
  painter.paint(Canvas(rec), Size.square(size.toDouble()));
  final image = await rec.endRecording().toImage(size, size);
  final data = await image.toByteData(format: ui.ImageByteFormat.png);
  image.dispose();
  return data!.buffer.asUint8List();
}

Future<ui.Image> _decodeImage(Uint8List bytes) async {
  final codec = await ui.instantiateImageCodec(bytes, targetWidth: 512);
  return (await codec.getNextFrame()).image;
}

// ── Page ─────────────────────────────────────────────────────────────────────

enum _Mode { text, link, wifi, contact, email, sms, image }

class QrPage extends StatefulWidget {
  const QrPage({super.key});
  @override
  State<QrPage> createState() => _QrPageState();
}

class _QrPageState extends State<QrPage> {
  // Every text field of every mode, by key.
  final _f = {
    for (final k in [
      'text', 'link', 'ssid', 'wpass', 'first', 'last', 'phone', 'email', 'company', 'title', 'website', //
      'address', 'to', 'subject', 'body', 'number', 'message',
    ])
      k: TextEditingController(),
  };
  bool _read = false; // Create / Read
  _Mode _mode = _Mode.text;
  WifiSecurity _wifiSec = WifiSecurity.wpa;
  bool _wifiHidden = false;
  bool _withLogo = true; // Videl logo (default) or none
  bool _rounded = false; // dot style: Square (default) or Rounded
  Color _dark = const Color(0xFF2563EB); // solid colour, or the gradient's Start
  Color _end = const Color(0xFF7C3AED);
  QrFillKind _fillKind = QrFillKind.solid;
  int _angle = 45;
  Color _light = Colors.white;
  int _size = 1024;

  ui.Image? _videlLogo;
  Uint8List? _logoRgba; // the same 512 px bitmap, for logoMask
  List<String>? _maskRows; // _mask was computed for these rows
  Set<int> _mask = const {};
  List<String>? _rows;
  String _problem = ''; // under the preview: too long, failed
  Timer? _debounce;
  int _seq = 0;

  // Image mode: picked file (not uploaded until the user confirms), then the upload.
  String? _imgPath;
  QrUpload? _upload;
  String? _uploadedPath; // a newer pick needs its own upload
  bool _uploading = false;
  String _imgStatus = '';

  bool _busy = false;
  String _status = '';

  // Read: the picked picture and what was found in it.
  String? _readPath;
  List<String>? _found;
  bool _reading = false;
  String _readStatus = '';

  String _v(String k) => _f[k]!.text;

  String get _content => switch (_mode) {
        _Mode.text => _v('text'),
        _Mode.link => normalizeLink(_v('link')),
        _Mode.wifi => wifiPayload(_v('ssid'), _v('wpass'), _wifiSec, _wifiHidden),
        _Mode.contact => vcardPayload(
            first: _v('first'),
            last: _v('last'),
            phone: _v('phone'),
            email: _v('email'),
            company: _v('company'),
            title: _v('title'),
            website: _v('website'),
            address: _v('address')),
        _Mode.email => mailtoPayload(_v('to'), _v('subject'), _v('body')),
        _Mode.sms => smsPayload(_v('number'), _v('message')),
        _Mode.image => _upload?.url ?? '',
      };

  String get _emptyHint => switch (_mode) {
        _Mode.wifi => 'Type the network name to make a code',
        _Mode.contact => 'Type a name, phone or email to make a code',
        _Mode.email => 'Type an email address to make a code',
        _Mode.sms => 'Type a phone number to make a code',
        _Mode.image => 'Upload an image to make its code',
        _ => 'Type something to make a code',
      };

  @override
  void initState() {
    super.initState();
    rootBundle.load('assets/videl_logo.png').then((d) async {
      final img = await _decodeImage(d.buffer.asUint8List());
      final rgba = (await img.toByteData())!.buffer.asUint8List();
      if (mounted) {
        setState(() {
          _videlLogo = img;
          _logoRgba = rgba;
        });
      }
    });
  }

  @override
  void dispose() {
    _debounce?.cancel();
    for (final c in _f.values) {
      c.dispose();
    }
    super.dispose();
  }

  /// Rebuild the modules shortly after the last change (typing, mode, logo, style).
  void _refresh() {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 200), () async {
      final seq = ++_seq, content = _content;
      if (content.isEmpty) {
        setState(() {
          _rows = null;
          _problem = '';
        });
        return;
      }
      try {
        final rows = await PythonRunner.qrMatrix(content, qrLevel(logo: _withLogo, rounded: _rounded));
        if (!mounted || seq != _seq) return;
        setState(() {
          _rows = rows;
          _problem = rows == null ? msgTooLong : '';
        });
      } catch (e) {
        if (mounted && seq == _seq) setState(() => _problem = 'Failed: $e');
      }
    });
  }

  void _copy(String text, [String what = 'Copied']) {
    Clipboard.setData(ClipboardData(text: text));
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(what), duration: const Duration(seconds: 2)));
  }

  Future<void> _open(String uri) async {
    var ok = false;
    try {
      ok = await launchUrl(Uri.parse(uri), mode: LaunchMode.externalApplication);
    } catch (_) {}
    if (!ok && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('No app on this phone can open it.')));
    }
  }

  Future<void> _pickImage() async {
    final r = await FilePicker.platform.pickFiles(type: FileType.image);
    final path = r?.files.single.path;
    if (path == null) return;
    setState(() {
      _imgPath = path;
      _imgStatus = '';
    });
  }

  /// The bytes to upload: metadata removed (EXIF incl. GPS, XMP, comments) after
  /// applying the EXIF rotation. GIF goes as is; HEIC etc. become JPEG.
  Future<(Uint8List, String)> _cleanImage(String path) async {
    final bytes = await File(path).readAsBytes();
    final mime = imageMime(bytes);
    if (mime == 'image/gif') return (bytes, mime!);
    final tmp = (await getTemporaryDirectory()).path;
    try {
      if (mime == null) {
        // Android's decoder applies the rotation; the JPEG it writes has no metadata.
        final out = p.join(tmp, 'qr_upload.jpg');
        await PythonRunner.imageConvert(path, out, 'jpg');
        return (await File(out).readAsBytes(), 'image/jpeg');
      }
      final fmt = mime.substring(6); // jpeg | png | webp
      final out = p.join(tmp, 'qr_upload.$fmt');
      await PythonRunner.stripMetadata(path, out, fmt);
      return (await File(out).readAsBytes(), mime);
    } catch (_) {
      throw QrUploadError(400, 'unsupported'); // never upload the original instead
    }
  }

  Future<void> _uploadImage() async {
    final path = _imgPath;
    if (path == null) return;
    setState(() {
      _uploading = true;
      _imgStatus = 'Uploading...';
    });
    try {
      final (bytes, mime) = await _cleanImage(path);
      if (bytes.length > qrMaxUpload) throw QrUploadError(413, 'too_large');
      final up = await uploadQrImage(bytes, mime);
      if (!mounted) return;
      setState(() {
        _upload = up;
        _uploadedPath = path;
        _imgStatus = '';
      });
      _refresh();
    } catch (e) {
      if (mounted) setState(() => _imgStatus = qrUploadMessage(e));
    } finally {
      if (mounted) setState(() => _uploading = false);
    }
  }

  Future<void> _deleteUpload() async {
    final up = _upload;
    if (up == null) return;
    setState(() => _uploading = true);
    try {
      await deleteQrImage(up);
      if (!mounted) return;
      setState(() {
        _upload = null;
        _imgStatus = 'Deleted from the server.';
      });
      _refresh();
    } catch (e) {
      if (mounted) {
        setState(() => _imgStatus = e is QrUploadError && e.status == 403
            ? "The server didn't accept the delete key."
            : qrUploadMessage(e));
      }
    } finally {
      if (mounted) setState(() => _uploading = false);
    }
  }

  Future<void> _pickToRead() async {
    final r = await FilePicker.platform.pickFiles(type: FileType.image);
    final path = r?.files.single.path;
    if (path == null) return;
    setState(() {
      _readPath = path;
      _found = null;
      _reading = true;
      _readStatus = '';
    });
    try {
      final found = await PythonRunner.qrDecode(path);
      if (!mounted) return;
      setState(() {
        _found = found;
        _readStatus = found.isEmpty ? msgNoCode : '';
      });
    } catch (e) {
      if (mounted) setState(() => _readStatus = msgNoCode);
    } finally {
      if (mounted) setState(() => _reading = false);
    }
  }

  QrPainter? get _painter {
    final rows = _rows, logo = _withLogo ? _videlLogo : null, rgba = _logoRgba;
    if (rows == null) return null;
    // Once per new code, not on every repaint while a colour is dragged.
    if (logo != null && rgba != null && !identical(rows, _maskRows)) {
      _maskRows = rows;
      _mask = logoMask(rows.length, rgba, logo.width, logo.height);
    }
    return QrPainter(rows, QrFill(_dark, _fillKind, _end, _angle), _light, logo,
        rounded: _rounded, clear: logo == null ? const {} : _mask);
  }

  Future<Uint8List> _bytes(QrPainter painter, bool svg) async {
    if (!svg) return qrPng(painter, _size);
    final logo = painter.logo;
    final png = logo == null ? null : (await logo.toByteData(format: ui.ImageByteFormat.png))!.buffer.asUint8List();
    return utf8.encode(
        qrSvg(painter.rows, painter.fill, _light, _size, rounded: _rounded, logoPng: png, clear: painter.clear));
  }

  Future<void> _save({bool svg = false}) async {
    final painter = _painter;
    if (painter == null) return;
    if (!await Permission.manageExternalStorage.isGranted) {
      final r = await Permission.manageExternalStorage.request();
      if (r.isPermanentlyDenied) await openAppSettings();
      if (!r.isGranted) {
        setState(() => _status = 'Storage permission required');
        return;
      }
    }
    setState(() => _busy = true);
    final t = DateTime.now();
    String two(int v) => v.toString().padLeft(2, '0');
    final stamp = '${t.year}${two(t.month)}${two(t.day)}_${two(t.hour)}${two(t.minute)}${two(t.second)}';
    // SVG goes to Download: in Pictures the gallery and photo picker show it as a broken tile.
    final outDir = '/storage/emulated/0/${svg ? 'Download' : 'Pictures'}/Videl';
    final out = p.join(outDir, 'qr_$stamp.${svg ? 'svg' : 'png'}');
    var ok = false;
    try {
      await Directory(outDir).create(recursive: true);
      await File(out).writeAsBytes(await _bytes(painter, svg));
      await PythonRunner.mediaScan(out);
      ok = true;
      if (mounted) setState(() => _status = 'Saved · ${svg ? 'Download' : 'Pictures'}/Videl/${p.basename(out)}');
    } catch (e) {
      if (mounted) setState(() => _status = 'Failed: $e');
    } finally {
      await RecentJobs.add(RecentJob(
          tool: 'qr', input: _content, output: ok ? out : '', status: ok ? 'success' : 'failed'));
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _share({bool svg = false}) async {
    final painter = _painter;
    if (painter == null) return;
    setState(() => _busy = true);
    try {
      final f = File(p.join((await getTemporaryDirectory()).path, svg ? 'videl-qr.svg' : 'videl-qr.png'));
      await f.writeAsBytes(await _bytes(painter, svg));
      await PythonRunner.shareFile(f.path, svg ? 'image/svg+xml' : 'image/png');
    } catch (e) {
      if (mounted) setState(() => _status = 'Failed: $e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// Live: the code (page and a small copy in the dialog, which covers the page
  /// preview) follows the picker while dragging; Cancel puts the old colour back.
  Future<void> _pickColor(String title, Color current, ValueChanged<Color> onPicked) async {
    // ColorPicker resets to pickerHsvColor on every rebuild: keep it current.
    var hsv = HSVColor.fromColor(current);
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: VidelColors.surface,
        title: Text(title),
        content: SingleChildScrollView(
          child: StatefulBuilder(
            builder: (ctx, setDialog) {
              final painter = _painter;
              return Column(mainAxisSize: MainAxisSize.min, children: [
                if (painter != null)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 12),
                    child: ClipRRect(
                      borderRadius: BorderRadius.circular(8),
                      child: SizedBox.square(dimension: 96, child: CustomPaint(painter: painter)),
                    ),
                  ),
                ColorPicker(
                  pickerColor: current,
                  pickerHsvColor: hsv,
                  onColorChanged: (_) {},
                  onHsvColorChanged: (h) {
                    hsv = h;
                    setState(() => onPicked(h.toColor()));
                    setDialog(() {});
                  },
                  paletteType: PaletteType.hsvWithHue,
                  enableAlpha: false,
                  labelTypes: const [],
                  hexInputBar: true,
                  displayThumbColor: true,
                ),
              ]);
            },
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('OK')),
        ],
      ),
    );
    if (ok != true && mounted) setState(() => onPicked(current));
  }

  // ── UI ──────────────────────────────────────────────────────────────────────

  static Widget _label(String s) => Padding(
        padding: const EdgeInsets.only(top: 16, bottom: 8),
        child: Text(s, style: const TextStyle(fontWeight: FontWeight.w600)),
      );

  Widget _chips<T>(List<(T, String)> items, T value, ValueChanged<T> onPick) => Wrap(
        spacing: 8,
        runSpacing: 8,
        children: [
          for (final (v, label) in items)
            ChoiceChip(
              label: Text(label),
              selected: value == v,
              selectedColor: VidelColors.accent.withValues(alpha: 0.3),
              onSelected: (_) => onPick(v),
            ),
        ],
      );

  Widget _field(String k, String label, {TextInputType? type, int maxLines = 1, String? hint}) => Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: TextField(
          controller: _f[k],
          keyboardType: type ?? (maxLines > 1 ? TextInputType.multiline : null),
          minLines: 1,
          maxLines: maxLines,
          autocorrect: type == null,
          decoration: InputDecoration(labelText: label, hintText: hint),
          onChanged: (_) => _refresh(),
        ),
      );

  /// Seven modes don't fit one row of pills on a phone: two segmented rows
  /// that share one selection (labels only: with icons "Contact" wraps).
  Widget _modeRow(List<(_Mode, String)> items) => SegmentedButton<_Mode>(
        showSelectedIcon: false,
        emptySelectionAllowed: true,
        segments: [
          for (final (m, label) in items) ButtonSegment(value: m, label: Text(label)),
        ],
        selected: items.any((i) => i.$1 == _mode) ? {_mode} : const {},
        onSelectionChanged: (s) {
          if (s.isEmpty) return; // tapping the selected one keeps it
          setState(() => _mode = s.first);
          _refresh();
        },
      );

  Widget _swatch(String label, Color c, ValueChanged<Color> onPicked) => Expanded(
        child: InkWell(
          onTap: () => _pickColor(label, c, onPicked),
          borderRadius: BorderRadius.circular(10),
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: Row(children: [
              Container(
                width: 32,
                height: 32,
                decoration: BoxDecoration(
                  color: c,
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: VidelColors.border),
                ),
              ),
              const SizedBox(width: 10),
              Flexible(child: Text(label)),
            ]),
          ),
        ),
      );

  Widget _wifiSection() => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        _field('ssid', 'Network name', type: TextInputType.text),
        if (_wifiSec != WifiSecurity.none) _field('wpass', 'Password', type: TextInputType.visiblePassword),
        _chips([(WifiSecurity.wpa, 'WPA/WPA2/WPA3'), (WifiSecurity.wep, 'WEP'), (WifiSecurity.none, 'None')],
            _wifiSec, (s) {
          setState(() => _wifiSec = s);
          _refresh();
        }),
        CheckboxListTile(
          value: _wifiHidden,
          contentPadding: EdgeInsets.zero,
          controlAffinity: ListTileControlAffinity.leading,
          title: const Text('Hidden network'),
          onChanged: (v) {
            setState(() => _wifiHidden = v ?? false);
            _refresh();
          },
        ),
      ]);

  Widget _contactSection() => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Row(children: [
          Expanded(child: _field('first', 'First name')),
          const SizedBox(width: 10),
          Expanded(child: _field('last', 'Last name')),
        ]),
        _field('phone', 'Phone', type: TextInputType.phone),
        _field('email', 'Email', type: TextInputType.emailAddress),
        _field('company', 'Company'),
        _field('title', 'Job title'),
        _field('website', 'Website', type: TextInputType.url),
        _field('address', 'Address'),
      ]);

  Widget _imageSection() {
    final up = _upload;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      OutlinedButton.icon(
        onPressed: _uploading ? null : _pickImage,
        icon: const Icon(Icons.image_outlined),
        label: Text(_imgPath == null ? 'Pick image' : 'Change image'),
      ),
      if (_imgPath != null) ...[
        const SizedBox(height: 10),
        ClipRRect(
          borderRadius: BorderRadius.circular(12),
          child: Image.file(File(_imgPath!), height: 140, fit: BoxFit.cover,
              errorBuilder: (_, __, ___) => Text(p.basename(_imgPath!))),
        ),
        if (up == null || _uploadedPath != _imgPath) ...[
          const SizedBox(height: 10),
          const Text(
              "This image will be uploaded to Videl's server. Anyone with the code can open it. "
              'It is deleted automatically after 30 days.',
              style: TextStyle(color: VidelColors.textSecondary, height: 1.4)),
          const SizedBox(height: 10),
          ElevatedButton.icon(
            onPressed: _uploading ? null : _uploadImage,
            icon: const Icon(Icons.cloud_upload_rounded),
            label: const Text('Upload image'),
          ),
        ],
      ],
      if (up != null) ...[
        const SizedBox(height: 10),
        Row(children: [
          Expanded(child: SelectableText(up.url, style: const TextStyle(color: VidelColors.accentLight))),
          IconButton(
            tooltip: 'Copy link',
            icon: const Icon(Icons.copy_rounded, size: 18),
            onPressed: () => _copy(up.url),
          ),
        ]),
        OutlinedButton.icon(
          onPressed: _uploading ? null : _deleteUpload,
          icon: const Icon(Icons.delete_outline_rounded),
          label: const Text('Delete from server'),
        ),
        const SizedBox(height: 8),
        OutlinedButton.icon(
          onPressed: () => _copy(qrDeleteLink(up), 'Delete link copied'),
          icon: const Icon(Icons.link_rounded),
          label: const Text('Copy delete link'),
        ),
        const Padding(
          padding: EdgeInsets.only(top: 6),
          child: Text(msgDeleteLinkHint, style: TextStyle(color: VidelColors.textSecondary, fontSize: 12)),
        ),
      ],
      if (_uploading) const Padding(padding: EdgeInsets.only(top: 8), child: LinearProgressIndicator()),
      if (_imgStatus.isNotEmpty)
        Padding(
          padding: const EdgeInsets.only(top: 8),
          child: Text(_imgStatus, style: const TextStyle(color: VidelColors.textSecondary)),
        ),
    ]);
  }

  Widget _resultCard(String text) {
    final info = parseQrPayload(text), f = info.fields;
    String field(String k) => f[k] ?? '';
    final (title, details) = switch (info.kind) {
      QrKind.url => ('Link', <String>[]),
      QrKind.wifi => ('Wi-Fi', ['Network: ${field('ssid')}', 'Security: ${field('security')}']),
      QrKind.contact => ('Contact', [if (field('name').isNotEmpty) field('name')]),
      QrKind.email => ('Email', [field('address')]),
      QrKind.sms => ('SMS', ['To: ${field('number')}', if (field('message').isNotEmpty) field('message')]),
      QrKind.tel => ('Phone', [field('number')]),
      QrKind.text => ('Text', <String>[]),
    };
    Widget btn(String label, IconData icon, VoidCallback onTap) =>
        OutlinedButton.icon(onPressed: onTap, icon: Icon(icon, size: 18), label: Text(label));
    return Container(
      margin: const EdgeInsets.only(top: 12),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: VidelColors.surface,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: VidelColors.border),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text(title, style: const TextStyle(fontWeight: FontWeight.w600)),
        for (final d in details) Padding(padding: const EdgeInsets.only(top: 4), child: Text(d)),
        const SizedBox(height: 8),
        SelectableText(text, style: const TextStyle(color: VidelColors.textSecondary, fontSize: 13)),
        const SizedBox(height: 10),
        Wrap(spacing: 8, runSpacing: 8, children: [
          if (info.kind == QrKind.url) btn('Open link', Icons.open_in_new_rounded, () => _open(text.trim())),
          if (info.kind == QrKind.email) btn('Open email app', Icons.mail_outline_rounded, () => _open(text.trim())),
          if (info.kind == QrKind.wifi)
            btn('Copy password', Icons.key_rounded, () => _copy(field('password'), 'Password copied')),
          btn(info.kind == QrKind.url || info.kind == QrKind.email || info.kind == QrKind.sms || info.kind == QrKind.tel
                  ? 'Copy'
                  : 'Copy text',
              Icons.copy_rounded, () => _copy(text)),
        ]),
      ]),
    );
  }

  Widget _readSection() => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        ElevatedButton.icon(
          onPressed: _reading ? null : _pickToRead,
          icon: const Icon(Icons.photo_library_outlined),
          label: Text(_readPath == null ? 'Pick image' : 'Pick another image'),
        ),
        const SizedBox(height: 8),
        const Text('The picture is read on this phone. Nothing is uploaded.',
            style: TextStyle(color: VidelColors.textSecondary, fontSize: 12)),
        if (_readPath != null) ...[
          const SizedBox(height: 12),
          ClipRRect(
            borderRadius: BorderRadius.circular(12),
            child: Image.file(File(_readPath!), height: 180, fit: BoxFit.contain,
                errorBuilder: (_, __, ___) => Text(p.basename(_readPath!))),
          ),
        ],
        if (_reading) const Padding(padding: EdgeInsets.only(top: 12), child: LinearProgressIndicator()),
        if (_readStatus.isNotEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 12),
            child: Text(_readStatus, style: const TextStyle(color: VidelColors.warning)),
          ),
        for (final t in _found ?? const <String>[]) _resultCard(t),
      ]);

  Widget _createSection() {
    final painter = _painter;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 260),
          child: AspectRatio(
            aspectRatio: 1,
            child: ClipRRect(
              borderRadius: BorderRadius.circular(12),
              child: painter != null
                  ? CustomPaint(painter: painter)
                  : Container(
                      color: VidelColors.surface,
                      alignment: Alignment.center,
                      padding: const EdgeInsets.all(20),
                      child: Text(
                        _problem.isNotEmpty ? _problem : _emptyHint,
                        textAlign: TextAlign.center,
                        style: TextStyle(color: _problem.isNotEmpty ? VidelColors.warning : VidelColors.textMuted),
                      ),
                    ),
            ),
          ),
        ),
      ),
      if (painter != null && _problem.isNotEmpty)
        Padding(
          padding: const EdgeInsets.only(top: 8),
          child: Text(_problem, textAlign: TextAlign.center, style: const TextStyle(color: VidelColors.warning)),
        ),
      _label('Content'),
      _modeRow(const [
        (_Mode.text, 'Text'),
        (_Mode.link, 'Link'),
        (_Mode.wifi, 'Wi-Fi'),
        (_Mode.contact, 'Contact'),
      ]),
      const SizedBox(height: 8),
      _modeRow(const [
        (_Mode.email, 'Email'),
        (_Mode.sms, 'SMS'),
        (_Mode.image, 'Image'),
      ]),
      const SizedBox(height: 12),
      switch (_mode) {
        _Mode.text => _field('text', 'Text', maxLines: 6, hint: 'Any text'),
        _Mode.link => _field('link', 'Link', type: TextInputType.url, hint: 'videl.app'),
        _Mode.wifi => _wifiSection(),
        _Mode.contact => _contactSection(),
        _Mode.email => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            _field('to', 'Email address', type: TextInputType.emailAddress),
            _field('subject', 'Subject'),
            _field('body', 'Message', maxLines: 5),
            const Text(msgEmailHint, style: TextStyle(color: VidelColors.textSecondary, fontSize: 12)),
          ]),
        _Mode.sms => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            _field('number', 'Phone number', type: TextInputType.phone),
            _field('message', 'Message', maxLines: 5),
          ]),
        _Mode.image => _imageSection(),
      },
      _label('Centre logo'),
      _chips([(true, 'Videl logo'), (false, 'No logo')], _withLogo, (l) {
        setState(() => _withLogo = l);
        _refresh();
      }),
      _label('Dot style'),
      _chips([(false, 'Square'), (true, 'Rounded')], _rounded, (r) {
        setState(() => _rounded = r);
        _refresh();
      }),
      _label('Code colour'),
      _chips([(QrFillKind.solid, 'Solid'), (QrFillKind.linear, 'Linear'), (QrFillKind.radial, 'Radial')], _fillKind,
          (k) => setState(() => _fillKind = k)),
      const SizedBox(height: 8),
      if (_fillKind == QrFillKind.solid)
        Row(children: [
          _swatch('Code colour', _dark, (c) => _dark = c),
          _swatch('Background', _light, (c) => _light = c),
        ])
      else ...[
        Row(children: [
          _swatch('Start', _dark, (c) => _dark = c),
          _swatch('End', _end, (c) => _end = c),
        ]),
        if (_fillKind == QrFillKind.linear)
          Row(children: [
            const Text('Angle'),
            Expanded(
              child: Slider(
                value: _angle.toDouble(),
                max: 359,
                divisions: 359,
                onChanged: (v) => setState(() => _angle = v.round()),
              ),
            ),
            SizedBox(width: 40, child: Text('$_angle°', textAlign: TextAlign.end)),
          ]),
        Row(children: [_swatch('Background', _light, (c) => _light = c), const Spacer()]),
      ],
      if (fillLowContrast(QrFill(_dark, _fillKind, _end), _light))
        const Padding(
          padding: EdgeInsets.only(top: 6),
          child: Text(msgLowContrast, style: TextStyle(color: VidelColors.warning, fontSize: 12)),
        ),
      _label('Size'),
      _chips([for (final s in [512, 1024, 2048]) (s, '$s px')], _size, (s) => setState(() => _size = s)),
      const SizedBox(height: 20),
      Row(children: [
        Expanded(
          child: ElevatedButton.icon(
            onPressed: (_busy || painter == null) ? null : _save,
            icon: const Icon(Icons.save_alt_rounded),
            label: const Text('Save PNG'),
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: ElevatedButton.icon(
            onPressed: (_busy || painter == null) ? null : () => _save(svg: true),
            icon: const Icon(Icons.save_alt_rounded),
            label: const Text('Save SVG'),
          ),
        ),
      ]),
      const SizedBox(height: 10),
      Row(children: [
        Expanded(
          child: OutlinedButton.icon(
            onPressed: (_busy || painter == null) ? null : _share,
            icon: const Icon(Icons.share_rounded),
            label: const Text('Share'),
          ),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: OutlinedButton.icon(
            onPressed: (_busy || painter == null) ? null : () => _share(svg: true),
            icon: const Icon(Icons.share_rounded),
            label: const Text('Share SVG'),
          ),
        ),
      ]),
      if (_status.isNotEmpty)
        Padding(
          padding: const EdgeInsets.only(top: 12),
          child: Text(_status, style: const TextStyle(color: VidelColors.textSecondary)),
        ),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('QR Generator')),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          SegmentedButton<bool>(
            showSelectedIcon: false,
            segments: const [
              ButtonSegment(value: false, icon: Icon(Icons.qr_code_2_rounded), label: Text('Create')),
              ButtonSegment(value: true, icon: Icon(Icons.qr_code_scanner_rounded), label: Text('Read')),
            ],
            selected: {_read},
            onSelectionChanged: (s) => setState(() => _read = s.first),
          ),
          const SizedBox(height: 16),
          _read ? _readSection() : _createSection(),
        ]),
      ),
    );
  }
}
