import 'dart:math' as math;

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/design/category_icons.dart';
import 'package:kassensturz_mobile/core/widgets/klar_widgets.dart';
import 'package:material_ui/material_ui.dart';

double _contrast(Color front, Color back) {
  final a = front.computeLuminance();
  final b = back.computeLuminance();
  return (math.max(a, b) + 0.05) / (math.min(a, b) + 0.05);
}

void main() {
  for (final theme in [AppTheme.light(), AppTheme.dark()]) {
    test('Schrift ist auf jeder Fläche lesbar (${theme.brightness.name})', () {
      final klar = theme.extension<KlarColors>()!;
      void readable(String what, Color front, Color back) => expect(
        _contrast(front, back),
        greaterThanOrEqualTo(4.5),
        reason: what,
      );
      for (final (name, back) in [
        ('Seite', klar.surface),
        ('Karte', klar.card),
      ]) {
        readable('$name: Schrift', klar.ink, back);
        readable('$name: Nebentext', klar.mutedInk, back);
        readable('$name: Grün', klar.accent, back);
        readable('$name: Warnung', klar.warn, back);
      }
      for (final back in [klar.hero, klar.heroEnd]) {
        readable('Kopf: Betrag', Colors.white, back);
        readable('Kopf: Nebentext', HeroCard.softWhite, back);
        readable('Kopf: Linie', HeroCard.line, back);
      }
      readable('Symbol', klar.ink, klar.tile);
      readable('Hinweis', klar.onSoftWarn, klar.softWarn);
      readable('Weicher Knopf', klar.brand, klar.softBrand);
      readable('Knopf', klar.onBrand, klar.brand);
    });
  }

  testWidgets('Kopfkarte zeigt den Betrag als einen Text', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: const HeroCard(label: 'Frei', amount: '−1.234,56 €'),
      ),
    );
    expect(find.text('−1.234,56 €'), findsOneWidget);
  });

  test('Kategorien haben ein Symbol', () {
    expect(categoryIcon('Supermarkt'), Icons.shopping_cart_outlined);
    // Eigene Unterkategorie: wie die Oberkategorie.
    expect(
      categoryIcon('Bäcker', parent: 'Lebensmittel & Drogerie'),
      Icons.shopping_basket_outlined,
    );
    // Eigene Kategorie: Initiale statt Symbol.
    expect(categoryIcon('Aquarium'), isNull);
    expect(categoryIcon(null), Icons.help_outline_rounded);
  });
}
