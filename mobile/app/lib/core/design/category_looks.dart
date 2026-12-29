import '../networking/mobile_connection_controller.dart';
import 'klar_tint.dart';

/// Farbe und Symbol einer Kategorie, wie der Server sie in einer Buchung nennt.
extension CategoryLooks on MobileConnectionController {
  CategoryLook lookOf(Object? category) => category is Map
      ? lookOfCategory(
          id: category['id'] is int ? category['id'] as int : null,
          name: category['name']?.toString(),
        )
      : CategoryLook.named(null);

  CategoryLook lookOfCategory({int? id, String? name}) {
    final own = categories.where((c) => c.id == id).firstOrNull;
    final parent = own?.parentId == null
        ? null
        : categories.where((c) => c.id == own!.parentId).firstOrNull;
    return CategoryLook.named(name ?? own?.name, parent: parent?.name);
  }
}
