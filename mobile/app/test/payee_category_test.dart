import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/core/networking/mobile_models.dart';
import 'package:kassensturz_mobile/features/budget/triage_page.dart';
import 'package:kassensturz_mobile/features/transactions/transaction_editor_page.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

const _capabilities = [...fullCapabilities, 'triage', 'payee.category'];

const _booking = {
  'id': 1,
  'account_id': 2,
  'booking_date': '2026-11-02',
  'amount_cents': -2500,
  'currency': 'EUR',
  'manual': false,
  'counterparty': 'Erfundener Laden',
  'purpose': 'Test',
  'account_name': 'Girokonto',
  'category': {'id': 99, 'name': 'Sonstiges'},
};

/// Ein Server mit vier Buchungen desselben Empfängers; [kept] davon sind schon
/// fest anders zugeordnet.
class _Server {
  _Server({this.kept = 0, this.capabilities = _capabilities});

  final int kept;
  final List<String> capabilities;
  final puts = <Map<String, dynamic>>[];
  final patches = <Map<String, dynamic>>[];

  late final transport = ScriptedTransport((request) {
    final path = request.uri.path;
    if (path == '/api/v1/triage') {
      final open = puts.isEmpty && patches.isEmpty;
      return jsonResponse(200, {
        'items': open ? [_booking] : <Object>[],
        'total': open ? 1 : 0,
        'expense_cents': 2500,
      });
    }
    if (path == '/api/v1/transactions/1/payee-category') {
      final body = jsonDecode(request.body!) as Map<String, dynamic>;
      final all = body['overwrite'] == true;
      puts.add(body);
      return jsonResponse(200, {
        'count': all ? 4 : 4 - kept,
        'changed': all ? kept : 4 - kept,
        'kept': all ? 0 : kept,
        'payee': 'Erfundener Laden',
        'category': 'Wohnen',
        'rule': null,
      });
    }
    if (request.method == 'PATCH') {
      patches.add(jsonDecode(request.body!) as Map<String, dynamic>);
      return jsonResponse(200, {
        'transaction': _booking,
        'also_changed': 0,
        'learned': false,
      });
    }
    return serverAnswer(request, capabilities: capabilities);
  });
}

Future<MobileConnectionController> _open(
  WidgetTester tester,
  _Server server,
  Widget Function(MobileConnectionController controller) page,
) async {
  final controller = (await tester.runAsync(() async {
    final controller = MobileConnectionController(
      apiClient: MobileApiClient(
        sessionStore: await pairedStore(),
        transport: server.transport,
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
      home: Builder(
        builder: (context) => Scaffold(
          body: TextButton(
            onPressed: () => Navigator.of(
              context,
            ).push(MaterialPageRoute<void>(builder: (_) => page(controller))),
            child: const Text('Öffnen'),
          ),
        ),
      ),
    ),
  );
  await tester.tap(find.text('Öffnen'));
  await tester.pumpAndSettle();
  return controller;
}

void main() {
  testWidgets('holding a category sorts every booking of the payee', (
    tester,
  ) async {
    final server = _Server();
    await _open(tester, server, (c) => TriagePage(controller: c));
    expect(find.textContaining('alle Ausgaben bei diesem'), findsOneWidget);

    await tester.longPress(find.widgetWithText(ActionChip, 'Wohnen'));
    await tester.pumpAndSettle();
    expect(server.puts, [
      {'category_id': 5, 'overwrite': false},
    ]);
    expect(server.patches, isEmpty);
    expect(
      find.text('4 Buchungen haben jetzt eine Kategorie.'),
      findsOneWidget,
    );
  });

  testWidgets('fixed bookings are asked about once', (tester) async {
    for (final answer in ['So lassen', 'Auch ändern']) {
      final server = _Server(kept: 3);
      await _open(tester, server, (c) => TriagePage(controller: c));
      await tester.longPress(find.widgetWithText(ActionChip, 'Wohnen'));
      // Hinter der Frage dreht sich der Ladekreis weiter, darum kein pumpAndSettle.
      for (var i = 0; i < 10; i++) {
        await tester.pump(const Duration(milliseconds: 100));
      }
      expect(find.textContaining('3 weitere Buchungen'), findsOneWidget);
      await tester.tap(find.text(answer));
      await tester.pumpAndSettle();
      expect([
        for (final put in server.puts) put['overwrite'],
      ], answer == 'So lassen' ? [false] : [false, true]);
      await tester.tap(find.text('Fertig'));
      await tester.pumpAndSettle();
    }
  });

  testWidgets('a tap still sorts one booking', (tester) async {
    final server = _Server();
    await _open(tester, server, (c) => TriagePage(controller: c));
    await tester.tap(find.widgetWithText(ActionChip, 'Wohnen'));
    await tester.pumpAndSettle();
    expect(server.puts, isEmpty);
    expect(server.patches, [
      {'category_id': 5},
    ]);
  });

  testWidgets('holding works while editing a booking', (tester) async {
    final server = _Server();
    await _open(
      tester,
      server,
      (c) => TransactionEditorPage(
        controller: c,
        existing: ServerTransaction.fromJson(_booking),
      ),
    );
    await tester.ensureVisible(find.text('Sonstiges'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Sonstiges'));
    await tester.pumpAndSettle();
    await tester.longPress(find.text('Wohnen'));
    await tester.pumpAndSettle();
    expect(server.puts, [
      {'category_id': 5, 'overwrite': false},
    ]);
    expect(find.byType(TransactionEditorPage), findsNothing);
    expect(
      find.text('Wohnen für 4 Buchungen: Erfundener Laden.'),
      findsOneWidget,
    );
  });

  testWidgets('an older server offers no long press', (tester) async {
    final server = _Server(capabilities: const [...fullCapabilities, 'triage']);
    await _open(tester, server, (c) => TriagePage(controller: c));
    expect(find.textContaining('Lange drücken'), findsNothing);
  });
}
