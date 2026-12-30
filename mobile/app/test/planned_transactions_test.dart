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
}) => {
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
  List<Map<String, dynamic>> upcoming,
) async {
  tester.view.physicalSize = const Size(390, 844);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  final controller = MobileConnectionController(
    apiClient: MobileApiClient(
      sessionStore: await pairedStore(),
      transport: ScriptedTransport(
        (request) => request.uri.path == '/api/v1/overview'
            ? jsonResponse(200, {
                'as_of': '${_day(0)}T08:00:00+00:00',
                'accounts': <Object>[],
                'budgets': <Object>[],
                'alerts': <Object>[],
                'month': {'income_cents': 0, 'expense_cents': 0},
                'forecast': {'free_cents': 0, 'upcoming': upcoming},
              })
            : serverAnswer(request, transactions: _bookings),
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
  return controller;
}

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
    expect(find.textContaining('überfällig'), findsOneWidget);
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

  testWidgets('few planned payments leave no gap at the top', (tester) async {
    await _pump(tester, [_upcoming('Miete', 1, -77000)]);
    expect(tester.getTopLeft(find.text('Morgen, geplant')).dy, lessThan(260));
  });

  testWidgets('a planned payment cannot be opened or selected', (tester) async {
    await _pump(tester, [_upcoming('Miete', 1, -77000)]);
    await tester.tap(find.text('Miete'));
    await tester.longPress(find.text('Miete'));
    await tester.pumpAndSettle();
    expect(find.text('Miete'), findsOneWidget);
    expect(find.textContaining('ausgewählt'), findsNothing);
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
