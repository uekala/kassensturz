import 'dart:math' as math;

import 'package:flutter_test/flutter_test.dart';
import 'package:kassensturz_mobile/core/design/app_appearance.dart';
import 'package:kassensturz_mobile/core/design/app_theme.dart';
import 'package:kassensturz_mobile/core/design/klar_tint.dart';
import 'package:kassensturz_mobile/core/widgets/klar_widgets.dart';
import 'package:material_ui/material_ui.dart';

double _contrast(Color front, Color back) {
  final a = Color.alphaBlend(front, back).computeLuminance();
  final b = back.computeLuminance();
  return (math.max(a, b) + 0.05) / (math.min(a, b) + 0.05);
}

void main() {
  for (final accent in AppAccent.values) {
    for (final theme in [AppTheme.light(accent), AppTheme.dark(accent)]) {
      final mode = '${accent.name}, ${theme.brightness.name}';
      test('Schrift ist auf jeder Farbe lesbar ($mode)', () {
        final klar = theme.extension<KlarColors>()!;
        void readable(String what, Color front, Color back) => expect(
          _contrast(front, back),
          greaterThanOrEqualTo(4.5),
          reason: what,
        );
        for (final tint in KlarTint.values) {
          final colors = tint.colors(theme.brightness);
          readable('${tint.name}: Knopf', colors.strong, colors.soft);
          readable('${tint.name}: Seite', colors.strong, klar.surface);
          readable('${tint.name}: Symbol', colors.onStrong, colors.strong);
          readable('${tint.name}: Titel', klar.ink, colors.soft);
          readable('${tint.name}: Text', klar.mutedInk, colors.soft);
          readable('${tint.name}: Kopf', HeroCard.softWhite, colors.hero);
        }
        readable('Kopf', HeroCard.softWhite, klar.hero);
        readable('Einnahme', klar.income, klar.surface);
        readable('Warnung', klar.onSoftWarn, klar.softWarn);
        readable('Warnknopf', klar.warn, klar.surface);
        readable('Weicher Knopf', klar.brand, klar.softBrand);
        readable('Knopf', klar.onBrand, klar.brand);
      });
    }
  }

  test('Kategorien behalten ihre Farbe', () {
    expect(CategoryLook.named('Supermarkt').tint, KlarTint.teal);
    // Eigene Unterkategorie: wie die Oberkategorie.
    expect(
      CategoryLook.named('Bäcker', parent: 'Lebensmittel & Drogerie').tint,
      KlarTint.teal,
    );
    // Eigene Kategorie: immer dieselbe Farbe, Initiale statt Symbol.
    final own = CategoryLook.named('Aquarium');
    expect(own.icon, isNull);
    expect(own.tint, CategoryLook.named('Aquarium').tint);
    expect(CategoryLook.named(null).tint, KlarTint.slate);
  });
}
