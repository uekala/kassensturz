import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/accounts/server_finance_pages.dart';
import 'package:kassensturz_mobile/features/more/contracts_page.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

const _contractPath = '/api/v1/contracts/history';
const _budgetPath = '/api/v1/budgets/history';

Map<String, dynamic> _history(Map<int, int> cents, int average, {int? limit}) =>
    {
      'months': [
        for (var month = 1; month <= 12; month++)
          {
            'month': '2026-${month.toString().padLeft(2, '0')}',
            'cents': cents[month] ?? 0,
          },
      ],
      'average_cents': average,
      'limit_cents': ?limit,
    };

Future<(ScriptedTransport, MobileConnectionController)> _pump(
  WidgetTester tester,
  Widget Function(MobileConnectionController controller) page, {
  bool supported = true,
  Map<String, dynamic>? total,
}) async {
  final transport = ScriptedTransport((request) {
    if (request.uri.path == _contractPath) {
      return jsonResponse(200, _history({10: 80000, 11: 200000}, 140000));
    }
    if (request.uri.path == _budgetPath) {
      return jsonResponse(
        200,
        _history({10: 70000, 11: 40000}, 55000, limit: 50000),
      );
    }
    if (request.uri.path == '/api/v1/overview') {
      return jsonResponse(200, {
        'budgets': [
          {
            'category_id': 5,
            'name': 'Testkategorie',
            'limit_cents': 50000,
            'spent_cents': 10000,
          },
          {
            'category_id': 6,
            'name': 'Unterkategorie',
            'limit_cents': 20000,
            'spent_cents': 4000,
          },
        ],
        'budget_total': ?total,
        'alerts': <Object>[],
        'forecast': <String, Object>{},
        'month': <String, Object>{},
      });
    }
    return serverAnswer(
      request,
      capabilities: [...fullCapabilities, if (supported) 'planning.history'],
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
    await controller.loadFinancialData();
    return controller;
  }))!;
  addTearDown(controller.dispose);
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light(),
      home: Scaffold(
        body: AnimatedBuilder(
          animation: controller,
          builder: (_, _) => page(controller),
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
  return (transport, controller);
}

int _calls(ScriptedTransport transport, String path) =>
    transport.requests.where((r) => r.uri.path == path).length;

void main() {
  testWidgets('contracts show what was debited each month', (tester) async {
    await _pump(tester, (c) => ContractsView(controller: c));
    expect(find.text('Verlauf'), findsOneWidget);
    expect(find.text('November 2026'), findsOneWidget);
    expect(find.text('2.000,00 €'), findsOneWidget);
    expect(find.text('Im Schnitt 1.400,00 € im Monat'), findsOneWidget);
    expect(find.textContaining('Linie:'), findsNothing);
  });

  testWidgets('budgets show the line of today and months above it', (
    tester,
  ) async {
    final (transport, controller) = await _pump(
      tester,
      (c) => ServerBudgetPage(controller: c),
    );
    expect(find.text('November 2026'), findsOneWidget);
    expect(
      find.text('Im Schnitt 550,00 € im Monat, ohne den laufenden'),
      findsOneWidget,
    );
    expect(
      find.text('Linie: deine heutigen Budgets, zusammen 500,00 €'),
      findsOneWidget,
    );

    Color? bar(String label) =>
        (tester
                    .widget<Container>(
                      find.descendant(
                        of: find.byWidgetPredicate(
                          (w) => w is Semantics && w.properties.label == label,
                        ),
                        matching: find.byType(Container),
                      ),
                    )
                    .decoration
                as BoxDecoration?)
            ?.color;
    final klar = KlarColors.of(tester.element(find.text('Verlauf')));
    expect(bar('November 2026, 400,00 €'), klar.accent);
    await tester.tap(find.text('O'));
    await tester.pumpAndSettle();
    expect(bar('Oktober 2026, 700,00 €'), klar.warn);

    // Neue Übersichtsdaten, etwa nach einem geänderten Budget, laden ihn neu.
    final before = _calls(transport, _budgetPath);
    await tester.runAsync(controller.loadFinancialData);
    await tester.pumpAndSettle();
    expect(_calls(transport, _budgetPath), before + 1);
  });

  testWidgets('the card uses the total of the server', (tester) async {
    await _pump(
      tester,
      (c) => ServerBudgetPage(controller: c),
      total: {'limit_cents': 50000, 'spent_cents': 10000},
    );
    expect(find.text('Ausgegeben: 100,00 € von 500,00 €'), findsOneWidget);
  });

  testWidgets('without a total the card adds up the budgets', (tester) async {
    await _pump(tester, (c) => ServerBudgetPage(controller: c));
    expect(find.text('Ausgegeben: 140,00 € von 700,00 €'), findsOneWidget);
  });

  testWidgets('an older server is not asked for either history', (
    tester,
  ) async {
    final (transport, _) = await _pump(
      tester,
      (c) => Column(
        children: [
          Expanded(child: ContractsView(controller: c)),
          Expanded(child: ServerBudgetPage(controller: c)),
        ],
      ),
      supported: false,
    );
    expect(find.text('Verlauf'), findsNothing);
    expect(_calls(transport, _contractPath), 0);
    expect(_calls(transport, _budgetPath), 0);
  });
}
