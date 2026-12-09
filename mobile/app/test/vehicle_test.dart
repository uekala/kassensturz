import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/formatting.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/accounts/account_edit_sheet.dart';

import 'support/fake_server.dart';

const _capabilities = [
  ...fullCapabilities,
  'accounts.manage',
  'accounts.value',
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
  testWidgets('a vehicle is created with value and yearly loss', (
    tester,
  ) async {
    final writes = <RecordedRequest>[];
    final transport = ScriptedTransport((request) {
      if (request.method != 'GET' &&
          request.uri.path.startsWith('/api/v1/accounts')) {
        writes.add(request);
        if (request.method == 'POST') {
          return jsonResponse(201, {
            'account': {'id': 11},
          });
        }
        return jsonResponse(200, {'account': null});
      }
      return serverAnswer(request, capabilities: _capabilities);
    });
    final controller = (await tester.runAsync(() => _controller(transport)))!;
    addTearDown(controller.dispose);
    await _pump(tester, AccountEditSheet(controller: controller));

    await tester.enterText(find.byType(TextField).first, 'Erfundener Kombi');
    await tester.tap(find.byType(DropdownButtonFormField<String>));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Fahrzeug').last);
    await tester.pumpAndSettle();
    await tester.enterText(
      find.widgetWithText(TextField, 'Wert heute (optional)'),
      '18.500',
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Wertverlust pro Jahr'),
      '15',
    );
    await tester.tap(find.text('Speichern'));
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();

    expect(
      [for (final w in writes) '${w.method} ${w.uri.path}'],
      [
        'POST /api/v1/accounts',
        'PUT /api/v1/accounts/11/value',
        'PATCH /api/v1/accounts/11',
      ],
    );
    expect(jsonDecode(writes[0].body!), {
      'name': 'Erfundener Kombi',
      'kind': 'fahrzeug',
    });
    expect(jsonDecode(writes[1].body!), {'value_cents': 1850000});
    expect(jsonDecode(writes[2].body!), {'depreciation_milli': 15000});
  });

  testWidgets('the yearly loss of a vehicle can be changed and removed', (
    tester,
  ) async {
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
        accountId: 11,
        name: 'Erfundener Kombi',
        vehicle: true,
        depreciationMilli: 15000,
      ),
    );
    final loss = find.widgetWithText(TextField, 'Wertverlust pro Jahr');
    expect(find.text('15'), findsOneWidget);
    await tester.enterText(loss, '12,5');
    await tester.tap(find.text('Speichern'));
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(jsonDecode(writes.last.body!), {'depreciation_milli': 12500});
  });

  testWidgets('a house gains value and gets a description', (tester) async {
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
        accountId: 12,
        name: 'Erfundene Wohnung',
        vehicle: true,
        assetKind: 'immobilie',
      ),
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Wertverlust pro Jahr'),
      '−2',
    );
    await tester.enterText(
      find.widgetWithText(
        TextField,
        'Beschreibung für die Marktwert-Schätzung',
      ),
      'Wohnung, 80 m², Krefeld',
    );
    await tester.tap(find.text('Speichern'));
    await tester.runAsync(() => Future<void>.delayed(Duration.zero));
    await tester.pumpAndSettle();
    expect(jsonDecode(writes.last.body!), {
      'depreciation_milli': -2000,
      'asset_details': 'Wohnung, 80 m², Krefeld',
    });
  });

  test('percent from thousandths', () {
    expect(formatPercentMilli(15000), '15');
    expect(formatPercentMilli(3490), '3,49');
  });
}
