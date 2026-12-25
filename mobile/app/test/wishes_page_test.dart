import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/budget/budget_editor_sheet.dart';
import 'package:kassensturz_mobile/features/budget/wishes_page.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

Future<MobileConnectionController> _controller(
  WidgetTester tester,
  ScriptedTransport transport,
) async {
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
  return controller;
}

void main() {
  testWidgets('writes down a wish and later drops it', (tester) async {
    Map<String, dynamic>? created;
    var dropped = false;
    final transport = ScriptedTransport((request) {
      final path = request.uri.path;
      if (!path.startsWith('/api/v1/wishes')) return jsonResponse(404, {});
      if (path.endsWith('/drop')) dropped = true;
      if (request.method == 'POST' && path == '/api/v1/wishes') {
        created = Map<String, dynamic>.from(jsonDecode(request.body!) as Map);
      }
      final wish = {
        'id': 3,
        'name': 'Testkopfhörer',
        'cents': 12000,
        'status': dropped ? 'dropped' : 'open',
        'remind_on': '2026-12-20',
        'decided_on': dropped ? '2026-12-25' : null,
        'days_left': 0,
        'due': !dropped,
        'budget': {'name': 'Shopping', 'left_cents': 21000},
      };
      return jsonResponse(200, {
        'open': [if (created != null && !dropped) wish],
        'closed': [if (dropped) wish],
        'saved_cents': dropped ? 12000 : 0,
        'saved_count': dropped ? 1 : 0,
        'wait_days': 7,
      });
    });
    final controller = await _controller(tester, transport);
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: WishesPage(controller: controller),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Gerade steht nichts auf der Liste.'), findsOneWidget);

    await tester.tap(find.text('Wunsch aufschreiben'));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.byKey(const ValueKey('wish-name')),
      'Testkopfhörer',
    );
    await tester.enterText(find.byKey(const ValueKey('wish-amount')), '120');
    await tester.tap(find.text('14 Tage'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Aufschreiben'));
    await tester.pumpAndSettle();
    expect(created, {'name': 'Testkopfhörer', 'cents': 12000, 'days': 14});
    expect(find.textContaining('Bedenkzeit ist um'), findsOneWidget);
    expect(find.textContaining('sind noch 210,00 € übrig'), findsOneWidget);

    await tester.tap(find.textContaining('Testkopfhörer'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Doch nicht'));
    await tester.pumpAndSettle();
    expect(dropped, isTrue);
    expect(find.text('120,00 € nicht ausgegeben'), findsOneWidget);
    expect(find.textContaining('Nicht gekauft am'), findsOneWidget);
  });

  testWidgets('an older server offers no switch per purchase', (tester) async {
    final controller = await _controller(
      tester,
      ScriptedTransport((_) => jsonResponse(404, {})),
    );
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: Scaffold(
          body: BudgetEditorSheet(
            controller: controller,
            categoryId: 5,
            categoryName: 'Shopping',
            limitCents: 30000,
            brake: true,
          ),
        ),
      ),
    );
    expect(find.text('Nach jedem Kauf melden'), findsNothing);
    expect(controller.canShowWishes, isFalse);
  });
}
