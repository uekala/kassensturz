import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/more/categories_page.dart';
import 'package:kassensturz_mobile/features/more/rules_section.dart';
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

void main() {
  test('rule summary names target, field, direction and state', () {
    expect(
      ruleSummary({
        'category': {'id': 5, 'name': 'Wohnen'},
        'transfer': false,
        'field': 'any',
        'sign': 'out',
        'enabled': true,
      }),
      '→ Wohnen · nur Ausgaben',
    );
    expect(
      ruleSummary({
        'category': {'id': 9, 'name': 'Umbuchung'},
        'transfer': true,
        'field': 'purpose',
        'sign': 'any',
        'enabled': false,
      }),
      '→ Umbuchung · nur Verwendungszweck · aus',
    );
  });

  testWidgets('rules are listed, created, switched and deleted', (
    tester,
  ) async {
    final rules = <Map<String, dynamic>>[
      {
        'id': 1,
        'pattern': 'Erfundener Verein',
        'field': 'any',
        'sign': 'any',
        'enabled': true,
        'transfer': false,
        'category': {'id': 5, 'name': 'Wohnen'},
      },
    ];
    final writes = <RecordedRequest>[];
    final transport = ScriptedTransport((request) {
      final path = request.uri.path;
      if (path == '/api/v1/learned') return jsonResponse(200, {'items': []});
      if (path == '/api/v1/rules' && request.method == 'GET') {
        return jsonResponse(200, {'items': List.of(rules)});
      }
      if (path.startsWith('/api/v1/rules')) {
        writes.add(request);
        if (request.method == 'POST') {
          final body = jsonDecode(request.body!) as Map<String, dynamic>;
          rules.add({
            'id': 2,
            'pattern': body['pattern'],
            'field': 'any',
            'sign': body['sign'],
            'enabled': true,
            'transfer': false,
            'category': {'id': body['category_id'], 'name': 'Wohnen'},
          });
          return jsonResponse(201, {'rule': rules.last, 'recategorized': 3});
        }
        if (request.method == 'PATCH') {
          rules.first['enabled'] = false;
          return jsonResponse(200, {'rule': rules.first, 'recategorized': 1});
        }
        rules.removeWhere((r) => path.endsWith('/${r['id']}'));
        return jsonResponse(200, {'ok': true, 'recategorized': 0});
      }
      return serverAnswer(
        request,
        capabilities: [...fullCapabilities, 'manage', 'rules'],
      );
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    expect(controller.canManageRules, isTrue);
    tester.view.physicalSize = const Size(390, 2400);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: CategoriesPage(controller: controller),
      ),
    );
    await _settle(tester);
    expect(find.text('„Erfundener Verein“'), findsOneWidget);
    expect(find.text('→ Wohnen'), findsOneWidget);

    await tester.tap(find.text('Regel anlegen'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Speichern'));
    await tester.pump();
    expect(find.text('Bitte einen Suchbegriff eingeben.'), findsOneWidget);
    await tester.enterText(find.byType(TextField).last, 'Erfundene Miete');
    await tester.tap(find.text('Speichern'));
    await tester.pump();
    expect(find.text('Bitte eine Kategorie wählen.'), findsOneWidget);
    await tester.tap(find.text('Kategorie wählen'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Wohnen').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Ausgaben'));
    await tester.pump();
    await tester.tap(find.text('Speichern'));
    await _settle(tester);
    expect(jsonDecode(writes.last.body!), {
      'pattern': 'Erfundene Miete',
      'category_id': 5,
      'sign': 'out',
      'field': 'any',
    });
    expect(find.text('Regel angelegt. 3 Buchungen neu zugeordnet.'), findsOne);
    expect(find.text('„Erfundene Miete“'), findsOneWidget);

    await tester.tap(find.byType(Switch).first);
    await _settle(tester);
    expect(writes.last.method, 'PATCH');
    expect(jsonDecode(writes.last.body!), {'enabled': false});
    expect(find.text('→ Wohnen · aus'), findsOneWidget);

    await tester.tap(find.byTooltip('Regel löschen').first);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Löschen'));
    await _settle(tester);
    expect(writes.last.method, 'DELETE');
    expect(writes.last.uri.path, '/api/v1/rules/1');
    expect(find.text('„Erfundener Verein“'), findsNothing);
  });

  testWidgets('an older server shows no rules', (tester) async {
    final transport = ScriptedTransport((request) {
      if (request.uri.path == '/api/v1/learned') {
        return jsonResponse(200, {'items': []});
      }
      return serverAnswer(
        request,
        capabilities: [...fullCapabilities, 'manage'],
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
    await _settle(tester);
    expect(find.text('Regel anlegen'), findsNothing);
    expect(
      transport.requests.where((r) => r.uri.path == '/api/v1/rules'),
      isEmpty,
    );
  });
}
