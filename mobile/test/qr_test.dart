import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:videl_mobile/features/tools/qr_page.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('normalizeLink adds https only when there is no scheme', () {
    expect(normalizeLink(' videl.app '), 'https://videl.app');
    expect(normalizeLink('www.x.com/a?b=1'), 'https://www.x.com/a?b=1');
    expect(normalizeLink('http://x.com'), 'http://x.com');
    expect(normalizeLink('HTTPS://x.com'), 'HTTPS://x.com');
    expect(normalizeLink('mailto:a@b.com'), 'mailto:a@b.com');
    expect(normalizeLink('tel:123456'), 'tel:123456');
    expect(normalizeLink('localhost:8080/x'), 'https://localhost:8080/x');
    expect(normalizeLink('videl.app:8080'), 'https://videl.app:8080');
    expect(normalizeLink('  '), '');
  });

  test('contrast warning', () {
    expect(contrastRatio(Colors.black, Colors.white), closeTo(21, 0.01));
    expect(lowContrast(const Color(0xFF2563EB), Colors.white), isFalse); // defaults: 5.2:1
    expect(lowContrast(const Color(0xFFFFEB3B), Colors.white), isTrue); // too pale
    expect(lowContrast(Colors.white, Colors.black), isTrue); // inverted
  });

  test('imageMime sniffs the allowed types only', () {
    expect(imageMime([0xFF, 0xD8, 0xFF, 0xE0]), 'image/jpeg');
    expect(imageMime([0x89, 0x50, 0x4E, 0x47, 0x0D]), 'image/png');
    expect(imageMime(ascii.encode('GIF89a')), 'image/gif');
    expect(imageMime(ascii.encode('RIFF\x00\x00\x00\x00WEBPVP8 ')), 'image/webp');
    expect(imageMime(ascii.encode('RIFF\x00\x00\x00\x00WAVE')), isNull);
    expect(imageMime([0, 0, 0, 0x18, 0x66, 0x74, 0x79, 0x70]), isNull); // HEIC
    expect(imageMime([]), isNull);
  });

  test('upload errors map to plain messages', () {
    expect(qrUploadMessage(QrUploadError(413, 'too_large')), msgTooLarge);
    expect(qrUploadMessage(QrUploadError(400, 'unsupported')), msgWrongType);
    expect(qrUploadMessage(QrUploadError(400, 'empty')), msgWrongType);
    expect(qrUploadMessage(QrUploadError(429, 'rate_limited')), msgRateLimited);
    expect(qrUploadMessage(QrUploadError(502)), msgUnreachable);
    expect(qrUploadMessage(const SocketException('no route')), msgUnreachable);
    expect(qrUploadMessage(http.ClientException('x')), msgUnreachable);
  });

  test('upload and delete follow the server API', () async {
    final client = MockClient((r) async {
      if (r.method == 'POST') {
        expect(r.url.toString(), 'https://i.videl.app/upload');
        expect(r.headers['Content-Type'], 'image/png');
        if (r.bodyBytes.length > 3) return http.Response('{"error":"too_large"}', 413);
        return http.Response(
            '{"url":"https://i.videl.app/abc","id":"abc","delete_token":"t","expires_at":"2027-01-29T00:00:00Z"}',
            201);
      }
      expect(r.method, 'DELETE');
      expect(r.url.toString(), 'https://i.videl.app/abc');
      return http.Response('', r.headers['X-Delete-Token'] == 't' ? 204 : 403);
    });
    final up = await uploadQrImage(Uint8List.fromList([1, 2, 3]), 'image/png', client: client);
    expect(up.url, 'https://i.videl.app/abc');
    await deleteQrImage(up, client: client);
    await expectLater(deleteQrImage(QrUpload(up.url, 'abc', 'wrong'), client: client),
        throwsA(isA<QrUploadError>().having((e) => e.status, 'status', 403)));
    await expectLater(uploadQrImage(Uint8List(10), 'image/png', client: client),
        throwsA(isA<QrUploadError>().having(qrUploadMessage, 'message', msgTooLarge)));
  });

  test('QrPainter exports a pixel-exact PNG with the logo pad cleared', () async {
    // 21x21 all dark; at 29 modules * 4 px = 116 px every module is 4 px.
    final rec = ui.PictureRecorder();
    Canvas(rec).drawRect(const Rect.fromLTWH(0, 0, 10, 10), Paint()..color = const Color(0xFFFF0000));
    final logo = await rec.endRecording().toImage(10, 10);
    final rows = List.filled(21, '1' * 21);
    final png = await qrPng(QrPainter(rows, Colors.black, Colors.white, logo), 116);
    final img = await decodeImageFromList(png);
    final data = (await img.toByteData())!;
    int r(int x, int y) => data.getUint8((y * 116 + x) * 4);
    int g(int x, int y) => data.getUint8((y * 116 + x) * 4 + 1);
    expect(r(15, 15), 255); // quiet zone (4 modules = 16 px)
    expect(r(16, 16), 0); // first module, sharp edge
    expect(r(40, 58), 0); // a module left of the logo pad
    expect(g(46, 58), 255); // pad: box 18.5 px + 1 module each side, background colour
    expect((r(58, 58), g(58, 58)), (255, 0)); // the logo itself
  });

  // ── Version 2 ──

  test('error level: H with logo, Q when rounded, else M', () {
    expect(qrLevel(logo: true, rounded: true), 'h');
    expect(qrLevel(logo: false, rounded: true), 'q');
    expect(qrLevel(logo: false, rounded: false), 'm');
  });

  test('Wi-Fi payload: field order, escaping, nopass, hidden', () {
    expect(wifiPayload('My;Net', 'a:b"c', WifiSecurity.wpa, false), r'WIFI:T:WPA;S:My\;Net;P:a\:b\"c;;');
    expect(wifiPayload(r'a\b,c', 'x', WifiSecurity.wep, true), r'WIFI:T:WEP;S:a\\b\,c;P:x;H:true;;');
    expect(wifiPayload('Cafe', 'ignored', WifiSecurity.none, false), 'WIFI:T:nopass;S:Cafe;;');
    expect(wifiPayload('', 'x', WifiSecurity.wpa, false), '');
  });

  test('vCard payload: CRLF, escaping, empty lines left out', () {
    expect(
        vcardPayload(first: ' Ann ', last: 'Lee', phone: '+1 555', company: 'A, B; C', address: r'1 Main\St'),
        'BEGIN:VCARD\r\nVERSION:3.0\r\nN:Lee;Ann;;;\r\nFN:Ann Lee\r\nORG:A\\, B\\; C\r\n'
        'TEL;TYPE=CELL:+1 555\r\nADR;TYPE=WORK:;;1 Main\\\\St;;;;\r\nEND:VCARD');
    expect(vcardPayload(email: 'a@b.co'),
        'BEGIN:VCARD\r\nVERSION:3.0\r\nN:;;;;\r\nFN:\r\nEMAIL:a@b.co\r\nEND:VCARD');
    expect(vcardPayload(first: 'X', title: 'line1\nline2'), contains('TITLE:line1\\nline2\r\n'));
    expect(vcardPayload(company: 'Only a company'), '');
  });

  test('mailto payload: RFC 3986 encoding, empty parameters left out', () {
    expect(mailtoPayload(' a@b.co ', 'Hi there & more', 'Line 1\nÄ+~'),
        'mailto:a@b.co?subject=Hi%20there%20%26%20more&body=Line%201%0A%C3%84%2B~');
    expect(mailtoPayload('a@b.co', '', 'x'), 'mailto:a@b.co?body=x');
    expect(mailtoPayload('a@b.co', '', ''), 'mailto:a@b.co');
    expect(mailtoPayload(' ', 's', 'b'), '');
  });

  test('SMS payload keeps digits and one leading +', () {
    expect(smsPayload(' +1 (555) 123-4567 ', 'Hello: there'), 'SMSTO:+15551234567:Hello: there');
    expect(smsPayload('0100 200', ''), 'SMSTO:0100200:');
    expect(smsPayload('12+34', 'x'), 'SMSTO:1234:x');
    expect(smsPayload('abc', 'x'), '');
  });

  test('delete link keeps the token after #', () {
    expect(qrDeleteLink(QrUpload('https://i.videl.app/abc', 'abc', 'tok')), 'https://i.videl.app/d/abc#tok');
  });

  test('SVG: viewBox with quiet zone, one background rect, one path', () {
    final rows = ['1101', '0110', '0000', '1001'];
    final svg = qrSvg(rows, const Color(0xFF2563EB), Colors.white, 1024);
    expect(svg, startsWith('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 12" width="1024" height="1024">'));
    expect(svg, contains('<rect width="12" height="12" fill="#ffffff"/>'));
    expect('<path'.allMatches(svg).length, 1);
    expect(svg, contains('<path fill="#2563eb" shape-rendering="crispEdges" d="'
        'M4 4 h 2 v 1 h -2 zM7 4 h 1 v 1 h -1 zM5 5 h 2 v 1 h -2 zM4 7 h 1 v 1 h -1 zM7 7 h 1 v 1 h -1 z"/>'));
    expect(svg, endsWith('</svg>'));
    expect(svg, isNot(contains('<script')));
    expect(svg, isNot(contains('<image')));
  });

  test('SVG rounded: finders stay squares, other modules are arcs, logo pad + image', () {
    final rows = List.generate(21, (_) => '1' * 21);
    final svg = qrSvg(rows, Colors.black, Colors.white, 512, rounded: true, logoPng: Uint8List.fromList([1, 2, 3]));
    expect('<path'.allMatches(svg).length, 1);
    expect(svg, isNot(contains('crispEdges')));
    expect(svg, contains('d="M4 4 h 7 v 1 h -7 zM11 4.5 a .5 .5 0 1 0 1 0 a .5 .5 0 1 0 -1 0 z'));
    expect(svg, contains('M18 4 h 7 v 1 h -7 z')); // top-right finder row
    // 21 modules: box 4.62, pad 6.62 centred in 29.
    expect(svg, contains('<rect x="11.19" y="11.19" width="6.62" height="6.62" rx="1" fill="#ffffff"/>'));
    expect(svg, contains('<image href="data:image/png;base64,AQID" x="12.19" y="12.19" width="4.62" height="4.62" '
        'preserveAspectRatio="xMidYMid meet"/>'));
  });

  test('payload types are detected and parsed', () {
    expect(parseQrPayload('https://videl.app').kind, QrKind.url);
    expect(parseQrPayload('HTTP://X.COM').kind, QrKind.url);
    final w = parseQrPayload(r'WIFI:T:WPA;S:My\;Net;P:a\:b\"c;H:true;;');
    expect(w.kind, QrKind.wifi);
    expect(w.fields, {'ssid': 'My;Net', 'security': 'WPA', 'password': 'a:b"c'});
    expect(parseQrPayload('WIFI:S:Open;T:nopass;;').fields['security'], 'None');
    // Round trip with the generator.
    const pw = r'p\a;s,s:"w';
    expect(parseQrPayload(wifiPayload(r'n\,e', pw, WifiSecurity.wpa, false)).fields['password'], pw);
    final v = parseQrPayload(vcardPayload(first: 'Ann', last: 'Lee, Jr', phone: '1'));
    expect((v.kind, v.fields['name']), (QrKind.contact, 'Ann Lee, Jr'));
    expect(parseQrPayload('BEGIN:VCARD\nN:Doe;John;;;\nEND:VCARD').fields['name'], 'John Doe');
    expect(parseQrPayload('MECARD:N:Doe,John;TEL:1;;').fields['name'], 'John Doe');
    final e = parseQrPayload('mailto:a%40b.co?subject=x');
    expect((e.kind, e.fields['address']), (QrKind.email, 'a@b.co'));
    expect(parseQrPayload('SMSTO:+123:Hi: you').fields, {'number': '+123', 'message': 'Hi: you'});
    expect(parseQrPayload('sms:+123?body=Hi%20you').fields, {'number': '+123', 'message': 'Hi you'});
    expect(parseQrPayload('tel:+123').fields['number'], '+123');
    expect(parseQrPayload('just words').kind, QrKind.text);
    expect(parseQrPayload('ftp://x').kind, QrKind.text);
  });

  test('QrPainter rounded draws circles but keeps finders square', () async {
    final rows = List.filled(21, '1' * 21);
    // 29 modules * 20 px: module (x, y) starts at (x + 4) * 20.
    final png = await qrPng(QrPainter(rows, Colors.black, Colors.white, null, rounded: true), 580);
    final data = (await (await decodeImageFromList(png)).toByteData())!;
    int r(int x, int y) => data.getUint8((y * 580 + x) * 4);
    expect(r(80, 80), 0); // finder corner: square
    expect(r(220, 220), 255); // corner of a non-finder module: outside its circle
    expect(r(230, 230), 0); // its centre
  });
}
