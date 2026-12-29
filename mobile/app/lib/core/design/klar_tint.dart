import 'package:material_ui/material_ui.dart';

/// Acht feste Farben, an denen man Bereiche, Kategorien und Kontogruppen
/// wiedererkennt. Sie hängen nicht an der Akzentfarbe. Orange fehlt mit Absicht:
/// Es bleibt dem vorbehalten, was Aufmerksamkeit braucht.
enum KlarTint {
  blue(0xFF1F4FE0, 0xFFE4EAFD, 0xFF9DB9FF, 0xFF1A274D),
  sky(0xFF0B6386, 0xFFDDF1FA, 0xFF86D3F2, 0xFF10313F),
  teal(0xFF0D665B, 0xFFDAF3EE, 0xFF7FDCCB, 0xFF12352F),
  green(0xFF1B6A33, 0xFFE0F4E4, 0xFF8EDDA1, 0xFF17351F),
  yellow(0xFF765200, 0xFFFFF1C7, 0xFFF2CE66, 0xFF38300F),
  pink(0xFFA82262, 0xFFFCE4EF, 0xFFFFA6CB, 0xFF43182C),
  violet(0xFF6236B5, 0xFFEFE7FC, 0xFFCDB2FF, 0xFF30214D),
  slate(0xFF46566A, 0xFFE9EDF2, 0xFFB8C5D4, 0xFF262E38);

  const KlarTint(this._strong, this._soft, this._darkStrong, this._darkSoft);

  final int _strong;
  final int _soft;
  final int _darkStrong;
  final int _darkSoft;

  /// Die Farben für eine Helligkeit.
  TintColors colors(Brightness brightness) => brightness == Brightness.dark
      ? TintColors(
          strong: Color(_darkStrong),
          onStrong: const Color(0xFF0B1220),
          soft: Color(_darkSoft),
          hero: Color(_strong),
        )
      : TintColors(
          strong: Color(_strong),
          onStrong: const Color(0xFFFFFFFF),
          soft: Color(_soft),
          hero: Color(_strong),
        );

  TintColors of(BuildContext context) => colors(Theme.of(context).brightness);
}

@immutable
class TintColors {
  const TintColors({
    required this.strong,
    required this.onStrong,
    required this.soft,
    required this.hero,
  });

  /// Symbole, Balken und Schrift auf [soft] oder auf der Seite.
  final Color strong;
  final Color onStrong;

  /// Fläche von Kacheln und Knöpfen.
  final Color soft;

  /// Kräftige Fläche der Kopfkarte, hell wie dunkel mit weißer Schrift.
  final Color hero;
}

/// Farbe und Symbol einer Kategorie.
@immutable
class CategoryLook {
  const CategoryLook(this.tint, [this.icon]);

  final KlarTint tint;

  /// Null bei einer eigenen Kategorie, die nichts Bekanntem zugeordnet ist.
  final IconData? icon;

  /// Kennt die eingebauten Kategorien am Namen. Eine eigene Unterkategorie sieht aus
  /// wie ihre Oberkategorie [parent]; alles andere bekommt eine Farbe, die am Namen
  /// hängt und deshalb immer dieselbe ist.
  factory CategoryLook.named(String? name, {String? parent}) {
    if (name == null || name.isEmpty) {
      return const CategoryLook(KlarTint.slate, Icons.help_outline_rounded);
    }
    final known = _known[name] ?? _known[parent];
    if (known != null) return known;
    // Nicht hashCode: Der darf sich zwischen App-Starts ändern.
    final sum = name.runes.fold<int>(7, (h, r) => (h * 31 + r) & 0xFFFFFF);
    return CategoryLook(KlarTint.values[sum % KlarTint.values.length]);
  }

  static const _known = <String, CategoryLook>{
    'Einnahmen': CategoryLook(KlarTint.green, Icons.payments_outlined),
    'Gehalt': CategoryLook(KlarTint.green, Icons.work_outline_rounded),
    'Erstattungen': CategoryLook(KlarTint.green, Icons.undo_rounded),
    'Sonstige Einnahmen': CategoryLook(KlarTint.green, Icons.add_card_rounded),
    'Wohnen': CategoryLook(KlarTint.sky, Icons.home_outlined),
    'Miete & Nebenkosten': CategoryLook(KlarTint.sky, Icons.key_rounded),
    'Strom & Gas': CategoryLook(KlarTint.sky, Icons.bolt_rounded),
    'Internet & Telefon': CategoryLook(KlarTint.sky, Icons.wifi_rounded),
    'Rundfunkbeitrag': CategoryLook(KlarTint.sky, Icons.radio_rounded),
    'Haushalt & Einrichtung': CategoryLook(KlarTint.sky, Icons.chair_outlined),
    'Lebensmittel & Drogerie': CategoryLook(
      KlarTint.teal,
      Icons.shopping_basket_outlined,
    ),
    'Supermarkt': CategoryLook(KlarTint.teal, Icons.shopping_cart_outlined),
    'Drogerie': CategoryLook(KlarTint.teal, Icons.soap_outlined),
    'Mobilität': CategoryLook(KlarTint.blue, Icons.commute_rounded),
    'Laden & Tanken': CategoryLook(KlarTint.blue, Icons.ev_station_outlined),
    'Auto': CategoryLook(KlarTint.blue, Icons.directions_car_outlined),
    'Bahn & ÖPNV': CategoryLook(KlarTint.blue, Icons.train_outlined),
    'Parken & Maut': CategoryLook(KlarTint.blue, Icons.local_parking_rounded),
    'Versicherungen': CategoryLook(KlarTint.slate, Icons.shield_outlined),
    'Abos & Medien': CategoryLook(
      KlarTint.violet,
      Icons.subscriptions_outlined,
    ),
    'Streaming & Musik': CategoryLook(
      KlarTint.violet,
      Icons.play_circle_outline_rounded,
    ),
    'Software & Cloud': CategoryLook(KlarTint.violet, Icons.cloud_outlined),
    'Zeitungen & Magazine': CategoryLook(
      KlarTint.violet,
      Icons.newspaper_rounded,
    ),
    'Shopping': CategoryLook(KlarTint.pink, Icons.shopping_bag_outlined),
    'Online-Shopping': CategoryLook(KlarTint.pink, Icons.inventory_2_outlined),
    'Versandkosten': CategoryLook(KlarTint.pink, Icons.local_shipping_outlined),
    'Kleidung & Schuhe': CategoryLook(KlarTint.pink, Icons.checkroom_rounded),
    'Elektronik': CategoryLook(KlarTint.pink, Icons.devices_rounded),
    'Freizeit': CategoryLook(KlarTint.yellow, Icons.celebration_outlined),
    'Restaurants & Lieferdienste': CategoryLook(
      KlarTint.yellow,
      Icons.restaurant_rounded,
    ),
    'Hobby & Sport': CategoryLook(KlarTint.yellow, Icons.sports_soccer_rounded),
    'Reisen': CategoryLook(KlarTint.yellow, Icons.luggage_outlined),
    'Gesundheit': CategoryLook(KlarTint.pink, Icons.medical_services_outlined),
    'Bildung': CategoryLook(KlarTint.violet, Icons.school_outlined),
    'Finanzen': CategoryLook(KlarTint.slate, Icons.account_balance_outlined),
    'Bargeld': CategoryLook(KlarTint.slate, Icons.payments_outlined),
    'Gebühren & Zinsen': CategoryLook(KlarTint.slate, Icons.percent_rounded),
    'Steuern': CategoryLook(KlarTint.slate, Icons.gavel_rounded),
    'Sparen & Investieren': CategoryLook(
      KlarTint.green,
      Icons.savings_outlined,
    ),
    'Kredite & Raten': CategoryLook(KlarTint.slate, Icons.event_repeat_rounded),
    'Spenden & Geschenke': CategoryLook(
      KlarTint.pink,
      Icons.card_giftcard_rounded,
    ),
    'Sonstiges': CategoryLook(KlarTint.slate, Icons.more_horiz_rounded),
    'Umbuchung': CategoryLook(KlarTint.slate, Icons.swap_horiz_rounded),
  };
}
