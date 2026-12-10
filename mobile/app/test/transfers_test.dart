import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/features/accounts/transfers_page.dart';

// Nur erfundene Konten und Beträge.
const _accounts = [
  (id: 1, name: 'Erfundenes Giro'),
  (id: 2, name: 'Erfundenes Tagesgeld'),
];

Map<String, dynamic>? result;

Future<void> _open(WidgetTester tester) async {
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light(),
      home: Builder(
        builder: (context) => Scaffold(
          body: TextButton(
            onPressed: () async {
              result = await showModalBottomSheet<Map<String, dynamic>>(
                context: context,
                isScrollControlled: true,
                builder: (_) => const TransferForm(accounts: _accounts),
              );
            },
            child: const Text('öffnen'),
          ),
        ),
      ),
    ),
  );
  await tester.tap(find.text('öffnen'));
  await tester.pumpAndSettle();
}

void main() {
  test('Zustände erkannter Umbuchungen sind lesbar', () {
    expect(transferStateLabel('counted'), 'zählt');
    expect(transferStateLabel('confirmed'), 'bestätigt');
    expect(transferStateLabel('excluded'), 'ausgeschlossen');
    expect(transferStateLabel('replaced'), 'ersetzt durch eine eigene');
    expect(transferIntervals[3], 'vierteljährlich');
  });

  testWidgets('Formular verlangt einen Betrag und liefert die Regel', (
    tester,
  ) async {
    await _open(tester);
    await tester.tap(find.text('Anlegen'));
    await tester.pumpAndSettle();
    expect(find.text('Bitte gib den Betrag ein.'), findsOneWidget);

    await tester.enterText(find.byType(TextField).first, '150,50');
    await tester.tap(find.text('Anlegen'));
    await tester.pumpAndSettle();
    expect(find.text('Neue Umbuchung'), findsNothing);
    expect(result, {
      'source_id': 1,
      'target_id': 2,
      'cents': 15050,
      'day': 1,
      'months': 1,
    });
  });
}
