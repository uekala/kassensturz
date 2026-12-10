import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/features/accounts/loans_page.dart';
import 'package:kassensturz_mobile/features/accounts/server_finance_pages.dart';

// Nur erfundene Konten und Beträge.
void main() {
  test('the account row says what is left and what the minus costs', () {
    expect(
      overdraftLine({
        'limit_cents': 200000,
        'rate_milli': 12000,
        'used_cents': 50000,
        'available_cents': 150000,
        'over_cents': 0,
        'interest_month_cents': 500,
      }),
      'noch 1.500,00 € verfügbar · ca. 5,00 € Zinsen im Monat',
    );
    expect(
      overdraftLine({
        'limit_cents': null,
        'rate_milli': null,
        'used_cents': 3000,
        'available_cents': null,
        'over_cents': 0,
        'interest_month_cents': null,
      }),
      'im Dispo · Dispozins fehlt',
    );
    expect(
      overdraftLine({
        'limit_cents': 100000,
        'used_cents': 120000,
        'available_cents': -20000,
        'over_cents': 20000,
        'rate_milli': 12000,
        'interest_month_cents': 1200,
      }),
      '200,00 € über dem Dispo · ca. 12,00 € Zinsen im Monat',
    );
    // Ein Girokonto im Plus ohne Rahmen braucht keine Zeile.
    expect(overdraftLine({'limit_cents': null, 'used_cents': 0}), isNull);
    expect(overdraftLine(null), isNull);
  });

  test('the loans page line names limit, room and rate', () {
    expect(
      overdraftDetail({
        'limit_cents': 100000,
        'available_cents': 60000,
        'rate_milli': 11900,
        'interest_month_cents': 397,
        'over_cents': 0,
      }),
      'Rahmen 1.000,00 € · noch 600,00 € frei · 11,9 % Zins · ca. 3,97 € im Monat',
    );
  });

  testWidgets('the loans page shows the overdraft section', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: Scaffold(
          body: Builder(
            builder: (context) => ListView(
              children: overdraftSection(context, {
                'used_cents': 40000,
                'interest_month_cents': 400,
                'items': [
                  {
                    'id': 1,
                    'name': 'Erfundenes Giro',
                    'limit_cents': 100000,
                    'rate_milli': 12000,
                    'used_cents': 40000,
                    'available_cents': 60000,
                    'over_cents': 0,
                    'interest_month_cents': 400,
                  },
                ],
              }),
            ),
          ),
        ),
      ),
    );
    expect(find.text('Dispo'), findsOneWidget);
    expect(find.text('Erfundenes Giro'), findsOneWidget);
    expect(find.text('−400,00 €'), findsOneWidget);
    expect(
      find.textContaining('kostet etwa 4,00 € Zinsen im Monat'),
      findsOneWidget,
    );
  });
}
