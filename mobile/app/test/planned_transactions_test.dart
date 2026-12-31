import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/app/kassensturz_app.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/transactions/planned_transactions.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

String _day(int fromToday) {
  final now = DateTime.now();
  final day = DateTime(now.year, now.month, now.day + fromToday);
  return '${day.year}-${day.month.toString().padLeft(2, '0')}-'
      '${day.day.toString().padLeft(2, '0')}';
}

Map<String, dynamic> _upcoming(
  String name,
  int fromToday,
  int cents, {
  int account = 1,
  bool overdue = false,
  Map<String, dynamic>? ref,
}) => {
  'ref': ref,
  'date': _day(fromToday),
  'name': name,
  'amount_cents': cents,
  'interval': 'monatlich',
  'overdue': overdue,
  'account_id': account,
  'account_name': account == 1 ? 'Girokonto' : 'Zweitkonto',
  'category': {'id': 6, 'name': 'Lebensmittel'},
};

final _bookings = <Map<String, dynamic>>[
  for (var i = 0; i < 20; i++)
    {
      'id': i + 1,
      'amount_cents': -1000 - i,
      'counterparty': 'Gebucht $i',
      'purpose': '',
      'booking_date': _day(-i),
      'category': null,
      'account_name': 'Girokonto',
      'manual': false,
    },
];

Future<MobileConnectionController> _pump(
  WidgetTester tester,
  List<Map<String, dynamic>> upcoming, {
  List<RecordedRequest>? sent,
  bool oldServer = false,
  List<Map<String, dynamic>> early = const [],
}) async {
  tester.view.physicalSize = const Size(390, 844);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  final controller = MobileConnectionController(
    apiClient: MobileApiClient(
      sessionStore: await pairedStore(),
      transport: ScriptedTransport((request) {
        if (request.method != 'GET') sent?.add(request);
        return request.uri.path == '/api/v1/overview'
            ? jsonResponse(200, {
                'as_of': '${_day(0)}T08:00:00+00:00',
                'accounts': [
                  {'id': 1, 'name': 'Girokonto', 'in_forecast': true},
                  {'id': 2, 'name': 'Zweitkonto', 'in_forecast': true},
                  {'id': 3, 'name': 'Sparbuch', 'in_forecast': false},
                ],
                'plans': {
                  'planned': [
                    {
                      'id': 9,
                      'label': 'Reifen',
                      'cents': 30000,
                      'due_date': _day(3),
                    },
                  ],
                  'expected': <Object>[],
                },
                'budgets': <Object>[],
                'alerts': <Object>[],
                'month': {'income_cents': 0, 'expense_cents': 0},
                'forecast': {'free_cents': 0, 'upcoming': upcoming},
              })
            : request.method != 'GET'
            ? jsonResponse(200, {'ok': true})
            : serverAnswer(
                request,
                transactions: [...early, ..._bookings],
                capabilities: [
                  ...fullCapabilities,
                  'plans',
                  'plans.edit',
                  'transfers',
                  'transactions.bulk',
                  if (!oldServer) 'upcoming.edit',
                ],
              );
      }),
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
  return controller;
}

Map<String, dynamic> _body(RecordedRequest request) =>
    jsonDecode(request.body!) as Map<String, dynamic>;

void main() {
  testWidgets('opens at today with the next payments right above', (
    tester,
  ) async {
    await _pump(tester, [
      _upcoming('Miete', 1, -77000, overdue: true),
      for (var i = 2; i < 22; i++) _upcoming('Vertrag $i', i, -1000),
      _upcoming('Erst später', 40, -5000),
    ]);

    expect(find.text('Morgen, geplant'), findsOneWidget);
    expect(find.textContaining('schon fällig'), findsOneWidget);
    final planned = tester.getTopLeft(find.text('Miete')).dy;
    final booked = tester.getTopLeft(find.text('Gebucht 0')).dy;
    expect(planned, lessThan(booked));
    expect(planned, greaterThan(150));
    expect(booked, lessThan(700));
    // Suche und Filter stehen fest darüber.
    expect(find.byTooltip('Filter').hitTestable(), findsOneWidget);
    // Der ganze Monat ist da, was danach kommt nicht.
    expect(find.text('Vertrag 21'), findsOneWidget);
    expect(find.text('Erst später'), findsNothing);
  });

  testWidgets('a booking dated ahead stands in order among the planned', (
    tester,
  ) async {
    Map<String, dynamic> early(int id, String name, int day) => {
      ..._bookings.first,
      'id': id,
      'counterparty': name,
      'booking_date': _day(day),
    };
    final controller = await _pump(
      tester,
      [
        _upcoming('Miete', 1, -77000),
        _upcoming('Strom', 3, -5000),
        for (var i = 5; i < 22; i++) _upcoming('Vertrag $i', i, -1000),
      ],
      early: [early(90, 'Übertrag', 4), early(91, 'Erstattung', 3)],
    );
    double top(String text) => tester.getTopLeft(find.text(text)).dy;
    expect(top('Vertrag 5'), lessThan(top('Übertrag')));
    expect(top('Übertrag'), lessThan(top('Erstattung')));
    expect(top('Erstattung'), lessThan(top('Strom')));
    expect(top('Strom'), lessThan(top('Miete')));
    expect(top('Miete'), lessThan(top('Gebucht 0')));
    expect(find.textContaining('vorgemerkt'), findsOneWidget);
    // „Heute“ ist weiter im Blick, und die Buchung lässt sich auswählen.
    expect(top('Gebucht 0'), lessThan(700));
    await tester.ensureVisible(find.text('Übertrag'));
    await tester.pumpAndSettle();
    await tester.longPress(find.text('Übertrag'));
    await tester.pumpAndSettle();
    expect(find.textContaining('ausgewählt'), findsOneWidget);
    await tester.tap(find.text('Übertrag'));
    await tester.pumpAndSettle();

    // Ohne Geplantes bleibt sie oben und beschriftet.
    await controller.setTransactionSearch('x');
    await tester.pumpAndSettle();
    expect(find.text('Miete'), findsNothing);
    expect(find.textContaining('vorgemerkt'), findsNWidgets(2));
    expect(top('Übertrag'), lessThan(top('Gebucht 0')));
  });

  testWidgets('few planned payments leave no gap at the top', (tester) async {
    await _pump(tester, [_upcoming('Miete', 1, -77000)]);
    expect(tester.getTopLeft(find.text('Morgen, geplant')).dy, lessThan(260));
  });

  final contract = {
    'kind': 'contract',
    'key': 'miete',
    'due': _day(1),
    'changed': false,
  };

  testWidgets('an older server or a missing reference opens nothing', (
    tester,
  ) async {
    await _pump(tester, [
      _upcoming('Miete', 1, -77000, ref: contract),
      _upcoming('Ohne Bezug', 2, -100),
    ], oldServer: true);
    await tester.tap(find.text('Miete'));
    await tester.tap(find.text('Ohne Bezug'));
    await tester.longPress(find.text('Miete'));
    await tester.pumpAndSettle();
    expect(find.text('Speichern'), findsNothing);
    expect(find.textContaining('ausgewählt'), findsNothing);
  });

  testWidgets('saves only what was changed', (tester) async {
    final sent = <RecordedRequest>[];
    await _pump(tester, [
      _upcoming('Miete', 1, -77000, ref: contract),
    ], sent: sent);
    await tester.tap(find.text('Miete'));
    await tester.pumpAndSettle();
    expect(find.text('Änderungen zurücksetzen'), findsNothing);
    await tester.enterText(find.widgetWithText(TextField, 'Betrag'), '800,50');
    await tester.tap(find.text('Lebensmittel').last);
    await tester.pumpAndSettle();
    expect(find.text('Gehalt'), findsNothing);
    await tester.tap(find.text('Wohnen').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Girokonto').last);
    await tester.pumpAndSettle();
    expect(find.text('Sparbuch'), findsNothing);
    await tester.tap(find.text('Zweitkonto').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Speichern'));
    await tester.pumpAndSettle();
    expect(sent.single.uri.path, '/api/v1/upcoming/change');
    expect(_body(sent.single), {
      'key': 'miete',
      'due': _day(1),
      'amount_cents': -80050,
      'category_id': 5,
      'account_id': 2,
    });
    expect(find.text('Speichern'), findsNothing);
  });

  testWidgets('a payment can be left out once and brought back', (
    tester,
  ) async {
    final sent = <RecordedRequest>[];
    await _pump(tester, [
      _upcoming('Miete', 1, -77000, ref: contract),
    ], sent: sent);
    await tester.tap(find.text('Miete'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Fällt diesmal aus'));
    await tester.pumpAndSettle();
    expect(_body(sent.single)['skip'], isTrue);
    await tester.tap(find.text('Rückgängig'));
    await tester.pumpAndSettle();
    expect(_body(sent.last)['skip'], isFalse);
  });

  testWidgets('a contract can be stopped or reset', (tester) async {
    final sent = <RecordedRequest>[];
    await _pump(tester, [
      _upcoming('Miete', 1, -77000, ref: {...contract, 'changed': true}),
    ], sent: sent);
    await tester.tap(find.text('Miete'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Änderungen zurücksetzen'));
    await tester.pumpAndSettle();
    expect(_body(sent.single)['reset'], isTrue);
    await tester.tap(find.text('Miete'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Kommt nicht mehr'));
    await tester.pumpAndSettle();
    expect(sent.last.uri.path, '/api/v1/contracts/miete');
    expect(_body(sent.last), {'status': 'ignored'});
  });

  testWidgets('a detected transfer becomes an own one or is excluded', (
    tester,
  ) async {
    final sent = <RecordedRequest>[];
    await _pump(tester, [
      _upcoming(
        'Übertrag an Sparen',
        1,
        -5000,
        ref: {
          'kind': 'transfer',
          'rule_id': null,
          'detected_key': 'transfer:1:3',
          'source_id': 1,
          'target_id': 3,
          'day': 4,
        },
      ),
    ], sent: sent);
    await tester.tap(find.text('Übertrag an Sparen'));
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField, 'Betrag'), '60');
    await tester.tap(find.text('Speichern'));
    await tester.pumpAndSettle();
    expect(_body(sent.single), {
      'source_id': 1,
      'target_id': 3,
      'cents': 6000,
      'day': 4,
      'detected_key': 'transfer:1:3',
    });
    await tester.tap(find.text('Übertrag an Sparen'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Kommt nicht mehr'));
    await tester.pumpAndSettle();
    expect(sent.last.uri.path, '/api/v1/transfers/exclude');
  });

  testWidgets('an own transfer is changed and removed for good', (
    tester,
  ) async {
    final sent = <RecordedRequest>[];
    await _pump(tester, [
      _upcoming(
        'Übertrag an Sparen',
        1,
        -5000,
        ref: {
          'kind': 'transfer',
          'rule_id': 7,
          'detected_key': 'transfer:1:3',
          'source_id': 1,
          'target_id': 3,
          'day': 4,
        },
      ),
    ], sent: sent);
    await tester.tap(find.text('Übertrag an Sparen'));
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField, 'Am Tag'), '9');
    await tester.tap(find.text('Speichern'));
    await tester.pumpAndSettle();
    expect(
      (sent.single.method, sent.single.uri.path),
      ('PATCH', '/api/v1/transfers/7'),
    );
    expect(_body(sent.single), {'cents': 5000, 'day': 9});
    sent.clear();
    await tester.tap(find.text('Übertrag an Sparen'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Kommt nicht mehr'));
    await tester.pumpAndSettle();
    expect(
      [for (final r in sent) '${r.method} ${r.uri.path}'],
      ['POST /api/v1/transfers/exclude', 'DELETE /api/v1/transfers/7'],
    );
  });

  testWidgets('a one-off expense opens its known actions', (tester) async {
    await _pump(tester, [
      _upcoming('Reifen', 3, -30000, ref: {'kind': 'planned', 'id': 9}),
    ]);
    await tester.tap(find.text('Reifen'));
    await tester.pumpAndSettle();
    expect(find.text('Ändern'), findsOneWidget);
  });

  testWidgets('filters apply to planned payments too', (tester) async {
    final controller = await _pump(tester, [
      _upcoming('Miete', 1, -77000),
      _upcoming('Gehalt', 2, 300000, account: 2),
    ]);
    List<Object?> names() => [
      for (final item in plannedTransactions(controller, DateTime.now()))
        item['counterparty'],
    ];
    expect(names(), ['Gehalt', 'Miete']);

    await controller.setTransactionKind('in');
    expect(names(), ['Gehalt']);
    await controller.setTransactionKind(null);
    await controller.setTransactionFilter(accountId: 1);
    expect(names(), ['Miete']);
    await controller.setTransactionFilter();
    await controller.setTransactionSearch('kiosk');
    expect(names(), isEmpty);
    await controller.setTransactionSearch('');
    await controller.setTransactionMonth(_day(0).substring(0, 7));
    expect(names(), isEmpty);
    await tester.pumpAndSettle();
  });
}
