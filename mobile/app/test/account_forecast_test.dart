import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/features/accounts/account_forecast_page.dart';
import 'package:kassensturz_mobile/features/dashboard/plans.dart';

// Nur erfundene Konten und Beträge.
const _data = {
  'ready': true,
  'account': {'id': 4, 'name': 'Erfundenes Giro', 'balance_cents': 10000},
  'until': '2027-01-29',
  'period_label': 'bis zum nächsten Gehalt',
  'income_cents': 0,
  'fixed_out_cents': -30000,
  'transfers_in_cents': 50000,
  'transfers_out_cents': 0,
  'daily_rate_cents': 1000,
  'everyday_cents': -20000,
  'end_cents': 10000,
  'low': {'date': '2027-01-15', 'cents': -25000},
  'everyday': {
    'month_cents': 30000,
    'basis': 'months',
    'months': [
      {'month': '2026-12', 'cents': 30000},
    ],
    'categories': [
      {'name': 'Lebensmittel', 'month_cents': 30000},
    ],
  },
  'days': [
    {
      'date': '2027-01-14',
      'balance_cents': -5000,
      'payments': [
        {'name': 'Erfundene Miete', 'amount_cents': -30000},
      ],
    },
    {'date': '2027-01-15', 'balance_cents': -25000, 'payments': []},
    {'date': '2027-01-29', 'balance_cents': 10000, 'payments': []},
    {'date': '2027-02-10', 'balance_cents': 0, 'payments': []},
  ],
  'note': 'Erfundene Erklärung.',
};

void main() {
  test('the account of a dispo alert comes from its key', () {
    expect(dispoAccountOfAlert({'key': 'dispo-calc:12:2026-50'}), 12);
    expect(dispoAccountOfAlert({'key': 'dispo-soon-over:3:2026-50'}), 3);
    expect(dispoAccountOfAlert({'key': 'drift:3:100'}), isNull);
  });

  testWidgets('the breakdown lists parts, everyday basis and the days', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: Scaffold(
          body: Builder(
            builder: (context) =>
                ListView(children: forecastBreakdown(context, _data)),
          ),
        ),
      ),
    );
    expect(find.text('Feste Zahlungen'), findsOneWidget);
    expect(find.text('−300,00 €'), findsWidgets);
    expect(find.text('Umbuchungen herein'), findsOneWidget);
    expect(find.text('Alltagsausgaben (10,00 € am Tag)'), findsOneWidget);
    expect(find.textContaining('Erfundene Miete'), findsOneWidget);
    expect(find.text('Lebensmittel'), findsOneWidget);
    // Nach dem Zeitraum kommt nichts mehr.
    expect(find.text('10.02.'), findsNothing);
  });

  testWidgets('the server explains which month the everyday rate uses', (
    tester,
  ) async {
    final data = {
      ..._data,
      'everyday': {
        ...(_data['everyday']! as Map<String, Object>),
        'explain': 'Gerechnet wird mit Oktober 2026 (180,00 €).',
      },
    };
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: Scaffold(
          body: Builder(
            builder: (context) =>
                ListView(children: forecastBreakdown(context, data)),
          ),
        ),
      ),
    );
    expect(
      find.textContaining('Gerechnet wird mit Oktober 2026'),
      findsOneWidget,
    );
    expect(find.textContaining('Mittlerer Monat'), findsNothing);
  });

  testWidgets('hand-filled account and yearly payments are explained', (
    tester,
  ) async {
    Map<String, dynamic>? picked;
    final data = {
      ..._data,
      'topup': true,
      'everyday': {
        ...(_data['everyday']! as Map<String, Object>),
        'rare': [
          {
            'name': 'Erfundene Versicherung AG',
            'cents': 38000,
            'date': '2026-10-15',
            'next_due': '2027-10-15',
            'account_id': 4,
          },
        ],
      },
    };
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: Scaffold(
          body: Builder(
            builder: (context) => ListView(
              children: forecastBreakdown(
                context,
                data,
                onRare: (r) => picked = r,
              ),
            ),
          ),
        ),
      ),
    );
    expect(find.textContaining('füllst du von Hand auf'), findsOneWidget);
    expect(find.text('Erfundene Versicherung AG'), findsOneWidget);
    await tester.ensureVisible(find.text('Als Vertrag'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Als Vertrag'));
    expect(picked?['next_due'], '2027-10-15');
  });
}
