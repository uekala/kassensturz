import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/app/kassensturz_app.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

Map<String, dynamic> _tx(int id, String name, int cents) => {
  'id': id,
  'account_id': 1,
  'amount_cents': cents,
  'counterparty': name,
  'purpose': '',
  'booking_date': '2026-11-09',
  'value_date': '2026-11-09',
  'currency': 'EUR',
  'category': {'id': 6, 'name': 'Lebensmittel'},
  'account_name': 'Bargeld',
  'manual': false,
  'receipt_count': 0,
};

final _transactions = [
  _tx(2, 'Erfundener Laden', -1190),
  _tx(3, 'Erfundener Kiosk', -350),
  _tx(4, 'Erfundene Tankstelle', -6000),
];

MobileHttpResponse _answer(RecordedRequest request) {
  if (request.uri.path == '/api/v1/projects') {
    return jsonResponse(200, {
      'items': [
        {'id': 11, 'name': 'Urlaub', 'archived': false},
        {'id': 12, 'name': 'Alt', 'archived': true},
      ],
    });
  }
  if (request.uri.path == '/api/v1/transactions/bulk') {
    return jsonResponse(200, {'changed': 2});
  }
  return serverAnswer(
    request,
    capabilities: [...fullCapabilities, 'projects', 'transactions.bulk'],
    transactions: _transactions,
  );
}

Future<ScriptedTransport> _pump(WidgetTester tester) async {
  tester.view.physicalSize = const Size(390, 844);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  final transport = ScriptedTransport(_answer);
  final controller = MobileConnectionController(
    apiClient: MobileApiClient(
      sessionStore: await pairedStore(),
      transport: transport,
      refreshRetryDelay: Duration.zero,
    ),
    readRetryDelay: Duration.zero,
  );
  await tester.pumpWidget(
    KassensturzApp(mobileConnectionController: controller),
  );
  await tester.pumpAndSettle();
  await tester.tap(find.text('Umsätze').last);
  await tester.pumpAndSettle();
  return transport;
}

Map<String, dynamic> _lastBulk(ScriptedTransport transport) =>
    jsonDecode(
          transport.requests
              .lastWhere((r) => r.uri.path == '/api/v1/transactions/bulk')
              .body!,
        )
        as Map<String, dynamic>;

void main() {
  testWidgets('long press selects transactions and assigns a category', (
    tester,
  ) async {
    final transport = await _pump(tester);
    await tester.longPress(find.text('Erfundener Laden'));
    await tester.pump();
    expect(find.text('1 ausgewählt'), findsOneWidget);
    await tester.tap(find.text('Erfundener Kiosk'));
    await tester.pump();
    expect(find.text('2 ausgewählt'), findsOneWidget);
    // Ein zweiter Tipp nimmt die Buchung wieder heraus.
    await tester.tap(find.text('Erfundene Tankstelle'));
    await tester.tap(find.text('Erfundene Tankstelle'));
    await tester.pump();
    expect(find.text('2 ausgewählt'), findsOneWidget);

    await tester.tap(find.text('Kategorie'));
    await tester.pumpAndSettle();
    expect(find.text('Kategorie für 2 Buchungen'), findsOneWidget);
    await tester.tap(find.text('Wohnen').last);
    await tester.pumpAndSettle();

    final body = _lastBulk(transport);
    expect(body['ids'], unorderedEquals([2, 3]));
    expect(body['category_id'], 5);
    expect(body.containsKey('project_id'), isFalse);
    expect(find.text('2 Buchungen geändert.'), findsOneWidget);
    expect(find.text('2 ausgewählt'), findsNothing);
  });

  testWidgets('selection assigns a project or clears it', (tester) async {
    final transport = await _pump(tester);
    await tester.longPress(find.text('Erfundener Laden'));
    await tester.pump();
    await tester.tap(find.text('Projekt'));
    await tester.pumpAndSettle();
    expect(find.text('Alt'), findsNothing);
    await tester.tap(find.text('Urlaub'));
    await tester.pumpAndSettle();
    expect(_lastBulk(transport), {
      'ids': [2],
      'project_id': 11,
    });

    await tester.longPress(find.text('Erfundener Kiosk'));
    await tester.pump();
    await tester.tap(find.text('Projekt'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Aus dem Projekt nehmen'));
    await tester.pumpAndSettle();
    expect(_lastBulk(transport), {
      'ids': [3],
      'project_id': null,
    });
  });

  testWidgets('the close button and back end the selection', (tester) async {
    await _pump(tester);
    await tester.longPress(find.text('Erfundener Laden'));
    await tester.pump();
    await tester.tap(find.byTooltip('Auswahl aufheben'));
    await tester.pump();
    expect(find.text('1 ausgewählt'), findsNothing);
    expect(find.text('Suchen'), findsOneWidget);
  });

  testWidgets('an older server offers no selection', (tester) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final controller = MobileConnectionController(
      apiClient: MobileApiClient(
        sessionStore: await pairedStore(),
        transport: ScriptedTransport(
          (request) => serverAnswer(request, transactions: _transactions),
        ),
        refreshRetryDelay: Duration.zero,
      ),
      readRetryDelay: Duration.zero,
    );
    await tester.pumpWidget(
      KassensturzApp(mobileConnectionController: controller),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Umsätze').last);
    await tester.pumpAndSettle();
    await tester.longPress(find.text('Erfundener Laden'));
    await tester.pump();
    expect(find.text('1 ausgewählt'), findsNothing);
  });
}
