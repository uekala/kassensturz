import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Merkt sich, wie oft eine Kachel der Übersicht geöffnet wurde, damit die oft
/// genutzten vorn stehen. Bleibt nur auf diesem Handy.
class TileUsage {
  TileUsage._();

  static const _key = 'tile_usage';
  static const _storage = FlutterSecureStorage();

  /// Öffnungen je Kachel.
  static final ValueNotifier<Map<String, int>> counts = ValueNotifier(const {});

  /// Liest die gespeicherten Zahlen. Ein Speicher, der nicht antwortet, lässt die
  /// Reihenfolge, wie sie ist.
  static Future<void> load({Future<String?> Function()? read}) async {
    try {
      final value = await (read ?? () => _storage.read(key: _key))().timeout(
        const Duration(seconds: 3),
      );
      final decoded = value == null ? null : jsonDecode(value);
      counts.value = decoded is Map
          ? {
              for (final entry in decoded.entries)
                if (entry.key is String && entry.value is int)
                  entry.key as String: entry.value as int,
            }
          : const {};
    } on Object {
      counts.value = const {};
    }
  }

  /// Zählt eine Öffnung von [key].
  static Future<void> record(
    String key, {
    Future<void> Function(String value)? write,
  }) async {
    final next = {...counts.value, key: (counts.value[key] ?? 0) + 1};
    counts.value = next;
    try {
      await (write ?? (v) => _storage.write(key: _key, value: v))(
        jsonEncode(next),
      );
    } on Object {
      // Nicht gespeichert heißt nur: Nach dem Neustart zählt es von vorn.
    }
  }

  /// [keys] mit den oft geöffneten vorn; Gleichstand behält die Reihenfolge.
  static List<String> order(List<String> keys, Map<String, int> counts) {
    final indexed = [for (var i = 0; i < keys.length; i++) (i, keys[i])];
    indexed.sort((a, b) {
      final byUse = (counts[b.$2] ?? 0).compareTo(counts[a.$2] ?? 0);
      return byUse != 0 ? byUse : a.$1.compareTo(b.$1);
    });
    return [for (final (_, key) in indexed) key];
  }
}
