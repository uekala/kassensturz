import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/transactions/split_section.dart';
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
  test('split lines name each part and the rest without sign', () {
    expect(
      splitLines({
        'amount_cents': -5000,
        'category': {'id': 6, 'name': 'Lebensmittel'},
        'splits': [
          {
            'id': 1,
            'amount_cents': -1200,
            'category': {'id': 5, 'name': 'Wohnen'},
          },
        ],
        'rest_cents': -3800,
      }),
      ['Wohnen: 12,00 €', 'Rest bei Lebensmittel: 38,00 €'],
    );
    expect(formatAmountInput(1205), '12,05');
  });

  testWidgets('a booking is split and the part is shown', (tester) async {
    var splits = <Map<String, dynamic>>[];
    final writes = <RecordedRequest>[];
    Map<String, dynamic> answer() => {
      'amount_cents': -5000,
      'category': {'id': 6, 'name': 'Lebensmittel'},
      'splits': splits,
      'rest_cents':
          -5000 -
          splits.fold<int>(0, (sum, s) => sum + (s['amount_cents'] as int)),
    };
    final transport = ScriptedTransport((request) {
      if (request.uri.path == '/api/v1/transactions/42/splits') {
        if (request.method == 'PUT') {
          writes.add(request);
          final body = jsonDecode(request.body!) as Map<String, dynamic>;
          splits = [
            for (final part in body['splits'] as List)
              {
                'id': 1,
                'amount_cents': part['amount_cents'],
                'category': {'id': part['category_id'], 'name': 'Wohnen'},
              },
          ];
        }
        return jsonResponse(200, answer());
      }
      return serverAnswer(
        request,
        capabilities: [...fullCapabilities, 'transactions.split'],
      );
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    expect(controller.canSplit, isTrue);
    tester.view.physicalSize = const Size(390, 2400);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: Scaffold(
          body: SplitSection(controller: controller, transactionId: 42),
        ),
      ),
    );
    await _settle(tester);

    await tester.tap(find.text('Auf mehrere Kategorien aufteilen'));
    await tester.pumpAndSettle();
    expect(find.text('Rest bei Lebensmittel: 50,00 €'), findsOneWidget);
    await tester.enterText(find.byType(TextField).first, '60');
    await tester.pump();
    expect(find.text('10,00 € zu viel verteilt'), findsOneWidget);
    await tester.tap(find.text('Speichern'));
    await tester.pump();
    expect(find.text('Bitte für jeden Teil eine Kategorie wählen.'), findsOne);

    await tester.tap(find.text('Kategorie'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Wohnen').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Speichern'));
    await tester.pump();
    expect(find.textContaining('mehr als die Buchung'), findsOneWidget);

    await tester.enterText(find.byType(TextField).first, '12');
    await tester.pump();
    expect(find.text('Rest bei Lebensmittel: 38,00 €'), findsOneWidget);
    await tester.tap(find.text('Speichern'));
    await _settle(tester);
    expect(jsonDecode(writes.last.body!), {
      'splits': [
        {'category_id': 5, 'amount_cents': -1200},
      ],
    });
    expect(find.text('Wohnen: 12,00 €'), findsOneWidget);
    expect(find.text('Rest bei Lebensmittel: 38,00 €'), findsOneWidget);

    await tester.tap(find.text('Aufteilung ändern'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Aufteilung entfernen'));
    await _settle(tester);
    expect(jsonDecode(writes.last.body!), {'splits': <Object>[]});
    expect(find.text('Auf mehrere Kategorien aufteilen'), findsOneWidget);
  });

  testWidgets('an older server shows no split button', (tester) async {
    final transport = ScriptedTransport(
      (request) => serverAnswer(request, capabilities: fullCapabilities),
    );
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    expect(controller.canSplit, isFalse);
  });
}
