import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/more/exemption_page.dart';
import 'package:kassensturz_mobile/features/more/papers_page.dart';
import 'package:kassensturz_mobile/features/more/tax_suggestions_page.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

const _capabilities = [
  ...fullCapabilities,
  'papers',
  'tax.suggestions',
  'exemption',
];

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
  return controller;
}

Future<void> _show(WidgetTester tester, Widget page) async {
  await tester.pumpWidget(MaterialApp(theme: AppTheme.light(), home: page));
  await tester.pumpAndSettle();
}

Map<String, dynamic> _suggestion(String payee, String kind, List<int> ids) => {
  'kind': kind,
  'label': kind,
  'payee': payee,
  'reason': 'Name oder Verwendungszweck passt',
  'last_date': '2026-03-10',
  'count': ids.length,
  'total_cents': 10000 * ids.length,
  'ids': ids,
};

void main() {
  testWidgets('only ticked suggestions are taken over, with the chosen kind', (
    tester,
  ) async {
    final accepted = <Object?>[];
    final dismissed = <Object?>[];
    var items = [
      _suggestion('Erfundener Elektriker', 'handwerker', [1, 2]),
      _suggestion('Erfundener Verein', 'spende', [3]),
      _suggestion('Erfundene Praxis', 'gesundheit', [4]),
    ];
    final transport = ScriptedTransport((request) {
      final path = request.uri.path;
      if (path == '/api/v1/tax/suggestions/accept') {
        accepted.add(jsonDecode(request.body!));
        items = items.sublist(1);
        return jsonResponse(200, {'updated': 2});
      }
      if (path == '/api/v1/tax/suggestions/dismiss') {
        dismissed.add(jsonDecode(request.body!));
        return jsonResponse(200, {'ok': true});
      }
      if (path == '/api/v1/tax/suggestions') {
        expect(request.uri.queryParameters['year'], '2026');
        return jsonResponse(200, {'year': 2026, 'count': 4, 'items': items});
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = await _controller(tester, transport);
    tester.view.physicalSize = const Size(1200, 3000);
    addTearDown(tester.view.reset);
    await _show(tester, TaxSuggestionsPage(controller: controller, year: 2026));

    expect(find.text('200,00 €'), findsOneWidget);
    final button = find.widgetWithText(FilledButton, 'Übernehmen');
    expect(tester.widget<FilledButton>(button).onPressed, isNull);

    await tester.tap(find.text('Erfundener Elektriker'));
    await tester.tap(find.text('Handwerkerleistung'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Haushaltsnahe Dienstleistung'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('2 Buchungen übernehmen'));
    await tester.pumpAndSettle();
    expect(accepted, [
      {
        'ids': [1, 2],
        'kind': 'haushaltsnah',
      },
    ]);
    expect(find.text('Erfundener Elektriker'), findsNothing);

    await tester.pump(const Duration(seconds: 5));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Nicht mehr vorschlagen').first);
    await tester.pumpAndSettle();
    expect(find.text('Erfundener Verein'), findsNothing);
    await tester.tap(find.text('Rückgängig'));
    await tester.pumpAndSettle();
    expect(find.text('Erfundener Verein'), findsOneWidget);
    expect(dismissed, [
      {'payee': 'Erfundener Verein', 'dismissed': true},
      {'payee': 'Erfundener Verein', 'dismissed': false},
    ]);
  });

  testWidgets('exemption orders are shown and a new one is saved', (
    tester,
  ) async {
    Object? saved;
    final transport = ScriptedTransport((request) {
      final path = request.uri.path;
      if (path.startsWith('/api/v1/exemption')) {
        if (request.method == 'POST') saved = jsonDecode(request.body!);
        return jsonResponse(200, {
          'year': 2026,
          'years': [2026, 2025],
          'joint': false,
          'limit_cents': 100000,
          'assigned_cents': 80000,
          'free_cents': 20000,
          'income_cents': 13000,
          'used_cents': 12000,
          'orders': [
            {
              'id': 'a',
              'bank': 'Musterbank',
              'cents': 80000,
              'account_ids': [1],
              'accounts': ['Tagesgeld'],
              'used_cents': 12000,
              'over_cents': 0,
            },
          ],
          'uncovered': [
            {'account_id': 2, 'name': 'Depot', 'income_cents': 1000},
          ],
          'accounts': [
            {'id': 1, 'name': 'Tagesgeld', 'bank': null},
            {'id': 2, 'name': 'Depot', 'bank': null},
          ],
        });
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = await _controller(tester, transport);
    tester.view.physicalSize = const Size(1200, 3000);
    addTearDown(tester.view.reset);
    await _show(tester, ExemptionPage(controller: controller));

    expect(find.text('800,00 € von 1.000,00 € verteilt'), findsOneWidget);
    expect(find.text('200,00 € noch frei'), findsOneWidget);
    expect(find.text('Musterbank, 800,00 €'), findsOneWidget);
    expect(
      find.text('Depot: 10,00 € ohne eingetragenen Auftrag'),
      findsOneWidget,
    );

    await tester.tap(find.text('Auftrag eintragen'));
    await tester.pumpAndSettle();
    // Das Konto der Musterbank ist schon vergeben und steht nicht zur Wahl.
    expect(find.widgetWithText(CheckboxListTile, 'Tagesgeld'), findsNothing);
    await tester.enterText(find.byType(TextField).first, 'Zweitbank');
    await tester.enterText(find.byType(TextField).last, '200');
    await tester.tap(find.widgetWithText(CheckboxListTile, 'Depot'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Speichern'));
    await tester.pumpAndSettle();
    expect(saved, {
      'bank': 'Zweitbank',
      'cents': 20000,
      'account_ids': [2],
    });
    expect(find.text('Speichern'), findsNothing);
  });

  testWidgets('an older server offers neither of them', (tester) async {
    for (final (capabilities, matcher) in [
      (_capabilities, findsOneWidget),
      ([...fullCapabilities, 'papers'], findsNothing),
    ]) {
      final transport = ScriptedTransport((request) {
        if (request.uri.path == '/api/v1/papers') {
          return jsonResponse(200, {
            'tax': {'year': 2026, 'years': <int>[], 'groups': <Object>[]},
            'warranties': <String, Object>{},
          });
        }
        return serverAnswer(request, capabilities: capabilities);
      });
      final controller = await _controller(tester, transport);
      await _show(tester, PapersPage(key: UniqueKey(), controller: controller));
      expect(find.text('Freistellungsaufträge'), matcher);
      expect(find.text('Vorschläge für 2026'), matcher);
    }
  });
}
