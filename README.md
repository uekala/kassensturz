# Kassensturz

**Dein Haushaltsbuch in Home Assistant: Bankabruf, Verträge, Budgets und Prognose, komplett lokal.**

Kassensturz holt die Umsätze deiner Konten per Open Banking, FinTS oder Datei, ordnet sie automatisch zu, erkennt
Verträge und Abos und rechnet aus, wie viel bis zum nächsten Gehalt wirklich frei ist. Depots, Sachwerte und Kredite
gehören mit ins Vermögen. Alles läuft auf deinem eigenen Gerät, ohne Cloudkonto, ohne Werbung und ohne
Vertragswechsel-Angebote. Dazu gibt es eine Handy-App für Android, die direkt mit deinem Server spricht.

![Kassensturz: Übersicht in der Weboberfläche und in der Handy-App](docs/screenshot.png)

## Auf einen Blick

| | |
|---|---|
| 💶 **Frei bis zum Gehalt** | Kontostand minus feste Abbuchungen bis zum nächsten Gehaltseingang, dazu Tagesbudget und Prognose. „Kann ich mir das leisten?“ prüft eine Ausgabe vorab. |
| 🏦 **Bankabruf** | Open Banking über Enable Banking (auch C24, N26 und Revolut), FinTS für Sparkassen, Volksbanken, ING, DKB, comdirect und viele mehr, dazu Datei-Import und Eingangsordner. |
| 📄 **Verträge mit Gedächtnis** | Erkennung über Gläubiger-ID und Mandat, Hinweis bei Preiserhöhungen mit Mehrkosten pro Jahr, Erinnerung vor der Kündigungsfrist, Kündigungsschreiben auf Knopfdruck. |
| 📊 **Budgets und Auswertung** | Monatsbudgets mit Plan-Strich und Vorschlägen aus deinen Ausgaben, wahlweise im Kalender- oder Gehaltsmonat. Verlauf über zwölf Monate, Monatsabschluss, Jahresrückblick und PDF-Berichte. |
| 🎯 **Planen** | Kontostand zwölf Monate voraus mit „Was wäre, wenn“, Schuldenplan, Sparziele, Rücklagen für Jahreskosten, Projekte mit Rahmen, geplante Ausgaben und erwartete Eingänge. |
| 🛍️ **Weniger ausgeben** | Die Shopping-Bremse meldet nach einem Kauf, was vom Budget übrig ist. Die Wunschliste fragt nach einer Bedenkzeit, ob du es noch willst. |
| 🧾 **Belege und Steuer** | Kassenbon fotografieren, passende Buchung finden und nach Artikeln aufteilen. Vorschläge für die Steuererklärung, Freistellungsaufträge und Garantien. |
| 📈 **Vermögen** | Konten nach Alltag, Rücklagen, Depots, Immobilien, Sachwerte und Kredite gegliedert. Depots mit Positionen per FinTS oder von Hand, Kurse für Wertpapiere und Krypto aus dem Netz. Fahrzeug und Immobilie mit Wertverlust oder -steigerung, Kredite mit Tilgungsplan, Ballonrate und Sondertilgung. |
| 👨‍👩‍👧 **Haushalt** | Für Paare und Familien: Konten gehören einer Person oder allen, jedes Handy sieht nur das Eigene und das Gemeinsame. Eigene Budgets und Ausgleich untereinander. |
| 🏠 **Home Assistant** | Sensoren für Kontostand, frei verfügbar, Prognose, Fixkosten, Budgets und Vermögen, Benachrichtigungen aufs Handy und ein Zahlungskalender. |
| 🔒 **Privatsphäre** | Daten bleiben auf deinem Gerät, Zugangsdaten verschlüsselt. PIN-Sperre für die Weboberfläche und ein Privatmodus, der alle Beträge verbirgt. |

![Handy-App: Übersicht, Planung mit Verlauf und Konten](docs/screenshots-mobil.png)

*Die Bilder zeigen erfundene Beispieldaten, keine echten Konten.*

## Installation in Home Assistant

1. In Home Assistant *Einstellungen → Apps → App Store* öffnen.
2. Oben rechts im Menü *Repositories* wählen und `https://github.com/uekala/kassensturz` hinzufügen.
3. **Kassensturz** installieren und starten. Beim ersten Mal wird die App auf dem Gerät gebaut, das dauert einige
   Minuten.
4. Über die Seitenleiste öffnen und ein Konto anbinden oder zuerst die Beispieldaten ausprobieren.

Ohne GitHub geht es auch lokal: den Ordner `kassensturz/` per Samba oder SSH nach `/addons/kassensturz` kopieren,
im App Store *Nach Updates suchen* und unter „Lokale Apps“ installieren.

Alles Weitere, vom Bankabruf über den Haushalt bis zu den Sensoren, steht in der [Anleitung](kassensturz/DOCS.md).

## Banken und Formate

- **Open Banking:** alle Banken, die Enable Banking anbindet, darunter C24, N26 und Revolut (ohne FinTS). Für eigene Konten kostenlos.
- **FinTS:** Sparkassen, Volks- und Raiffeisenbanken, ING, DKB, comdirect und alle weiteren Banken mit
  FinTS-PIN/TAN, auf Wunsch auch die Bestände eines Depots (etwa bei der ING). Nötig ist eine kostenlose Produkt-ID.
- **Datei-Import und Eingangsordner:** zusätzlich PayPal, American Express, Revolut, Klarna, Advanzia (auch als PDF)
  sowie CAMT.052/.053 und MT940.
- **Umstieg von Finanzguru:** Der Excel-Export bringt Historie und Kategorien mit.

**Welcher Weg für welche Bank?** Hat deine Bank FinTS, nimm FinTS. Hat sie keins, nimm Open Banking. Über
*Bank verbinden → FinTS* klappt eine Bank ohne FinTS nie, egal welche Zugangsdaten du einträgst.

| Bank | Weg | Was du brauchst |
|---|---|---|
| Sparkasse, Volksbank, ING, DKB, comdirect, 1822direkt | FinTS | Anmeldename und PIN aus dem Online-Banking, Produkt-ID, TAN-App |
| C24 Bank | Open Banking | Telefonnummer aus der C24-App und C24-PIN, Bestätigung in der C24-App; Konten vorher bei Enable Banking verknüpfen |
| N26, Revolut, PayPal | Open Banking | Zugangsdaten der Bank bzw. von PayPal, Freigabe in deren App |
| Klarna | Datei-Import | CSV; bei Enable Banking steht Klarna nur unter Schweden, die Anmeldung mit deutschem Klarna-Konto klappt dort nicht |
| Advanzia (gebührenfrei.de) | Datei-Import | PDF-Monatsabrechnung aus dem Portal; weder FinTS noch bei Enable Banking |

Open Banking braucht einmalig eine kostenlose App bei Enable Banking; die Schritte stehen in der
[Anleitung](kassensturz/DOCS.md#bankabruf-per-open-banking).

## Was anders ist als bei den bekannten Finanz-Apps

- **Lokal:** Die Daten bleiben auf deinem Home-Assistant-Gerät. Niemand außer dir sieht deine Umsätze.
- **Keine Doppelzählung:** PayPal-, Klarna- und Kreditkartenumsätze werden mit den Abbuchungen auf dem Girokonto
  verrechnet, Umbuchungen zwischen eigenen Konten erkannt.
- **Nachvollziehbare Kategorien:** Jede Zuordnung zeigt, woher sie kommt. Korrekturen werden auf Wunsch zur Regel,
  mit Vorschau, wie viele Buchungen sie betrifft. Buchungen lassen sich aufteilen.
- **Selbstkontrolle:** Kassensturz gleicht berechnete und gemeldete Kontostände ab und meldet Auffälligkeiten wie
  doppelte Abbuchungen oder ungewöhnlich hohe Beträge.
- **Offen:** Export aller Buchungen als CSV, Änderungsprotokoll mit wer, was, wann. Kein Datensilo.

## Handy-App

Die Flutter-App für Android verbindet sich per HTTPS direkt mit deinem Kassensturz, zum Beispiel über Tailscale.
Die wichtigste Zahl steht groß auf einer dunklen Karte, darunter folgen kurze Listen. Die App gibt es in Hell und Dunkel:

- **Übersicht:** frei verfügbar bis zum Gehalt mit Verlauf, darunter Knöpfe für Ausgabe, Kassenbon, Kontoauszug und
  „Leisten?“, Hinweise, die letzten Umsätze und alle weiteren Bereiche, etwa Auswertung, Wunschliste und Verträge.
- **Umsätze:** Suche und Schnellfilter wie *Diesen Monat* oder *Ausgaben* mit einem Tipp. Geplante Zahlungen stehen
  über den gebuchten und lassen sich ändern, verschieben oder einmal auslassen. Buchungen bearbeiten, aufteilen und
  mit Belegen versehen.
- **Planung:** Budgets, Verträge und Einkommen, jeweils mit dem Verlauf der letzten zwölf Monate. Dazu Sparziele,
  Jahreskosten und Projekte.
- **Konten:** Nettovermögen und eine Zeile je Gruppe mit Summe. Dahinter Depots mit Positionen und Kursen, Kredite mit
  Tilgungsplan und Sondertilgungsrechner.

![Handy-App: Umsätze mit geplanten Zahlungen, Auswertung und Tilgungsplan](docs/screenshots-vermoegen.png)

Benachrichtigungen zeigt die App auf Wunsch selbst, ohne Google-Dienst und ohne Home Assistant. Findet Kassensturz für
eine neue Buchung keine Kategorie, lässt sie sich direkt in der Mitteilung wählen.

Die App-Sperre nutzt Fingerabdruck, Gesicht oder die PIN des Handys, der Privatmodus verbirgt alle Beträge. Im
Heimnetz nimmt die App auf Wunsch eine interne Adresse und wechselt unterwegs selbst zur externen.

Signierte Android-Versionen erscheinen bei den [Releases](https://github.com/uekala/kassensturz/releases)
(Einträge „Kassensturz Mobile“, Tag `mobile-v…`); die App meldet neue Versionen selbst. Sie tragen immer denselben Schlüssel und lassen sich deshalb über eine installierte
Version aktualisieren. Gekoppelt wird per QR-Code unter *Einstellungen → Mobile Geräte*.

Hintergrund: [Mobile-Client](mobile/README.md), [API-Spezifikation](docs/architecture/0003-mobile-api-contract.md),
[Sicherheit der Mobile-API](docs/architecture/0002-mobile-api-security.md).

## Eigenständiger Betrieb

Neben dem Home-Assistant-Add-on gibt es eine Docker-Variante für Linux-Server, zum Beispiel Unraid. Sie bindet aus
Sicherheitsgründen nur an `127.0.0.1` und ist von anderen Geräten aus nur über einen HTTPS-Proxy auf demselben
Server erreichbar, mit Benutzername und Passwort. Die [Anleitung für den eigenständigen Betrieb](deploy/standalone/README.md)
beschreibt Installation, Zugriff, Datenablage und Backup. Für Unraid gibt es eine fertige
[Vorlage mit Anleitung](deploy/unraid/README.md) (Tailscale Serve, ein Container je Haushalt).

## Entwicklung

```bash
cd kassensturz/app
pip install -r requirements.txt
KASSENSTURZ_DEV=1 KASSENSTURZ_DATA=/tmp/kassensturz python -m kassensturz
# Oberfläche: http://localhost:8099
```

Tests:

```bash
pip install pytest httpx
pytest tests
# optional mit der Test-Bank aus dem Quellcode von python-fints:
FINTS_TESTS_DIR=/pfad/zu/python-fints/tests pytest tests/test_fints_mock.py

# Handy-App
cd mobile/app && flutter test
```

Die Bilder der Handy-App entstehen aus echten Antworten des Servers mit Beispieldaten:
`python3 tools/app_fixture.py mobile/app/tool/bilder/server.json`, dann in `mobile/app`
`flutter test tool/bilder/app_bilder.dart` (Ausgabe unter `build/app-bilder`).

Aufbau: FastAPI und SQLite im Backend (`kassensturz/app/kassensturz`), eine Weboberfläche aus ES-Modulen ohne
Build-Schritt in `static/`, die Handy-App in `mobile/app`. FinTS übernimmt
[python-fints](https://github.com/raphaelm/python-fints), Open Banking läuft über die API von Enable Banking.
Architekturentscheidungen stehen in [`docs/architecture`](docs/architecture).

## Lizenz

Der Code steht unter der [MIT-Lizenz](LICENSE). Die mitgelieferten Schriften Inter und Space Grotesk stehen unter der
SIL Open Font License.
