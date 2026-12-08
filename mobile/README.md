# Kassensturz Mobile – Flutter für iOS und Android

**Beschlossen:** eine gemeinsame Flutter-Codebasis für iOS und Android.

Kassensturz Mobile wird gleichzeitig für beide Plattformen entwickelt. Oberfläche, API-Client, DTOs und Sitzungslogik werden gemeinsam in Dart umgesetzt; plattformspezifische Funktionen bleiben hinter Adaptern.

Die Architekturentscheidung ist in [ADR 0006 – Flutter Mobile Client](../docs/architecture/0006-flutter-mobile-client.md) festgehalten.

Die erste Serverplattform ist der vorhandene **Home Assistant Green**. Kassensturz läuft dort als bestehende Home-Assistant-App; ein separater Server wird zunächst nicht beschafft. Die Deployment-Entscheidung und die Sicherheitsgrenzen sind in [ADR 0007 – Home Assistant Green](../docs/architecture/0007-home-assistant-green-deployment.md) festgehalten.

## Produkt- und Vertrauensmodell

- Die App verbindet sich direkt mit genau einer vom Nutzer verwalteten Kassensturz-Installation.
- Remote-Zugriff ist über einen separaten Tailscale Service `svc:kassensturz` im eigenen Tailnet vorgesehen; Tailscale Funnel wird dafür nicht verwendet.
- Das optionale Host-Port-Mapping 8099/TCP bleibt standardmäßig deaktiviert. Der Zugang wird erst nach Verifikation des Tailscale-Proxy-Peers und dessen HTTPS-Headern freigeschaltet.
- Kein Kassensturz-Cloudkonto, kein Relay und kein zentraler Transaktionsspeicher.
- Die erste App-Version ist ein Companion-Client und kein eigener Bankconnector.
- FinTS-PINs, TANs, Bank-Sessions und Open-Banking-Private-Keys bleiben auf dem Server.
- Geräte-Credentials liegen auf iOS in der Keychain und auf Android in einer Keystore-geschützten Ablage.
- HTTPS und normale Zertifikatsprüfung sind zwingend. Es gibt keinen „unsichere Zertifikate ignorieren“-Schalter.
- Kein Finanzdaten-Offlinecache in Version 1; dafür ist zuerst eine eigene Datenschutz- und Verschlüsselungsentscheidung nötig.

## Status am 03.11.2026

- [x] Flutter als gemeinsamer Client für iOS und Android beschlossen.
- [x] Zielarchitektur, Sicherheitsgrenzen und erste UI-Funktionen dokumentiert.
- [x] Flutter-Dart-Projekt mit Demo-Oberfläche und Widget-Tests angelegt.
- [x] CI für Flutter-Formatierung, statische Analyse und Widget-Tests eingerichtet.
- [x] Reproduzierbares Erzeugen von Android- und iOS-Projektdateien ergänzt.
- [x] Serverseitiger, nicht authentifizierter Healthcheck mit HTTPS-Prüfung und API-Versionskontrolle.
- [x] Optionale HTTPS-Serveradresse in der Home-Assistant-App-Konfiguration für QR-Pairing; leerer Standardwert.
- [x] Verbindungstest aus dem Flutter-Einrichtungsformular vor dem Pairing.
- [x] Admin-Oberfläche zum Erzeugen einmaliger Pairing-Codes und Widerrufen gekoppelter Geräte.
- [x] Server-Endpunkte für Pairing, Refresh, Logout und lokale Geräteverwaltung.
- [x] Serverseitiger Pairing-/Token-Lifecycle mit Tests (Einmal-Secrets, Tokenrotation, Replay-Erkennung und Gerätewiderruf).
- [x] HTTPS-Sperre für reservierte Mobile-API-Pfade und Prüfung explizit vertrauenswürdiger Proxy-Header.
- [x] Netzwerk-Rate-Limits vor dem Route-Dispatch für Pairing, Refresh, Logout, Lesezugriffe und Geräteverwaltung.
- [x] Default-deny-Netzwerkgrenze; `trusted_proxies` und `mobile_client_networks` sind als HA-App-Optionen vorhanden und standardmäßig leer.
- [x] QR-Scanner für das versionsgebundene Kassensturz-Pairing-Format (iOS und Android).
- [x] Serverseitige QR-Erzeugung als lokales SVG; nur bei konfigurierter HTTPS-Adresse `mobile_server_url`.
- [x] Sichere Credential-Ablage und Tokenrotation über die Plattform-Speicher.
- [x] Demo-Oberflächen für Dashboard, Konten, Buchungen und Budgets mit klar gekennzeichneten Beispieldaten.
- [x] Manuelle lokale Kontenpflege mit verschlüsselter SQLite-Datenbank und Schlüsselablage im Betriebssystem.
- [x] Lokale Speicherung der Budgetlimits.
- [x] Allowlist-DTOs und geschützte Server-Endpunkte für Übersicht, Konten, Budgets und paginierte Buchungsliste.
- [x] Flutter-Anbindung an echte Serverdaten: Konten, Kategorien, Verträge, Umsätze anlegen/ändern/löschen (Server ab 0.3.0).
- [ ] Prüfung des neuen App-Stands durch die CI und auf einem Gerät.
- [ ] Integrationstests auf iOS und Android.
- [ ] Signierte Builds und Store-Veröffentlichungen.

**Aktueller Implementierungsstand:** Das Python-Backend stellt Mobile-Endpunkte für Pairing, Tokenrotation, Logout, lokale Geräteverwaltung, Geräteidentität, Übersicht und Buchungen bereit. Finanzdaten sind per Bearer-Token geschützt; Geräteverwaltung ist Ingress/Loopback vorbehalten. HTTPS, private Client-Netz-Allowlist und Netzwerk-Rate-Limits sind in der Middleware umgesetzt. Die Flutter-App ist noch nicht mit dem Server verbunden und nutzt für Dashboard/Buchungen weiterhin Beispieldaten. Die Kassensturz-Einstellungen können unter einem administrativen Home-Assistant-Ingress einen fünf Minuten gültigen Einmal-Code erzeugen und Geräte einzeln widerrufen. Der Add-on-Einstieg ist mit `panel_admin: true` auf Administratoren beschränkt; die Pairing-Routen verlangen zusätzlich die vom Supervisor gesetzte `X-Remote-User-Id`. Die Add-on-Optionen `trusted_proxies` und `mobile_client_networks` werden beim Start aus der HA-Konfiguration gelesen; Tailscale-Proxy-Adresse und `X-Forwarded-Proto` müssen vor einer Remote-Freigabe auf dem Green überprüft werden. Der aktuelle Rate-Limiter ist prozesslokal und setzt einen einzelnen App-Prozess voraus; gerätebezogene Limits und gemeinsamer Zustand für Mehrprozessbetrieb stehen noch aus. Die optionale Umgebungsvariable `KASSENSTURZ_MOBILE_CLIENT_NETWORKS` ist standardmäßig leer und öffnet weder einen Port noch registriert sie API-Routen. Die nativen Android-/iOS-Projektdateien werden per Bootstrap-Skript erzeugt und anschließend für einen lokalen Entwickler-Workspace eingecheckt. Die bestehenden Home-Assistant-Routen sind keine mobile Authentifizierung und dürfen nicht von der App verwendet werden.

## Geplante Projektstruktur

```text
mobile/
  README.md
  app/
    pubspec.yaml
    lib/
      main.dart
      app/
      core/
        config/
        networking/
        security/
        routing/
        design/
      features/
        server_connection/
        pairing/
        dashboard/
        accounts/
        transactions/
        budgets/
        contracts/
    test/
    integration_test/
    android/
    ios/
```

Der Dart-Quellcode und die Tests unter `mobile/app` sind bereits vorhanden. Die nativen `android/`- und `ios/`-Runner werden mit `tool/bootstrap-platforms.sh` aus dem Flutter-SDK generiert.

## Geplanter App-Umfang – erste Version

1. Serveradresse eingeben oder QR-Einrichtung starten.
2. Verbindung und Serverstatus anzeigen.
3. Pairing und Verwaltung des eigenen Geräts.
4. Dashboard und Kontenübersicht.
5. Buchungsliste mit Filtern und Pagination.
6. Budgets, Kategorien und Verträge.
7. Logout und klare Anzeige eines Gerätewiderrufs.

Die erste Version bleibt überwiegend lesend. Schreibende Funktionen werden erst ergänzt, wenn API-Berechtigungen und Sicherheitsprüfungen dafür freigegeben sind.

## Vorgesehene technische Bereiche

- `core/config`: Serveradresse und App-Konfiguration.
- `core/networking`: HTTPS-API-Client, DTOs, Fehlerbehandlung und Refresh-Single-Flight.
- `core/security`: Plattformadapter für Keychain und Android Keystore.
- `core/routing`: Navigation und geschützte App-Bereiche.
- `core/design`: gemeinsames Designsystem.
- `features/*`: fachliche Funktionen mit gemeinsamer Plattformlogik.

Die konkrete Auswahl und Versionierung von State-Management, Routing, HTTP-Client und QR-Paket erfolgt beim Bootstrap anhand der dann aktuellen Flutter-/Dart-Versionen. Das wird nicht vorab durch ungetestete Paketversionen festgeschrieben.

## API und Sicherheitsvorgaben

- Die App kommuniziert ausschließlich mit den versionierten Endpunkten unter `/api/v1`.
- Pairing-Secrets werden nie in URLs oder Query-Parametern übertragen.
- Access-Tokens kommen ausschließlich in den Authorization-Header.
- Refresh-Aufrufe laufen pro App-Instanz als Single-Flight.
- Nach Widerruf oder fehlgeschlagenem Refresh wird die lokale Sitzung gelöscht und erneutes Pairing verlangt.
- Credentials, Kontodaten und Verwendungszwecke dürfen nicht in Logs, Analytics oder Crash-Reports gelangen.

Die Spezifikation steht in:

- [Mobile API contract](../docs/architecture/0003-mobile-api-contract.md)
- [Mobile API security requirements](../docs/architecture/0002-mobile-api-security.md)
- [DTOs, Token-Lifecycle und Testmatrix](../docs/architecture/0004-mobile-api-dto-state-machine.md)

## Build- und Freigabereihenfolge

1. Mobile-API mit Pairing, Gerätewiderruf, Tokenrotation und Authentifizierung implementieren.
2. Sicherheits-Release-Gates und API-Tests bestehen lassen.
3. Flutter-Projekt für beide Plattformen bootstrappen und CI ergänzen.
4. UI-Grundgerüst und API-Mocks parallel entwickeln.
5. Den ersten echten End-to-End-Ablauf vom Pairing bis zum Dashboard integrieren.
6. Auf realen iOS- und Android-Geräten testen.
7. Signierte Builds und App-Store-/Google-Play-Veröffentlichung vorbereiten.

## Android-Updates und Signatur

Android installiert ein Update nur über eine vorhandene App, wenn beide mit demselben Schlüssel signiert sind und die Build-Nummer (`versionCode`) steigt. Die CI erzeugt die Android-Projektdateien bei jedem Lauf neu; ohne eigene Konfiguration signiert Flutter Release-Builds dann mit dem zufälligen Debug-Schlüssel des jeweiligen Runners. Deshalb ließ sich bisher keine neue APK über eine installierte Version installieren.

So ist es jetzt gelöst:

- **Release-APK nur auf Anforderung:** Workflow „Mobile Flutter“ → *Run workflow* → „Signierte Android-Release-APK bauen“. Ergebnis: Artefakt `kassensturz-android-release`.
- **Dauerhafter Upload-Schlüssel:** `tool/configure-android-signing.py` richtet nach `flutter create` die Release-Signatur ein. Der Schlüssel kommt aus GitHub-Actions-Secrets, Passwörter liest Gradle aus Umgebungsvariablen; nichts davon landet im Repository. Der Keystore wird nach dem Build vom Runner gelöscht.
- **Build-Nummer:** Laufnummer des Workflows + 1, steigt also bei jedem Build.
- **Prüfung:** `tool/verify-apk-signature.sh` bricht ab, wenn die APK mit einem Debug-Schlüssel signiert ist oder ein anderes Zertifikat trägt als in der Repository-Variable `ANDROID_SIGNING_CERT_SHA256` hinterlegt.
- **Debug-APKs** aus Pushes und Pull Requests bleiben Test-Builds. Sie lassen sich nicht als Update über eine Release-Version installieren.

### Einmalige Einrichtung und Prüfung (nur durch dich; Schlüssel nie ins Repo oder in einen Chat)

1. **Schlüssel und Secrets auf deinem Rechner anlegen** (Linux, macOS oder Git Bash/WSL unter Windows; braucht `keytool` aus einem JDK und ein angemeldetes `gh`):
   `bash mobile/app/tool/setup-android-signing.sh uekala/kassensturz`
   Das Skript fragt ein Passwort ab, erzeugt `kassensturz-upload.jks` (oder nutzt eine vorhandene Datei), setzt die vier Secrets und die Variable `ANDROID_SIGNING_CERT_SHA256`. Hat das Repo schon einen Schlüssel, bricht es ab, weil ein zweiter Schlüssel Updates verhindern würde.
2. **Sichern:** Keystore-Datei und Passwort (Passwortmanager plus Offline-Kopie). Ohne beides sind keine Updates mehr möglich.
3. **Erster signierter Build:** `gh workflow run "Mobile Flutter" --repo uekala/kassensturz --ref main -f android_release=true -f ios=false`. In der Zusammenfassung des Laufs muss der Abschnitt „Android-Signatur“ das Zertifikat und „Abgleich mit `ANDROID_SIGNING_CERT_SHA256`: ok“ zeigen.
4. APK laden (`gh run download <run-id> --repo uekala/kassensturz -n kassensturz-android-release`), die installierte Test-App einmal deinstallieren, dann `adb install app-release.apk`.
5. **Update-Test:** Workflow ein zweites Mal starten, neue APK laden, `adb install -r app-release.apk`. Erwartet: `Success`; `adb shell dumpsys package de.uekala.kassensturz.kassensturz_mobile | grep versionCode` zeigt die höhere Build-Nummer. Erst dann ist der Signatur-Fix bestätigt.

Hinweis: Kassensturz ist ein privates Repository. Solange GitHub Actions dort wegen der Abrechnung keine Jobs startet, sind Schritt 3 bis 5 nicht möglich.
