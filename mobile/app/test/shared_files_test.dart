import 'dart:async';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/app/kassensturz_app.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/core/share/shared_files.dart';
import 'package:kassensturz_mobile/features/accounts/statement_import.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

final _bytes = Uint8List.fromList([0x25, 0x50, 0x44, 0x46, 9]);

class _FakeSource implements SharedFileSource {
  _FakeSource(this.first);

  final List<String> first;
  final controller = StreamController<List<String>>.broadcast();
  final read_ = <String>[];
  var finished = 0;

  @override
  Future<List<String>> initial() async => first;

  @override
  Stream<List<String>> get updates => controller.stream;

  @override
  Future<PickedStatement?> read(String path) async {
    read_.add(path);
    return PickedStatement(name: path.split('/').last, bytes: _bytes);
  }

  @override
  Future<void> done() async => finished++;
}

Future<ScriptedTransport> _pump(
  WidgetTester tester,
  SharedFileSource source, {
  List<String> capabilities = const [...fullCapabilities, 'import'],
}) async {
  tester.view.physicalSize = const Size(390, 844);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  final transport = ScriptedTransport(
    (request) => serverAnswer(request, capabilities: capabilities),
    binaryHandler: (_) => binaryJson(200, {
      'status': 'imported',
      'format': 'Advanzia-Abrechnung (PDF)',
      'count': 3,
      'added': 3,
      'skipped': 0,
      'account': {'id': 3, 'name': 'Kreditkarte'},
      'sum_matches': true,
    }),
  );
  final controller = MobileConnectionController(
    apiClient: MobileApiClient(
      sessionStore: await pairedStore(),
      transport: transport,
      refreshRetryDelay: Duration.zero,
    ),
    readRetryDelay: Duration.zero,
  );
  await tester.pumpWidget(
    KassensturzApp(mobileConnectionController: controller, sharedFiles: source),
  );
  await tester.pumpAndSettle();
  return transport;
}

void main() {
  test('only copies in the app cache are deleted', () {
    expect(
      isAppCacheCopy('/data/user/0/de.uekala.kassensturz/cache/r.pdf'),
      isTrue,
    );
    expect(isAppCacheCopy('/storage/emulated/0/Download/r.pdf'), isFalse);
    expect(isAppCacheCopy('/storage/emulated/0/cache/r.pdf'), isFalse);
  });

  testWidgets('a file shared at start goes to the statement import', (
    tester,
  ) async {
    final source = _FakeSource(['/data/x/cache/Rechnung.pdf']);
    final transport = await _pump(tester, source);
    expect(find.text('Importiert'), findsOneWidget);
    final sent = transport.binaryRequests.single;
    expect(sent.uri.path, '/api/v1/import');
    expect(sent.uri.queryParameters['filename'], 'Rechnung.pdf');
    expect(sent.body, _bytes);
    expect(source.finished, 1);
  });

  testWidgets('a file shared while the app runs is imported too', (
    tester,
  ) async {
    final source = _FakeSource(const []);
    final transport = await _pump(tester, source);
    expect(transport.binaryRequests, isEmpty);
    source.controller.add(['/data/x/cache/auszug.csv', '/data/x/cache/b.csv']);
    await tester.pumpAndSettle();
    expect(
      transport.binaryRequests.single.uri.queryParameters['filename'],
      'auszug.csv',
    );
    // Die zweite Datei wird nur weggeräumt, nicht geschickt.
    expect(source.read_, containsAll(['/data/x/cache/b.csv']));
  });

  testWidgets('an older server explains why nothing was imported', (
    tester,
  ) async {
    final source = _FakeSource(['/data/x/cache/Rechnung.pdf']);
    final transport = await _pump(
      tester,
      source,
      capabilities: fullCapabilities,
    );
    expect(transport.binaryRequests, isEmpty);
    expect(find.textContaining('Kontoauszüge vom Handy'), findsOneWidget);
    expect(source.read_, ['/data/x/cache/Rechnung.pdf']);
  });
}
