import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/app/kassensturz_app.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/accounts/statement_import.dart';

import 'support/fake_server.dart';

void main() {
  // Meldung: Nach dem Import eines Advanzia-Auszugs zeigte die Konten-Seite den
  // alten Saldo, erst nach einem Tabwechsel den neuen.
  testWidgets('the accounts tab shows the new balance right after an import', (
    tester,
  ) async {
    var imported = false;
    final transport = ScriptedTransport(
      (request) {
        if (request.uri.path == '/api/v1/overview') {
          return jsonResponse(200, {
            'as_of': '2026-12-04T12:00:00+00:00',
            'accounts': [
              {
                'id': 3,
                'name': 'Advanzia',
                'type': 'kreditkarte',
                'balance_cents': imported ? -12345 : -100,
                'balance_known': true,
                'balance_date': '2026-12-04',
              },
            ],
            'budgets': [],
          });
        }
        return serverAnswer(
          request,
          capabilities: const [...fullCapabilities, 'import'],
        );
      },
      binaryHandler: (_) {
        imported = true;
        return binaryJson(200, {
          'status': 'imported',
          'added': 1,
          'skipped': 0,
          'account': {'id': 3, 'name': 'Advanzia'},
        });
      },
    );
    final controller = MobileConnectionController(
      apiClient: MobileApiClient(
        sessionStore: await pairedStore(),
        transport: transport,
        refreshRetryDelay: Duration.zero,
      ),
      readRetryDelay: Duration.zero,
    );
    await tester.pumpWidget(
      KassensturzApp(
        mobileConnectionController: controller,
        statementPicker: () async => PickedStatement(
          name: 'abrechnung.pdf',
          bytes: Uint8List.fromList([0x25, 0x50, 0x44, 0x46]),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Konten').last);
    await tester.pumpAndSettle();
    expect(find.text('−1,00 €'), findsWidgets);

    await tester.tap(find.text('Mehr'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Auszug importieren'));
    await tester.pumpAndSettle();
    expect(find.text('Eine neue Buchung auf „Advanzia“.'), findsOneWidget);
    await tester.tap(find.text('OK'));
    await tester.pumpAndSettle();

    // Ohne Tabwechsel.
    expect(find.text('−123,45 €'), findsWidgets);
    expect(find.text('−1,00 €'), findsNothing);
  });
}
