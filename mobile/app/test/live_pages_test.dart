import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/app/kassensturz_app.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/networking/mobile_api_client.dart';
import 'package:kassensturz_mobile/core/networking/mobile_connection_controller.dart';
import 'package:kassensturz_mobile/core/privacy.dart';
import 'package:kassensturz_mobile/features/accounts/server_finance_pages.dart';
import 'package:kassensturz_mobile/features/analysis/category_transactions_page.dart';

import 'support/fake_server.dart';

const _transactions = <Map<String, dynamic>>[
  {
    'id': 1,
    'amount_cents': -4217,
    'counterparty': 'Supermarkt',
    'purpose': '',
    'booking_date': '2026-11-09',
    'category': {'id': 6, 'name': 'Lebensmittel'},
    'account_name': 'Girokonto',
    'manual': false,
  },
  {
    'id': 2,
    'amount_cents': -1190,
    'counterparty': 'Bäckerei',
    'purpose': '',
    'booking_date': '2026-11-09',
    'category': {'id': 6, 'name': 'Lebensmittel'},
    'account_name': 'Bargeld',
    'manual': true,
  },
  {
    'id': 3,
    'amount_cents': 12000,
    'counterparty': 'Erstattung',
    'purpose': '',
    'booking_date': '2026-11-08',
    'category': null,
    'account_name': 'Girokonto',
    'manual': false,
  },
];

/// Das Lebensmittel-Budget, wie der Testserver es gerade gespeichert hat.
int _foodLimit = 45000;

MobileHttpResponse _answer(RecordedRequest request) {
  if (request.method == 'PUT' && request.uri.path == '/api/v1/budgets/6') {
    final limit = (jsonDecode(request.body!) as Map)['limit_cents'] as int?;
    _foodLimit = limit ?? 0;
  }
  if (request.uri.path == '/api/v1/overview') {
    return jsonResponse(200, {
      'goals': [
        {
          'id': 1,
          'name': 'Testurlaub',
          'target_cents': 250000,
          'saved_cents': 120000,
          'rest_cents': 130000,
          'due_date': '2027-06-21',
          'monthly_cents': 16250,
          'status': 'open',
          'progress': 0.48,
        },
      ],
      'as_of': '2026-11-10T12:00:00+00:00',
      'accounts': [
        {
          'name': 'Girokonto',
          'type': 'giro',
          'balance_cents': 242450,
          'balance_known': true,
          'balance_date': '2026-11-10',
        },
        {
          'name': 'Kreditkarte mit einem sehr langen Namen',
          'type': 'card',
          'balance_cents': -6732,
          'balance_known': false,
        },
        {
          'name': 'Testdepot',
          'type': 'depot',
          'balance_cents': 1234567,
          'balance_known': true,
          'balance_date': '2026-11-10',
          'in_forecast': false,
          'previous_value_cents': 1200000,
          'previous_value_date': '2026-10-01',
        },
        {
          'name': 'Testkredit',
          'type': 'kredit',
          'group': 'kredite',
          'balance_cents': -500000,
          'balance_known': true,
          'balance_date': '2026-11-10',
          'in_forecast': false,
          'matures_on': '2029-06-30',
        },
      ],
      'budgets': [
        {
          'category_id': 6,
          'name': 'Lebensmittel',
          'limit_cents': _foodLimit,
          'spent_cents': 31200,
          'remaining_cents': _foodLimit - 31200,
          'state': 'ok',
        },
        {
          'name': 'Freizeit',
          'limit_cents': 12000,
          'spent_cents': 14100,
          'remaining_cents': -2100,
          'state': 'over',
        },
      ],
      'alerts': [
        {
          'level': 'warning',
          'title': 'Budget überschritten',
          'message': 'Freizeit liegt über dem Limit.',
        },
      ],
      'forecast': {
        'free_cents': 128450,
        'balance_cents': 391218,
        'month_end_cents': 243100,
        'reserve': {
          'reserved_cents': 30000,
          'monthly_cents': 5000,
          'deducted': false,
          'items': [
            {
              'name': 'Testversicherung',
              'amount_cents': 60000,
              'next_due': '2027-05-01',
              'interval': 'jährlich',
              'monthly_cents': 5000,
              'reserved_cents': 30000,
            },
          ],
        },
      },
      'month': {'income_cents': 324000, 'expense_cents': -207800},
    });
  }
  return serverAnswer(request, transactions: _transactions);
}

Future<ScriptedTransport> _pumpConnectedApp(WidgetTester tester) async {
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
    KassensturzApp(mobileConnectionController: controller),
  );
  await tester.pumpAndSettle();
  return transport;
}

/// Die Auswertung steht auf der Übersicht unter den letzten Umsätzen.
Future<void> _openAnalysis(WidgetTester tester) async {
  final row = find.text('Auswertung');
  await tester.scrollUntilVisible(
    row,
    200,
    scrollable: find.byType(Scrollable).first,
  );
  await tester.ensureVisible(row);
  await tester.pumpAndSettle();
  await tester.tap(row);
}

void main() {
  _contractTests();
  _incomeTests();
  _affordTests();
  _savingsTests();
  testWidgets('privacy mode hides every amount and brings them back', (
    tester,
  ) async {
    addTearDown(() => PrivacyMode.hidden.value = false);
    await _pumpConnectedApp(tester);
    expect(find.text('1.284,50 €'), findsOneWidget);

    await tester.tap(find.byTooltip('Beträge verbergen'));
    await tester.pumpAndSettle();
    expect(find.text('1.284,50 €'), findsNothing);
    expect(find.textContaining(PrivacyMode.hiddenAmount), findsWidgets);
    expect(find.textContaining(RegExp(r'\d,\d\d €')), findsNothing);

    await tester.tap(find.byTooltip('Beträge zeigen'));
    await tester.pumpAndSettle();
    expect(find.text('1.284,50 €'), findsOneWidget);
  });

  testWidgets('quick filters narrow the bookings with one tap', (tester) async {
    final transport = await _pumpConnectedApp(tester);
    await tester.tap(find.text('Umsätze').last);
    await tester.pumpAndSettle();

    await tester.tap(find.widgetWithText(FilterChip, 'Diesen Monat'));
    await tester.pumpAndSettle();
    final now = DateTime.now();
    final month = '${now.year}-${now.month.toString().padLeft(2, '0')}';
    var query = transport.requests
        .lastWhere((r) => r.uri.path == '/api/v1/transactions')
        .uri
        .queryParameters;
    expect(query['month'], month);

    await tester.ensureVisible(find.widgetWithText(FilterChip, 'Ausgaben'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilterChip, 'Ausgaben'));
    await tester.pumpAndSettle();
    query = transport.requests
        .lastWhere((r) => r.uri.path == '/api/v1/transactions')
        .uri
        .queryParameters;
    expect(query['kind'], 'out');
    expect(query['month'], month);

    // Ein zweiter Tipp hebt den Filter wieder auf.
    await tester.ensureVisible(find.widgetWithText(FilterChip, 'Diesen Monat'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilterChip, 'Diesen Monat'));
    await tester.pumpAndSettle();
    query = transport.requests
        .lastWhere((r) => r.uri.path == '/api/v1/transactions')
        .uri
        .queryParameters;
    expect(query.containsKey('month'), isFalse);
  });

  testWidgets('connected app shows server data on every tab', (tester) async {
    final transport = await _pumpConnectedApp(tester);

    expect(find.text('NICHT VERBUNDEN'), findsNothing);
    expect(find.text('Frei verfügbar'), findsOneWidget);
    expect(find.text('1.284,50 €'), findsOneWidget);
    expect(find.text('Budget überschritten'), findsOneWidget);

    await _openAnalysis(tester);
    await tester.pumpAndSettle();
    expect(find.text('Nach Kategorie'), findsOneWidget);
    expect(find.text('Freizeit'), findsOneWidget);
    expect(find.textContaining('75 %'), findsOneWidget);
    expect(find.text('Letzte 12 Monate'), findsOneWidget);
    await tester.tap(find.byTooltip('Vorheriger Monat'));
    await tester.pumpAndSettle();
    final now = DateTime.now();
    final previous = DateTime(now.year, now.month - 1);
    expect(
      transport.requests.last.uri.queryParameters['month'],
      '${previous.year}-${previous.month.toString().padLeft(2, '0')}',
    );
    expect(find.text('Freizeit'), findsOneWidget);
    await tester.scrollUntilVisible(
      find.textContaining('Tiefster erwarteter Stand'),
      300,
    );
    await tester.pageBack();
    await tester.pumpAndSettle();

    await tester.tap(find.text('Umsätze').last);
    await tester.pumpAndSettle();
    expect(find.text('3 Buchungen'), findsOneWidget);
    expect(find.text('von Hand'), findsOneWidget);

    await tester.enterText(find.byType(TextField), 'kiosk');
    await tester.pump(const Duration(milliseconds: 500));
    await tester.pumpAndSettle();
    expect(transport.requests.last.uri.queryParameters['q'], 'kiosk');
    // Die Filter liegen hinter einem Knopf, damit die Liste oben beginnt.
    final inSheet = find.byType(SegmentedButton<String>);
    expect(inSheet, findsNothing);
    await tester.tap(find.byTooltip('Filter'));
    await tester.pumpAndSettle();
    await tester.tap(
      find.descendant(of: inSheet, matching: find.text('Ausgaben')),
    );
    await tester.pumpAndSettle();
    expect(transport.requests.last.uri.queryParameters['kind'], 'out');
    expect(transport.requests.last.uri.queryParameters['q'], 'kiosk');
    await tester.tap(find.text('Fertig'));
    await tester.pumpAndSettle();
    expect(find.textContaining('· Ausgaben'), findsOneWidget);
    await tester.tap(find.byTooltip('Suche leeren'));
    await tester.pumpAndSettle();
    expect(
      transport.requests.last.uri.queryParameters.containsKey('q'),
      isFalse,
    );

    await tester.tap(find.text('Planung').last);
    await tester.pumpAndSettle();
    expect(find.text('Von den Budgets noch übrig'), findsOneWidget);
    await tester.tap(find.text('Verträge'));
    await tester.pumpAndSettle();
    expect(find.text('Fixkosten pro Monat'), findsOneWidget);
    expect(find.text('Strom'), findsOneWidget);

    await tester.tap(find.text('Konten').last);
    await tester.pumpAndSettle();
    expect(find.text('Nettovermögen'), findsOneWidget);
    expect(find.text('12.345,67 €'), findsOneWidget);
    expect(find.text('−5.000,00 €'), findsOneWidget);
    // Mit Veränderung braucht das Depot kein Datum des Stands.
    await tester.tap(find.byKey(const ValueKey('kontengruppe-depots')));
    await tester.pumpAndSettle();
    expect(find.textContaining('Depot · Stand'), findsNothing);
    expect(find.textContaining('seit 01.10.2026'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();
    // Das Laufzeitende des Kredits steht erst im Tilgungsplan.
    await tester.scrollUntilVisible(
      find.byKey(const ValueKey('kontengruppe-kredite')),
      200,
      scrollable: find.byType(Scrollable).last,
    );
    await tester.tap(find.byKey(const ValueKey('kontengruppe-kredite')));
    await tester.pumpAndSettle();
    expect(find.text('Testkredit'), findsOneWidget);
    expect(find.textContaining('Kredit · Stand 10.11.2026'), findsOneWidget);
    expect(find.textContaining('läuft bis'), findsNothing);
    await tester.pageBack();
    await tester.pumpAndSettle();

    await tester.tap(find.byTooltip('Einstellungen'));
    await tester.pumpAndSettle();
    expect(find.text('Mit Kassensturz verbunden'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();

    await tester.tap(find.byTooltip('Umsatz anlegen'));
    await tester.pumpAndSettle();
    expect(find.text('Ausgabe eintragen'), findsOneWidget);
    await tester.tap(find.textContaining('Alle Angaben'));
    await tester.pumpAndSettle();
    expect(find.text('Neuer Umsatz'), findsOneWidget);
  });

  testWidgets('the app follows the dark setting of the phone', (tester) async {
    tester.platformDispatcher.platformBrightnessTestValue = Brightness.dark;
    addTearDown(tester.platformDispatcher.clearPlatformBrightnessTestValue);
    await _pumpConnectedApp(tester);

    final context = tester.element(find.text('Frei verfügbar'));
    expect(Theme.of(context).brightness, Brightness.dark);
    expect(KlarColors.of(context).surface, KlarColors.dark.surface);
    expect(Theme.of(context).scaffoldBackgroundColor, KlarColors.dark.surface);

    await _openAnalysis(tester);
    await tester.pumpAndSettle();
    expect(find.text('Nach Kategorie'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();

    for (final tab in ['Umsätze', 'Planung', 'Konten']) {
      await tester.tap(find.text(tab).last);
      await tester.pumpAndSettle();
    }
    await tester.tap(find.byTooltip('Umsatz anlegen'));
    await tester.pumpAndSettle();
    expect(find.text('Betrag in Euro'), findsOneWidget);
  });

  testWidgets('budgets can be changed, removed and created in the app', (
    tester,
  ) async {
    _foodLimit = 45000;
    addTearDown(() => _foodLimit = 45000);
    final transport = await _pumpConnectedApp(tester);
    await tester.tap(find.text('Planung').last);
    await tester.pumpAndSettle();
    expect(_inBudgets('312,00 € von 450,00 €'), findsOneWidget);

    // Ein Tipp auf das Budget zeigt seine Buchungen; ändern geht von dort.
    await tester.tap(_inBudgets('Lebensmittel'));
    await tester.pumpAndSettle();
    expect(find.text('Ausgegeben im ${_monthName()}'), findsOneWidget);
    await tester.tap(find.byTooltip('Budget ändern'));
    await tester.pumpAndSettle();
    expect(find.text('Budget Lebensmittel'), findsOneWidget);
    expect(find.text('450'), findsOneWidget);
    await tester.enterText(find.byType(TextFormField), '500,50');
    await tester.tap(find.text('Speichern'));
    await tester.pumpAndSettle();
    var put = transport.requests.lastWhere((r) => r.method == 'PUT');
    expect(put.uri.path, '/api/v1/budgets/6');
    expect(jsonDecode(put.body!), {'limit_cents': 50050});
    expect(find.text('Budget gespeichert'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();
    // Die Seite zeigt gleich den neuen Betrag, ohne den Tab zu wechseln.
    expect(_inBudgets('312,00 € von 500,50 €'), findsOneWidget);
    expect(_inBudgets('312,00 € von 450,00 €'), findsNothing);

    await tester.tap(_inBudgets('Lebensmittel'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Budget ändern'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Budget entfernen'));
    await tester.pumpAndSettle();
    await tester.pageBack();
    await tester.pumpAndSettle();
    put = transport.requests.lastWhere((r) => r.method == 'PUT');
    expect(jsonDecode(put.body!), {'limit_cents': null});

    await tester.tap(find.text('Anlegen').first);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Speichern'));
    await tester.pumpAndSettle();
    expect(find.text('Bitte eine Kategorie wählen.'), findsOneWidget);
    expect(find.text('Gehalt'), findsNothing);
    await tester.tap(find.byType(DropdownButtonFormField<int>));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Wohnen').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextFormField).last, '900');
    await tester.tap(find.text('Speichern'));
    await tester.pumpAndSettle();
    put = transport.requests.lastWhere((r) => r.method == 'PUT');
    expect(put.uri.path, '/api/v1/budgets/5');
    expect(jsonDecode(put.body!), {'limit_cents': 90000});
  });
}

/// Der laufende Monat, wie die Seite einer Kategorie ihn nennt.
String _monthName() {
  final now = DateTime.now();
  return monthLabel('${now.year}-${now.month.toString().padLeft(2, '0')}');
}

Finder _inBudgets(String text) => find.descendant(
  of: find.byType(ServerBudgetPage),
  matching: find.text(text),
);

void _affordTests() {
  testWidgets('the app answers whether a purchase fits', (tester) async {
    final transport = await _pumpConnectedApp(tester);

    await tester.tap(find.text('Leisten?'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Prüfen'));
    await tester.pumpAndSettle();
    expect(find.text('Bitte einen Betrag größer als 0 eingeben.'), findsOne);

    await tester.enterText(find.byType(TextField), '300');
    await tester.tap(find.text('Prüfen'));
    await tester.pumpAndSettle();
    final request = transport.requests.lastWhere(
      (r) => r.uri.path == '/api/v1/afford',
    );
    expect(request.uri.queryParameters, {'amount_cents': '30000'});
    expect(find.text('Knapp.'), findsOneWidget);
    expect(find.textContaining('Danach bleiben 200,00 €'), findsOneWidget);
    expect(find.textContaining('Die Prognose fällt am'), findsOneWidget);

    await tester.enterText(find.byType(TextField), '600');
    await tester.tap(find.text('Prüfen'));
    await tester.pumpAndSettle();
    expect(find.text('Nein, das reißt ein Loch.'), findsOneWidget);
    expect(find.textContaining('Es fehlen 100,00 €'), findsOneWidget);
  });

  testWidgets('the analysis shows the month in words', (tester) async {
    await _pumpConnectedApp(tester);
    await _openAnalysis(tester);
    await tester.pumpAndSettle();
    expect(
      find.textContaining('Gespart 1.162,00 €, Sparquote 36 %.'),
      findsOneWidget,
    );
    expect(find.textContaining('Auffällig: Lebensmittel.'), findsOneWidget);
    expect(find.text('Warum mehr als sonst?'), findsOneWidget);
    expect(find.text('Lebensmittel: +210,00 €'), findsOneWidget);
    expect(
      find.text('• Neuer Markt 150,00 €, 3 Zahlungen · neu'),
      findsOneWidget,
    );
    expect(find.text('• Supermarkt 300,00 € · sonst 240,00 €'), findsOneWidget);
  });
}

void _savingsTests() {
  testWidgets('planning shows savings goals and yearly costs', (tester) async {
    await _pumpConnectedApp(tester);
    await tester.tap(find.text('Planung').last);
    await tester.pumpAndSettle();
    final scrollable = find
        .descendant(
          of: find.byType(ServerBudgetPage),
          matching: find.byType(Scrollable),
        )
        .first;
    await tester.scrollUntilVisible(
      find.text('162,50 € im Monat bis 21.06.2027'),
      200,
      scrollable: scrollable,
    );
    expect(find.text('Testurlaub'), findsOneWidget);
    expect(find.text('1.200,00 € von 2.500,00 €'), findsOneWidget);
    await tester.scrollUntilVisible(
      find.text('Testversicherung'),
      200,
      scrollable: scrollable,
    );
    expect(find.text('Testversicherung'), findsOneWidget);
    expect(find.textContaining('zurückgelegt haben'), findsOneWidget);
  });
}

void _contractTests() {
  testWidgets('contracts can be changed and give a cancellation letter', (
    tester,
  ) async {
    final transport = await _pumpConnectedApp(tester);
    await tester.tap(find.text('Planung').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Verträge'));
    await tester.pumpAndSettle();
    expect(find.text('teurer'), findsOneWidget);

    await tester.tap(find.text('Strom'));
    await tester.pumpAndSettle();
    expect(find.text('Zuletzt 3,00 € teurer als sonst.'), findsOneWidget);
    await tester.tap(find.text('Neuen Preis übernehmen'));
    await tester.pumpAndSettle();
    final patch = transport.requests.lastWhere((r) => r.method == 'PATCH');
    expect(patch.uri.path, '/api/v1/contracts/manual%3Astrom');
    expect(jsonDecode(patch.body!), {'price_change_ack': true});
    expect(find.text('Preisänderung übernommen'), findsOneWidget);

    await tester.tap(find.text('Strom'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Kündigungsschreiben'));
    await tester.pumpAndSettle();
    final letter = transport.requests.lastWhere(
      (r) => r.uri.path.endsWith('/letter'),
    );
    expect(jsonDecode(letter.body!), {'mode': 'ordentlich'});
    expect(find.textContaining('Kündigung (ordentlich)'), findsOneWidget);
    expect(find.text('Schreiben kopieren'), findsOneWidget);
    expect(
      find.text('E-Mail-Adresse kopieren (kuendigung@example.org)'),
      findsOneWidget,
    );

    await tester.tap(find.text('Sonder'));
    await tester.pumpAndSettle();
    final special = transport.requests.lastWhere(
      (r) => r.uri.path.endsWith('/letter'),
    );
    expect(jsonDecode(special.body!), {'mode': 'sonder'});
  });
}

void _incomeTests() {
  testWidgets('several incomes are listed, one is the main salary', (
    tester,
  ) async {
    final transport = await _pumpConnectedApp(tester);
    await tester.tap(find.text('Planung').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Verträge'));
    await tester.pumpAndSettle();
    // Einkommen stehen nicht mehr zwischen den Verträgen.
    expect(find.text('Stadt Krefeld'), findsNothing);

    await tester.tap(find.text('Einkommen'));
    await tester.pumpAndSettle();
    expect(find.text('Einkommen pro Monat'), findsOneWidget);
    expect(find.text('3.595,00 €'), findsOneWidget);
    expect(find.text('2 regelmäßige Eingänge'), findsOneWidget);
    expect(find.text('Stadt Duisburg'), findsOneWidget);
    expect(find.text('Stadt Krefeld'), findsOneWidget);
    expect(find.text('Hauptgehalt'), findsOneWidget);

    await tester.tap(find.text('Stadt Krefeld'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Als Hauptgehalt festlegen'));
    await tester.pumpAndSettle();
    final patch = transport.requests.lastWhere((r) => r.method == 'PATCH');
    expect(patch.uri.path, '/api/v1/contracts/manual%3Akrefeld');
    expect(jsonDecode(patch.body!), {'main_income': true});

    await tester.tap(find.text('Einkommen eintragen'));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.widgetWithText(TextField, 'Von wem, z. B. Stadt Krefeld'),
      'Nebenjob',
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Betrag, der ankommt (netto)'),
      '520',
    );
    await tester.tap(find.text('Eintragen'));
    await tester.pumpAndSettle();
    final post = transport.requests.lastWhere(
      (r) => r.method == 'POST' && r.uri.path == '/api/v1/contracts',
    );
    expect(jsonDecode(post.body!), {
      'name': 'Nebenjob',
      'amount_cents': 52000,
      'interval': 'monatlich',
      'match_pattern': null,
    });
    expect(find.text('Einkommen eingetragen'), findsOneWidget);

    await tester.tap(find.text('Stadt Krefeld'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Löschen'));
    await tester.pumpAndSettle();
    final delete = transport.requests.lastWhere((r) => r.method == 'DELETE');
    expect(delete.uri.path, '/api/v1/contracts/manual%3Akrefeld');
  });
}
