import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/local_currency.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/core/privacy.dart';
import 'package:kassensturz_mobile/features/accounts/account_edit_sheet.dart';

import 'support/fake_server.dart';

const _capabilities = [
  ...fullCapabilities,
  'accounts.manage',
  'accounts.value',
  'accounts.local_currency',
];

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
  tester.view.physicalSize = const Size(390, 1000);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light(),
      home: Scaffold(body: sheet),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  test('the converted value names the day of the rate', () {
    const value = {
      'currency': 'TRY',
      'amount': 5012340,
      'rate': 50.1234,
      'rate_on': '2026-12-29',
    };
    expect(localValueLine(value), '≈ 5.012.340 ₺ · Kurs vom 29.12.2026');
    expect(
      localValueLine({...value, 'amount': null}),
      'Kurs für TRY fehlt noch',
    );
    expect(localValueLine(null), isNull);
    PrivacyMode.hidden.value = true;
    addTearDown(() => PrivacyMode.hidden.value = false);
    expect(localValueLine(value), isNull);
  });

  for (final (capabilities, offered) in [
    (_capabilities, true),
    ([...fullCapabilities, 'accounts.manage'], false),
  ]) {
    testWidgets('choosing the local currency, offered: $offered', (
      tester,
    ) async {
      final writes = <RecordedRequest>[];
      final transport = ScriptedTransport((request) {
        if (request.method == 'PATCH') {
          writes.add(request);
          return jsonResponse(200, {'account': null});
        }
        return serverAnswer(request, capabilities: capabilities);
      });
      final controller = (await tester.runAsync(() => _controller(transport)))!;
      addTearDown(controller.dispose);
      await _pump(
        tester,
        AccountEditSheet(
          controller: controller,
          accountId: 12,
          name: 'Erfundene Wohnung',
          vehicle: true,
          assetKind: 'immobilie',
        ),
      );
      if (!offered) {
        expect(find.text('nur Euro'), findsNothing);
        return;
      }
      await tester.tap(find.text('nur Euro'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Türkische Lira (TRY)').last);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Speichern'));
      await tester.runAsync(() => Future<void>.delayed(Duration.zero));
      await tester.pumpAndSettle();
      expect(jsonDecode(writes.single.body!), {'local_currency': 'TRY'});
    });
  }
}
