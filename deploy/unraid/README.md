# Kassensturz auf Unraid (ohne Home Assistant)

Diese Variante nutzt dasselbe Image wie der [eigenständige Betrieb mit Docker](../standalone/README.md)
(`ghcr.io/uekala/kassensturz`, amd64 und arm64) und dieselbe Sicherheitsgrenze:

- Host-Netz, die Oberfläche lauscht nur auf `127.0.0.1:8099` des Unraid-Servers.
- Kein Port-Mapping, keine Freigabe am Router.
- Von anderen Geräten (Handy, Laptop) nur über **Tailscale Serve auf dem Unraid-Server** und mit Passwort.

Ein Container ist ein Haushalt. Für einen zweiten Haushalt eine zweite Kopie mit eigenem Namen, eigenem
Ordner und eigenem Port anlegen (siehe unten). Innerhalb eines Haushalts gibt es Personen: Konten gehören
einer Person oder allen, und jedes gekoppelte Handy sieht nur die Konten seiner Person und die gemeinsamen.

## 1. Ordner anlegen

Im Unraid-Terminal:

```bash
mkdir -p /mnt/user/appdata/kassensturz/data /mnt/user/appdata/kassensturz/imports
chown -R 99:100 /mnt/user/appdata/kassensturz
chmod 700 /mnt/user/appdata/kassensturz/data
```

Der Container läuft als `nobody:users` (99:100), schreibgeschützt und ohne Linux-Capabilities.

## 2. Vorlage einspielen

```bash
wget -O /boot/config/plugins/dockerMan/templates-user/my-kassensturz.xml \
  https://raw.githubusercontent.com/uekala/kassensturz/main/deploy/unraid/kassensturz.xml
```

Danach unter *Docker → Add Container → Template* `kassensturz` wählen. Ein langes **Passwort** eintragen und
anwenden. `KASSENSTURZ_HOST` (erweiterte Ansicht) bleibt `127.0.0.1`.

Für den Bankabruf per FinTS zusätzlich die **FinTS-Produkt-ID** eintragen. Jeder Betreiber registriert dafür
eine eigene ID, kostenlos bei der Deutschen Kreditwirtschaft
([Produktregistrierung auf fints.org](https://www.fints.org/de/hersteller/produktregistrierung)); die Zuteilung
kann bis zu zwei Wochen dauern. Das Feld ist maskiert, die ID gehört nicht in Screenshots oder Protokolle.
Wer nur Open Banking oder Kontoauszüge nutzt, lässt es leer. Prüfen, ob sie im Container ankommt:

```bash
docker exec kassensturz sh -c 'test -n "$KASSENSTURZ_FINTS_PRODUCT_ID" && echo gesetzt || echo fehlt'
```

## 3. Zugriff von anderen Geräten über Tailscale

1. Das Plugin *Tailscale* aus den Community Apps installieren und den Server anmelden.
2. Im Unraid-Terminal:

   ```bash
   tailscale serve --bg --https=8443 http://127.0.0.1:8099
   ```

   `8443` ist frei gewählt, damit eine vorhandene Freigabe der Unraid-Oberfläche auf 443 bleibt.
3. Im Browser `https://<server>.<tailnet>.ts.net:8443` öffnen und mit Benutzername (Standard `kassensturz`)
   und Passwort anmelden.

**Ohne Passwort funktioniert der Zugriff über Tailscale Serve nicht:** Kassensturz lehnt weitergeleitete
Anfragen dann mit „403“ ab, damit über den Proxy nichts offen steht.

Proxys in eigenen Containern im Bridge-Netz (Nginx Proxy Manager, SWAG, Traefik) werden nicht unterstützt:
Sie erreichen `127.0.0.1` des Servers nicht.

## 4. Handy-App koppeln

In `/mnt/user/appdata/kassensturz/data/options.json` die Adresse eintragen und den Container neu starten:

```json
{ "mobile_server_url": "https://<server>.<tailnet>.ts.net:8443" }
```

Danach in der Weboberfläche unter *Einstellungen → Mobile Geräte → Gerät koppeln* den Code erzeugen und in der App eingeben.
Die übrigen Einstellungen aus der Home-Assistant-App (`sync_time`, `notify_service`, …) stehen ebenfalls in
`options.json`, mit denselben Namen.

## Mehrere Haushalte

Pro Haushalt eine eigene Kopie der Vorlage mit anderem Container-Namen, eigenem Ordner
(`/mnt/user/appdata/kassensturz-<name>`), eigenem `KASSENSTURZ_PORT` (z. B. `8100`) und eigenem Passwort.
Tailscale Serve dann je Haushalt auf einem eigenen HTTPS-Port, z. B.
`tailscale serve --bg --https=8444 http://127.0.0.1:8100`. Die Daten bleiben vollständig getrennt.

## Sicherung und Aktualisierung

- Zweite Sicherung (empfohlen): In der Vorlage bei *Zweite Sicherung* einen Ordner auf einer anderen Platte oder in einer
  Freigabe wählen, die du ohnehin sicherst, und darunter ein Passwort setzen. Der Ordner gehört `99:100`. Fehlen die
  Felder in einer älteren Installation: *Add another Path* mit Container-Pfad `/sicherung` und *Add another Variable*
  mit `KASSENSTURZ_BACKUP_PASSWORD`. Mehr dazu in der [Anleitung](../../kassensturz/DOCS.md#zweite-sicherung).
- Alles von Hand sichern: Container stoppen, `/mnt/user/appdata/kassensturz` sichern (z. B. mit *Appdata Backup*).
  `data/secrets.key` zusätzlich getrennt aufbewahren, siehe [Daten und Importe](../standalone/README.md#daten-und-importe).
- Aktualisieren: Unraid zeigt neue Versionen von `latest` unter *Docker* an. Wer gezielt aktualisieren will,
  trägt statt `latest` eine Version wie `0.3.115` ein.
