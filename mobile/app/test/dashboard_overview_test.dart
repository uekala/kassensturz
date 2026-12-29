import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/dashboard/live_dashboard_page.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

const _capabilities = [
  ...fullCapabilities,
  'stats',
  'afford',
  'wishes',
  'everyday',
  'projects',
  'papers',
  'outlook',
  'debt.plan',
  'year',
  'import',
  'receipts',
  'receipts.scan',
];

void main() {
  testWidgets('Übersicht zeigt das Wichtigste und klappt den Rest auf', (
    tester,
  ) async {
    final calls = <String>[];
    final controller = (await tester.runAsync(() async {
      final controller = MobileConnectionController(
        apiClient: MobileApiClient(
          sessionStore: await pairedStore(),
          transport: ScriptedTransport(
            (request) => request.uri.path == '/api/v1/overview'
                ? jsonResponse(200, {
                    'as_of': '2026-11-10T12:00:00+00:00',
                    'accounts': <Object>[],
                    'budgets': <Object>[],
                    'forecast': <String, Object>{},
                    'month': <String, Object>{},
                    'alerts': [
                      {'level': 'info', 'title': 'Nur zur Info'},
                      {'level': 'warning', 'title': 'Wird knapp'},
                      {'level': 'critical', 'title': 'Konto im Minus'},
                    ],
                  })
                : serverAnswer(request, capabilities: _capabilities),
          ),
          refreshRetryDelay: Duration.zero,
        ),
        readRetryDelay: Duration.zero,
      );
      await controller.restore();
      return controller;
    }))!;
    addTearDown(controller.dispose);
    // Schmales Handy mit großer Schrift: Die Knöpfe dürfen nicht überlaufen.
    tester.view.physicalSize = const Size(340, 4000);
    tester.view.devicePixelRatio = 1;
    tester.platformDispatcher.textScaleFactorTestValue = 1.4;
    addTearDown(tester.view.reset);
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: Scaffold(
          body: LiveDashboardPage(
            controller: controller,
            onOpenTransactions: () {},
            onOpenAnalysis: () {},
            onAddExpense: () => calls.add('ausgabe'),
            onScanReceipt: () => calls.add('bon'),
            onImportStatement: () => calls.add('auszug'),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    // Nur der dringendste Hinweis steht da, der Rest hinter einem Tipp.
    expect(find.text('Konto im Minus'), findsOneWidget);
    expect(find.text('+2'), findsOneWidget);
    expect(find.text('Wird knapp'), findsNothing);
    expect(find.text('Nur zur Info'), findsNothing);
    await tester.tap(find.text('Konto im Minus'));
    await tester.pumpAndSettle();
    expect(find.text('Wird knapp'), findsOneWidget);
    expect(find.text('Nur zur Info'), findsOneWidget);

    expect(find.byKey(const ValueKey('kachel-jahr')), findsNothing);
    await tester.tap(find.textContaining(RegExp(r'^Alle \d+$')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('kachel-jahr')), findsOneWidget);

    for (final label in ['Ausgabe', 'Kassenbon', 'Auszug']) {
      await tester.tap(find.text(label));
    }
    expect(calls, ['ausgabe', 'bon', 'auszug']);
    expect(find.text('Leisten?'), findsOneWidget);
  });
}
