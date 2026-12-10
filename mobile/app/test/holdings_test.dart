import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/accounts/holdings_page.dart';

import 'support/fake_server.dart';

const _capabilities = [...fullCapabilities, 'accounts.value', 'holdings'];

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

Future<void> _pump(WidgetTester tester, Widget page) async {
  tester.view.physicalSize = const Size(390, 1000);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  await tester.pumpWidget(MaterialApp(theme: AppTheme.light(), home: page));
  await tester.runAsync(() => Future<void>.delayed(Duration.zero));
  await tester.pumpAndSettle();
}

Future<void> _settle(WidgetTester tester) async {
  await tester.runAsync(() => Future<void>.delayed(Duration.zero));
  await tester.pumpAndSettle();
}

const _holdings = {
  'account_id': 5,
  'items': [
    {
      'id': 1,
      'account_id': 5,
      'source': 'hand',
      'kind': 'wertpapier',
      'isin': 'IE00B4L5Y983',
      'symbol': 'EUNL.DE',
      'name': 'Erfundener Welt-ETF',
      'quantity': 12.5,
      'price': 101.2,
      'price_date': '2026-12-09',
      'value_cents': 126500,
      'cost_cents': 100000,
      'gain_cents': 26500,
      'error': null,
    },
    {
      'id': 2,
      'account_id': 5,
      'source': 'hand',
      'kind': 'krypto',
      'isin': null,
      'symbol': 'bitcoin',
      'name': 'Bitcoin',
      'quantity': 0.01,
      'price': 80000.0,
      'price_date': '2026-12-10',
      'value_cents': 80000,
      'cost_cents': null,
      'gain_cents': null,
      'error': 'Der Kursdienst ist nicht erreichbar.',
    },
  ],
  'total_cents': 206500,
  'gain_cents': 26500,
  'cost_cents': 100000,
  'from_bank': false,
  'prices_at': '2026-12-10T09:30:00',
};

void main() {
  test('quantities are read and shown the German way', () {
    expect(parseQuantity('12,5'), 12.5);
    expect(parseQuantity('1.234,5'), 1234.5);
    expect(parseQuantity('0.00125'), 0.00125);
    expect(parseQuantity('0'), isNull);
    expect(parseQuantity('abc'), isNull);
    expect(formatQuantity(1234.5), '1.234,5');
    expect(formatQuantity(0.00125), '0,00125');
    expect(formatPrice(101.2), '101,20 €');
  });

  testWidgets('the depot shows its positions, value and gain', (tester) async {
    final transport = ScriptedTransport((request) {
      if (request.uri.path == '/api/v1/accounts/5/holdings') {
        return jsonResponse(200, _holdings);
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    expect(controller.canShowHoldings, isTrue);
    await _pump(
      tester,
      HoldingsPage(controller: controller, accountId: 5, name: 'Depot'),
    );

    expect(find.text('2.065,00 €'), findsOneWidget);
    expect(
      find.text('+265,00 € gegenüber Einstand 1.000,00 €'),
      findsOneWidget,
    );
    expect(find.text('Erfundener Welt-ETF'), findsOneWidget);
    expect(find.text('12,5 Stück · je 101,20 €'), findsOneWidget);
    expect(find.text('0,01 · je 80.000,00 €'), findsOneWidget);
    expect(find.text('Der Kursdienst ist nicht erreichbar.'), findsOneWidget);
    expect(find.text('Kurse jetzt holen'), findsOneWidget);
  });

  testWidgets('a new position is searched, picked and saved', (tester) async {
    final writes = <RecordedRequest>[];
    final transport = ScriptedTransport((request) {
      final path = request.uri.path;
      if (path == '/api/v1/accounts/5/holdings' && request.method == 'GET') {
        return jsonResponse(200, {
          'account_id': 5,
          'items': <Object>[],
          'total_cents': 0,
          'gain_cents': null,
          'cost_cents': null,
          'from_bank': false,
          'prices_at': null,
        });
      }
      if (path == '/api/v1/holdings/search') {
        expect(request.uri.queryParameters['kind'], 'wertpapier');
        return jsonResponse(200, {
          'items': [
            {
              'symbol': 'EUNL.DE',
              'name': 'Erfundener Welt-ETF',
              'code': 'EUNL.DE',
              'exchange': 'XETRA',
              'isin': 'IE00B4L5Y983',
            },
          ],
        });
      }
      if (request.method == 'POST' && path == '/api/v1/accounts/5/holdings') {
        writes.add(request);
        return jsonResponse(201, {'holding': <String, Object>{}});
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    await _pump(
      tester,
      HoldingsPage(controller: controller, accountId: 5, name: 'Depot'),
    );
    expect(find.text('Noch keine Positionen'), findsOneWidget);

    await tester.tap(find.text('Position hinzufügen'));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.widgetWithText(TextField, 'ISIN, WKN oder Name'),
      'IE00B4L5Y983',
    );
    await tester.testTextInput.receiveAction(TextInputAction.search);
    await _settle(tester);
    await tester.tap(find.text('Erfundener Welt-ETF'));
    await tester.pumpAndSettle();
    expect(
      find.text('Gewählt: Erfundener Welt-ETF (EUNL.DE, XETRA)'),
      findsOneWidget,
    );
    await tester.enterText(find.widgetWithText(TextField, 'Stückzahl'), '12,5');
    await tester.enterText(
      find.widgetWithText(TextField, 'Einstand gesamt (optional)'),
      '1.000,00',
    );
    await tester.tap(find.text('Hinzufügen'));
    await _settle(tester);

    expect(writes, hasLength(1));
    expect(jsonDecode(writes.single.body!), {
      'kind': 'wertpapier',
      'symbol': 'EUNL.DE',
      'isin': 'IE00B4L5Y983',
      'name': 'Erfundener Welt-ETF',
      'quantity': 12.5,
      'cost_cents': 100000,
    });
  });
}
