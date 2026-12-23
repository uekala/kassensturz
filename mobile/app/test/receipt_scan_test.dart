import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/app/kassensturz_app.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/transactions/receipt_items_page.dart';
import 'package:kassensturz_mobile/features/transactions/receipt_scan_page.dart';
import 'package:kassensturz_mobile/features/transactions/receipts_section.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

final _photo = Uint8List.fromList([0xff, 0xd8, 0xff, 1, 2, 3]);

const _match = {
  'id': 4,
  'account_id': 2,
  'amount_cents': -1567,
  'counterparty': 'Erfundener Markt',
  'purpose': '',
  'booking_date': '2026-12-03',
  'value_date': '2026-12-03',
  'currency': 'EUR',
  'category': null,
  'account_name': 'Girokonto',
  'manual': false,
  'receipt_count': 0,
};

Future<ScriptedTransport> _pump(
  WidgetTester tester, {
  required bool withMatch,
}) async {
  tester.view.physicalSize = const Size(390, 844);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  final transport = ScriptedTransport(
    (request) => serverAnswer(
      request,
      capabilities: [
        ...fullCapabilities,
        'receipts',
        'receipts.scan',
        'receipts.items',
      ],
    ),
    binaryHandler: (request) {
      if (request.uri.path == '/api/v1/receipts/scan') {
        return binaryJson(200, {
          'amount_cents': 1567,
          'date': '2026-12-03',
          'merchant': 'Erfundener Markt',
          'text_found': true,
          'matches': withMatch ? [_match] : <Object>[],
        });
      }
      if (request.uri.path.endsWith('/receipt-items')) {
        return binaryJson(200, {
          'amount_cents': -1567,
          'category': {'id': 1, 'name': 'Testmarkt'},
          'sum_cents': 1567,
          'has_splits': false,
          'items': [
            {
              'name': 'Bananen',
              'cents': 1367,
              'category_id': 1,
              'learned': false,
            },
            {
              'name': 'Leergut',
              'cents': -100,
              'category_id': null,
              'learned': false,
            },
            {
              'name': 'Lampe',
              'cents': 300,
              'category_id': null,
              'learned': false,
            },
          ],
        });
      }
      return binaryJson(201, {
        'receipt': {
          'id': 1,
          'tx_id': 4,
          'filename': 'bon.jpg',
          'mime': 'image/jpeg',
          'size': 6,
          'created': '2026-12-04T10:00:00+00:00',
        },
      });
    },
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
    KassensturzApp(
      mobileConnectionController: controller,
      receiptPicker: ({required bool camera}) async =>
          PickedReceipt(name: 'bon.jpg', bytes: _photo),
    ),
  );
  await tester.pumpAndSettle();
  await tester.tap(find.byTooltip('Umsatz anlegen'));
  await tester.pumpAndSettle();
  await tester.tap(find.byTooltip('Kassenbon fotografieren'));
  await tester.pumpAndSettle();
  return transport;
}

void main() {
  test('the summary names amount, day and shop', () {
    expect(
      receiptScanSummary({
        'amount_cents': 1567,
        'date': '2026-12-03',
        'merchant': 'Erfundener Markt',
      }),
      '15,67 € · 03.12.2026 · Erfundener Markt',
    );
    expect(receiptScanSummary({'amount_cents': null}), '');
  });

  testWidgets('a scanned bon is attached to the matching booking', (
    tester,
  ) async {
    final transport = await _pump(tester, withMatch: true);
    expect(find.text('15,67 € · 03.12.2026 · Erfundener Markt'), findsOne);
    final scan = transport.binaryRequests.first;
    expect(scan.uri.path, '/api/v1/receipts/scan');
    expect(scan.body, _photo);

    await tester.tap(find.text('Erfundener Markt').last);
    await tester.pumpAndSettle();
    final upload = transport.binaryRequests.last;
    expect(upload.uri.path, '/api/v1/transactions/4/receipts');
    expect(upload.body, _photo);
    expect(find.text('Beleg angehängt.'), findsOneWidget);
    expect(find.byType(ReceiptScanPage), findsNothing);
  });

  testWidgets('a scanned bon can be split by its articles', (tester) async {
    final transport = await _pump(tester, withMatch: true);
    await tester.tap(find.text('Danach nach Artikeln aufteilen'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Erfundener Markt').last);
    await tester.pumpAndSettle();
    expect(find.byType(ReceiptItemsPage), findsOneWidget);
    expect(find.textContaining('Alle Artikel gelesen'), findsOneWidget);
    expect(find.text('Bleibt bei Testmarkt'), findsNWidgets(3));

    await tester.tap(find.text('Lampe'));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(DropdownButtonFormField<int?>));
    await tester.pumpAndSettle();
    await tester.tap(find.textContaining('Wohnen').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).last, '2,50');
    await tester.tap(find.text('Übernehmen'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Aufteilen'));
    await tester.tap(find.text('Aufteilen'));
    await tester.pumpAndSettle();
    final put = transport.requests.lastWhere((r) => r.method == 'PUT');
    expect(put.uri.path, '/api/v1/transactions/4/receipt-items');
    final items = (jsonDecode(put.body!) as Map)['items'] as List;
    expect(items[0], {'name': 'Bananen', 'cents': 1367, 'category_id': null});
    expect((items[1] as Map)['cents'], -100);
    expect((items[2] as Map)['cents'], 250);
    expect((items[2] as Map)['category_id'], isA<int>());
    expect(find.byType(ReceiptItemsPage), findsNothing);
  });

  testWidgets('without a match the bon becomes a cash expense with receipt', (
    tester,
  ) async {
    final transport = await _pump(tester, withMatch: false);
    expect(find.textContaining('Keine Buchung über diesen Betrag'), findsOne);
    await tester.tap(find.text('Als Bar-Ausgabe eintragen'));
    await tester.pumpAndSettle();
    expect(find.text('15,67'), findsOneWidget);
    await tester.tap(find.widgetWithText(ChoiceChip, 'Wohnen'));
    await tester.pump();
    await tester.tap(find.text('Eintragen'));
    await tester.pumpAndSettle();

    final post = transport.requests.lastWhere(
      (r) => r.method == 'POST' && r.uri.path == '/api/v1/transactions',
    );
    final body = jsonDecode(post.body!) as Map<String, dynamic>;
    expect(body['amount_cents'], -1567);
    expect(body['booking_date'], '2026-12-03');
    expect(body['counterparty'], 'Erfundener Markt');
    expect(
      transport.binaryRequests.last.uri.path,
      '/api/v1/transactions/9/receipts',
    );
    expect(find.byType(ReceiptScanPage), findsNothing);
  });
}
