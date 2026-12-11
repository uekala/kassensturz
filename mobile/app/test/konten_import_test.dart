import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/accounts/konten_import_page.dart';
import 'package:kassensturz_mobile/features/dashboard/plans.dart';

import 'support/fake_server.dart';

// Nur erfundene Banken, Dateien und Beträge.
const _caps = [
  ...fullCapabilities,
  'accounts.delete',
  'inbox',
  'import.mapping',
  'banks.connect',
];

var _sessions = <Map<String, Object?>>[
  {
    'id': 3,
    'name': 'Erfundene Bank',
    'status': 'active',
    'days_left': 80,
    'accounts': [
      {'id': 1, 'name': 'Erfundenes Giro'},
    ],
  },
];

Map<String, Object?> _analysis(Map<String, Object?> mapping) => {
  'token': 't1',
  'format': 'CSV',
  'count': 3,
  'headers': ['Datum', 'Betrag', 'Partner'],
  'mapping': mapping,
  'fields': ['date', 'amount', 'counterparty'],
  'field_labels': {
    'date': 'Buchungstag',
    'amount': 'Betrag',
    'counterparty': 'Gegenseite',
  },
  'preview': [
    {
      'booking_date': '2026-12-01',
      'amount_cents': -1250,
      'counterparty': mapping['counterparty'] == 2 ? 'Erfundener Laden' : '',
    },
  ],
  'account_id': null,
};

ScriptedTransport _server() => ScriptedTransport((request) {
  final path = request.uri.path;
  if (path == '/api/v1/banks' && request.method == 'GET') {
    return jsonResponse(200, {'configured': true, 'sessions': _sessions});
  }
  if (path == '/api/v1/banks/3' && request.method == 'DELETE') {
    _sessions = [];
    return jsonResponse(200, {'ok': true});
  }
  if (path == '/api/v1/banks/aspsps') {
    return jsonResponse(200, {
      'items': [
        {'name': 'Erfundene Sparkasse', 'country': 'DE', 'beta': false},
        {'name': 'Ausgedachte Bank', 'country': 'DE', 'beta': false},
      ],
    });
  }
  if (path == '/api/v1/banks/connect') {
    return jsonResponse(200, {
      'name': 'Erfundene Sparkasse',
      'url': 'https://bank.example/freigabe',
      'days': 90,
    });
  }
  if (path == '/api/v1/banks/connect/complete') {
    return jsonResponse(200, {
      'id': 4,
      'name': 'Erfundene Sparkasse',
      'accounts': [
        {'id': 9, 'name': 'Erfundenes Giro 2'},
      ],
    });
  }
  if (path == '/api/v1/inbox') {
    return jsonResponse(200, {
      'available': true,
      'files': [
        {
          'filename': 'umsaetze.csv',
          'status': 'pending',
          'message': 'Konto nicht eindeutig – bitte zuordnen.',
          'format': 'CSV',
          'count': 3,
        },
      ],
      'recent': <Object>[],
    });
  }
  if (path == '/api/v1/inbox/analyze') {
    return jsonResponse(200, _analysis({'date': 0, 'amount': 1}));
  }
  if (path == '/api/v1/import/remap') {
    final body = jsonDecode(request.body!) as Map;
    return jsonResponse(
      200,
      _analysis(Map<String, Object?>.from(body['mapping'] as Map)),
    );
  }
  if (path == '/api/v1/import/commit') {
    return jsonResponse(200, {'added': 3, 'skipped': 0, 'account_id': 1});
  }
  if (path == '/api/v1/accounts/hidden') {
    return jsonResponse(200, {
      'items': [
        {'id': 8, 'name': 'Erfundenes Altkonto', 'kind': 'giro'},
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
  setUp(() {
    _sessions = [
      {
        'id': 3,
        'name': 'Erfundene Bank',
        'status': 'active',
        'days_left': 80,
        'accounts': [
          {'id': 1, 'name': 'Erfundenes Giro'},
        ],
      },
    ];
  });

  test('Die Fähigkeiten schalten Konten & Import frei', () async {
    final c = await _controller(_server());
    expect(c.canDeleteAccounts && c.canUseInbox, isTrue);
    expect(c.canMapImport && c.canConnectBanks, isTrue);
    expect(c.canManageImports, isTrue);
  });

  test('Unbekannte Aktionen des Servers werden kein Knopf', () {
    expect(knownPlanActions, contains('forecast'));
    expect(knownPlanActions, isNot(contains('etwas_neues')));
  });

  testWidgets('Bank trennen nach Rückfrage, ausgeblendete Konten sichtbar', (
    tester,
  ) async {
    final transport = _server();
    final controller = await _controller(transport);
    await _pump(tester, KontenImportPage(controller: controller));
    expect(find.text('Erfundene Bank'), findsOneWidget);
    expect(find.text('Erfundenes Altkonto'), findsOneWidget);
    await tester.tap(find.text('Erfundene Bank'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Trennen'));
    await tester.pumpAndSettle();
    expect(transport.count('DELETE', '/api/v1/banks/3'), 1);
    expect(find.text('Erfundene Bank'), findsNothing);
  });

  testWidgets('Neue Bank verbinden: wählen, freigeben, Adresse einfügen', (
    tester,
  ) async {
    final transport = _server();
    final controller = await _controller(transport);
    final opened = <Uri>[];
    await _pump(
      tester,
      BankConnectPage(
        controller: controller,
        openUrl: (uri) async {
          opened.add(uri);
          return true;
        },
      ),
    );
    await tester.enterText(find.byType(TextField), 'sparkasse');
    await tester.pumpAndSettle();
    expect(find.text('Ausgedachte Bank'), findsNothing);
    await tester.tap(find.text('Erfundene Sparkasse'));
    await tester.pumpAndSettle();
    expect(opened.single.host, 'bank.example');
    await tester.enterText(
      find.widgetWithText(TextField, 'Adresse der letzten Seite'),
      'https://x.example/?code=a&state=b',
    );
    await tester.tap(find.text('Verbindung abschließen'));
    await tester.pumpAndSettle();
    final done = transport.requests.lastWhere(
      (r) => r.uri.path == '/api/v1/banks/connect/complete',
    );
    expect(jsonDecode(done.body!), {
      'text': 'https://x.example/?code=a&state=b',
    });
  });

  testWidgets('Datei aus dem Eingangsordner mit Spaltenzuordnung importieren', (
    tester,
  ) async {
    final transport = _server();
    final controller = await _controller(transport);
    await _pump(tester, KontenImportPage(controller: controller));
    await tester.tap(find.text('Importieren'));
    await tester.pumpAndSettle();
    expect(find.text('Import prüfen'), findsOneWidget);
    await tester.tap(
      find.widgetWithText(DropdownButtonFormField<int?>, 'Gegenseite').first,
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Partner').last);
    await tester.pumpAndSettle();
    final remap = transport.requests.lastWhere(
      (r) => r.uri.path == '/api/v1/import/remap',
    );
    expect((jsonDecode(remap.body!) as Map)['mapping']['counterparty'], 2);
    expect(find.text('Erfundener Laden'), findsOneWidget);
    await tester.tap(find.text('3 Buchungen importieren'));
    await tester.pumpAndSettle();
    expect(find.text('Bitte ein Konto wählen.'), findsOneWidget);
  });
}
