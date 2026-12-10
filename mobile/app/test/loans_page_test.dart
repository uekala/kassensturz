import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/accounts/loan_create_sheet.dart';
import 'package:kassensturz_mobile/features/accounts/loan_curve.dart';
import 'package:kassensturz_mobile/features/accounts/loan_rate_section.dart';
import 'package:kassensturz_mobile/features/accounts/loan_sheet.dart';
import 'package:kassensturz_mobile/features/accounts/loans_page.dart';
import 'package:kassensturz_mobile/features/accounts/server_finance_pages.dart';

import 'support/fake_server.dart';

const _capabilities = [
  ...fullCapabilities,
  'accounts.manage',
  'accounts.value',
  'loans',
  'loans.list',
  'loans.link',
];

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
  tester.view.physicalSize = const Size(390, 900);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  await tester.pumpWidget(MaterialApp(theme: AppTheme.light(), home: page));
  await tester.runAsync(() => Future<void>.delayed(Duration.zero));
  await tester.pumpAndSettle();
}

const _loans = {
  'items': [
    {
      'id': 7,
      'name': 'Erfundener Autokredit',
      'ready': true,
      'missing': <String>[],
      'rest_cents': 1500000,
      'estimated': true,
      'entered_cents': 1600000,
      'entered_on': '2026-09-01',
      'start_cents': 2000000,
      'start_on': '2025-12-01',
      'paid_off_cents': 500000,
      'rate_milli': 3600,
      'payment_cents': 35000,
      'covers_interest': true,
      'months': 46,
      'end_date': '2030-10-01',
      'interest_cents': 110000,
      'missing_rates': 1,
    },
    {
      'id': 8,
      'name': 'Erfundener Kleinkredit',
      'ready': false,
      'missing': ['rate', 'payment'],
      'rest_cents': 50000,
      'estimated': false,
      'entered_cents': 50000,
      'entered_on': '2026-12-01',
      'start_cents': 50000,
      'start_on': '2026-12-01',
      'paid_off_cents': 0,
      'rate_milli': null,
      'payment_cents': null,
      'missing_rates': 0,
    },
  ],
  'rest_cents': 1550000,
  'payment_cents': 35000,
  'interest_cents': 110000,
  'debt_free_on': null,
};

/// Ein Eingabefeld nach dem Anfang seiner Beschriftung.
Finder _field(String label) => find.byWidgetPredicate(
  (widget) =>
      widget is TextField &&
      (widget.decoration?.labelText?.startsWith(label) ?? false),
);

void main() {
  testWidgets('the accounts tab leads to the loans', (tester) async {
    final transport = ScriptedTransport((request) {
      if (request.uri.path == '/api/v1/loans') {
        return jsonResponse(200, _loans);
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() async {
      final controller = await _controller(transport);
      await controller.loadFinancialData();
      return controller;
    }))!;
    addTearDown(controller.dispose);
    await _pump(
      tester,
      Scaffold(body: ServerAccountsPage(controller: controller)),
    );
    expect(find.text('Restschuld, Rate und Laufzeit im Blick'), findsOneWidget);
    await tester.tap(find.text('Kredite'));
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(find.text('Restschuld gesamt'), findsOneWidget);
  });

  testWidgets('loans sit in one place: the group Kredite', (tester) async {
    final transport = ScriptedTransport((request) {
      if (request.uri.path == '/api/v1/loans') {
        return jsonResponse(200, _loans);
      }
      if (request.uri.path == '/api/v1/overview') {
        return jsonResponse(200, {
          'as_of': '2026-11-10T12:00:00+00:00',
          'budgets': <Object>[],
          'alerts': <Object>[],
          'forecast': <String, Object>{},
          'month': <String, Object>{},
          'accounts': [
            for (final (id, name, type) in [
              (11, 'Erfundener Autokredit', 'kredit'),
              (12, 'Erfundener Hauskredit', 'kredit'),
              (13, 'Erfundene Kreditkarte', 'kreditkarte'),
            ])
              {
                'id': id,
                'name': name,
                'type': type,
                'group': 'kredite',
                'in_forecast': false,
                'balance_cents': -100000,
                'balance_known': true,
                'manual_entries': false,
              },
          ],
        });
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() async {
      final controller = await _controller(transport);
      await controller.loadFinancialData();
      return controller;
    }))!;
    addTearDown(controller.dispose);
    await _pump(
      tester,
      Scaffold(body: ServerAccountsPage(controller: controller)),
    );
    // Nur die Kachel der Gruppe, keine zweite Karte, deren Zahl sich mit der
    // Gruppe beißt; der Tilgungsplan steht hinter der Kachel.
    expect(find.text('Kredite'), findsOneWidget);
    expect(find.text('3 Konten'), findsOneWidget);
    expect(find.textContaining('2 Kredite ·'), findsNothing);
    await tester.tap(find.byKey(const ValueKey('kontengruppe-kredite')));
    await tester.pumpAndSettle();
    expect(
      find.text('Restschuld, Rate und Laufzeit der 2 Kredite'),
      findsOneWidget,
    );
    await tester.tap(find.text('Tilgungspläne'));
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(find.text('Restschuld gesamt'), findsOneWidget);
  });

  testWidgets('the loans page shows rest, progress, end and what is missing', (
    tester,
  ) async {
    final transport = ScriptedTransport((request) {
      if (request.uri.path == '/api/v1/loans') {
        return jsonResponse(200, _loans);
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    expect(controller.canListLoans, isTrue);
    await _pump(tester, LoansPage(controller: controller));

    expect(find.text('Restschuld gesamt'), findsOneWidget);
    expect(find.text('15.500,00 €'), findsOneWidget);
    expect(find.textContaining('350,00 € Raten im Monat'), findsOneWidget);
    expect(find.textContaining('1.100,00 € Zinsen'), findsOneWidget);
    expect(find.text('Erfundener Autokredit'), findsOneWidget);
    expect(
      find.text('5.000,00 € getilgt seit 01.12.2025 (25 %)'),
      findsOneWidget,
    );
    expect(
      find.text(
        '350,00 € im Monat · fertig 10/2030, noch 3 Jahre und 10 Monate',
      ),
      findsOneWidget,
    );
    expect(find.text('Eine Rate ist nicht gebucht.'), findsOneWidget);
    expect(find.text('Es fehlt: Sollzins, Monatsrate'), findsOneWidget);
    expect(find.text('Kredit anlegen'), findsOneWidget);
  });

  testWidgets('without loans the page explains how to start', (tester) async {
    final transport = ScriptedTransport((request) {
      if (request.uri.path == '/api/v1/loans') {
        return jsonResponse(200, {
          'items': <Object>[],
          'rest_cents': 0,
          'payment_cents': 0,
          'interest_cents': 0,
          'debt_free_on': null,
        });
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    await _pump(tester, LoansPage(controller: controller));
    expect(find.text('Noch kein Kredit'), findsOneWidget);
    expect(find.textContaining('Leg deinen Kredit'), findsOneWidget);
  });

  testWidgets('a new loan is created with rest, rate and payment', (
    tester,
  ) async {
    final writes = <RecordedRequest>[];
    final transport = ScriptedTransport((request) {
      if (request.method != 'GET' &&
          request.uri.path.startsWith('/api/v1/accounts')) {
        writes.add(request);
        if (request.method == 'POST') {
          return jsonResponse(201, {
            'account': {'id': 9},
          });
        }
        return jsonResponse(200, {'account': null});
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    await _pump(
      tester,
      Scaffold(body: LoanCreateSheet(controller: controller)),
    );

    await tester.tap(find.text('Kredit anlegen').last);
    await tester.pumpAndSettle();
    expect(find.text('Bitte gib dem Kredit einen Namen.'), findsOneWidget);

    await tester.enterText(
      find.byType(TextField).first,
      'Erfundener Autokredit',
    );
    await tester.tap(find.text('Kredit anlegen').last);
    await tester.pumpAndSettle();
    expect(find.textContaining('Gib Kreditbetrag und'), findsOneWidget);
    await tester.enterText(_field('Restschuld heute'), '15.000,00');
    await tester.enterText(_field('Sollzins'), '3,6');
    await tester.enterText(_field('Monatsrate'), '350');
    await tester.tap(find.text('Kredit anlegen').last);
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();

    expect(
      [for (final w in writes) '${w.method} ${w.uri.path}'],
      [
        'POST /api/v1/accounts',
        'PUT /api/v1/accounts/9/value',
        'PATCH /api/v1/accounts/9',
      ],
    );
    expect(jsonDecode(writes[0].body!), {
      'name': 'Erfundener Autokredit',
      'kind': 'kredit',
    });
    expect(jsonDecode(writes[1].body!), {'value_cents': 1500000});
    expect(jsonDecode(writes[2].body!), {
      'loan_rate_milli': 3600,
      'loan_payment_cents': 35000,
    });
  });

  test('loan points: entered, estimated, then the plan per year', () {
    final points = loanPoints({
      'history': [
        {'date': '2025-12-01', 'rest_cents': 2000000},
        {'date': '2026-09-01', 'rest_cents': 1600000},
      ],
      'since_entry': [
        {'date': '2026-10-01', 'rest_cents': 1570000},
        {'date': '2026-11-01', 'rest_cents': 1540000},
      ],
      'years': [
        {'year': 2026, 'rest_cents': 1510000},
        {'year': 2027, 'rest_cents': 1150000},
      ],
    });
    expect(
      [for (final p in points) p.cents],
      [2000000, 1600000, 1570000, 1540000, 1510000, 1150000],
    );
    expect(
      [for (final p in points) p.planned],
      [false, false, false, false, true, true],
    );
    expect(loanSpan(46), '3 Jahre und 10 Monate');
    expect(parseRateMilli('3,49'), 3490);
    expect(parseRateMilli('31'), isNull);
  });

  testWidgets('a booking links its payee to a loan and back', (tester) async {
    final writes = <RecordedRequest>[];
    String? payee;
    final transport = ScriptedTransport((request) {
      if (request.uri.path == '/api/v1/loans') {
        return jsonResponse(200, {
          'items': [
            {'id': 7, 'name': 'Erfundener Autokredit', 'payee': payee},
          ],
        });
      }
      if (request.method == 'PUT' &&
          request.uri.path == '/api/v1/accounts/7/loan/payee') {
        writes.add(request);
        final tx = (jsonDecode(request.body!) as Map)['transaction_id'];
        payee = tx == null ? null : 'Erfundene Kreditbank';
        return jsonResponse(200, {'payee': payee});
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    expect(controller.canLinkLoans, isTrue);
    await _pump(
      tester,
      Scaffold(
        body: LoanRateSection(
          controller: controller,
          transactionId: 42,
          counterparty: 'erfundene  Kreditbank',
        ),
      ),
    );
    expect(find.text('Keinen'), findsOneWidget);

    await tester.tap(find.text('Keinen'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Erfundener Autokredit'));
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(jsonDecode(writes.last.body!), {'transaction_id': 42});
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(find.text('Erfundener Autokredit'), findsOneWidget);
    expect(
      find.text('Jede Abbuchung an diesen Empfänger zählt als Rate.'),
      findsOneWidget,
    );

    await tester.tap(find.text('Erfundener Autokredit'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Keinen').last);
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(jsonDecode(writes.last.body!), {'transaction_id': null});
  });

  test('linked rates: every payment to the payee counts', () {
    final (ok, okMissing) = bookedRatesText({
      'payment_cents': 31000,
      'booked': {
        'linked': true,
        'expected': 3,
        'count': 3,
        'counterparty': 'Erfundene Kreditbank',
        'missing': <String>[],
      },
    })!;
    expect(okMissing, isFalse);
    expect(
      ok,
      '✓ Jede Abbuchung an Erfundene Kreditbank zählt als Rate. Seit dem '
      'Eintrag sind alle 3 Raten gebucht.',
    );
    final (gap, gapMissing) = bookedRatesText({
      'payment_cents': 31000,
      'booked': {
        'linked': true,
        'expected': 3,
        'count': 2,
        'counterparty': 'Erfundene Kreditbank',
        'missing': ['2026-11'],
      },
    })!;
    expect(gapMissing, isTrue);
    expect(gap, contains('Für 11/2026 ist keine gebucht'));
    expect(payeeKey(' Erfundene   KREDITBANK '), 'erfundene kreditbank');
  });

  testWidgets('a balloon loan is created with its final payment and end', (
    tester,
  ) async {
    final writes = <RecordedRequest>[];
    final transport = ScriptedTransport((request) {
      if (request.method != 'GET' &&
          request.uri.path.startsWith('/api/v1/accounts')) {
        writes.add(request);
        if (request.method == 'POST') {
          return jsonResponse(201, {
            'account': {'id': 9},
          });
        }
        return jsonResponse(200, {'account': null});
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    await _pump(
      tester,
      Scaffold(body: LoanCreateSheet(controller: controller)),
    );
    await tester.enterText(find.byType(TextField).first, 'Erfundener Ballon');
    await tester.enterText(_field('Restschuld heute'), '20000');
    await tester.enterText(_field('Sollzins'), '3');
    await tester.enterText(_field('Monatsrate'), '300');
    await tester.ensureVisible(find.text('Ballonkredit'));
    await tester.tap(find.text('Ballonkredit'));
    await tester.pumpAndSettle();
    await tester.enterText(_field('Schlussrate'), '14000');
    await tester.tap(find.text('Kredit anlegen').last);
    await tester.pumpAndSettle();
    expect(find.text('Bitte wähle das Laufzeitende.'), findsOneWidget);
    await tester.ensureVisible(find.text('Laufzeitende wählen'));
    await tester.tap(find.text('Laufzeitende wählen'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('OK'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Kredit anlegen').last);
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    final terms = jsonDecode(writes.last.body!) as Map;
    expect(terms['loan_balloon_cents'], 1400000);
    expect(terms['loan_payment_cents'], 30000);
    final now = DateTime.now();
    expect(DateTime.parse(terms['matures_on'] as String).year, now.year + 3);
  });

  test('balloon text names the due day and a differing contract', () {
    expect(
      balloonText({
        'balloon_cents': 1382431,
        'balloon_on': '2028-12-09',
        'balloon_contract_cents': 1400000,
      }),
      '13.824,31 € am 09.12.2028 (laut Vertrag 14.000,00 €)',
    );
    expect(
      balloonText({
        'balloon_cents': 1400000,
        'balloon_on': '2028-12-09',
        'balloon_contract_cents': 1400000,
      }),
      '14.000,00 € am 09.12.2028',
    );
  });

  testWidgets('a loan from the contract needs no rest of today', (
    tester,
  ) async {
    final writes = <RecordedRequest>[];
    final transport = ScriptedTransport((request) {
      if (request.method != 'GET' &&
          request.uri.path.startsWith('/api/v1/accounts')) {
        writes.add(request);
        if (request.method == 'POST') {
          return jsonResponse(201, {
            'account': {'id': 9},
          });
        }
        return jsonResponse(200, {'account': null});
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    await _pump(
      tester,
      Scaffold(body: LoanCreateSheet(controller: controller)),
    );
    await tester.enterText(find.byType(TextField).first, 'Erfundener Kredit');
    await tester.enterText(_field('Kreditbetrag'), '24000');
    await tester.enterText(_field('Anzahlung'), '5000');
    await tester.enterText(_field('Monatsrate'), '500');
    await tester.tap(find.text('Kreditbeginn wählen'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('OK'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Kredit anlegen').last);
    await tester.tap(find.text('Kredit anlegen').last);
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(
      [for (final w in writes) '${w.method} ${w.uri.path}'],
      ['POST /api/v1/accounts', 'PATCH /api/v1/accounts/9'],
    );
    final terms = jsonDecode(writes.last.body!) as Map;
    expect(terms['loan_amount_cents'], 2400000);
    expect(terms['loan_down_cents'], 500000);
    expect(terms['loan_payment_cents'], 50000);
    expect(terms['loan_start'], isA<String>());
  });

  test('contract and term in words', () {
    expect(
      contractText({
        'loan_amount_cents': 2400000,
        'loan_start': '2025-12-01',
        'loan_down_cents': 500000,
      }),
      '24.000,00 € seit 12/2025, Anzahlung 5.000,00 €',
    );
    expect(contractText({'loan_amount_cents': null}), isNull);
    expect(
      termText({'term_months': 48, 'elapsed_months': 12}),
      '4 Jahre, davon 1 Jahr um (25 %)',
    );
    expect(
      termText({'term_months': 48, 'elapsed_months': 0}),
      '4 Jahre, gerade begonnen',
    );
  });

  test('first linked rate as start hint', () {
    expect(
      startHintText({
        'start_hint': {'date': '2024-05-15', 'older': false},
      }),
      'Erste Rate am 15.05.2024 gefunden.',
    );
    expect(
      startHintText({
        'start_hint': {'date': '2026-11-03', 'older': true},
      }),
      startsWith('Erste Rate am 03.11.2026 gefunden. Deine Buchungen'),
    );
    expect(startHintText({'start_hint': null}), isNull);
  });

  test('asset behind a loan against the balloon', () {
    expect(
      assetText({
        'asset': {
          'name': 'Erfundener Kombi',
          'value_cents': 1950000,
          'end_value_cents': 1200000,
        },
        'balloon_cents': 1382431,
      }),
      'Erfundener Kombi, heute 19.500,00 €, am Kreditende geschätzt '
      '12.000,00 €, deckt die Schlussrate nicht (1.824,31 € fehlen)',
    );
    expect(assetText({'asset': null}), isNull);
  });
}
