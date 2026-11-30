import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/more/categories_page.dart';
import 'package:kassensturz_mobile/features/more/manage_sheets.dart';

import 'support/fake_server.dart';

const _capabilities = [...fullCapabilities, 'manage'];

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

void main() {
  testWidgets('a savings goal is sent in cents', (tester) async {
    final writes = <RecordedRequest>[];
    final transport = ScriptedTransport((request) {
      if (request.uri.path == '/api/v1/goals') {
        writes.add(request);
        return jsonResponse(201, {'id': 3});
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    expect(controller.canManage, isTrue);
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: Scaffold(
          body: Builder(
            builder: (context) => TextButton(
              onPressed: () => showGoalSheet(context, controller),
              child: const Text('Los'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Los'));
    await tester.pumpAndSettle();
    expect(find.text('Sparziel anlegen'), findsOneWidget);
    expect(find.text('Sparziel löschen'), findsNothing);

    await tester.tap(find.text('Speichern'));
    await tester.pumpAndSettle();
    expect(find.text('Wofür: Bitte ausfüllen.'), findsOneWidget);

    await tester.enterText(find.byType(TextField).at(0), 'Erfundener Urlaub');
    await tester.enterText(find.byType(TextField).at(1), '2.000');
    await tester.tap(find.text('Speichern'));
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(jsonDecode(writes.single.body!), {
      'name': 'Erfundener Urlaub',
      'target_cents': 200000,
      'saved_cents': 0,
    });
    expect(find.text('Sparziel anlegen'), findsNothing);
  });

  testWidgets('learned entries can be forgotten', (tester) async {
    final learned = [
      {
        'id': 5,
        'label': 'Erfundener Laden',
        'sign': 'out',
        'category': 'Essen',
      },
    ];
    final transport = ScriptedTransport((request) {
      final path = request.uri.path;
      if (path == '/api/v1/learned') {
        return jsonResponse(200, {'items': List.of(learned)});
      }
      if (request.method == 'DELETE' && path == '/api/v1/learned/5') {
        learned.clear();
        return jsonResponse(200, {'ok': true});
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: CategoriesPage(controller: controller),
      ),
    );
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(find.text('Kategorie anlegen'), findsOneWidget);

    final entry = find.text('Erfundener Laden');
    await tester.scrollUntilVisible(entry, 300);
    expect(entry, findsOneWidget);
    await tester.tap(find.byTooltip('Vergessen'));
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(find.text('Erfundener Laden'), findsNothing);
    expect(find.text('Noch nichts gelernt.'), findsOneWidget);
  });
}
