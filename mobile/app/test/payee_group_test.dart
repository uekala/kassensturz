import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/app/kassensturz_app.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

const _transactions = <Map<String, dynamic>>[
  {
    'id': 2,
    'account_id': 1,
    'amount_cents': -1190,
    'counterparty': 'Erfundmarkt GmbH 1234',
    'purpose': '',
    'booking_date': '2026-11-09',
    'value_date': '2026-11-09',
    'currency': 'EUR',
    'category': {'id': 6, 'name': 'Lebensmittel'},
    'account_name': 'Bargeld',
    'manual': true,
    'receipt_count': 0,
  },
];

Map<String, dynamic> _payee({required bool separated}) => {
  'name': 'Erfundmarkt GmbH 1234',
  'count': separated ? 1 : 3,
  'first_date': '2026-10-01',
  'month_cents': 1190,
  'year_cents': 3570,
  'last_year_cents': 0,
  'last_year_same_cents': 0,
  'average_cents': 297,
  'average_ticket_cents': 1190,
  'count_12': 3,
  'months': [
    {'month': '2026-11', 'cents': 1190},
  ],
  'recent': _transactions,
  'variants': separated
      ? <Map<String, dynamic>>[]
      : [
          {'name': 'Erfundmarkt GmbH 1234', 'count': 2},
          {'name': 'ERFUNDMARKT GMBH Duisburg', 'count': 1},
        ],
  'separated': separated,
};

void main() {
  testWidgets('similar payee names can be split on the payee page', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    var separated = <String>{};
    final transport = ScriptedTransport((request) {
      if (request.uri.path == '/api/v1/payee/separate') {
        final body = jsonDecode(request.body!) as Map<String, dynamic>;
        if (body['separate'] == true) {
          separated = {...separated, body['name'] as String};
        }
        return jsonResponse(200, {
          'name': body['name'],
          'separated': body['separate'],
        });
      }
      if (request.uri.path == '/api/v1/payee') {
        return jsonResponse(
          200,
          _payee(separated: separated.contains('Erfundmarkt GmbH 1234')),
        );
      }
      return serverAnswer(
        request,
        capabilities: [...fullCapabilities, 'payee', 'payee.group'],
        transactions: _transactions,
      );
    });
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
    await tester.tap(find.text('Erfundmarkt GmbH 1234'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Alle Buchungen bei diesem Empfänger'));
    await tester.pumpAndSettle();

    await tester.scrollUntilVisible(find.text('Zusammengefasst'), 200);
    expect(find.text('ERFUNDMARKT GMBH Duisburg (1)'), findsOneWidget);
    await tester.tap(find.text('Trennen').first);
    await tester.pumpAndSettle();

    final post = transport.requests.lastWhere(
      (r) => r.uri.path == '/api/v1/payee/separate',
    );
    expect(jsonDecode(post.body!), {
      'name': 'Erfundmarkt GmbH 1234',
      'separate': true,
    });
    await tester.scrollUntilVisible(find.text('Wieder zusammenfassen'), 200);
    expect(find.text('Wieder zusammenfassen'), findsOneWidget);
  });
}
