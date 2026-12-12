import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/accounts/finanzguru_page.dart';
import 'package:kassensturz_mobile/features/accounts/konten_import_page.dart';

import 'support/fake_server.dart';

// Nur erfundene Konten, Kategorien und Beträge.
const _caps = [...fullCapabilities, 'import.finanzguru'];

Map<String, Object?> _account(String ref, Object target, int willAdd) => {
  'ref': ref,
  'name': ref == 'pp@example.org' ? 'pp@example.org' : 'Erfundene Karte',
  'label': '',
  'count': 4,
  'first': '2026-06-01',
  'last': '2026-12-01',
  'target': target,
  'cutoff': null,
  'will_add': willAdd,
  'suggest': {'name': 'Erfundene Karte', 'kind': 'kreditkarte'},
};

final Map<String, Object?> _analysis = {
  'kind': 'finanzguru',
  'token': 'fg1',
  'count': 8,
  'first': '2026-06-01',
  'last': '2026-12-01',
  'skipped': <String, Object?>{},
  'transfers': 1,
  'accounts': [_account('pp@example.org', 7, 0), _account('f00d', 'new', 4)],
  'categories': [
    {'main': 'Freizeit', 'sub': 'Hobby', 'count': 3, 'suggest': 21},
  ],
  'targets': [
    {'id': 7, 'name': 'Erfundenes PayPal', 'kind': 'paypal'},
  ],
  'category_options': [
    {'id': 20, 'name': 'Freizeit', 'child': false},
    {'id': 21, 'name': 'Hobby', 'child': true},
  ],
};

ScriptedTransport _server() => ScriptedTransport((request) {
  final path = request.uri.path;
  if (path == '/api/v1/import/finanzguru/preview') {
    return jsonResponse(200, {
      ..._analysis,
      'accounts': [
        _account('pp@example.org', 7, 0),
        _account('f00d', 'skip', 0),
      ],
    });
  }
  if (path == '/api/v1/import/finanzguru/compare') {
    return jsonResponse(200, {
      'ready': false,
      'open': 1,
      'count': 8,
      'first': '2026-06-01',
      'last': '2026-12-01',
      'future': 0,
      'accounts': [
        {
          'ref': 'pp@example.org',
          'name': 'pp@example.org',
          'label': '',
          'target': 7,
          'account': 'Erfundenes PayPal',
          'automatic': true,
          'window': {'from': '2026-06-01', 'to': '2026-12-01'},
          'last_own': '2026-12-01',
          'balance': {
            'date': '2026-12-01',
            'finanzguru_cents': -601920,
            'kassensturz_cents': -591191,
            'difference_cents': 10729,
            'shift': {
              'date': '2026-12-03',
              'amount_cents': -10729,
              'counterparty': 'Erfundene Sollzinsen',
            },
          },
          'problems': ['1 Buchung aus Finanzguru fehlt in Kassensturz.'],
          'missing': [
            {
              'date': '2026-06-05',
              'amount_cents': -6542,
              'counterparty': 'Erfundener Versand',
            },
          ],
          'missing_count': 1,
          'missing_sum_cents': -6542,
          'funding_count': 12,
          'double_count': 1,
          'fee_count': 2,
          'installment_count': 3,
          'extra_count': 0,
        },
      ],
    });
  }
  if (path == '/api/v1/import/finanzguru/missing') {
    return jsonResponse(200, {
      'added': 1,
      'skipped': 0,
      'accounts': [
        {
          'account_id': 7,
          'name': 'Erfundenes PayPal',
          'added': 1,
          'skipped': 0,
        },
      ],
    });
  }
  if (path == '/api/v1/import/finanzguru/commit') {
    return jsonResponse(200, {
      'added': 4,
      'learned': 2,
      'categories_created': 0,
      'accounts': [
        {
          'name': 'Erfundene Karte',
          'created': true,
          'added': 4,
          'skipped': 0,
          'held_back': 0,
          'balance_known': false,
        },
      ],
    });
  }
  return serverAnswer(request, capabilities: _caps);
});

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

Future<void> _pump(WidgetTester tester, Widget page) async {
  tester.view.physicalSize = const Size(900, 3200);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(MaterialApp(theme: AppTheme.light(), home: page));
  await tester.pumpAndSettle();
}

void main() {
  test('Die Fähigkeit schaltet den Umzug frei', () async {
    final c = await _controller(_server());
    expect(c.canMoveFromFinanzguru, isTrue);
    expect(c.canManageImports, isTrue);
  });

  testWidgets('Abgleich steht oben in Konten & Import', (tester) async {
    final controller = await _controller(_server());
    await _pump(tester, KontenImportPage(controller: controller));
    expect(find.text('Mit Finanzguru abgleichen'), findsOneWidget);
    expect(find.text('Finanzguru-Export wählen'), findsOneWidget);
  });

  testWidgets('Konten zuordnen, abgleichen und übernehmen', (tester) async {
    final transport = _server();
    final controller = await _controller(transport);
    await _pump(
      tester,
      FinanzguruPage(controller: controller, analysis: _analysis),
    );
    expect(find.text('Von Finanzguru umziehen'), findsOneWidget);
    expect(find.text('4 Buchungen übernehmen'), findsOneWidget);
    expect(find.text('Erfundenes PayPal'), findsOneWidget);

    // Neues Konto → nicht übernehmen: Die Vorschau kommt neu
    await tester.tap(find.text('Neues Konto anlegen'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Nicht übernehmen').last);
    await tester.pumpAndSettle();
    final preview = transport.requests.lastWhere(
      (r) => r.uri.path == '/api/v1/import/finanzguru/preview',
    );
    final sent = (jsonDecode(preview.body!) as Map)['accounts'] as List;
    expect(sent.map((a) => (a as Map)['target']), [7, 'skip']);
    expect(find.text('0 Buchungen übernehmen'), findsOneWidget);

    await tester.tap(find.text('Nur abgleichen'));
    await tester.pumpAndSettle();
    expect(find.text('Abgleich mit Finanzguru'), findsOneWidget);
    expect(find.textContaining('Noch nicht so weit: 1 Konto'), findsOneWidget);
    expect(find.text('Erfundener Versand'), findsOneWidget);
    expect(find.textContaining('12 Gutschriften'), findsOneWidget);
    expect(find.textContaining('in Finanzguru doppelt'), findsOneWidget);
    expect(find.textContaining('2 Geldeingänge'), findsOneWidget);
    expect(find.textContaining('3 Raten'), findsOneWidget);
    expect(find.textContaining('Erfundene Sollzinsen'), findsOneWidget);

    // Nur die fehlenden Buchungen übernehmen, nach Rückfrage
    await tester.tap(find.text('1 fehlende übernehmen (−65,42 €)'));
    await tester.pumpAndSettle();
    expect(find.text('Fehlende übernehmen?'), findsOneWidget);
    await tester.tap(find.text('Übernehmen'));
    await tester.pumpAndSettle();
    final taken = transport.requests.lastWhere(
      (r) => r.uri.path == '/api/v1/import/finanzguru/missing',
    );
    expect((jsonDecode(taken.body!) as Map)['refs'], ['pp@example.org']);
    expect(find.text('1 Buchung übernommen'), findsOneWidget);

    await tester.tap(find.byTooltip('Zurück zur Zuordnung'));
    await tester.pumpAndSettle();
    expect(find.text('Von Finanzguru umziehen'), findsOneWidget);
  });

  testWidgets('Übernehmen nach Rückfrage zeigt das Ergebnis', (tester) async {
    final transport = _server();
    final controller = await _controller(transport);
    await _pump(
      tester,
      FinanzguruPage(controller: controller, analysis: _analysis),
    );
    await tester.tap(find.text('4 Buchungen übernehmen'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Übernehmen'));
    await tester.pumpAndSettle();
    final commit = transport.requests.lastWhere(
      (r) => r.uri.path == '/api/v1/import/finanzguru/commit',
    );
    final body = jsonDecode(commit.body!) as Map;
    expect(body['learn'], isTrue);
    expect((body['categories'] as List).single, {
      'main': 'Freizeit',
      'sub': 'Hobby',
      'target': 21,
    });
    expect(find.text('Umzug abgeschlossen'), findsOneWidget);
    expect(find.textContaining('4 Buchungen übernommen'), findsOneWidget);
    expect(find.textContaining('Kontostand fehlt'), findsOneWidget);
  });
}
