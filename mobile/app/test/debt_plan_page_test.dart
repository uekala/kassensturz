import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/accounts/debt_plan_page.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

void main() {
  testWidgets('calculates with extra money and a rate for the card', (
    tester,
  ) async {
    var sent = <String, dynamic>{
      'extra_cents': 0,
      'once_cents': 0,
      'strategy': 'rate',
    };
    final plan = {
      'done': true,
      'months': 20,
      'end_date': '2028-08-15',
      'interest_cents': 50000,
      'interest_saved_cents': 12345,
      'months_saved': 14,
      'steps': [
        {'name': 'Testkredit', 'months': 20, 'end_date': '2028-08-15'},
      ],
      'open': <String>[],
    };
    final transport = ScriptedTransport((request) {
      expect(request.uri.path, '/api/v1/debt-plan');
      if (request.method == 'PUT') {
        sent = Map<String, dynamic>.from(jsonDecode(request.body!) as Map);
      }
      return jsonResponse(200, {
        'rest_cents': 820000,
        'payment_cents': 25000,
        'interest_month_cents': 3400,
        'extra_cents': sent['extra_cents'],
        'once_cents': sent['once_cents'],
        'strategy': sent['strategy'],
        'savings_cents': 100000,
        'highest_rate_milli': 4990,
        'base': {'done': true},
        'plans': {
          'rate': plan,
          'small': {...plan, 'interest_cents': 51000},
        },
        'items': [
          {
            'id': 'loan:1',
            'kind': 'loan',
            'name': 'Testkredit',
            'rest_cents': 820000,
            'rate_milli': 4990,
            'payment_cents': 25000,
            'extra': true,
            'missing': <String>[],
            'planned': true,
          },
          {
            'id': 'card:2',
            'kind': 'card',
            'name': 'Testkarte',
            'rest_cents': 14000,
            'rate_milli': null,
            'payment_cents': 0,
            'extra': true,
            'missing': <String>[],
            'paid_in_full': true,
            'planned': false,
          },
          {
            'id': 'paypal:3',
            'kind': 'paypal',
            'name': 'PayPal, später bezahlen',
            'rest_cents': 9000,
            'rate_milli': null,
            'payment_cents': null,
            'extra': false,
            'missing': <String>[],
            'planned': true,
          },
        ],
      });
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
    tester.view.physicalSize = const Size(800, 3600);
    tester.view.devicePixelRatio = 2;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: DebtPlanPage(controller: controller),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Schuldenfrei 08/2028'), findsOneWidget);
    expect(find.textContaining('1 Jahr und 2 Monate früher'), findsOneWidget);
    expect(find.textContaining('10,00 € mehr Zinsen'), findsOneWidget);
    expect(find.textContaining('jeden Monat ganz bezahlt'), findsOneWidget);

    await tester.enterText(find.byKey(const ValueKey('debt-extra')), '150');
    await tester.tap(find.text('Berechnen'));
    await tester.pumpAndSettle();
    expect(sent['extra_cents'], 15000);
    expect((sent['items'] as Map).keys, ['loan:1', 'card:2']);

    await tester.tap(find.text('Testkarte'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const ValueKey('debt-rate')), '19,9');
    await tester.enterText(find.byKey(const ValueKey('debt-payment')), '50');
    await tester.tap(find.text('Übernehmen'));
    await tester.pumpAndSettle();
    expect((sent['items'] as Map)['card:2'], {
      'extra': true,
      'payment_cents': 5000,
      'rate_milli': 19900,
    });
  });
}
