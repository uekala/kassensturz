import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/features/transactions/contract_section.dart';
import 'package:material_ui/material_ui.dart';

import 'support/fake_server.dart';

const _button = 'Neuen Vertrag daraus machen';
const _capabilities = [
  ...fullCapabilities,
  'contracts.assign',
  'contracts.from_transaction',
];

/// Hält Antworten auf Vorschläge zurück, bis der Test sie freigibt.
class _GatedTransport extends ScriptedTransport {
  _GatedTransport(super.handler);

  final gates = <String, Completer<void>>{};

  @override
  Future<MobileHttpResponse> send({
    required String method,
    required Uri uri,
    required Map<String, String> headers,
    String? body,
  }) async {
    final answer = await super.send(
      method: method,
      uri: uri,
      headers: headers,
      body: body,
    );
    await gates[uri.queryParameters['tx_ids']]?.future;
    return answer;
  }
}

Map<String, dynamic> _draft(Set<int> picked) => {
  'name': 'Erfundene Versicherung',
  'amount_cents': -1250,
  'interval': picked.contains(5) ? 'monatlich' : 'jährlich',
  'intervals': ['monatlich', 'vierteljährlich', 'jährlich'],
  'next_due': picked.contains(5) ? '2027-02-01' : '2027-12-01',
  'account_id': 2,
  'category_id': 6,
  'ended': false,
  'future': picked.contains(5)
      ? {'by': 'word', 'pattern': 'VN-4711'}
      : {'by': 'none', 'pattern': null},
  'transactions': [
    for (final (id, day, old) in [
      (7, '2027-01-01', null),
      (6, '2026-12-01', null),
      (5, '2026-11-01', 'Erfundener Altvertrag'),
    ])
      {
        'id': id,
        'booking_date': day,
        'amount_cents': -1250,
        'counterparty': 'Erfundene Versicherung',
        'purpose': 'Beitrag $id',
        'account_name': 'Girokonto',
        'contract_name': old,
        'selected': picked.contains(id),
      },
  ],
};

void main() {
  late _GatedTransport transport;
  late bool created;
  late MobileHttpResponse Function()? failDraft;
  late MobileHttpResponse Function()? failCreate;

  setUp(() {
    created = false;
    failDraft = null;
    failCreate = null;
  });

  Future<void> open(
    WidgetTester tester, {
    List<String> capabilities = _capabilities,
    bool assignable = true,
  }) async {
    tester.view.physicalSize = const Size(1200, 3600);
    addTearDown(tester.view.resetPhysicalSize);
    transport = _GatedTransport((request) {
      switch ((request.method, request.uri.path)) {
        case ('GET', '/api/v1/transactions/7/contract'):
          return jsonResponse(200, {
            'assignable': assignable,
            'contract_key': created ? 'manual:1' : null,
            'contract_name': created ? 'Mein Vertrag' : null,
            'link': created ? 'tx' : null,
            'series_count': 2,
            'choices': [
              if (created) {'key': 'manual:1', 'name': 'Mein Vertrag'},
            ],
          });
        case ('GET', '/api/v1/transactions/7/contract/draft'):
          final ids = request.uri.queryParameters['tx_ids'];
          if (ids != null && failDraft != null) return failDraft!();
          return jsonResponse(
            200,
            _draft(
              ids == null ? {7, 6} : ids.split(',').map(int.parse).toSet(),
            ),
          );
        case ('POST', '/api/v1/transactions/7/contract'):
          if (failCreate != null) return failCreate!();
          created = true;
          return jsonResponse(200, {'contract_key': 'manual:1', 'count': 3});
      }
      return serverAnswer(request, capabilities: capabilities);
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
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: Scaffold(
          body: ContractSection(controller: controller, transactionId: 7),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  Future<void> openSheet(WidgetTester tester) async {
    await open(tester);
    await tester.tap(find.text(_button));
    await tester.pumpAndSettle();
  }

  Finder booking(int id) => find.byKey(ValueKey('booking-$id'));
  bool ticked(WidgetTester tester, int id) =>
      tester.widget<CheckboxListTile>(booking(id)).value!;

  testWidgets('creates a contract although none exists yet', (tester) async {
    await openSheet(tester);

    expect(find.text('12,50'), findsOneWidget);
    expect(find.text('jährlich'), findsOneWidget);
    expect(find.text('Nächste Zahlung 01.12.2027'), findsOneWidget);
    expect(find.text('Girokonto'), findsOneWidget);
    expect(find.textContaining('Lebensmittel'), findsOneWidget);
    expect(find.textContaining('nicht sicher zuordnen'), findsOneWidget);
    expect(find.textContaining('bisher bei Erfundener'), findsOneWidget);
    expect(
      [ticked(tester, 7), ticked(tester, 6), ticked(tester, 5)],
      [true, true, false],
    );
    // Die geöffnete Buchung lässt sich nicht abwählen.
    expect(tester.widget<CheckboxListTile>(booking(7)).onChanged, isNull);

    // Ein eigener Name bleibt, alles andere folgt den Häkchen.
    await tester.enterText(find.byType(TextField).first, 'Mein Vertrag');
    await tester.tap(booking(5));
    await tester.pumpAndSettle();
    expect(find.text('Mein Vertrag'), findsOneWidget);
    expect(find.text('monatlich'), findsOneWidget);
    expect(find.text('Nächste Zahlung 01.02.2027'), findsOneWidget);
    expect(find.textContaining('„VN-4711“'), findsOneWidget);

    await tester.tap(find.text('Vertrag anlegen'));
    await tester.pumpAndSettle();
    final sent = transport.requests.lastWhere((r) => r.method == 'POST');
    expect(jsonDecode(sent.body!), {
      'name': 'Mein Vertrag',
      'amount_cents': -1250,
      'interval': 'monatlich',
      'next_due': '2027-02-01',
      'account_id': 2,
      'category_id': 6,
      'tx_ids': [5, 6, 7],
    });
    expect(find.text('Vertrag angelegt, mit 3 Buchungen'), findsOneWidget);
    expect(find.text('Neuer Vertrag'), findsNothing);
    expect(find.text('Mein Vertrag'), findsOneWidget);
  });

  testWidgets('ignores an outdated suggestion', (tester) async {
    await openSheet(tester);
    final slow = transport.gates['5,6,7'] = Completer<void>();
    await tester.tap(booking(5));
    await tester.pump();
    // Solange der Vorschlag fehlt, wird nichts gespeichert.
    final save = find.widgetWithText(FilledButton, 'Vertrag anlegen');
    expect(tester.widget<FilledButton>(save).onPressed, isNull);

    await tester.tap(booking(5));
    await tester.pumpAndSettle();
    slow.complete();
    await tester.pumpAndSettle();
    expect(ticked(tester, 5), isFalse);
    expect(find.text('jährlich'), findsOneWidget);
    expect(tester.widget<FilledButton>(save).onPressed, isNotNull);
  });

  testWidgets('a failed suggestion restores the ticks', (tester) async {
    await openSheet(tester);
    failDraft = () =>
        jsonResponse(400, {'error': 'x', 'message': 'Geht nicht'});
    await tester.tap(booking(5));
    await tester.pumpAndSettle();
    expect(ticked(tester, 5), isFalse);
    expect(find.text('Neuer Vertrag'), findsOneWidget);
    expect(
      tester
          .widget<FilledButton>(
            find.widgetWithText(FilledButton, 'Vertrag anlegen'),
          )
          .onPressed,
      isNotNull,
    );
  });

  testWidgets('a refused contract keeps the form open', (tester) async {
    await openSheet(tester);
    await tester.enterText(find.byType(TextField).at(1), '0');
    await tester.tap(find.text('Vertrag anlegen'));
    await tester.pumpAndSettle();
    expect(find.textContaining('größer als 0'), findsOneWidget);
    expect(transport.requests.where((r) => r.method == 'POST'), isEmpty);

    failCreate = () => jsonResponse(400, {'error': 'x', 'message': 'Nein'});
    await tester.enterText(find.byType(TextField).at(1), '13');
    await tester.tap(find.text('Vertrag anlegen'));
    await tester.pumpAndSettle();
    expect(find.text('Neuer Vertrag'), findsOneWidget);
    expect(find.textContaining('größer als 0'), findsNothing);
    expect(find.text('13'), findsOneWidget);
  });

  testWidgets('stays hidden on older servers and for transfers', (
    tester,
  ) async {
    await open(tester, capabilities: [...fullCapabilities, 'contracts.assign']);
    expect(find.text(_button), findsNothing);
    expect(find.text('Vertrag'), findsNothing);
    await tester.pumpWidget(const SizedBox());
    await open(tester, assignable: false);
    expect(find.text(_button), findsNothing);
  });
}
