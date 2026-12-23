import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/more/vorab_page.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

void main() {
  testWidgets('shows the estimate and saves the shares held in January', (
    tester,
  ) async {
    Object? sent;
    var tax = 3308;
    final transport = ScriptedTransport((request) {
      expect(request.uri.path, startsWith('/api/v1/vorabpauschale'));
      if (request.uri.path.endsWith('/position')) {
        sent = jsonDecode(request.body!);
        tax = 2000;
      }
      return jsonResponse(200, {
        'year': 2026,
        'due': '2027-01-04',
        'base_rate': 320,
        'base_rate_known': true,
        'church': 0,
        'tax_cents': tax,
        'upper_limit': true,
        'exempt_choices': [30, 15, 0, 60, 80],
        'groups': [
          {
            'bank': 'Musterbank',
            'has_order': false,
            'taxable_cents': 12544,
            'covered_cents': 0,
            'tax_cents': tax,
            'payer': 'Testgiro',
            'booked_cents': null,
          },
        ],
        'items': [
          {
            'key': '2:IE00TEST0001',
            'name': 'Erfundener ETF',
            'account': 'Testdepot',
            'quantity': 100.0,
            'value_cents': 1000000,
            'exempt_percent': 30,
            'start_quantity': null,
            'vorab_cents': 17920,
            'basis': 'all',
            'error': null,
          },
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
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: VorabPage(controller: controller),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('33,08'), findsWidgets);
    expect(find.textContaining('4.1.2027'), findsOneWidget);
    await tester.tap(find.text('Erfundener ETF'));
    await tester.pumpAndSettle();
    expect(find.textContaining('100 Anteile'), findsOneWidget);
    await tester.enterText(find.byType(TextField), '12,5');
    await tester.tap(find.text('Speichern'));
    await tester.pumpAndSettle();
    expect(sent, {
      'key': '2:IE00TEST0001',
      'exempt_percent': 30,
      'start_quantity': 12.5,
    });
    expect(find.textContaining('20,00'), findsWidgets);
  });
}
