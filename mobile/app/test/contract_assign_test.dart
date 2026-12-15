import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/transactions/contract_section.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

void main() {
  testWidgets('assigns a booking to a contract of another account', (
    tester,
  ) async {
    String? key;
    final transport = ScriptedTransport((request) {
      if (request.uri.path == '/api/v1/transactions/7/contract') {
        if (request.method == 'PUT') {
          key = (jsonDecode(request.body!) as Map)['contract_key'] as String?;
          return jsonResponse(200, {'contract_key': key, 'count': 2});
        }
        return jsonResponse(200, {
          'assignable': true,
          'contract_key': key,
          'contract_name': key == null ? null : 'Erfundener Strom',
          'link': key == null ? null : 'series',
          'series_count': 2,
          'choices': [
            {
              'key': 'name:erfundener strom:out',
              'name': 'Erfundener Strom',
              'amount_cents': -8500,
              'interval': 'monatlich',
              'account_name': 'Altes Konto',
              'active': false,
            },
          ],
        });
      }
      return serverAnswer(
        request,
        capabilities: [...fullCapabilities, 'contracts.assign'],
      );
    });
    final controller = MobileConnectionController(
      apiClient: MobileApiClient(
        sessionStore: await pairedStore(),
        transport: transport,
        refreshRetryDelay: Duration.zero,
      ),
      readRetryDelay: Duration.zero,
    );
    addTearDown(controller.dispose);
    await controller.restore();
    expect(controller.canAssignContract, isTrue);

    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: Scaffold(
          body: ContractSection(controller: controller, transactionId: 7),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Keiner'), findsOneWidget);

    await tester.tap(find.text('Keiner'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Altes Konto'), findsOneWidget);
    await tester.tap(find.text('Auch künftige ähnliche Buchungen'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Erfundener Strom'));
    await tester.pumpAndSettle();

    final sent = jsonDecode(
      transport.requests.lastWhere((r) => r.method == 'PUT').body!,
    );
    expect(sent, {'contract_key': 'name:erfundener strom:out', 'series': true});
    expect(find.text('Erfundener Strom'), findsOneWidget);
    expect(
      find.text('Von dir zugeordnet, mit allen ähnlichen Buchungen'),
      findsOneWidget,
    );
  });
}
