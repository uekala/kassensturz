import 'dart:async';

import 'package:flutter/widgets.dart';

import 'app/kassensturz_app.dart';
import 'core/design/app_appearance.dart';
import 'core/networking/mobile_api_client.dart';
import 'core/networking/mobile_connection_controller.dart';
import 'core/networking/mobile_session_store.dart';
import 'core/privacy.dart';
import 'core/tile_usage.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  // Vor dem ersten Bild lesen, damit im Privatmodus keine Beträge aufblitzen.
  await Future.wait([PrivacyMode.load(), AppAppearance.load()]);
  // Die Reihenfolge der Kacheln darf nachkommen; sie hält den Start nicht auf.
  unawaited(TileUsage.load());
  // Die App führt keine Finanzdaten auf dem Gerät: Konten, Budgets und Umsätze
  // kommen nur vom gekoppelten Kassensturz-Server. Dateien von Versionen vor
  // 0.2.0 bleiben unberührt und werden nicht gelesen.
  runApp(
    KassensturzApp(
      mobileConnectionController: MobileConnectionController(
        apiClient: MobileApiClient(sessionStore: SecureMobileSessionStore()),
      ),
    ),
  );
}
