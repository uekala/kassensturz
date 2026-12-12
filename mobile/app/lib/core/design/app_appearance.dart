import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:material_ui/material_ui.dart';

enum AppAccent {
  blue('Kobaltblau'),
  teal('Petrol'),
  violet('Violett');

  const AppAccent(this.label);
  final String label;
}

typedef Appearance = ({ThemeMode mode, AppAccent accent, bool accountList});

abstract final class AppAppearance {
  static const _storage = FlutterSecureStorage();
  static const _key = 'app_appearance';
  static final preferences = ValueNotifier<Appearance>((
    mode: ThemeMode.system,
    accent: AppAccent.blue,
    accountList: false,
  ));
  static Future<void> _pending = Future<void>.value();

  static Future<void> load() async {
    try {
      final saved = await _storage
          .read(key: _key)
          .timeout(const Duration(seconds: 3));
      final fields = saved?.split(':');
      if (fields == null || fields.length != 3) return;
      preferences.value = (
        mode:
            ThemeMode.values
                .where((mode) => mode.name == fields[0])
                .firstOrNull ??
            ThemeMode.system,
        accent:
            AppAccent.values
                .where((accent) => accent.name == fields[1])
                .firstOrNull ??
            AppAccent.blue,
        accountList: fields[2] == 'list',
      );
    } on Object {
      // Auf Geräten ohne verfügbaren Speicher bleibt die Systemdarstellung aktiv.
    }
  }

  static void set({ThemeMode? mode, AppAccent? accent, bool? accountList}) {
    final old = preferences.value;
    final next = (
      mode: mode ?? old.mode,
      accent: accent ?? old.accent,
      accountList: accountList ?? old.accountList,
    );
    preferences.value = next;
    _pending = _pending.then((_) async {
      try {
        await _storage.write(
          key: _key,
          value:
              '${next.mode.name}:${next.accent.name}:${next.accountList ? 'list' : 'tiles'}',
        );
      } on Object {
        // Die Auswahl gilt bis zum nächsten App-Start.
      }
    });
  }
}
