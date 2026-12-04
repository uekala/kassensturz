import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/analysis/category_transactions_page.dart';
import 'package:kassensturz_mobile/features/transactions/transactions_page.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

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

Future<void> _settle(WidgetTester tester) async {
  await tester.runAsync(() => Future<void>.delayed(Duration.zero));
  await tester.pumpAndSettle();
}

const _booking = {
  'id': 7,
  'account_id': 1,
  'booking_date': '2026-03-14',
  'amount_cents': -2350,
  'counterparty': 'Erfundene Drogerie',
  'category': {'id': 6, 'name': 'Lebensmittel'},
  'account_name': 'Girokonto',
};

void main() {
  test('month labels and the last months', () {
    expect(monthLabel('2026-03'), 'März 2026');
    expect(monthLabel('kaputt'), 'kaputt');
    final months = recentMonths(DateTime(2026, 2, 10), count: 3);
    expect(months, ['2026-02', '2026-01', '2025-12']);
  });

  testWidgets('a category of the analysis lists its bookings', (tester) async {
    final transport = ScriptedTransport(
      (request) => serverAnswer(request, transactions: [_booking]),
    );
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: CategoryTransactionsPage(
          controller: controller,
          categoryId: 5,
          name: 'Wohnen',
          month: '2026-03',
          cents: 2350,
        ),
      ),
    );
    await _settle(tester);
    final query = transport.requests
        .lastWhere((r) => r.uri.path == '/api/v1/transactions')
        .uri
        .queryParameters;
    expect(query['month'], '2026-03');
    expect(query['category_id'], '5');
    expect(find.text('Ausgegeben im März 2026'), findsOneWidget);
    expect(find.textContaining('Erfundene Drogerie'), findsOneWidget);
  });

  test('the month filter goes to the server and counts as filter', () async {
    final transport = ScriptedTransport(
      (request) => serverAnswer(request, transactions: [_booking]),
    );
    final controller = await _controller(transport);
    addTearDown(controller.dispose);
    await controller.setTransactionMonth('2026-03');
    expect(controller.filterMonth, '2026-03');
    expect(controller.hasTransactionFilter, isTrue);
    final query = transport.requests
        .lastWhere((r) => r.uri.path == '/api/v1/transactions')
        .uri
        .queryParameters;
    expect(query['month'], '2026-03');
    await controller.setTransactionMonth(null);
    expect(controller.hasTransactionFilter, isFalse);
  });
}
