import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/app/kassensturz_app.dart';
import 'package:kassensturz_mobile/app/kassensturz_shell.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/core/networking/mobile_models.dart';
import 'package:kassensturz_mobile/features/payee/payee_page.dart';
import 'package:kassensturz_mobile/features/transactions/quick_entry_sheet.dart';
import 'package:material_ui/material_ui.dart';
import 'package:quick_actions/quick_actions.dart';

import 'support/fake_server.dart';

const _transactions = <Map<String, dynamic>>[
  {
    'id': 2,
    'account_id': 1,
    'amount_cents': -1190,
    'counterparty': 'Bäckerei',
    'purpose': '',
    'booking_date': '2026-11-09',
    'value_date': '2026-11-09',
    'currency': 'EUR',
    'category': {'id': 6, 'name': 'Lebensmittel'},
    'account_name': 'Bargeld',
    'manual': true,
    'receipt_count': 0,
  },
];

const _payee = {
  'name': 'Bäckerei',
  'count': 14,
  'first_date': '2025-12-01',
  'month_cents': 2380,
  'year_cents': 16660,
  'last_year_cents': 1190,
  'last_year_same_cents': 0,
  'average_cents': 1388,
  'average_ticket_cents': 1190,
  'count_12': 14,
  'months': [
    {'month': '2025-12', 'cents': 1190},
    {'month': '2026-01', 'cents': 2380},
  ],
  'recent': _transactions,
};

MobileHttpResponse _answer(RecordedRequest request) {
  if (request.uri.path == '/api/v1/payee') {
    return jsonResponse(200, _payee);
  }
  return serverAnswer(
    request,
    capabilities: [...fullCapabilities, 'payee'],
    transactions: _transactions,
  );
}

class _FakeQuickActions extends QuickActions {
  _FakeQuickActions();

  QuickActionHandler? handler;
  List<ShortcutItem> items = const [];

  @override
  Future<void> initialize(QuickActionHandler handler) async {
    this.handler = handler;
  }

  @override
  Future<void> setShortcutItems(List<ShortcutItem> items) async {
    this.items = items;
  }
}

Future<ScriptedTransport> _pump(
  WidgetTester tester, {
  QuickActions? quickActions,
}) async {
  tester.view.physicalSize = const Size(390, 844);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  final transport = ScriptedTransport(_answer);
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
      quickActions: quickActions,
    ),
  );
  await tester.pumpAndSettle();
  return transport;
}

void main() {
  test('quick entry offers recently used categories first', () {
    const categories = [
      ServerCategory(id: 5, name: 'Wohnen', kind: 'expense'),
      ServerCategory(id: 6, name: 'Lebensmittel', kind: 'expense', parentId: 5),
      ServerCategory(id: 7, name: 'Gehalt', kind: 'income'),
      ServerCategory(id: 8, name: 'Freizeit', kind: 'expense'),
    ];
    final picked = quickEntryCategories(categories, _transactions);
    expect(picked.map((c) => c.name), ['Lebensmittel', 'Wohnen', 'Freizeit']);
  });

  testWidgets('plus button books a cash expense in two taps', (tester) async {
    final transport = await _pump(tester);
    await tester.tap(find.byTooltip('Umsatz anlegen'));
    await tester.pumpAndSettle();
    expect(find.text('Ausgabe eintragen'), findsOneWidget);

    await tester.tap(find.text('Eintragen'));
    await tester.pumpAndSettle();
    expect(find.text('Bitte einen Betrag größer als 0 eingeben.'), findsOne);

    await tester.enterText(find.byType(TextField).first, '4,50');
    await tester.tap(find.widgetWithText(ChoiceChip, 'Lebensmittel'));
    await tester.pump();
    await tester.tap(find.text('Eintragen'));
    await tester.pumpAndSettle();

    final post = transport.requests.lastWhere((r) => r.method == 'POST');
    final body = jsonDecode(post.body!) as Map<String, dynamic>;
    expect(post.uri.path, '/api/v1/transactions');
    expect(body['amount_cents'], -450);
    expect(body['category_id'], 6);
    expect(body['account_id'], 1);
    expect(body['counterparty'], 'Lebensmittel');
    expect(find.text('Auf dem Server gespeichert.'), findsOneWidget);
  });

  testWidgets('a transaction leads to everything at that payee', (
    tester,
  ) async {
    final transport = await _pump(tester);
    await tester.tap(find.text('Umsätze').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Bäckerei'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Alle Buchungen bei diesem Empfänger'));
    await tester.pumpAndSettle();

    final request = transport.requests.lastWhere(
      (r) => r.uri.path == '/api/v1/payee',
    );
    expect(request.uri.queryParameters['name'], 'Bäckerei');
    expect(find.text('In diesem Jahr'), findsOneWidget);
    expect(find.text('166,60 €'), findsOneWidget);
    expect(find.textContaining('14 Mal in den letzten zwölf'), findsOneWidget);
    expect(find.text('Die letzten 1 von 14 Buchungen.'), findsOneWidget);
    expect(find.byType(PayeeMonthBars), findsOneWidget);
  });

  testWidgets('shortcuts on the app icon open the matching place', (
    tester,
  ) async {
    final actions = _FakeQuickActions();
    await _pump(tester, quickActions: actions);
    expect(actions.items.map((i) => i.localizedTitle), [
      'Ausgabe eintragen',
      'Kontoauszug importieren',
      'Kassenbon fotografieren',
      'Umsätze',
    ]);

    actions.handler!(shortcutTransactions);
    await tester.pumpAndSettle();
    expect(find.text('Bäckerei'), findsOneWidget);

    actions.handler!(shortcutExpense);
    await tester.pumpAndSettle();
    expect(find.text('Ausgabe eintragen'), findsWidgets);
  });

  test('payee text names count, average and the first booking', () {
    final text = payeeText(_payee, income: false);
    expect(text, contains('Im Schnitt 13,88 € im Monat.'));
    expect(text, contains('Erste Buchung am 01.12.2025.'));
  });
}
