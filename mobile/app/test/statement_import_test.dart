import 'dart:typed_data';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/accounts/statement_import.dart';

import 'support/fake_server.dart';

const _capabilities = [...fullCapabilities, 'import'];
final _file = Uint8List.fromList([0x25, 0x50, 0x44, 0x46, 1, 2, 3]);

Future<MobileConnectionController> _controller(
  ScriptedTransport transport,
) async {
  final controller = MobileConnectionController(
    apiClient: MobileApiClient(
      sessionStore: await pairedStore(),
      transport: transport,
      refreshRetryDelay: Duration.zero,
    ),
    readRetryDelay: Duration.zero,
  );
  await controller.restore();
  return controller;
}

Map<String, dynamic> _imported(int accountId, String name) => {
  'status': 'imported',
  'format': 'Advanzia-Abrechnung (PDF)',
  'count': 3,
  'first': '2026-10-16',
  'last': '2026-11-05',
  'added': 3,
  'skipped': 0,
  'account': {'id': accountId, 'name': name},
  'sum_matches': true,
};

Future<void> _pump(
  WidgetTester tester,
  MobileConnectionController controller,
) async {
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light(),
      home: Scaffold(
        body: Builder(
          builder: (context) => TextButton(
            onPressed: () => importStatement(
              context,
              controller,
              picker: () async =>
                  PickedStatement(name: 'rechnung.pdf', bytes: _file),
            ),
            child: const Text('Los'),
          ),
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  test('the summary says what arrived', () {
    expect(
      statementSummary(_imported(7, 'Advanzia')),
      '3 neue Buchungen auf „Advanzia“.\n'
      'Zeitraum: 16.10.2026 bis 05.11.2026.\n'
      'Die Summe passt zu den Salden der Abrechnung.',
    );
    expect(
      statementSummary({
        ..._imported(7, 'Advanzia'),
        'added': 0,
        'skipped': 3,
        'sum_matches': false,
      }),
      startsWith('Nichts Neues: Alle Buchungen der Datei waren schon da.'),
    );
    expect(
      statementSummary({'status': 'charging', 'added': 2}),
      '2 neue Ladevorgänge aus Ladecockpit.',
    );
  });

  testWidgets('a statement is sent and the result is shown', (tester) async {
    final transport = ScriptedTransport(
      (request) => serverAnswer(request, capabilities: _capabilities),
      binaryHandler: (_) => binaryJson(200, _imported(2, 'Girokonto')),
    );
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    expect(controller.canImportStatements, isTrue);
    await _pump(tester, controller);

    await tester.tap(find.text('Los'));
    await tester.pumpAndSettle();
    expect(find.text('Importiert'), findsOneWidget);
    expect(find.textContaining('3 neue Buchungen auf „Girokonto“.'), findsOne);
    final sent = transport.binaryRequests.single;
    expect(sent.uri.path, '/api/v1/import');
    expect(sent.uri.queryParameters, {'filename': 'rechnung.pdf'});
    expect(sent.body, _file);
    await tester.tap(find.text('OK'));
    await tester.pumpAndSettle();
    expect(find.text('Importiert'), findsNothing);
  });

  testWidgets('the app asks for the account when the server cannot tell', (
    tester,
  ) async {
    final transport = ScriptedTransport(
      (request) => serverAnswer(request, capabilities: _capabilities),
      binaryHandler: (request) =>
          request.uri.queryParameters.containsKey('account_id')
          ? binaryJson(200, _imported(2, 'Girokonto'))
          : binaryJson(200, {
              'status': 'choose_account',
              'format': 'Advanzia-Abrechnung (PDF)',
              'count': 3,
            }),
    );
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    await _pump(tester, controller);

    await tester.tap(find.text('Los'));
    await tester.pumpAndSettle();
    expect(find.text('Auf welches Konto?'), findsOneWidget);
    await tester.tap(find.text('Girokonto'));
    await tester.pumpAndSettle();
    expect(find.text('Importiert'), findsOneWidget);
    expect(transport.binaryRequests, hasLength(2));
    expect(
      transport.binaryRequests.last.uri.queryParameters['account_id'],
      '2',
    );
  });

  testWidgets('a refused file shows the reason of the server', (tester) async {
    final transport = ScriptedTransport(
      (request) => serverAnswer(request, capabilities: _capabilities),
      binaryHandler: (_) => binaryJson(400, {
        'error': {
          'code': 'invalid_request',
          'message': 'Dieses Format kennt Kassensturz noch nicht.',
        },
      }),
    );
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    await _pump(tester, controller);

    await tester.tap(find.text('Los'));
    await tester.pumpAndSettle();
    expect(find.text('Nicht importiert'), findsOneWidget);
    expect(
      find.text('Dieses Format kennt Kassensturz noch nicht.'),
      findsOneWidget,
    );
  });
}
