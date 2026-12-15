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
    await tester.enterText(find.byType(TextField).at(1), '2000');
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

  testWidgets('an own category is moved and deleted', (tester) async {
    final writes = <RecordedRequest>[];
    final transport = ScriptedTransport((request) {
      final path = request.uri.path;
      if (path == '/api/v1/categories/8') {
        writes.add(request);
        return jsonResponse(200, {'ok': true});
      }
      if (path == '/api/v1/learned') {
        return jsonResponse(200, {'items': <Object>[]});
      }
      if (path == '/api/v1/categories') {
        return jsonResponse(200, {
          'items': [
            {'id': 5, 'name': 'Mobilität', 'kind': 'expense', 'custom': false},
            {'id': 6, 'name': 'Freizeit', 'kind': 'expense', 'custom': false},
            {'id': 7, 'name': 'Gehalt', 'kind': 'income', 'custom': false},
            {
              'id': 8,
              'name': 'Erfundenes Rad',
              'kind': 'expense',
              'parent_id': 5,
              'custom': true,
            },
          ],
        });
      }
      return serverAnswer(
        request,
        capabilities: [..._capabilities, 'categories.manage'],
      );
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

    // Eine eingebaute Kategorie lässt sich nur umbenennen.
    await tester.tap(find.text('Mobilität'));
    await tester.pumpAndSettle();
    expect(find.text('Kategorie umbenennen'), findsOneWidget);
    expect(find.text('Kategorie löschen'), findsNothing);
    await tester.tapAt(const Offset(20, 20));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Erfundenes Rad'));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(DropdownButtonFormField<int>));
    await tester.pumpAndSettle();
    expect(find.text('Gehalt').hitTestable(), findsNothing);
    await tester.tap(find.text('Freizeit').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Speichern'));
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(writes.single.method, 'PATCH');
    expect(jsonDecode(writes.single.body!), {'parent_id': 6});
    expect(find.text('Kategorie bearbeiten'), findsNothing);

    await tester.tap(find.text('Erfundenes Rad'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Kategorie löschen'));
    await tester.pumpAndSettle();
    expect(find.textContaining('gehen an „Mobilität“'), findsOneWidget);
    await tester.tap(find.text('Löschen'));
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(writes.last.method, 'DELETE');
    expect(find.text('Kategorie gelöscht.'), findsOneWidget);
  });
}
