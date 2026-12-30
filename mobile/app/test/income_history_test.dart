import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/budget/income_page.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

Map<String, dynamic> _history(Map<int, int> cents, int average) => {
  'months': [
    for (var month = 1; month <= 12; month++)
      {
        'month': '2026-${month.toString().padLeft(2, '0')}',
        'cents': cents[month] ?? 0,
      },
  ],
  'average_cents': average,
};

Future<ScriptedTransport> _pump(
  WidgetTester tester,
  Map<String, dynamic> history, {
  bool supported = true,
}) async {
  final transport = ScriptedTransport((request) {
    if (request.uri.path == '/api/v1/incomes/history') {
      return jsonResponse(200, history);
    }
    return serverAnswer(
      request,
      capabilities: [...fullCapabilities, if (supported) 'incomes.history'],
    );
  });
  final controller = (await tester.runAsync(() async {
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
  }))!;
  addTearDown(controller.dispose);
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light(),
      home: Scaffold(body: IncomeView(controller: controller)),
    ),
  );
  await tester.pumpAndSettle();
  return transport;
}

void main() {
  testWidgets('the last twelve months are shown and a tap names the amount', (
    tester,
  ) async {
    await _pump(tester, _history({9: 310000, 10: 320000, 11: 330000}, 320000));
    expect(find.text('Verlauf'), findsOneWidget);
    // Ohne Auswahl steht der letzte Monat mit einem Eingang da, nicht der leere Dezember.
    expect(find.text('November 2026'), findsOneWidget);
    expect(find.text('3.300,00 €'), findsOneWidget);
    expect(find.text('Im Schnitt 3.200,00 € im Monat'), findsOneWidget);

    await tester.tap(find.text('O'));
    await tester.pumpAndSettle();
    expect(find.text('Oktober 2026'), findsOneWidget);
    expect(find.text('3.200,00 €'), findsOneWidget);
  });

  testWidgets('a single month says when the history appears', (tester) async {
    await _pump(tester, _history({12: 310000}, 310000));
    expect(find.text('Verlauf'), findsNothing);
    expect(find.textContaining('ab dem zweiten Monat'), findsOneWidget);
  });

  testWidgets('an older server is not asked for the history', (tester) async {
    final transport = await _pump(tester, const {}, supported: false);
    expect(find.text('Verlauf'), findsNothing);
    expect(
      transport.requests.where((r) => r.uri.path == '/api/v1/incomes/history'),
      isEmpty,
    );
  });
}
