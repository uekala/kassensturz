import '../../core/networking/mobile_connection_controller.dart';

/// Was bis heute in einem Monat noch kommt, in der Form der Buchungen und wie sie
/// das Späteste zuerst: Verträge, Gehalt, Umbuchungen, Raten und Geplantes.
///
/// Leer für ein Kind und bei Filtern, zu denen der Server nichts Geplantes kennt.
List<Map<String, dynamic>> plannedTransactions(
  MobileConnectionController controller,
  DateTime now,
) {
  if (controller.isReadOnly ||
      controller.filterSearch.isNotEmpty ||
      controller.filterMonth != null ||
      controller.filterCategoryId != null ||
      (controller.canFilterParts && controller.viewPart != null)) {
    return const [];
  }
  final forecast = controller.overviewData?['forecast'];
  final upcoming = forecast is Map ? forecast['upcoming'] : null;
  if (upcoming is! List) return const [];
  final today = _iso(now);
  // Der 31. Januar plus ein Monat ist der letzte Februar, nicht der 3. März.
  final next = DateTime(now.year, now.month + 1, now.day);
  final until = _iso(
    next.day == now.day ? next : DateTime(now.year, now.month + 2, 0),
  );
  final account = controller.filterAccountId;
  final items = <Map<String, dynamic>>[];
  for (final entry in upcoming.whereType<Map>()) {
    final date = entry['date'];
    final cents = entry['amount_cents'];
    if (date is! String || cents is! int) continue;
    // Nach Mitternacht liegt der Stand von gestern noch im Speicher.
    if (date.compareTo(today) < 0 || date.compareTo(until) > 0) continue;
    if (account != null && entry['account_id'] != account) continue;
    if (controller.filterKind == 'in' && cents <= 0) continue;
    if (controller.filterKind == 'out' && cents >= 0) continue;
    items.add({
      'booking_date': date,
      'counterparty': entry['name'],
      'amount_cents': cents,
      'category': entry['category'],
      'account_name': entry['account_name'],
      'overdue': entry['overdue'],
      'account_id': entry['account_id'],
      'ref': entry['ref'],
    });
  }
  // Der Server sortiert nach Tag; umgekehrt steht morgen direkt über „Heute“.
  return items.reversed.toList();
}

String _iso(DateTime date) =>
    '${date.year.toString().padLeft(4, '0')}-'
    '${date.month.toString().padLeft(2, '0')}-'
    '${date.day.toString().padLeft(2, '0')}';
