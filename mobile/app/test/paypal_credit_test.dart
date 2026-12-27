import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/accounts/paypal_credit_page.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

Map<String, dynamic> _item(
  int id,
  String payee,
  String status, {
  int? months,
  bool manual = false,
  List<Map<String, dynamic>> due = const [],
}) => {
  'id': id,
  'account_id': 1,
  'payee': payee,
  'bought_on': '2026-06-18',
  'amount_cents': 84000,
  'refunded_cents': 0,
  'manual': manual,
  'editable': manual,
  'extra_cents': manual ? 5040 : 0,
  'months': months,
  'rate_cents': months == null ? null : 7420,
  'planned': false,
  'closed': false,
  'paid_cents': status == 'done' ? 84000 : 37100,
  'paid_count': status == 'done' ? 1 : 5,
  'open_cents': status == 'done' ? 0 : 51940,
  'open_count': due.length,
  'due': due,
  'status': status,
};

void main() {
  testWidgets('a purchase entered by hand can be corrected', (tester) async {
    final sent = <Object?>[];
    final transport = ScriptedTransport((request) {
      if (request.uri.path.startsWith('/api/v1/paypal-credit')) {
        if (request.method != 'GET') sent.add(jsonDecode(request.body ?? ''));
        return jsonResponse(200, {
          'accounts': [
            {'id': 1, 'name': 'PayPal'},
          ],
          'open_cents': 89040,
          'open': [
            _item(
              1,
              'Erfundener Drucker',
              'open',
              months: 12,
              manual: true,
              due: [
                {'date': '2099-12-23', 'cents': 7420},
              ],
            ),
          ],
          // Zum Kauf am 18.06.2026 passt die Reihe vom 3. des Monats nicht.
          'loose': [
            {
              'account_id': 1,
              'rate_cents': 7420,
              'count': 3,
              'since': '2026-10-03',
              'next_on': '2099-12-03',
            },
          ],
          'unclear': [],
          'done': [],
        });
      }
      return serverAnswer(
        request,
        capabilities: [...fullCapabilities, 'paypal.credit'],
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
    tester.view.physicalSize = const Size(1200, 3600);
    addTearDown(tester.view.reset);
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: PaypalCreditPage(controller: controller),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Erfundener Drucker'));
    await tester.pumpAndSettle();
    expect(find.textContaining('etwa 50,40 € Zinsen'), findsOneWidget);
    expect(find.text('Gekauft am 18.06.2026'), findsOneWidget);

    await tester.enterText(find.byType(TextField).at(1), '799');
    await tester.tap(find.text('Speichern'));
    await tester.pumpAndSettle();
    expect(find.textContaining('läuft schon eine Rate'), findsOneWidget);
    expect(sent, isEmpty);
    await tester.tap(find.text('Speichern'));
    await tester.pumpAndSettle();
    expect(sent, [
      {'amount_cents': 79900, 'rate_cents': 7420, 'months': 12},
    ]);
  });

  testWidgets('open purchases show their instalments and can be changed', (
    tester,
  ) async {
    final sent = <(String, String, Object?)>[];
    final transport = ScriptedTransport((request) {
      final path = request.uri.path;
      if (path.startsWith('/api/v1/paypal-credit')) {
        if (request.method != 'GET') {
          sent.add((request.method, path, jsonDecode(request.body ?? 'null')));
        }
        return jsonResponse(200, {
          'accounts': [
            {'id': 1, 'name': 'PayPal'},
          ],
          'open_cents': 51940,
          'open_count': 1,
          'monthly_cents': 7420,
          'next': {'date': '2099-12-23', 'cents': 7420},
          'last_report': '2026-12-05',
          'open': [
            _item(
              1,
              'Erfundener Drucker',
              'open',
              months: 12,
              due: [
                {'date': '2099-12-23', 'cents': 7420},
                {'date': '2100-01-23', 'cents': 7420},
              ],
            ),
          ],
          'loose': [
            {
              'rate_cents': 15000,
              'count': 11,
              'since': '2026-01-06',
              'next_on': '2099-12-06',
            },
          ],
          'unclear': [_item(2, 'Erfundener Shop', 'unclear')],
          'done': [_item(3, 'Erfundener Laden', 'done')],
        });
      }
      return serverAnswer(
        request,
        capabilities: [...fullCapabilities, 'paypal.credit'],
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
    expect(controller.canShowPaypalCredit, isTrue);
    tester.view.physicalSize = const Size(1200, 3600);
    addTearDown(tester.view.reset);
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: PaypalCreditPage(controller: controller),
      ),
    );
    await tester.pumpAndSettle();

    expect(
      find.text('Noch 2 Raten, nächste Abbuchung 23.12.2099: 74,20 €'),
      findsOneWidget,
    );
    expect(find.text('Monatsrate seit 06.01.2026'), findsOneWidget);
    expect(find.textContaining('Keine passende Zahlung'), findsOneWidget);
    expect(find.text('Erfundener Laden'), findsNothing);
    await tester.tap(find.text('Erledigt (1)'));
    await tester.pumpAndSettle();
    expect(find.text('Erfundener Laden'), findsOneWidget);

    await tester.tap(find.text('Erfundener Shop'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Ist bezahlt'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Erfundener Drucker'));
    await tester.pumpAndSettle();
    expect(find.textContaining('5 von 12 Raten'), findsOneWidget);
    await tester.enterText(find.byType(TextField).last, '99');
    await tester.tap(find.text('Ratenplan speichern'));
    await tester.pumpAndSettle();
    expect(
      find.text('Bitte gib eine Anzahl von 1 bis 60 Raten ein.'),
      findsOneWidget,
    );
    await tester.enterText(find.byType(TextField).last, '24');
    await tester.tap(find.text('Ratenplan speichern'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Kauf eintragen'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).at(0), 'Neuer Shop');
    await tester.enterText(find.byType(TextField).at(1), '100');
    await tester.tap(find.text('Speichern'));
    await tester.pumpAndSettle();

    expect(sent[0].$1, 'PATCH');
    expect(sent[0].$2, '/api/v1/paypal-credit/2');
    expect(sent[0].$3, {'closed': true});
    expect(sent[1].$3, {'rate_cents': 7420, 'months': 24});
    expect(sent[2].$1, 'POST');
    expect(sent[2].$3, containsPair('amount_cents', 10000));
    expect(sent[2].$3, containsPair('months', null));
  });
}
