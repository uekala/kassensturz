import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/budget/outlook_page.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

Map<String, dynamic> _line(int end) => {
  'curve': [100000, end],
  'months': [
    {
      'month': '2027-01',
      'in_cents': 200000,
      'fixed_cents': 50000,
      'everyday_cents': 30000,
      'low_cents': end,
      'low_on': '2027-01-31',
      'end_cents': end,
      'events': <Object>[],
    },
  ],
  'low': {'date': '2027-01-31', 'cents': end},
  'end_cents': end,
};

void main() {
  testWidgets('adds a change and ends a contract', (tester) async {
    var changes = <Object?>[
      {
        'type': 'monthly',
        'on': true,
        'date': '2027-01-01',
        'cents': -1000,
        'label': 'Testabo',
        'until': null,
      },
      {
        'type': 'contract',
        'on': false,
        'date': '2027-02-01',
        'cents': 0,
        'key': 'k1',
        'name': 'Testvertrag',
      },
    ];
    final transport = ScriptedTransport((request) {
      expect(request.uri.path, startsWith('/api/v1/outlook'));
      if (request.method == 'PUT') {
        changes = (jsonDecode(request.body!) as Map)['changes'] as List;
      }
      return jsonResponse(200, {
        'today': '2027-01-01',
        'until': '2027-12-31',
        'start_cents': 100000,
        'base': _line(220000),
        'changed': _line(-5000),
        'loans': [
          {'date': '2027-06-01', 'name': 'Testkredit', 'cents': 15000},
        ],
        'everyday_month_cents': 30000,
        'contracts': [
          {
            'key': 'k1',
            'name': 'Testvertrag',
            'amount_cents': -2000,
            'interval': 'monatlich',
            'income': false,
          },
        ],
        'changes': [
          for (final change in changes.cast<Map<String, dynamic>>())
            {...change, if (change['key'] == 'k1') 'name': 'Testvertrag'},
        ],
      });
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
      return controller;
    }))!;
    addTearDown(controller.dispose);
    tester.view.physicalSize = const Size(900, 3600);
    tester.view.devicePixelRatio = 2;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: OutlookPage(controller: controller),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Ende Dezember 2027'), findsOneWidget);
    expect(find.textContaining('−2.250,00'), findsOneWidget);
    expect(find.textContaining('Juni 2027 abbezahlt'), findsOneWidget);
    expect(find.text('endet am 01.02.2027'), findsOneWidget);

    await tester.tap(find.byType(Switch).last);
    await tester.pumpAndSettle();
    expect(changes[1], {
      'type': 'contract',
      'on': true,
      'date': '2027-02-01',
      'cents': 0,
      'key': 'k1',
    });

    await tester.tap(find.text('Änderung hinzufügen'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Übernehmen'));
    await tester.pumpAndSettle();
    expect(find.text('Bitte gib einen Betrag ein.'), findsOneWidget);
    await tester.enterText(
      find.byKey(const ValueKey('outlook-label')),
      'Reise',
    );
    await tester.enterText(
      find.byKey(const ValueKey('outlook-amount')),
      '1.200',
    );
    await tester.tap(find.text('Übernehmen'));
    await tester.pumpAndSettle();
    expect(changes, hasLength(3));
    expect((changes[2]! as Map)['cents'], -120000);
    expect((changes[2]! as Map)['label'], 'Reise');

    await tester.tap(find.text('Testabo'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Entfernen'));
    await tester.pumpAndSettle();
    expect(changes, hasLength(2));
  });
}
