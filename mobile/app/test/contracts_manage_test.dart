import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/more/contract_detail_page.dart';
import 'package:kassensturz_mobile/features/more/contracts_page.dart';

import 'support/fake_server.dart';

// Nur erfundene Namen, Adressen und Beträge.
const _caps = [...fullCapabilities, 'contracts.manage'];

Map<String, Object?> _details(String status) => {
  'key': 'kfit',
  'name': 'Erfundenes Fitnessstudio',
  'kind': 'expense',
  'status': 'confirmed',
  'customer_no': null,
  'notice_months': 1,
  'contract_end': null,
  'provider_email': 'kuendigung@example.org',
  'provider_address': null,
  'notes': null,
  'cancel_effective': null,
  'events': [
    {
      'id': 5,
      'mode': 'ordinary',
      'status': status,
      'prepared_at': '2026-12-10T10:00:00Z',
    },
  ],
  'contact': null,
  'sources': <Object>[],
};

var _status = 'handed_off';

ScriptedTransport _server() => ScriptedTransport((request) {
  final path = request.uri.path;
  if (path == '/api/v1/contracts/kfit/details') {
    return jsonResponse(200, _details(_status));
  }
  if (path == '/api/v1/contracts/kfit/cancellations/5/sent') {
    _status = 'sent';
    return jsonResponse(200, {
      'event': {'id': 5, 'status': 'sent'},
      'details': _details(_status),
    });
  }
  if (path == '/api/v1/contracts/kfit/research') {
    return jsonResponse(200, {
      'results': [
        {
          'title': 'Erfundene Kündigungsseite',
          'url': 'https://example.org/kuendigen',
          'domain': 'example.org',
          'snippet': 'erfunden',
        },
      ],
      'notice': 'Suchtreffer sind ungeprüft.',
    });
  }
  if (path == '/api/v1/contracts/kfit/contact/confirm') {
    return jsonResponse(200, {
      'contract_fields_updated': <Object>[],
      'details': _details(_status),
    });
  }
  if (path == '/api/v1/cancellations/pending') {
    return jsonResponse(200, {
      'items': [
        {
          'id': 5,
          'contract_key': 'kfit',
          'contract_name': 'Erfundenes Fitnessstudio',
          'mode': 'ordinary',
          'status': 'handed_off',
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

Widget _page(MobileConnectionController controller) => ContractDetailPage(
  controller: controller,
  contractKey: 'kfit',
  name: 'Erfundenes Fitnessstudio',
);

void main() {
  setUp(() => _status = 'handed_off');

  test('Die Fähigkeit schaltet Verträge wie im Web frei', () async {
    final c = await _controller(_server());
    expect(c.canManageContracts, isTrue);
  });

  testWidgets('Vertragsdaten speichern und Versand bestätigen', (tester) async {
    final transport = _server();
    final controller = await _controller(transport);
    await _pump(tester, _page(controller));
    await tester.enterText(
      find.widgetWithText(TextField, 'Kunden- oder Vertragsnummer'),
      'KS-4711',
    );
    await tester.tap(find.text('Speichern'));
    await tester.pumpAndSettle();
    final put = transport.requests.lastWhere((r) => r.method == 'PUT');
    final body = jsonDecode(put.body!) as Map;
    expect(body['customer_no'], 'KS-4711');
    expect(body['notice_months'], 1);
    expect(body.containsKey('cancel_effective'), isFalse);

    await tester.tap(find.text('Versand bestätigen'));
    await tester.pumpAndSettle();
    expect(find.text('Kündigung versendet?'), findsOneWidget);
    await tester.tap(find.text('Ja'));
    await tester.pumpAndSettle();
    final sent = transport.requests.lastWhere(
      (r) => r.uri.path.endsWith('/sent'),
    );
    expect(jsonDecode(sent.body!), {'user_confirmed_sent': true});
    expect(find.text('Bestätigung vom Anbieter erhalten'), findsOneWidget);
  });

  testWidgets('Recherche: Kontakt nur nach eigener Prüfung übernehmen', (
    tester,
  ) async {
    final transport = _server();
    final controller = await _controller(transport);
    await _pump(tester, _page(controller));
    await tester.tap(find.text('Anbieter recherchieren'));
    await tester.pumpAndSettle();
    expect(find.text('Erfundene Kündigungsseite'), findsOneWidget);
    await tester.tap(find.text('Kontakt übernehmen'));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.widgetWithText(TextField, 'Kündigungs-E-Mail (optional)'),
      'kuendigung@example.org',
    );
    await tester.tap(find.text('Geprüfte Kontaktdaten übernehmen'));
    await tester.pumpAndSettle();
    expect(
      find.text('Bitte bestätige zuerst deine eigene Prüfung.'),
      findsOneWidget,
    );
    await tester.tap(find.byType(CheckboxListTile));
    await tester.tap(find.text('Geprüfte Kontaktdaten übernehmen'));
    await tester.pumpAndSettle();
    final confirm = transport.requests.lastWhere(
      (r) => r.uri.path.endsWith('/contact/confirm'),
    );
    final body = jsonDecode(confirm.body!) as Map;
    expect(body['user_confirmed'], isTrue);
    expect(body['source_url'], 'https://example.org/kuendigen');
    expect(body['email'], 'kuendigung@example.org');
  });

  testWidgets('Offene Kündigungen stehen über den Verträgen', (tester) async {
    final controller = await _controller(_server());
    await _pump(tester, Scaffold(body: ContractsView(controller: controller)));
    expect(find.text('Offene Kündigungen (1)'), findsOneWidget);
    expect(find.text('Ausgeblendete Zahlungen'), findsOneWidget);
  });
}
