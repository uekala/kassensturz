import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/accounts/account_edit_sheet.dart';

import 'support/fake_server.dart';

const _capabilities = [...fullCapabilities, 'accounts.manage'];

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

Future<void> _pump(WidgetTester tester, Widget sheet) async {
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light(),
      home: Scaffold(body: sheet),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('a new account is sent with its kind', (tester) async {
    final writes = <RecordedRequest>[];
    final transport = ScriptedTransport((request) {
      if (request.method == 'POST' && request.uri.path == '/api/v1/accounts') {
        writes.add(request);
        return jsonResponse(201, {
          'account': {'id': 9},
        });
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    expect(controller.canManageAccounts, isTrue);
    await _pump(tester, AccountEditSheet(controller: controller));

    await tester.tap(find.text('Speichern'));
    await tester.pumpAndSettle();
    expect(find.text('Bitte gib dem Konto einen Namen.'), findsOneWidget);

    await tester.enterText(find.byType(TextField), 'Erfundenes Tagesgeld');
    await tester.tap(find.byType(DropdownButtonFormField<String>));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Tagesgeld').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Speichern'));
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(jsonDecode(writes.single.body!), {
      'name': 'Erfundenes Tagesgeld',
      'kind': 'tagesgeld',
    });
  });

  testWidgets('a loan gets a new name, rate and payment', (tester) async {
    final writes = <RecordedRequest>[];
    final transport = ScriptedTransport((request) {
      if (request.method == 'PATCH') {
        writes.add(request);
        return jsonResponse(200, {'account': null});
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    await _pump(
      tester,
      AccountEditSheet(
        controller: controller,
        accountId: 7,
        name: 'Erfundener Kredit',
        loan: true,
      ),
    );

    await tester.enterText(find.byType(TextField).at(0), 'Autokredit');
    await tester.enterText(find.byType(TextField).at(1), '3,99');
    await tester.enterText(find.byType(TextField).at(2), '250');
    await tester.tap(find.text('Speichern'));
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(writes.single.uri.path, '/api/v1/accounts/7');
    expect(jsonDecode(writes.single.body!), {
      'name': 'Autokredit',
      'loan_rate_milli': 3990,
      'loan_payment_cents': 25000,
    });
  });

  testWidgets('a giro gets its overdraft limit and rate', (tester) async {
    final writes = <RecordedRequest>[];
    final transport = ScriptedTransport((request) {
      if (request.method == 'PATCH') {
        writes.add(request);
        return jsonResponse(200, {'account': null});
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    await _pump(
      tester,
      AccountEditSheet(
        controller: controller,
        accountId: 7,
        name: 'Erfundenes Giro',
        overdraft: true,
        overdraftCents: 100000,
      ),
    );

    expect(find.text('1000,00'), findsOneWidget);
    await tester.enterText(find.byType(TextField).at(1), '2.000');
    await tester.enterText(find.byType(TextField).at(2), '12,5');
    await tester.tap(find.text('Speichern'));
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(jsonDecode(writes.single.body!), {
      'overdraft_cents': 200000,
      'overdraft_rate_milli': 12500,
    });
  });

  testWidgets('a giro gets a monthly amount by hand and back', (tester) async {
    final writes = <RecordedRequest>[];
    final transport = ScriptedTransport((request) {
      if (request.method == 'PATCH') {
        writes.add(request);
        return jsonResponse(200, {'account': null});
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    await _pump(
      tester,
      AccountEditSheet(
        controller: controller,
        accountId: 7,
        name: 'Erfundenes Verrechnungskonto',
        overdraft: true,
      ),
    );
    await tester.enterText(find.byType(TextField).at(3), '0');
    await tester.tap(find.byType(Switch));
    await tester.tap(find.text('Speichern'));
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(jsonDecode(writes.single.body!), {
      'everyday_override_cents': 0,
      'forecast_warn': false,
    });
  });

  testWidgets('hiding an account asks first', (tester) async {
    final writes = <RecordedRequest>[];
    final transport = ScriptedTransport((request) {
      if (request.method == 'PATCH') {
        writes.add(request);
        return jsonResponse(200, {'account': null});
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    await _pump(
      tester,
      AccountEditSheet(
        controller: controller,
        accountId: 7,
        name: 'Altes Giro',
      ),
    );

    await tester.tap(find.text('Konto ausblenden'));
    await tester.pumpAndSettle();
    expect(find.text('Konto ausblenden?'), findsOneWidget);
    expect(writes, isEmpty);
    await tester.tap(find.text('Ausblenden'));
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(jsonDecode(writes.single.body!), {'archived': true});
  });
}
