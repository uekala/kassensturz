import 'package:material_ui/material_ui.dart';

import '../networking/mobile_connection_controller.dart';

/// Das Symbol einer eingebauten Kategorie, erkannt am Namen. Eine eigene
/// Unterkategorie bekommt das ihrer Oberkategorie [parent]; null heißt: eine eigene
/// Kategorie, für die es kein passendes Symbol gibt.
IconData? categoryIcon(String? name, {String? parent}) {
  if (name == null || name.isEmpty) return Icons.help_outline_rounded;
  return _known[name] ?? _known[parent];
}

extension CategoryIcons on MobileConnectionController {
  /// Zu einer Kategorie, wie der Server sie an einer Buchung mitschickt.
  IconData? iconOf(Object? category) => category is Map
      ? iconOfCategory(
          id: category['id'] is int ? category['id'] as int : null,
          name: category['name']?.toString(),
        )
      : categoryIcon(null);

  IconData? iconOfCategory({int? id, String? name}) {
    final own = categories.where((c) => c.id == id).firstOrNull;
    final parent = categories.where((c) => c.id == own?.parentId).firstOrNull;
    return categoryIcon(name ?? own?.name, parent: parent?.name);
  }
}

const _known = <String, IconData>{
  'Einnahmen': Icons.payments_outlined,
  'Gehalt': Icons.work_outline_rounded,
  'Erstattungen': Icons.undo_rounded,
  'Sonstige Einnahmen': Icons.add_card_rounded,
  'Wohnen': Icons.home_outlined,
  'Miete & Nebenkosten': Icons.key_rounded,
  'Strom & Gas': Icons.bolt_rounded,
  'Internet & Telefon': Icons.wifi_rounded,
  'Rundfunkbeitrag': Icons.radio_rounded,
  'Haushalt & Einrichtung': Icons.chair_outlined,
  'Lebensmittel & Drogerie': Icons.shopping_basket_outlined,
  'Supermarkt': Icons.shopping_cart_outlined,
  'Drogerie': Icons.soap_outlined,
  'Mobilität': Icons.commute_rounded,
  'Laden & Tanken': Icons.ev_station_outlined,
  'Auto': Icons.directions_car_outlined,
  'Bahn & ÖPNV': Icons.train_outlined,
  'Parken & Maut': Icons.local_parking_rounded,
  'Versicherungen': Icons.shield_outlined,
  'Abos & Medien': Icons.subscriptions_outlined,
  'Streaming & Musik': Icons.play_circle_outline_rounded,
  'Software & Cloud': Icons.cloud_outlined,
  'Zeitungen & Magazine': Icons.newspaper_rounded,
  'Shopping': Icons.shopping_bag_outlined,
  'Online-Shopping': Icons.inventory_2_outlined,
  'Versandkosten': Icons.local_shipping_outlined,
  'Kleidung & Schuhe': Icons.checkroom_rounded,
  'Elektronik': Icons.devices_rounded,
  'Freizeit': Icons.celebration_outlined,
  'Restaurants & Lieferdienste': Icons.restaurant_rounded,
  'Hobby & Sport': Icons.sports_soccer_rounded,
  'Reisen': Icons.luggage_outlined,
  'Gesundheit': Icons.medical_services_outlined,
  'Bildung': Icons.school_outlined,
  'Finanzen': Icons.account_balance_outlined,
  'Bargeld': Icons.payments_outlined,
  'Gebühren & Zinsen': Icons.percent_rounded,
  'Steuern': Icons.gavel_rounded,
  'Sparen & Investieren': Icons.savings_outlined,
  'Kredite & Raten': Icons.event_repeat_rounded,
  'Spenden & Geschenke': Icons.card_giftcard_rounded,
  'Sonstiges': Icons.more_horiz_rounded,
  'Umbuchung': Icons.swap_horiz_rounded,
};
