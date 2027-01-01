# Änderungen

## 0.3.219

- Doppelte Buchungen aus Open Banking: Hast du an einer davon eine Steuerart oder das Ende einer Garantie gesetzt, bleibt
  sie stehen. Bisher schützten nur Notiz, eigene Kategorie, Beleg, Aufteilung und Zuordnungen davor.
- Geänderter Buchungstag: Eine Buchung rutscht nicht mehr auf den Platz einer anderen, die knapp vor dem geprüften
  Zeitraum liegt.
- Kontostand: War eine Zahlung erst vorgemerkt und kommt dann mit einem späteren Buchungstag, zählt sie nicht mehr zweimal.
  Eine alte Abweichung im Selbsttest bringt die Rechnung auch nicht mehr durcheinander.
- Sparrate aus einem anderen Konto: War Kassensturz länger aus und zahlen mehrere Sparraten aus demselben Konto, fehlt
  beim Nachholen kein Termin mehr.

## 0.3.218

- Buchung öffnen und unter „Vertrag“ auf *Neuen Vertrag daraus machen* tippen: Das Formular ist ausgefüllt, darunter
  stehen die Buchungen, die dazugehören, jede mit Häkchen. Künftige Abbuchungen kommen von selbst dazu. Der Abschnitt
  „Vertrag“ erscheint jetzt auch, wenn es noch gar keinen Vertrag gibt.
- Mehrere Verträge beim selben Anbieter bleiben getrennt, auch bei fast gleichen Beträgen. Kassensturz unterscheidet sie an
  einer Nummer im Verwendungszweck, sonst am Betrag. Reicht beides nicht, zählen nur die angehakten Buchungen, und das
  steht im Formular.
- Ein Vertrag aus einer Buchung endet von selbst, wenn nichts mehr abgebucht wird, und läuft mit der nächsten Abbuchung
  weiter. Verträge von *Vertrag hinzufügen* laufen weiter, bis du sie beendest.
- Verträge mit Suchbegriff: Ihre Buchungen erscheinen nicht mehr zusätzlich als beendete Reihe unter „Nicht mehr
  abgebucht“. Passen mehrere Suchbegriffe, gilt der längste.
- Open Banking: Meldet die Bank eine Buchung später mit einem anderen Buchungstag, steht sie nicht mehr doppelt da. Schon
  vorhandene Doppelte entfernt der nächste Abruf, sofern niemand sie bearbeitet hat.
- Kontostand: Buchungen, die die Bank am Wochenende oder an Feiertagen schon mit dem nächsten Bankarbeitstag meldet, zählen
  nicht mehr zweimal.

## 0.3.217

- Sparrate aus einem anderen Konto: Beim Depot und beim VL-Vertrag lässt sich unter „Kommt aus“ ein Konto mit
  eingetragenem Wert wählen, etwa das Verrechnungskonto beim selben Broker. Am Termin wächst das Depot, und der Wert
  des anderen Kontos sinkt um die Sparrate. Bisher blieb er stehen, und das Vermögen stieg jeden Monat zu weit.

## 0.3.216

- Kinderhandys: Ist „Offene Budgets abziehen“ eingeschaltet, mindern die Budgets des Haushalts dort nicht mehr
  „Frei verfügbar“, und ihre Summe wird nicht mehr mitgeschickt.
- Budgets automatisch aufteilen: Der Festbetrag einer Unterkategorie zählt nicht mehr zusätzlich, wenn auch die
  Oberkategorie ein Budget hat oder bekommt. Es bleibt mehr zum Verteilen.

## 0.3.215

- Kinderhandys: Der Hinweis „Budgets höher als das Einkommen“ und Hinweise zu überschrittenen Budgets des Haushalts
  erscheinen dort nicht mehr. Bisher stand darin auch das Einkommen des Haushalts.
- Budgets speichern: Haben eine Oberkategorie und ihre Unterkategorie beide ein Budget, zählt das Geld auch bei der
  Obergrenze nur noch einmal. Bisher konnte „Höchstens … sind noch frei“ zu wenig nennen.

## 0.3.214

- Budgets: Haben eine Oberkategorie und ihre Unterkategorie beide ein Budget, zählt das Geld in der Summe nur noch
  einmal. Das betrifft den Hinweis „mehr als das Einkommen“ und in der Handy-App die schwarze Karte unter *Planung →
  Budgets* (ab App 0.3.141).

## 0.3.213

- Für die Handy-App: Der Server liefert auch für Verträge und Budgets die letzten zwölf Monate. Die App zeigt sie unter
  *Planung* als Verlauf (ab App 0.3.140). Bei den Verträgen zählt, was wirklich abgebucht wurde. Bei den Budgets zählen
  die Ausgaben in den Kategorien, die heute ein Budget haben.

## 0.3.212

- Für die Handy-App: Der Server liefert das Einkommen der letzten zwölf Monate. Die App zeigt es unter *Planung →
  Einkommen* als Verlauf (ab App 0.3.139). Beendete Einkommen und Nachzahlungen mit der Kategorie Gehalt zählen mit,
  ausgeblendete nicht.

## 0.3.211

- Übersicht: Ist der Alltag in der Prognose ausgeschaltet, steht unter *Frei verfügbar* nicht mehr „rund 0 € im Monat“,
  sondern was du laut Buchungen ausgibst. Hast du einen Betrag festgelegt, steht das auch so da.
- *Als Nächstes*: Was fällig, aber noch nicht gebucht ist, heißt jetzt „schon fällig, noch nicht gebucht“ statt „morgen,
  überfällig“.

## 0.3.210

- *Frei verfügbar* mit eingerechneten Budgets zieht feste Zahlungen nicht mehr doppelt ab. Hatte die Miete ein eigenes
  Budget, zählte sie einmal als Abbuchung und einmal als offenes Budget. Haben Ober- und Unterkategorie beide ein
  Budget, zählt jetzt nur das der Oberkategorie.

## 0.3.209

- *Frei verfügbar* zählt das nächste Hauptgehalt nicht mehr mit. War als erwarteter Tag der 30. oder 31. eingetragen und
  kam das Gehalt schon am letzten Bankarbeitstag davor, stand der Betrag um ein Gehalt zu hoch. Der Zeitraum endet jetzt
  immer am Tag vor dem nächsten Gehalt.

## 0.3.208

- Eine geplante Zahlung lässt sich in der App ändern, verschieben oder einmal ausfallen lassen (ab App 0.3.137). Das gilt
  auch für *Frei verfügbar*, den Zahlungskalender und die Rücklage für seltene Kosten. Kategorie und Konto eines
  Vertrags bleiben, wie du sie wählst, auch wenn die Buchungen etwas anderes nahelegen.
- Ausgeblendete Zahlungen bleiben ausgeblendet, auch wenn der Vertrag zwischendurch nicht mehr erkannt wurde.

## 0.3.207

- Für die Handy-App: Zu jeder kommenden Zahlung schickt der Server jetzt auch Konto und Kategorie mit. Die App zeigt
  damit geplante Umsätze in der Umsatzliste (ab App 0.3.136).

## 0.3.206

- Das Web trägt jetzt die Farben der App: Knöpfe und der gewählte Bereich sind schwarz, im Dunkelmodus weiß. Links,
  Linien und Balken sind grün statt blau, Warnungen bleiben orange. Bei der Akzentfarbe gibt es noch Grün und Violett;
  Kobaltblau und Petrol werden zu Grün.

## 0.3.205

- Neues Logo, passend zum Aussehen der App: schwarzer Grund, weißes K, der Pfeil nach oben in Grün. Es steht oben im
  Web, im Browser-Tab und im Add-on-Store. Auf Unraid gilt es für das Symbol des Containers.

## 0.3.204

- Immobilie im Ausland: Wähle im Konto die *Landeswährung*, etwa Türkische Lira. Unter dem Euro-Wert steht dann der
  umgerechnete Betrag mit dem Tag des Wechselkurses, im Web und in der App. Gespeichert und gerechnet wird weiter in
  Euro. Den Kurs holt Kassensturz alle sechs Stunden, hinaus geht nur das Währungskürzel.

## 0.3.203

- Zahlungen an DHL, Hermes und DPD landen von selbst unter „Versandkosten“. Es zählt nur der Empfänger: Ein Kauf mit
  „Versand mit DHL“ im Verwendungszweck bleibt, wo er ist. Nach dem Update ordnet Kassensturz auch frühere Zahlungen
  einmal neu zu; was du von Hand gesetzt hast und was gelernt ist, bleibt.

## 0.3.202

- Neue Kategorie „Versandkosten“ unter „Shopping“, wählbar im Web und in der App, auch beim Aufteilen einer Buchung.
  Hast du schon eine eigene mit diesem Namen, bleibt es bei der einen. Zugeordnet wird von Hand, vorhandene Buchungen
  ändern sich nicht.

## 0.3.201

- Python-Pakete aktualisiert (FastAPI, Starlette, python-multipart, pypdf, Pygments) und neuer Stand des
  Python-Grundabbilds.

## 0.3.200

- Protokoll: Die harmlosen Bankmeldungen 3060 und 3076 („keine starke Authentifizierung erforderlich“) stehen nicht mehr
  als Warnung darin. Alle anderen Rückmeldungen der Bank bleiben sichtbar.

## 0.3.199

- „Budget überschritten“ meldet sich je Gehaltsmonat einmal. Bisher zählte der Kalendermonat: Nach dem Gehalt am
  Monatsende blieb die Meldung für den neuen Zeitraum bis zum Ersten aus. Dasselbe gilt für eigene Budgets und für
  „Budgets höher als das Einkommen“.
- Jahresvorschau: Bei verknüpften Krediten zählt jede offene Rate. Bisher fehlte die letzte, wenn die Rate deutlich
  später im Monat abgeht als der Tag, an dem die Restschuld eingetragen ist. Beim Ballonkredit steht die Schlussrate
  jetzt an ihrem Fälligkeitstag.

## 0.3.198

- PayPal später bezahlen: Bei einem von Hand eingetragenen Kauf lassen sich Händler, Kaufdatum und Kaufpreis jetzt ändern.
- Läuft schon eine gleich hohe Monatsrate, die nicht zum Kaufdatum passt, fragt Kassensturz vor dem Speichern nach.
  Bisher zählte sie dann doppelt in der Prognose.
- Beim Kauf steht, wie viel Zinsen und Gebühren in den Raten stecken.
- App-Schnittstelle: `PATCH /api/v1/paypal-credit/{id}` nimmt auch `payee`, `bought_on` und `amount_cents`; die Übersicht
  liefert je Kauf `editable` und `extra_cents`.

## 0.3.197

- Shopping-Bremse: Nach einem Kauf meldet die App, was vom Budget übrig ist und für wie viele Tage. An ist das für
  *Shopping* mit Unterkategorien, sobald dort ein Budget steht. Jedes andere Budget lässt sich dazuschalten.
- Wunschliste auf der Budgetseite und in der App: einen Kauf aufschreiben statt ihn gleich zu machen. Nach der Bedenkzeit
  (7 Tage, wählbar) fragt Kassensturz nach. Was du nicht kaufst, zählt als „nicht ausgegeben“.
- App-Schnittstelle: `/api/v1/wishes`, `PUT /api/v1/budgets/{id}/brake`, neue Fähigkeiten `wishes` und
  `budgets.brake`. DB-Version 35.

## 0.3.196

- Kassenbon nach Artikeln aufteilen: Kassensturz liest vom Beleg einer Ausgabe die Artikel mit Preis, schlägt je Artikel
  eine Kategorie vor und teilt die Buchung danach auf. Die Wahl merkt es sich für den nächsten Bon. Alles läuft lokal.
- App-Schnittstelle: `/api/v1/transactions/{id}/receipt-items`, neue Fähigkeit `receipts.items`. DB-Version 34.

## 0.3.195

- Mitteilungen der App: Neue Buchungen ohne Kategorie kommen einzeln mit bis zu drei Kategorien zum Antippen, höchstens
  drei je Abruf. Die Wahl wird gemerkt wie jede andere und steht im Änderungsprotokoll.
- Der Schlüssel für die Mitteilungen darf dafür eine Frage mit einer der angebotenen Kategorien beantworten, sonst nichts.
- App-Schnittstelle: `choices` in `/api/v1/notices/new`, neu `POST /api/v1/notices/category`. DB-Version 33.

## 0.3.194

- Schuldenplan: Kredite, Dispo, Kreditkarten und PayPal-Raten gemeinsam planen. Kassensturz rechnet, welche Schuld zuerst
  weg sollte, wann du schuldenfrei bist und wie viel Zinsen ein zusätzlicher Betrag spart. Unter *Planung* und bei den
  Krediten unter *Konten*, in der App als Kachel.
- App-Schnittstelle: `/api/v1/debt-plan`, neue Fähigkeit `debt.plan`.

## 0.3.193

- Zwölf Monate voraus: Unter *Planung* und in der App zeigt Kassensturz den Kontostand der nächsten zwölf Monate mit
  Verträgen, Einkommen, Raten und Alltag. Endet ein Kredit in dieser Zeit, fällt die Rate danach weg.
- „Was wäre, wenn“: eine Anschaffung, eine neue monatliche Zahlung, einen geänderten oder beendeten Vertrag oder andere
  Ausgaben im Alltag ausprobieren und mit dem jetzigen Verlauf vergleichen. An deinen Daten ändert das nichts.
- App-Schnittstelle: `/api/v1/outlook`, neue Fähigkeit `outlook`.

## 0.3.192

- Vorabpauschale: Kassensturz schätzt, wie viel Steuer die Bank Anfang Januar auf deine Fonds und ETFs einzieht, und nimmt
  den Betrag in Prognose und Zahlungskalender auf. Freistellungsaufträge, Ausschüttungen und Käufe im Jahr zählen mit.
  Unter *Einstellungen → Vorabpauschale* und in der App unter *Steuer und Garantien*.
- Dafür fragt Kassensturz einmal in der Woche beim Kursdienst die Kurse des Jahres ab. Hinaus gehen nur Kürzel oder ISIN.
- App-Schnittstelle: `/api/v1/vorabpauschale`, neue Fähigkeit `vorabpauschale`.

## 0.3.191

- Neues Basis-Image mit Python 3.14.11 und aktuellen Debian-Paketen: schließt bekannte Lücken in OpenSSL, glibc und
  weiteren Systembibliotheken. An den Funktionen ändert sich nichts.

## 0.3.190

- Freigabe erneuern: Gibt die Bank dabei keine Konten frei, löscht Kassensturz die neue, leere Sitzung bei Enable Banking
  nicht mehr. Das Löschen konnte bei Banken mit nur einer Einwilligung je Person auch die bestehende Freigabe beenden.

## 0.3.189

- PayPal „Später bezahlen“: Unter *Konten* stehen offene Käufe, restliche Raten und die nächsten Abbuchungen. Die Käufe
  kommen aus dem Aktivitätsbericht von PayPal, die Zahlungen ordnet Kassensturz nach Betrag und Tag selbst zu.
- Prognose und Zahlungskalender kennen diese Abbuchungen jetzt. Bisher fehlten sie, weil Raten als Umbuchung gelten.
- Wer den Aktivitätsbericht schon importiert hat, importiert ihn noch einmal: Buchungen kommen nicht doppelt, die Käufe
  mit „Später bezahlen“ merkt sich Kassensturz erst ab dieser Version.
- App-Schnittstelle: `/api/v1/paypal-credit`, neue Fähigkeit `paypal.credit`. Neue Tabelle `paypal_credits`.

## 0.3.188

- Steuer: Kassensturz schlägt Ausgaben vor, die für die Steuererklärung zählen könnten, etwa Handwerker, Spenden,
  Versicherungen oder Kinderbetreuung. Übernommen wird nur, was du ankreuzt; was nie passt, schlägt es nicht mehr vor.
  Unter *Einstellungen → Steuer* und in der App unter *Steuer und Garantien*.
- Freistellungsaufträge: je Bank eintragen und sehen, wie viel von den 1.000 € (zusammen veranlagt 2.000 €) verteilt und
  durch gebuchte Zinsen und Dividenden verbraucht ist. Konten mit Erträgen ohne Auftrag stehen dabei.
- App-Schnittstelle: `/api/v1/tax/suggestions` und `/api/v1/exemption`. Neue Fähigkeiten `tax.suggestions`, `exemption`.

## 0.3.187

- Zweite Sicherung: Einmal am Tag schreibt Kassensturz Datenbank und Belege verschlüsselt in einen Ordner an einem anderen
  Ort. Einrichten über `backup_folder` und `backup_password`, in Docker und Unraid über den Ordner `/sicherung` und
  `KASSENSTURZ_BACKUP_PASSWORD`. Stand und „jetzt schreiben“ unter *Einstellungen → Zustand* und in der App unter *Daten*;
  klappt es länger nicht, erscheint ein Hinweis. Eine leere Installation übernimmt die Datei aus dem Eingangsordner.
- Bankabruf über Open Banking bis zu dreimal am Tag, ab der eingestellten Uhrzeit alle sechs Stunden (`syncs_per_day`). Neue
  Buchungen kommen so oft noch am selben Tag. FinTS bleibt bei einem Abruf am Tag.
- App-Schnittstelle: `external` in `GET /api/v1/health/details`, neu `POST /api/v1/health/external-backup`.

## 0.3.186

- Beendet die Bank eine Freigabe vorzeitig, sagt die Meldung das jetzt auch. Bisher riet sie dann, App-ID und Schlüssel zu
  prüfen, obwohl beide stimmen.

## 0.3.185

- Freigabe erneuern: Kassensturz löscht die alte Sitzung bei Enable Banking nicht mehr. Das Löschen widerruft auch die
  Einwilligung bei der Bank und kann bei Banken mit nur einer Einwilligung je Person die gerade erneuerte gleich wieder
  beenden. Das kann erklären, warum PayPal täglich eine neue Freigabe verlangt.
- Beendet die Bank eine Freigabe vor ihrem Ablaufdatum, stehen Fehlercode und eigentliches Ablaufdatum jetzt unter Konten
  und im Protokoll.

## 0.3.184

- Kategorie lange drücken: Sie gilt dann für alle Buchungen dieses Empfängers oder Absenders, alte wie künftige, unter
  *Zuordnen* und in jeder Buchung. Ähnliche Schreibweisen („Beispielmarkt Krefeld“, „VISA Beispielmarkt“) zählen mit,
  Einnahmen und Ausgaben bleiben getrennt. Ist ein Teil schon fest anders zugeordnet, von dir oder aus Finanzguru, fragt
  Kassensturz einmal nach. Überträge zwischen eigenen Konten und aufgeteilte Buchungen bleiben, wie sie sind.
- Mehr wird von selbst erkannt: rund 500 weitere Suchbegriffe für Händler, Versicherer, Krankenkassen und Anbieter, dazu alles, was auf
  „…versicherung“ endet. Uber Eats zählt jetzt zu Restaurants und nicht mehr zu Bahn & ÖPNV, die ADAC Versicherung zu
  Versicherungen. Der Bestand wird beim Start einmal neu zugeordnet; von Hand Gesetztes bleibt.
- Neue Schreibweisen eines Empfängers übernehmen die Kategorie, die du für ihn schon gewählt hast.
- App-Schnittstelle: `PUT /api/v1/transactions/{id}/payee-category`. Neue Fähigkeit `payee.category`.

## 0.3.183

- Neue Option `sensor_assets`: Ist `sensors` aus, schickt Kassensturz auf Wunsch nur noch die Sachwerte an Home Assistant.
  So läuft die Marktwert-Schätzung für Fahrzeuge und Immobilien weiter, ohne dass Kontostände, Budgets oder Schulden dort
  stehen.

## 0.3.182

- Benachrichtigungen kann die Handy-App jetzt selbst zeigen, ohne Home Assistant und ohne fremden Dienst. Sobald sie in der
  App eingeschaltet sind, schickt Home Assistant sie nicht mehr zusätzlich. Sensoren und Ereignisse bleiben. Jede Person
  bekommt nur, was sie sehen darf, auch bei Warnungen und Rückblicken.
- App-Schnittstelle: `PUT /api/v1/notices` und `GET /api/v1/notices/new` mit eigenem Schlüssel je Gerät, der nur
  Mitteilungen lesen darf. Neue Fähigkeit `notices`, nicht für Kinderhandys.

## 0.3.181

- Erfolge für die App: Monatsmedaille für gehaltene Budgets, zwölf Abzeichen, ein Glückwunsch zum erreichten Sparziel und
  eine freiwillige Wochen-Challenge. Alles gilt je Person, rechnet nur mit dem, was sie sieht, und lässt sich ausschalten.
  Verdientes bleibt, auch wenn ein Budget später geändert wird; Verpasstes meldet Kassensturz nicht.
- App-Schnittstelle: `GET` und `PUT /api/v1/rewards`, `POST …/seen`, `POST` und `DELETE …/challenge`. Neue Fähigkeit
  `rewards`, nicht für Kinderhandys.

## 0.3.180

- Eigene Kategorien verschieben und löschen, im Web unter Einstellungen → Kategorien & Regeln und in der App. Beim
  Verschieben behalten die Buchungen ihre Kategorie, Auswertung und Budgets zählen sie bei der neuen Oberkategorie. Beim
  Löschen gehen Buchungen, Regeln und Verträge an die Oberkategorie oder „Sonstiges“.
- App-Schnittstelle: `custom` in `GET /api/v1/categories`, `parent_id` in `PATCH /api/v1/categories/{id}`, neu
  `DELETE /api/v1/categories/{id}`. Neue Fähigkeit `categories.manage`.

## 0.3.179

- Kurse abrufen, wo auch die Banken abgerufen werden: Unter „Konten“ und in der Übersicht steht neben dem Bankabruf ein
  Knopf „Kurse abrufen“ für alle Positionen mit Kurs aus dem Netz, mit dem Zeitpunkt des letzten Abrufs. Bisher ging das
  nur in den Positionen eines Depots.
- App-Schnittstelle: Feld `prices` (`count`, `prices_at`) in `GET /api/v1/sync`.

## 0.3.178

- Dispo mit eigenem Blatt: Beim Girokonto öffnet der Knopf „Dispo“ Rahmen und Zinssatz. Bisher standen beide weit unten
  im Kontoformular.
- Der Dispo-Rahmen kommt vom Bankabruf, wenn deine Bank ihn mitliefert, per Open Banking (Abfrage höchstens alle 7 Tage)
  und per FinTS. Ein von Hand eingetragener Rahmen bleibt immer stehen; leerst du ihn, gilt wieder der Wert der Bank.
- Dispozins suchen: „Zinssatz suchen“ schlägt Sätze von der Website deiner Bank vor, jeweils mit Fundstelle und Zitat.
  Gesucht wird nur nach dem Banknamen, gespeichert wird erst mit „Speichern“.
- Behoben: Bei der Suche nach Anbietern fehlte der Textauszug zu den Treffern.

## 0.3.177

- Verträge von Hand zuordnen: In jeder Buchung lässt sich unter „Vertrag“ ein anderer Vertrag wählen, auch einer, der
  bisher von einem anderen Konto abgebucht wurde oder den Kassensturz nicht als denselben erkannt hat. Auf Wunsch gilt
  das auch für alle ähnlichen und künftigen Buchungen des Empfängers. Aus zwei erkannten Verträgen wird so wieder einer,
  mit durchgehendem Verlauf, und die Prognose erwartet die nächste Zahlung vom richtigen Konto.
- Eine Nachzahlung mit deutlich anderem Betrag gehört nach dem Zuordnen zum Vertrag, ändert aber weder den erwarteten
  Betrag noch den nächsten Termin. Jede Zuordnung lässt sich wieder aufheben.

## 0.3.176

- Bankarbeitstage: Der 3. Oktober (Tag der Deutschen Einheit) gilt als bankfreier Tag, wie die übrigen
  bundeseinheitlichen Feiertage. Ein fester Zahltag am 27. oder 28. bleibt nur dann „Monatsende“, wenn er der
  letzte Bankarbeitstag ist (Test ergänzt, passt zum Gehaltsmonat aus 0.3.175).

## 0.3.175

- Gehaltsmonat mit Hauptgehalt und Zahltag ab dem 15.: Der Monat beginnt mit dem Gehalt im Vormonat
  (z. B. 28.11. eröffnet Dezember). Zuvor startete er erst am Zahltag im Label-Monat – „Diesen Monat“ in der
  App zeigte dann keine Buchungen, „Letzten Monat“ die aktuellen.

## 0.3.174

- Budgets: Nach erkanntem Hauptgehaltseingang wird die gewählte Strategie automatisch erneut angewandt –
  Festbeträge (Fixkosten) bleiben, der Rest wird wie bei „Automatisch aufteilen“ mit behaltenen Festbeträgen
  neu verteilt. Ohne gespeicherte Strategie oder ohne Hauptgehalts-Regel ändert sich nichts.

## 0.3.173

- Budget-Vorschläge bleiben unter dem freien Rest bis zum Einkommen – auch wenn das Gehalt auf einem privaten
  Konto liegt und die Vorschläge nur gemeinsame Ausgaben auswerten. Jeder Vorschlag und „Alle übernehmen“
  passen zum Deckel beim Speichern („Höchstens … sind noch frei“); Senkungen werden zuerst übernommen.

## 0.3.172

- Automatisch aufteilen mit „Festbeträge behalten“: Die restlichen Prozent-Anteile werden so gekürzt, dass
  Festbeträge plus Anteile das Monatseinkommen nicht mehr überziehen (Rundung der Festbeträge in Basispunkte).
  Liegen die Festbeträge allein schon über dem Einkommen, weist die Vorschau darauf hin und Web/App lösen den
  Haken „Festbeträge behalten“, damit Übernehmen die Überplanung behebt.

## 0.3.171

- Gehalt zum Monatsende: Ein fester Zahltag am 27. oder 28. gilt nicht mehr als Monatsende, nur Buchungen am
  letzten Bankarbeitstag. Christi Himmelfahrt und Pfingstmontag zählen als bankfreie Tage (wie Karfreitag und
  Ostermontag), damit der letzte Bankarbeitstag in solchen Monaten stimmt.

## 0.3.170

- PayPal: Ein Händlerkauf mit „Pay later“ / Ratentext im Verwendungszweck zählt wieder als Ausgabe. Raten an
  PayPal Europe bleiben Umbuchung (Empfänger PayPal Europe oder Ratenwort im Empfängernamen) – die Ratenwörter
  greifen nicht mehr in Verwendungszweck/Buchungstext.

## 0.3.169

- Texte nennen nicht mehr Home Assistant als Ort der Verwaltung, sondern die Weboberfläche bzw. den
  Kassensturz-Server (Kassensturz läuft auch eigenständig, etwa auf Unraid). Die Hinweise zur
  Home-Assistant-Anbindung (Sensoren, Kalender) bleiben.

## 0.3.168

- Budgetvorschläge bleiben im Einkommen: Erst die Senkungen, dann die Erhöhungen nach Größe; was nicht mehr ganz
  passt, wird auf den freien Rest gekürzt („capped“) oder fällt weg. Wer alle übernimmt, liegt nie über dem
  Einkommen. Ohne Einkommensregel wie bisher.
- Automatisch aufteilen: Schalter „Festbeträge behalten“. Aus, werden auch Budgets mit festem Betrag neu als
  Anteil aufgeteilt (`keep_fixed: false`, auch in der Mobile-API); feste Beträge an Unterkategorien werden dabei
  entfernt. So lässt sich eine Überplanung mit einem Schritt beheben.

## 0.3.167

- Prozent-Budgets können nicht mehr verplanen, als reinkommt: Ein Anteil wird nur gespeichert, wenn er zusammen
  mit den übrigen Anteilen und den Festbeträgen (gemessen am Einkommen der Budgets) höchstens 100 % ergibt. Sonst
  sagt die Meldung, wie viel Prozent noch frei sind. Gilt in Web und App.
- Automatisch aufteilen: Brauchen Festbeträge mehr als den Anteil ihrer Gruppe, geht das von „Wünsche“, dann
  „Sparen“ ab. Zusammen bleibt die Aufteilung immer bei höchstens 100 %.
- Hinweis „Budgets höher als das Einkommen“, wenn die Budgets zusammen mehr ergeben als das Einkommen (etwa durch
  Festbeträge): in der Übersicht, auf der Budget-Seite und in der App (`budget_plan` in der Übersicht).

## 0.3.166

- Mobile-API: `budget_income_mode` („stabil“ oder „periode“) unter `/api/v1/settings` lesen und ändern.

## 0.3.165

- Budgets nach regelmäßigem Einkommen (neu, Standard): Prozent-Budgets, die automatische Aufteilung und der
  Sparplan rechnen mit dem festen Betrag der Einkommensregel, ohne festen Betrag mit dem üblichen Eingang (Median)
  der letzten sechs Perioden. Weihnachtsgeld oder eine Prämie werfen die Budgets so nicht um. Abschaltbar unter
  Einstellungen → Einkommen; dann zählt wie bisher, was in der Periode eingegangen ist (`budget_income_mode`).
- Notgroschen: drei typische Monatsausgaben (Median der letzten drei 30-Tage-Abschnitte), höchstens drei
  regelmäßige Monatseinkommen. Ein teurer Monat treibt das Ziel nicht mehr in die Höhe.
- Automatisch aufteilen: Kategorien mit festem Betrag bleiben unverändert. Ihr Betrag zählt zum Anteil ihrer
  Gruppe, verteilt wird nur der Rest. Die Vorschau zeigt sie als „fest“; ein Hinweis erscheint, wenn die
  Festbeträge mehr brauchen als der Gruppenanteil.
- Budgetvorschläge lassen Kategorien mit Anteil am Einkommen aus und schlagen dort keine hohen Festbeträge mehr vor.
- Home Assistant: Der Sensor „Einkommen Periode“ hat die Attribute `grundlage` und `eingegangen`.

## 0.3.164

- Hinweiskästen ohne Symbol (z. B. „Kontostand passt nicht zu den Buchungen“ in der Kontoansicht, Einstellungen,
  Schutz, Kreditrechner, Budget-Prüfung) nutzen wieder die volle Breite statt eines Worts pro Zeile.

## 0.3.163

- Budgets automatisch aufteilen: Strategie „Ausgewogen“ (50/30/20), „Sparfokus“ (50/15/35), „Genießer“
  (50/40/10) oder eigene Anteile für Bedarf, Wünsche und Sparen. Innerhalb einer Gruppe richtet sich der Anteil
  nach den Ausgaben der letzten drei Monate; Sparen bekommt seinen Anteil als Ziel. Erst ein Vorschlag mit
  Hinweisen (etwa wenn der Bedarf mehr braucht als vorgesehen), dann „Übernehmen“ setzt die Prozent-Budgets.
  Die Gruppe einer Kategorie lässt sich ändern (`budget_group`). Datenbank Version 26.
- Plan und Ist: Mit gewählter Strategie zeigt „Budgets“ je Gruppe den geplanten und den tatsächlichen Anteil am
  Einkommen der Periode, dazu den Spar-Anteil: Er füllt die Sparziele der Reihe nach (mit Datum die nötige
  Monatsrate, ohne Datum bis zum Ziel), der Rest steht als „Investieren“ da. „Notgroschen anlegen“ legt ein
  Sparziel über drei durchschnittliche Monatsausgaben an erster Stelle an. Sparziele haben dafür eine
  Reihenfolge (`priority`). Datenbank Version 27.
- Mobile-API: `GET/POST /api/v1/budget-strategy` (Vorlagen, Vorschlag, Übernehmen, Plan und Ist, Sparplan), Fähigkeit `budgets.strategy`.
- Einkommensregeln (`/api/salary-rules`): Konto, Auftraggeber oder IBAN, Stichwort im Verwendungszweck
  und ein Mindestbetrag erkennen einen Geldeingang; ein erwarteter Betrag gilt, wenn im Zeitraum nichts kam.
  Mehrere Einkommen sind möglich, höchstens eine Regel ist das Hauptgehalt. Ohne Regel bleibt alles wie bisher.
- Hat das Hauptgehalt einen erwarteten Tag, beginnt der Gehaltsmonat mit seinem Eingang (bis fünf Tage davor oder
  danach); kommt bis fünf Tage danach nichts, am erwarteten Tag. Im Kalendermonat bleibt die Regel außen vor, in der
  Automatik gilt mit Hauptgehalt immer der Gehaltsmonat.
- Kategorie-Budget als Anteil am Einkommen der Periode (`budget_bp`, Basispunkte 0 bis 10000). Ist er gesetzt,
  gilt er statt des Festbetrags; Einkommen ist die Summe aller aktiven Einkommensregeln (mit erwartetem Betrag als
  Rückfall). Ohne Einkommensregel ist das Prozent-Budget 0. Personen-Budgets bleiben Festbeträge.
- Mit Hauptgehalt rechnet die Prognose bis zum Ende des Gehaltsmonats (Tag vor dem nächsten Eingang) statt bis
  zum nächsten Vertragstermin binnen 40 Tagen. Neue Einstellung `forecast_reserve_budgets` (Standard aus): offene
  Restbudgets werden vom frei Verfügbaren und vom Tagesbudget abgezogen. Neue Felder `forecast_end`,
  `forecast_basis`, `budgets_reserved_cents`.
- Sensoren: „frei verfügbar“ nennt Prognoseende, Grundlage und reservierte Budgets. Neuer Sensor „Einkommen
  Periode“ mit der Summe der aktiven Einkommensregeln (ohne Regel gibt es ihn nicht). Budget-Sensoren nennen Art,
  Anteil am Einkommen und einen Hinweis, wenn ein Prozent-Budget ohne Einkommensregel 0 ist. `/api/overview`
  liefert dazu `income_period`.
- Einstellungen → Du & Haushalt: neuer Abschnitt „Einkommen“ zum Anlegen, Bearbeiten und Entfernen der
  Einkommensregeln, dazu der Schalter „Offene Budgets vom frei Verfügbaren abziehen“.
- Budgets: Beim Festlegen wählst du „Festbetrag“ oder „Anteil am Einkommen“ (Prozent). Die Zeile zeigt dann
  „30 % von 2.500 €“, mit „(geschätzt)“, solange das Einkommen nur der erwartete Betrag ist. Die Übersicht führt
  reservierte offene Budgets in der Rechnung zu „frei verfügbar“ auf.
- Mobile-API: `PUT /api/v1/budgets/{id}` nimmt alternativ `share_bp` (Anteil am Einkommen, Hundertstel Prozent);
  ein Festbetrag ersetzt einen Anteil. Budgets in der Übersicht tragen `basis`, `share_bp`, `income_cents`,
  `estimated` und `hint`, die Prognose `forecast_end`, `forecast_basis` und `budgets_reserved_cents`.
- Zuordnen: Kassensturz ordnet mehr Buchungen ohne Zutun zu.
  - Das Wörterbuch erkennt Wortteile in zusammengesetzten Namen: „Adlerapotheke“, „Stadtbäckerei“, „Autowerkstatt“,
    „Friseursalon“, „Physiopraxis“, „Grillhaus“, „Optik“ und ähnliche. Bisher kannte es nur ganze Wörter.
  - Geld von einem Händler, bei dem du sonst einkaufst (eine Retoure ohne das Wort „Erstattung“), kommt in die
    Kategorie des Händlers und mindert dort die Ausgaben. Nicht bei Verkaufsplattformen (Kleinanzeigen, Vinted, eBay)
    und nicht bei Kredit, Sparen, Zinsen, Miete, Steuern, Auto, Spenden und Bargeld.
  - Ein sehr sicherer Vorschlag wird gleich übernommen: wenn ein Wort im Namen bei mindestens vier Empfängern
    vorkommt und du alle in dieselbe Kategorie gelegt hast.
  - „Kartenzahlung“, „VISA“, „Lastschrift“ und ähnliche Wörter vor dem Händler zählen beim Lernen nicht mehr. Wer
    eine Kartenzahlung zuordnet, meint diesen Händler, nicht alle Kartenzahlungen. Schon Gelerntes wird einmal
    entsprechend umgeschrieben.
  - Neu in Web und App: „Alle Vorschläge übernehmen“ in „Zuordnen“. Jede Übernahme wird gemerkt wie eine eigene Wahl.
  - Von Hand Zugeordnetes bleibt, wie es ist. Der Bestand wird einmal neu zugeordnet (Regel-Fassung 10).
- App 0.3.105: Knopf „Alle Vorschläge übernehmen“ in „Zuordnen“.

## 0.3.162

- Verträge am 29., 30. oder 31.: Prognose und Kalender zählen monatliche und längere Termine immer vom selben Tag
  aus. Eine Zahlung am 31. liegt nach dem Februar wieder am 31. (31.01. → 28.02. → 31.03.) und rutscht nicht mehr
  dauerhaft auf den 28. Gehalt zum Monatsende folgt weiter dem letzten Bankarbeitstag.

## 0.3.161

- Abgleich mit Finanzguru: Weicht der Kontostand am Vergleichstag ab, stimmt aber am letzten Tag des Exports, gilt
  das nicht mehr als Problem. Bei PayPal über Open Banking fehlen die Gegenbuchungen der Karte zu Käufen; rückwärts
  gerechnet liegt der Stand davor um diese Beträge daneben, obwohl nichts fehlt. Web und App (0.3.103) sagen das.

## 0.3.160

- PayPal-Aktivitätsbericht: Zahlungen in fremder Währung (etwa USD bei GitHub oder Shops aus China) kommen mit dem
  Eurobetrag aus der zugehörigen Währungsumrechnung, statt als „Fremdwährung“ übersprungen zu werden.

## 0.3.159

- PayPal-Aktivitätsbericht (CSV von paypal.com): Die Zeilen, die einen Kauf nur finanzieren (Abbuchung vom
  Bankkonto, Kreditkarte, PayPal-Käuferkredit „Später bezahlen“, Währungsumrechnung), zählen als Umbuchung und nicht
  mehr als Einnahme oder Ausgabe. Auf einem PayPal-Konto, das selbst abruft, trägt der Bericht nur nach, was der Abruf
  nicht liefert (vor allem Käufe mit „Später bezahlen“ und ihre Erstattungen); Finanzierungszeilen fallen dort weg,
  und eine Buchung gilt schon als vorhanden, wenn der Abruf denselben Betrag bis zu zwei Tage daneben hat.
  Bestehende Buchungen werden einmal neu zugeordnet (Regeln Version 9).

## 0.3.158

- Abgleich mit Finanzguru: Fehlen Buchungen, die die Bank nicht liefert (etwa PayPal-Käufe mit „Später bezahlen“,
  von denen Open Banking nur die Raten bringt), lassen sie sich je Konto mit einem Knopf aus Finanzguru übernehmen.
  Übernommen wird genau, was der Abgleich als fehlend zeigt, mit Kategorie und Notiz aus Finanzguru. Web und App
  (0.3.102).

## 0.3.157

- Abgleich mit Finanzguru: Weicht der Kontostand um genau eine Buchung ab, die Kassensturz bis zu 35 Tage nach dem
  Stichtag bucht und Finanzguru schon davor (oder umgekehrt), ist das ein Datumsversatz, keine Lücke. Beispiel: die
  Sollzinsen der Advanzia-Karte (107,29 €). Web und App (0.3.101) nennen die Buchung.

## 0.3.156

- Abgleich mit Finanzguru: Steht eine Buchung in Finanzguru doppelt (gleicher Tag, Betrag und Empfänger) und hat
  Kassensturz sie einmal, fehlt nichts.
- Abgleich mit Finanzguru, PayPal: Geld von Personen zeigt Finanzguru vor der PayPal-Gebühr, Kassensturz danach
  (etwa 423 € gegen 412,12 €). Das gilt jetzt als dieselbe Buchung, eine Gebührenzeile in Finanzguru ebenso.
- Abgleich mit Finanzguru, PayPal: Raten und „Später bezahlen“ bucht Finanzguru als Gutschrift, Kassensturz als
  Zahlung an „PayPal (Europe)“. Gleicher Betrag mit anderem Vorzeichen zählt jetzt als vorhanden.
- Handy-App 0.3.100 zeigt diese Fälle im Abgleich.

## 0.3.155

- Handy-App 0.3.99: Den Export aus Finanzguru übernimmst und gleichst du jetzt auch in der App ab, wie in der
  Weboberfläche (Konten und Kategorien zuordnen, „Nur abgleichen“, übernehmen). Weil der Export alle Konten enthält,
  geht das nur mit einem Handy, das alle Konten sieht. Neue Fähigkeit `import.finanzguru`.

## 0.3.154

- Abgleich mit Finanzguru: Buchungen, die Kassensturz einst aus dem Finanzguru-Export übernommen hat, zählen jetzt als
  vorhanden. Bisher meldete der Abgleich sie als fehlend, etwa ältere PayPal-Käufe.
- Abgleich mit Finanzguru, PayPal: Finanzguru führt zu jedem Kauf, den das Bankkonto bezahlt, eine Gutschrift in gleicher
  Höhe. PayPal liefert Kassensturz nur den Kauf. Diese Gutschriften gelten nicht mehr als fehlend; der Abgleich nennt
  ihre Zahl.

## 0.3.153

- Abgleich mit Finanzguru: Eine Kreditkarte, die Finanzguru nur „Master-Card“ oder „Visa“ nennt (ohne IBAN), wird
  jetzt der Kreditkarte in Kassensturz zugeordnet, wenn es dort genau eine gibt.
- Abgleich mit Finanzguru: Der Kontostand wird am Ende des verglichenen Zeitraums verglichen. Buchungen der letzten
  zwei Tage, die Finanzguru schon hat und die Bank Kassensturz noch nicht geliefert hat, führen nicht mehr zu einer
  Abweichung.

## 0.3.152

- Prognose: Den Alltag (Einkäufe, Tanken, Freizeit ohne Verträge) kannst du jetzt selbst festlegen oder ganz
  ausschalten, im Web und in der App unter „Alltag in der Prognose“. Ein fester Betrag ersetzt die Automatik für alle
  Konten; „Alltag aus“ heißt, die Prognose rechnet nur mit Einkommen, Verträgen und Geplantem. „Wieder automatisch“
  stellt den Durchschnitt aus den Buchungen zurück.

## 0.3.151

- Bankabruf: Ein FinTS-Zugang ohne PIN und ohne Konten zu einer Bank, die schon über Open Banking läuft (etwa ein
  liegengebliebener DKB-Versuch), gilt als doppelt. Er steht mit Hinweis in der Liste, macht den Stand aber nicht mehr
  zu „Noch nicht alle Banken abgerufen“ und löst keine Abruf-Hinweise aus.
- Zugänge, die noch nie liefen und keine Konten haben, zählen nicht mehr für die Frage, ob alle Banken abgerufen sind.
- Heißen zwei Zugänge gleich, nennt die App den Weg dazu, z. B. „DKB (Open Banking)“ und „DKB (FinTS)“.

## 0.3.150

- Advanzia: Der Umsatzexport aus dem Portal (PDF mit „Exported date range“ und den Spalten Date, Counterparty,
  Description, Category, Amount) lässt sich importieren, auch vom Handy. Vorher kam „Datei nicht lesbar“, weil
  Kassensturz als PDF nur die Monatsabrechnung kannte. Einkäufe zählen negativ, Einzahlungen und Erstattungen positiv.
- Ausgleich der Kreditkarte: Ein Betrag, der auf den Cent genau vom Girokonto abgeht und binnen vier Tagen auf der
  Karte ankommt, ist eine Umbuchung an die Karte, egal welcher Name auf beiden Seiten steht. Auf der Karte gilt
  „Einzahlung“ bzw. „payment“ als Ausgleich.

## 0.3.149

- Überträge zwischen eigenen Konten werden auch ohne Gegen-IBAN erkannt: Steht auf einem anderen eigenen Konto
  binnen vier Tagen derselbe Betrag mit anderem Vorzeichen und demselben Namen, sind beide Buchungen Umbuchungen.
  Vorher zählte etwa ein Übertrag vom CSV-Konto (1822) auf ein Open-Banking-Konto als Ausgabe unter „Kredite & Raten“,
  wenn für den eigenen Namen dort etwas gelernt war. Fehlt der Name auf einer Seite, gilt das erst ab 500 €.
- Kommt die Gegenbuchung erst mit einem späteren Import, wird die erste Hälfte nachträglich mit umgestellt.
- Eine Zahlung an den eigenen Namen in genau der Höhe der letzten Kreditkartenabrechnung (bis 45 Tage danach) gilt
  als Ausgleich der Karte, auch ohne „Advanzia“ im Text. Die Einkäufe zählen schon auf der Karte.
- Der Bestand wird einmal neu zugeordnet; von Hand gesetzte Kategorien bleiben.

## 0.3.148

- „Kontostand wird knapp“ sagt jetzt, wie viel davon eine Kreditkarte in Raten ausmacht, die ganz mitzählt, und
  was ohne sie bliebe. Liegt es nur an ihr, ist es eine Warnung statt „kritisch“.
- App: Unbekannte Aktionen an einem Hinweis erscheinen nicht mehr als Knopf mit dem rohen Namen (etwa „forecast“
  in Apps vor 0.3.86).
- App 0.3.95.

## 0.3.147

- App wie Web, Schritt 4: Konten und Import, in der App unter „Mehr → Verwaltung → Konten & Import“.
  - Konto löschen (mit allen Buchungen, nach ausdrücklicher Rückfrage) und ausgeblendete Konten wieder einblenden
    (`DELETE /api/v1/accounts/{id}`, `/api/v1/accounts/hidden`, `…/show`, Fähigkeit `accounts.delete`). Konten einer
    anderen Person lassen sich nicht löschen.
  - Eingangsordner: Dateien ansehen, jetzt prüfen, eine wartende Datei einem Konto zuordnen und importieren oder sie
    löschen (`/api/v1/inbox`, Fähigkeit `inbox`). Den Pfad auf dem Server bekommt das Handy nicht.
  - Dateien mit eigener Spaltenzuordnung importieren, wie „Spaltenzuordnung prüfen“ im Web; der normale Import bietet
    das bei unbekanntem Format direkt an (`/api/v1/import/analyze`, `…/remap`, `…/commit`, Fähigkeit `import.mapping`).
  - Neue Bank über Open Banking verbinden und Verbindungen trennen (`/api/v1/banks`, `…/connect`, Fähigkeit
    `banks.connect`). Abgerufen wird erst beim nächsten regulären Abruf.
- Bewusst weiter nur im Web: Open-Banking-Schlüssel einrichten, FinTS-Zugänge mit Bank-PIN und der einmalige Umstieg
  von Finanzguru (große Zuordnungstabelle für Konten und Kategorien).
- App 0.3.94.

## 0.3.146

- App wie Web, Schritt 3: Verträge.
  - Im Vertrag „Vertragsdaten und Kündigungen“: Name, Kundennummer, Kündigungsfrist, Vertragsende, E-Mail und
    Anschrift des Anbieters, Notizen und „gekündigt zum“ ändern (`GET/PUT /api/v1/contracts/{key}/details`).
  - Kündigungsvorgänge wie im Web: „E-Mail öffnen“ im Kündigungsschreiben vermerkt den Vorgang und öffnet die
    Mail-App; danach Versand bestätigen, Anbieterbestätigung eintragen oder den Vorgang abbrechen – jeder Schritt mit
    ausdrücklicher Bestätigung (`/api/v1/contracts/{key}/cancellations…`). Offene Kündigungen stehen über der
    Vertragsliste (`/api/v1/cancellations/pending`).
  - Anbieter recherchieren, Seite sicher prüfen, Quellen ungeprüft speichern und selbst geprüfte Kontaktangaben
    übernehmen; ein schon eingetragener anderer Kontakt wird nie überschrieben.
  - Ausgeblendete Zahlungen ansehen und wieder einblenden (`/api/v1/contracts/hidden`).
  - Neue Fähigkeit `contracts.manage`; ein Kinderhandy bekommt sie nicht.
- App 0.3.93.

## 0.3.145

- App wie Web, Schritt 2: Übersicht, Umsätze und Projekte.
  - Alltag in der Prognose: neue Kachel „Alltag“ mit Monaten, Kategorien und Empfängern; Empfänger herausnehmen und
    wieder mitzählen (`/api/v1/forecast/everyday`, Fähigkeit `everyday`).
  - Hinweis zu einer Kreditkarte in Raten: „Aus der Prognose nehmen“ (Konto-Feld `in_forecast`) oder „So lassen“
    (`/api/v1/hints/dismiss`, Fähigkeit `hints`).
  - Geplante Ausgaben ändern (`PATCH /api/v1/planned/{id}`); Geplantes und Erwartetes mit der passenden Buchung
    abhaken (`{"tx_id"}`, die Übersicht liefert dazu `candidates`; Fähigkeit `plans.edit`).
  - Buchung: „Automatisch zuordnen“ löst eine von Hand gewählte Kategorie (`POST /api/v1/transactions/{id}/reset`,
    Feld `category_locked` in der Liste), „Regel daraus“ schlägt einen Suchbegriff vor (`…/suggest-rule`).
  - Projekte ändern, abschließen, wieder öffnen, löschen und alle Treffer einer Suche zuordnen
    (`DELETE /api/v1/projects/{id}`, `POST …/assign`, Fähigkeit `projects.manage`).
  - Offene Ladevorgänge einer Abbuchung zuordnen (`/api/v1/charging/unlinked`, `…/suggestions`, `…/link`).
- App 0.3.92.

## 0.3.144

- App wie Web, Schritt 1: Was bisher nur in den Einstellungen der Weboberfläche ging, geht jetzt auch in der App
  unter „Mehr → Verwaltung“: Angaben für Kündigungen, Sicherheitspuffer, Rücklage und „Monat rechnen nach“
  (`/api/v1/settings`), Personen des Haushalts anlegen, ändern, entfernen und ihre eigenen Budgets
  (`/api/v1/persons`), ähnliche Empfänger mit Schwelle, Gruppen, Trennen und Wieder-Zusammenfassen
  (`/api/v1/payees/groups`), Zahlungskalender (`/api/v1/calendar`), gekoppelte Geräte ansehen und andere abmelden
  (`/api/v1/devices`), alle sichtbaren Buchungen als CSV (`/api/v1/export.csv`), Zustand, Sicherung prüfen und
  Wiederherstellung proben (`/api/v1/health/...`). Eingetragene Ausgleichszahlungen lassen sich im Haushalt wieder
  entfernen. Neue Fähigkeiten `settings`, `persons`, `calendar`, `devices`, `export`, `health.check`; ein Kinderhandy
  bekommt keine davon.
- Bewusst nur im Web: Bank-PIN und Bankzugänge, PIN-Sperre und Privatmodus des Webs, ein neues Handy koppeln und einer
  Person zuordnen, die komplette Sicherung und die Datenbank herunterladen, Beispieldaten.
- App 0.3.91: Verwaltung mit Kacheln für diese Bereiche.

## 0.3.143

- Alltagsausgaben je Kategorie: Für jede Kategorie zählt der mittlere Monat (Median) der letzten sechs vollen Monate
  statt des mittleren von drei Gesamtmonaten. Was nur in einem Monat anfällt, etwa eine Jahresversicherung, hebt die
  Rate nicht mehr; was fast jeden Monat anfällt, zählt mit seinem üblichen Betrag. Die Kategorien in der
  Aufschlüsselung ergeben zusammen die Rate; ein Satz (`everyday.explain`) erklärt die Rechnung. Neu: `daily_cents`,
  `months` je Kategorie.
- Mögliche Jahresbeiträge: Zahlungen, die in sechs Monaten nur einmal kamen und nach Versicherung, Abo, Gebühr oder
  Steuer aussehen (`everyday.rare`), lassen sich in der Prognose eines Girokontos mit einem Klick als jährlicher
  Vertrag anlegen. Dann stehen sie an ihrem Tag in der Prognose.
- Konten, die du von Hand auffüllst (fast nur Überträge von eigenen Konten, kein Einkommen, kein regelmäßiger
  Übertrag), rechnen in der Prognose je Konto ohne Alltagsrate, nur mit den festen Zahlungen (`topup`). Ein eigener
  Betrag beim Konto geht vor. Die Gesamtprognose bleibt unverändert.
- Behoben: Die Prognose eines Girokontos im Web zeigte seit 0.3.142 „undefined“ statt des Erklärsatzes.
- App 0.3.90: Hinweis für von Hand aufgefüllte Konten, Erklärsatz, Jahresbeiträge mit „Als Vertrag“.

## 0.3.142

- Alltagsausgaben nachvollziehbar: Kategorien und Empfänger unter „Alltagsausgaben“ (Prognose je Konto und Übersicht)
  stammen jetzt aus genau dem Monat, mit dem die Prognose rechnet (dem mittleren der letzten drei vollen Monate, auf
  30 Tage gerechnet), und ergeben zusammen die Rate. Bisher war es der Schnitt aller drei Monate, sodass ein teurer
  Monat, der gar nicht zählt, die Tabelle aufblähte. Ein Satz (`everyday.explain`) sagt, welcher Monat zählt und
  welche nicht.
- App 0.3.89: zeigt diesen Satz in der Prognose eines Girokontos.

## 0.3.141

- Regelmäßige Umbuchungen zwischen eigenen Konten selbst pflegen (Web: Konten → „Umbuchungen“; App: Prognose eines
  Girokontos → „Regelmäßige Umbuchungen“): eigene anlegen (von, an, Betrag, Tag, Rhythmus), erkannte bestätigen oder
  ausschließen und wieder zählen lassen. Eine eigene Regel ersetzt die erkannte Reihe zwischen denselben Konten, damit
  nichts doppelt zählt; ausgeschlossene Reihen fallen aus der Prognose je Konto und aus der Gesamtprognose.
- Schnittstelle: `GET/POST /api/transfers`, `POST /api/transfers/exclude`, `PATCH/DELETE /api/transfers/{id}` und
  dieselben Wege unter `/api/v1/transfers`. Neue Fähigkeit `transfers`. Erkannte Umbuchungen tragen jetzt auch das
  Zielkonto (`target_id`).
- App 0.3.88: Seite „Umbuchungen“.

## 0.3.140

- Alltagsausgaben aufgeteilt: Käufe in „Sparen & Investieren“ und Raten in „Kredite & Raten“, die kein erkannter
  Vertrag sind, stehen als „Sparen und Raten“ getrennt vom Alltag (Prognose: `saving_daily_cents`, Aufschlüsselung
  je Konto: `daily_everyday_cents`, `daily_saving_cents`). Sie fließen trotzdem ab und zählen weiter in der Prognose;
  die Summe bleibt gleich.
- Ausgaben je Monat von Hand je Girokonto (`everyday_override_cents`, Web und App): ersetzt die Rate aus den
  Buchungen in der Prognose dieses Kontos und in der Gesamtprognose. 0 heißt keine Ausgaben, etwa für ein
  Verrechnungskonto, das du von Hand auffüllst; leer heißt wieder automatisch.
- App 0.3.87: Feld „Ausgaben im Monat“ beim Girokonto, Aufteilung in der Prognose-Seite.

## 0.3.139

- Prognose je Girokonto zum Nachrechnen: Ein Klick auf einen Dispo-Hinweis (Web: Übersicht; App: „Aufschlüsselung“)
  oder auf „Prognose“ beim Girokonto zeigt Kontostand, erwartete Einnahmen, feste Zahlungen, Umbuchungen herein und
  hinaus, die Alltagsausgaben pro Tag mit ihrer Grundlage (Monate, Kategorien) und den Verlauf bis zum nächsten Gehalt
  mit den Zahlungen je Tag. Dort lässt sich die Warnung für das Konto auch abschalten.
- Schnittstelle: `GET /api/accounts/{id}/forecast` und `GET /api/v1/accounts/{id}/forecast` mit allen
  Bestandteilen (`income_cents`, `fixed_out_cents`, `transfers_in_cents`, `transfers_out_cents`, `daily_rate_cents`,
  `everyday`, `items`, `days`). Neue Fähigkeit `accounts.forecast`; Dispo-Hinweise bieten die Aktion `forecast`.
- App 0.3.86: Seite „Prognose“ für Girokonten, erreichbar über den Hinweis und über das Konto.

## 0.3.138

- Dispo-Warnungen nach der Prognose rechnen nur noch bis zum nächsten Gehalt (mindestens eine Woche) statt 45 Tage
  und haben zwei Stufen: „Überziehung droht“ (Warnung), wenn ein Dispo-Rahmen eingetragen ist oder schon die festen
  Zahlungen das Konto ins Minus ziehen; „rechnerisch knapp“ (nur Hinweis), wenn erst die üblichen Alltagsausgaben des
  Kontos es ins Minus ziehen. Das passierte bisher bei jedem Konto, das von Hand aufgefüllt wird, etwa einem
  Verrechnungskonto beim Broker, weil die Prognose nur regelmäßige Eingänge kennt.
- Je Girokonto lassen sich die Warnungen nach der Prognose abschalten (Web und App, Feld `forecast_warn`). Ein Minus
  heute meldet Kassensturz trotzdem; ohne Rahmen heißt der Hinweis „ist im Minus“.
- Wird ein Konto zum Spar- oder Tagesgeldkonto, zählt es nicht mehr zur Prognose, außer du stellst es ausdrücklich
  anders ein. Bisher blieb der Haken bei einer Umstellung von Hand stehen.
- Enable Banking: Das „Extra-Konto“ (ING) wird als Tagesgeld erkannt, auch wenn die Bank es als Girokonto meldet.
- Text der Hinweise: kein doppelter Punkt mehr nach dem Datum.
- App 0.3.85: Schalter „Warnen, wenn es ins Minus rutscht“ beim Girokonto.

## 0.3.137

- Ähnliche Empfänger werden zusammengefasst: „REWE Markt GmbH 1234“ und „REWE MARKT GMBH Duisburg“ zählen als ein
  Empfänger. Zusammengefasst wird, wenn ein Name der Anfang des anderen ist (Wort für Wort), wenn nur Leerzeichen
  fehlen oder wenn sich genau ein langes Wort um einen Tippfehler unterscheidet (Standard: 90 % ähnlich).
  Namen, bei denen erst das zweite Wort zählt („Stadt Duisburg“ und „Stadt Krefeld“, „Sparkasse …“, „Finanzamt …“),
  und Zahlungsdienste wie PayPal oder SumUp werden nie über das erste Wort zusammengefasst.
- Gilt für die Empfänger-Seite der App, „An wen am meisten“ in der Übersicht, „Woher kommt das Mehr“ in der
  Auswertung und das Erkennen großer Einzelausgaben. Verträge, Einkommen und Gelerntes bleiben beim genauen Namen.
- Falsch zusammengefasst? Unter Einstellungen → Kategorien & Regeln → „Ähnliche Empfänger“ und auf der
  Empfänger-Seite der App lässt sich jede Schreibweise trennen und wieder zusammenfassen. Die Schwelle ist dort
  einstellbar (aus, 85, 90, 95 %).
- App 0.3.84: Empfänger-Seite zeigt, welche Schreibweisen zusammengefasst sind, mit „Trennen“ und „Wieder
  zusammenfassen“ (Fähigkeit `payee.group`).

## 0.3.136

- Trade Republic: Der Transaktionsexport aus der Trade-Republic-App (CSV) wird erkannt, beim Hochladen im Web, in der
  Handy-App und im Eingangsordner. Kontobuchungen kommen mit Gegenseite, Verwendungszweck, Gebühr und Steuer aufs
  Konto „Trade Republic“. Käufe, Verkäufe, Sparpläne und Saveback ergeben die Positionen im Depot „Trade Republic“
  (Stückzahl und Einstand je Wertpapier, Kurse wie gewohnt aus dem Netz). Überlappende Exporte zählen nichts doppelt.
  Neue Tabelle `depot_trades` (Datenbank 22). Positionen aus dem Export stehen mit „aus dem Export“ in der Liste.
- App 0.3.83: Positionen aus dem Export heißen „aus dem Export“, und „Kurse jetzt holen“ gilt auch für sie.

## 0.3.135

- FinTS-Depots: Der Depotbestand kam nie an. Im Protokoll stand „Depotbestand nicht abgerufen: 'NoneType' object is
  not subscriptable“. Ursache: Depots stehen ohne BIC in der Kontenliste, python-fints braucht daraus aber das
  Länderkennzeichen für die Depotanfrage. Kassensturz nimmt jetzt den BIC der Bank von den anderen Konten des Zugangs
  (sonst das Land aus IBAN oder Bankkennung).
- Fehler beim Depotabruf nennen im Protokoll und in der Meldung jetzt Bankzugang und Depot (Depotnummer nur mit den
  letzten vier Stellen) und sagen, ob die Bank abgelehnt hat oder ein Fehler im Programm vorliegt.

## 0.3.134

- Zuordnen: Wer bei einer Einnahme „Sonstige Einnahmen“ (oder bei einer Ausgabe „Sonstiges“) selbst wählt, hat
  die Buchung zugeordnet. Bisher tauchte sie danach wieder in „Zuordnen“ auf, als wäre die Wahl nicht übernommen
  worden. Das gilt im Web und in der App.
- App 0.3.82: gleiche Versionsnummer zum Add-on, das Zuordnen kommt vom Server.

## 0.3.133

- Web: Hauptgehalt wählen. Bei mehreren Einkommen lässt sich unter Verträge festlegen, welches den Gehaltsmonat
  bestimmt; bisher ging das nur in der App.
- Web: Abschnitt „Kredite“ in den Konten mit Restschuld, Monatsraten und schuldenfrei-Datum. Im Kredit lässt sich
  die Rate mit dem Empfänger einer Buchung verknüpfen; Kassensturz schlägt Empfänger mit passendem Betrag zuerst vor.
- Web: Mehrere Buchungen auf einmal einer Kategorie oder einem Projekt zuordnen („Mehrere auswählen“ in Umsätze).
- Web: Kassenbon lesen (Umsätze → „Kassenbon lesen“). Wie in der App: Betrag, Datum und Geschäft erkennen, an eine
  passende Buchung hängen oder als Barzahlung auf ein Konto ohne Bankabruf buchen, mit dem Bon als Beleg.
- Umbuchungen: Ein Teil einer aufgeteilten Buchung, die als Umbuchung markiert ist, zählt jetzt auch im Kassenbuch
  als Umbuchung.
- Mehrere Personen: Die Liste „Gelernt“ in der App zeigt nur Empfänger aus Konten, die die Person selbst sieht.
  Namen aus privaten Konten anderer erscheinen dort nicht mehr.
- Tests: Rauchtests der Weboberfläche im echten Browser und ein Bankabruf gegen eine nachgebaute FinTS-Bank (TAN,
  App-Freigabe, TAN-Verfahren und -Medium, Depot, Abruf im Hintergrund).
- App 0.3.81: klarere Begriffe („Buchung speichern“, „Von den Budgets noch übrig“), Einstellungen mit Zahnrad, der
  Punkt an den Einstellungen erscheint nur noch offline.

## 0.3.132

- Dispokredit: Beim Girokonto lassen sich Dispo-Rahmen und Dispozins eintragen, im Web und in der App. Das Konto
  zeigt dann, was bis zum Ende des Rahmens noch verfügbar ist und was ein Minus ungefähr an Zinsen im Monat kostet.
  In der Kontenliste steht „im Dispo“ oder „über Dispo“.
- Warnung je Konto: Ist ein Girokonto im Minus, rutscht es nach der Prognose ins Minus oder über den Rahmen, gibt es
  einen eigenen Hinweis mit Datum und tiefstem Stand. Bisher warnte Kassensturz nur, wenn die Summe aller Konten
  knapp wurde. Die Prognose je Konto rechnet Verträge, geplante Ausgaben, regelmäßige Überträge (auch zwischen eigenen
  Konten) und die Alltagsausgaben dieses Kontos.
- Kredite-Übersicht in der App: neuer Abschnitt „Dispo“ mit genutztem Betrag, Rahmen und Zinsen je Konto. Er zählt
  nicht in die Restschuld; im Vermögen bleibt ein Minus auf dem Girokonto unter „Alltag“.
- App-Schnittstelle: Feld `overdraft` an jedem Konto, `overdraft_cents` und `overdraft_rate_milli` per
  `PATCH /api/v1/accounts/{id}`, `overdrafts` in `GET /api/v1/loans`. Neue Fähigkeit `accounts.overdraft`.
- App 0.3.80: Dispo eintragen, Dispo-Zeile am Konto, Abschnitt Dispo bei den Krediten.

## 0.3.131

- Monat rechnen nach: neu „Automatisch“ und als Standard. Kennt Kassensturz einen Gehaltseingang aus den letzten zwei
  Monaten, gilt der Gehaltsmonat, sonst der Kalendermonat. Bisher stand mitten im Monat „Einnahmen 0 €“ und ein
  Fehlbetrag da, nur weil das Gehalt erst am Monatsende kommt. Das gilt in Übersicht, Planung, Auswertung, Budgets und
  Monatsbericht, im Web und in der App.
- Beim Update wird ein gespeicherter Kalendermonat einmal auf „Automatisch“ umgestellt: Bisher schickte jedes Speichern
  der Einstellungen den vorausgewählten Kalendermonat mit. Ein gewählter Gehaltsmonat bleibt. Wer den Kalendermonat
  wirklich will, wählt ihn in den Einstellungen noch einmal.
- Planung im Web: Im laufenden Monat heißt die Summe „Überschuss bisher“ oder „Fehlbetrag bisher“.
- App 0.3.79: kein Vorschaubild mit Beträgen mehr in der Liste der offenen Apps.

## 0.3.130

- FinTS: Ein gespeichertes TAN-Verfahren bleibt gültig, auch wenn die Bank die erlaubten Verfahren im Dialog nicht
  noch einmal nennt. Bisher brach der Abruf dann mit `KeyError: '903'` ab, sobald die Bank eine TAN verlangte (Code 9075).
- Das Protokoll nennt bei einem gescheiterten FinTS-Abruf den Bankzugang, damit klar ist, welche Bank was geantwortet hat.

## 0.3.129

- Mehrere Einkommen: Kassensturz führt jeden regelmäßigen Eingang als eigenes Einkommen, und einer ist das
  Hauptgehalt (ohne Wahl der größte ab 200 €). „Frei bis zum nächsten Gehalt“ rechnet bis zum Hauptgehalt; ein
  zweiter Arbeitgeber oder Nebenjob mitten im Monat beendet den Zeitraum nicht mehr, sondern zählt darin als Einnahme.
- Eingänge in der Kategorie Gehalt sind schon nach zwei Monaten erkannt und dürfen im Betrag schwanken.
- App-Schnittstelle: Einträge von Hand anlegen (`POST /api/v1/contracts`), löschen oder ausblenden
  (`DELETE /api/v1/contracts/{key}`), selbst angelegte ändern und das Hauptgehalt wählen (`PATCH` mit
  `main_income`). Neue Fähigkeit `incomes`. Ein Eintrag von Hand mit Suchbegriff ersetzt eine schon erkannte Reihe
  derselben Buchungen, statt sie doppelt zu zählen.
- App 0.3.77: neuer Bereich *Planung → Einkommen* mit allen Eingängen, Hauptgehalt, Einkommen eintragen, ändern und
  löschen. Die Verträge zeigen keine Einnahmen mehr.

## 0.3.128

- VL-Verträge können Positionen haben wie ein Depot, etwa der Fonds eines VL-Sparplans bei der FNZ Bank (kein FinTS):
  Fonds nach ISIN suchen, Anteile eintragen, der Kurs kommt aus dem Netz.
- Sparrate bei genau einer von Hand gepflegten Position (Depot oder VL): Am Termin kauft sie Anteile zum letzten Kurs,
  Stückzahl und Einstand wachsen mit. Das ist eine Schätzung; die echte Stückzahl vom Auszug trägst du ab und zu nach.
- FinTS neben Open Banking: Ein Konto, das seine Umsätze schon über Open Banking bekommt, lässt der FinTS-Abruf aus. So
  kann ein FinTS-Zugang nur für das Depot dazukommen (etwa bei der DKB), ohne doppelte Umsätze.
## 0.3.127

- Depots mit Positionen: Beim FinTS-Abruf fragt Kassensturz jetzt auch den Depotbestand ab (HKWPD) und legt das Depot
  selbst an. Wertpapier, Stückzahl, Kurs, Wert und Einstand kommen von der Bank. Klappt der Depotabruf nicht, laufen
  die Umsätze trotzdem durch; der Grund steht im Ergebnis des Abrufs.
- Positionen von Hand für Depots ohne FinTS (etwa Trade Republic) und für Krypto: suchen nach ISIN, WKN oder Name,
  Stückzahl und Einstand eintragen. Kurse holt Kassensturz alle sechs Stunden aus dem Netz (Yahoo Finance, CoinGecko);
  es gehen nur die Kürzel hinaus. Der Wert des Depots ist die Summe der Positionen, mit Gewinn gegenüber dem Einstand.
- Neue Tabelle `holdings` (Datenbank-Version 21), neue Fähigkeit `holdings` für die App.
## 0.3.126

- Unraid und Docker ohne Home Assistant: Die FinTS-Produkt-ID steht jetzt als maskiertes Feld
  `KASSENSTURZ_FINTS_PRODUCT_ID` in der Unraid-Vorlage und in `deploy/standalone/docker-compose.yml`. Die Variable
  wirkte schon vorher und hat Vorrang vor `fints_product_id` in `options.json`. Fehlt die ID, nennt die Meldung beim
  Bankabruf jetzt auch die Umgebungsvariable.

## 0.3.125

- Marktwert-Schätzung: Die geplante Aufgabe kann zusätzlich den recherchierten Wertverlust pro Jahr liefern
  (`id:heute:kreditende:wertverlust`, Tausendstel Prozent, bei Immobilien negativ für eine Wertsteigerung). Kassensturz
  übernimmt ihn am Sachwert; ein Fahrzeug bekommt keine Wertsteigerung. Ein fehlender Wert am Kreditende überschreibt den
  bisherigen nicht mehr. Der Sensor `sensor.kassensturz_sachwerte` nennt den Wertverlust je Sachwert
  (`wertverlust_prozent`).

## 0.3.124

- Open Banking: Konten, die die Bank als Girokonto meldet, deren Bezeichnung aber auf ein Sparkonto zeigt (Tagesgeld,
  Sparkonto, etwa das Tagesgeld-Pocket der C24 Bank ohne eigene IBAN), werden als Tagesgeld angelegt.
- Anleitung: C24 Bank hat kein FinTS und läuft über Open Banking; Zugangsdaten und Ablauf stehen jetzt im Abschnitt
  Open Banking.

## 0.3.122

- Tilgungsplan: Ist eine Rate verknüpft, aber kein Kreditbeginn eingetragen, nennt der Plan die erste gefundene
  Abbuchung an den Empfänger als Vorschlag (`start_hint`). Liegt sie am Anfang der Buchungen ihres Kontos, steht dabei,
  dass der Kredit wohl älter ist (`older`).

## 0.3.121

- Marktwert-Schätzung für Sachwerte: Fahrzeug und Immobilie bekommen eine Beschreibung für die Schätzung
  (`asset_details`, etwa Modell, Baujahr, Kilometer), ein Kredit lässt sich mit dem Sachwert dahinter verknüpfen
  (`loan_asset_id`). Der neue Sensor `sensor.kassensturz_sachwerte` nennt alle Sachwerte mit Beschreibung, Wert und
  Kredit. Eine geplante Aufgabe außerhalb schreibt ihre Schätzung in `input_text.kassensturz_marktwerte`
  (`id:wert_heute_cent:wert_kreditende_cent;…`); Kassensturz übernimmt sie beim nächsten Abruf genau einmal als neuen
  Wert und merkt sich den Wert am Kreditende. Kassensturz selbst liest keine Portale aus.
- Tilgungsplan: Gegenwert des Kredits mit Wert heute und am Kreditende, beim Ballonkredit verglichen mit der Schlussrate.
- Immobilien können eine feste Wertentwicklung pro Jahr haben; negativ ist eine Wertsteigerung (bis 20 % im Jahr).
- Neue Spalten, Datenbank-Version 20.

## 0.3.120

- Kredite laut Vertrag: Kreditbetrag, Kreditbeginn und Anzahlung lassen sich am Kredit eintragen (`loan_amount_cents`,
  `loan_start`, `loan_down_cents`; Web-Formular und `PATCH /api/v1/accounts/{id}`). Ohne eingetragene Restschuld
  rechnet der Tilgungsplan dann vom Kreditbeginn bis heute; eine eingetragene Restschuld gilt weiter, weil sie genauer
  ist. Der Fortschritt („getilgt“) misst sich am Kreditbetrag. Tilgungsplan und `/api/v1/loans` nennen die Laufzeit laut
  Vertrag (`term_months`) und wie viel davon um ist (`elapsed_months`). Neue Spalten, Datenbank-Version 19.

## 0.3.119

- Neue Kontoart *Fahrzeug* für Autos und andere Sachwerte: Wert von Hand eintragen, optional mit Wertverlust in % pro
  Jahr (`depreciation_milli`). Der Wert sinkt jeden Monat um ein Zwölftel davon und steht im Verlauf; ein neu
  eingetragener Wert gilt. Fahrzeuge zählen im Vermögen zur neuen Gruppe *Sachwerte* (auch im Sensor
  `sensor.kassensturz_vermoegen`, Attribut `sachwerte`). App: Kontoart `fahrzeug` anlegbar, `depreciation_milli` über
  `PATCH /api/v1/accounts/{id}` und in der Übersicht. Neue Spalte `accounts.depreciation_milli` (Datenbank-Version 18).

## 0.3.118

- Kredit mit seiner Rate verknüpfen: Am Kredit lässt sich der Empfänger der Rate speichern
  (`PUT /api/v1/accounts/{id}/loan/payee` mit einer Buchungs-ID, Fähigkeit `loans.link`). Dann zählt jede Abbuchung an
  ihn als Rate, auch wenn der Betrag schwankt, und die Restschuld folgt den wirklich gebuchten Raten statt der
  Schätzung. Ohne eingetragene Monatsrate gilt die letzte Abbuchung als Rate. Neue Spalte `accounts.loan_payee`
  (Datenbank-Version 17).
- Ballonkredite: Am Kredit lässt sich eine Schlussrate laut Vertrag eintragen (`loan_balloon_cents`, auch über
  `PATCH /api/v1/accounts/{id}` zusammen mit `matures_on`). Der Tilgungsplan rechnet die Raten bis zum Laufzeitende und
  nennt, was dann als Schlussrate offen ist (`balloon_cents`, `balloon_on`), auch bei einer Sondertilgung. Deckt die
  Rate nur die Zinsen (endfällig), ist die ganze Schuld die Schlussrate. Neue Spalte `accounts.loan_balloon_cents`.

## 0.3.117

- App: Alle Kredite auf einen Blick (`GET /api/v1/loans`, Fähigkeit `loans.list`): Restschuld heute, Monatsrate,
  Enddatum, Zinsen bis zum Ende, was seit der ersten eingetragenen Restschuld getilgt ist und ob eine Rate fehlt.
- Der Tilgungsplan eines Kredits liefert jetzt auch den Verlauf: jede eingetragene Restschuld (`history`) und die
  geschätzte Restschuld nach jeder Rate seit dem letzten Eintrag (`since_entry`).

## 0.3.116

- Sicherheit im eigenständigen Betrieb (Docker, Unraid): Ohne `KASSENSTURZ_WEB_PASSWORD` lehnt Kassensturz jetzt
  Anfragen ab, die über einen Proxy auf demselben Rechner kommen (etwa Tailscale Serve). Bisher galten sie als
  lokaler Zugriff, und über den Proxy stand ohne Passwort alles offen. Als Home-Assistant-App ändert sich nichts.

## 0.3.115

- Behoben: Kartenzahlungen landeten in einer fremden Kategorie (z. B. „Mobilität“). Beim Umsortieren merkt sich
  Kassensturz neben dem Namen auch IBAN und Gläubiger-ID. Kartenzahlungen kommen aber oft alle von derselben IBAN des
  Kartenabwicklers, und so galt eine Korrektur an der Tankstelle für jede Kartenzahlung ohne eigenen Treffer. IBANs und
  Gläubiger-IDs, unter denen mindestens drei verschiedene Händler buchen, werden jetzt nicht mehr gelernt und bereits
  Gelerntes dazu nicht mehr angewendet. Beim Start werden die Buchungen einmal neu zugeordnet; von Hand gesetzte
  Kategorien bleiben.

## 0.3.114

- PayPal-Ratenzahlung und „Bezahlung nach 30 Tagen“: Die Raten stehen im PayPal-Konto mit PayPal (Europe) als
  Empfänger. PayPal zieht sie direkt vom Bankkonto ein, der PayPal-Kontostand ändert sich dabei nicht. Bisher meldete
  der Selbsttest deshalb „Kontostand PayPal passt nicht“, und die Rate zählte zusätzlich zum Kauf als Ausgabe. Jetzt
  sind Raten an PayPal selbst eine Umbuchung (der Kauf zählt einmal) und bleiben aus dem Kontostand-Abgleich heraus.
  Bestehende Buchungen werden beim Start einmal neu zugeordnet; von Hand gesetzte Kategorien bleiben.
- App: Ein Hinweis zum Kontostand lässt sich in der App zurücksetzen (`POST /api/v1/accounts/{id}/balance-check/reset`,
  Fähigkeit `accounts.drift`).

## 0.3.113

- Budgets rechnen Erstattungen wie die Auswertung: Eine Erstattung mindert nur ihre eigene Kategorie, höchstens bis
  auf null. Eine Retoure unter „Schuhe“ ohne Schuhkauf im selben Monat senkt also nicht mehr den Verbrauch des
  Budgets „Kleidung“, sondern zählt wie in der Auswertung als Einnahme.

## 0.3.112

- Alle Python-Abhängigkeiten stehen jetzt mit fester Version in `requirements.txt`, auch die indirekten wie Starlette
  und Pydantic. Home Assistant baut das Add-on aus dem Dockerfile; bisher konnte jede neue Unterversion beim nächsten
  Bau hereinrutschen, wie am 04.12.2026 bei `opentelemetry-api`. Ein Test prüft, dass nichts ungepinnt bleibt, und
  Dependabot hebt die Python-Pakete gemeinsam in einem PR an.

## 0.3.111

- Behoben: In der ersten Woche eines Monats brach die Neuberechnung seit 0.3.108 alle 15 Minuten ab („max()
  iterable argument is empty“), sobald ein Empfänger in den Vergleichsmonaten nur eine Erstattung hatte und im
  Rückblicksmonat nichts. Dadurch fehlten Meldungen zu neuen Buchungen sowie Budget- und Auffälligkeits-Ereignisse,
  und der Monatsrückblick in Web und App lieferte einen Fehler. „Warum mehr als sonst?“ nennt jetzt nur Empfänger
  mit Buchungen im Monat.
- Ein Fehler im Monats- oder Wochenrückblick hält die übrige Neuberechnung nicht mehr auf.

## 0.3.110

- Umsatzliste der App: Der Filter nach Kategorie findet auch Unterkategorien und aufgeteilte Teile anderer Buchungen,
  wie in der Weboberfläche. Der Monatsfilter folgt der Einstellung Kalender- oder Gehaltsmonat.
- Abhängigkeit `opentelemetry-api` auf 1.45.3 festgehalten: Die neue 1.46 passt nicht zu FastAPI 0.165, und das
  Add-on startete damit nicht mehr sauber.

## 0.3.109

- Buchungen lassen sich jetzt auch in der App auf mehrere Kategorien aufteilen (`GET` und `PUT
  /api/v1/transactions/{id}/splits`, Fähigkeit `transactions.split`). Das Handy eines Kindes darf nicht aufteilen.

## 0.3.108

- Erstattungen mindern die Ausgabe: Eine Gutschrift in einer Ausgaben-Kategorie, etwa eine Retoure unter „Kleidung“,
  zählt nicht mehr als Einnahme, sondern zieht die Ausgaben dieser Kategorie ab, in Auswertung, Budgets und den
  Rückblicken. Eine Kategorie fällt höchstens auf null, ein Rest zählt als Einnahme. Gutschriften unter „Erstattungen“
  bleiben Einnahmen.

## 0.3.107

- Fertige Karte fürs Dashboard in Home Assistant: frei verfügbar, Kontostand, Prognose und Ausgaben des Monats, Budgets
  mit Ampel, die nächsten fünf Abbuchungen, ob alle Konten aktuell sind, und der Kontostand der letzten 90 Tage. Nur
  eingebaute Karten, keine aus HACS. Steht in der Dokumentation zum Einfügen und unter
  `kassensturz/dashboard/finanzen-karte.yaml`.
- `sensor.kassensturz_naechste_zahlung` hat das neue Attribut `naechste`: die nächsten fünf festen Abbuchungen mit
  `empfaenger`, `datum` und `betrag`.
- Dokumentation: Nach einem Neustart von Home Assistant sind die Sensoren spätestens nach einer Minute wieder da (stand
  an einer Stelle noch mit 15 Minuten).

## 0.3.106

- Erinnerung an die Advanzia-Rechnung: Beim Import der Monatsabrechnung als PDF (Weboberfläche, App, Eingangsordner)
  merkt sich Kassensturz den neuen Saldo als Rechnungsbetrag und die Frist aus der Abrechnung; steht keine darin,
  rechnet es mit drei Wochen nach dem Rechnungsdatum und sagt das dazu. Fünf Tage vorher, am Tag davor und am Tag
  selbst kommt ein Hinweis, danach einer als überfällig, in der App und als Benachrichtigung. Erledigt ist die
  Rechnung, sobald genug Geld angekommen ist: Gutschriften auf dem Kartenkonto oder Überweisungen von einem anderen
  Konto an Advanzia oder gebührenfrei.de. Eine neue Abrechnung löst die vorige ab. Neue Tabelle `card_bills`
  (Datenbank-Version 16).

## 0.3.105

- Eigene Regeln in der App: Neue Adressen `GET/POST /api/v1/rules`, `PATCH /api/v1/rules/{id}` (an- und ausschalten)
  und `DELETE /api/v1/rules/{id}` (Fähigkeit `rules`). Eine Regel hat Suchbegriff (bis 80 Zeichen), Kategorie, wo
  gesucht wird (überall, nur Empfänger, nur Verwendungszweck) und für welche Richtung (alle, Ausgaben, Einnahmen); eine
  Umbuchungs-Kategorie macht sie zur Umbuchungsregel. Nach jeder Änderung ordnet Kassensturz neu zu und sagt, wie viele
  Buchungen sich geändert haben. Das Handy eines Kindes sieht und ändert keine Regeln.

## 0.3.104

- Suche nach Betrag: In der App und in der Weboberfläche findet „12,99“ Buchungen über genau 12,99 €, Ausgaben wie
  Einnahmen; „12“ findet alles von 12,00 bis 12,99 €, „1.299“ versteht den Tausenderpunkt. Die Textsuche bleibt, wie
  sie war. Die Weboberfläche fand bisher nur Ziffernfolgen im Centbetrag, also auch 212,99 € bei „12,99“.
- Mehrere Buchungen auf einmal zuordnen: Neue Adresse `POST /api/v1/transactions/bulk` für die App (Fähigkeit
  `transactions.bulk`). Nimmt bis zu 200 Buchungen, die die Person sieht, und genau eines von `category_id` oder
  `project_id` (null nimmt aus dem Projekt). Eine Kategorie wird gelernt wie beim einzelnen Ändern. Im
  Änderungsprotokoll steht ein Eintrag mit der Anzahl.

## 0.3.103

- Sensoren nach einem Neustart von Home Assistant: Kassensturz prüft jede Minute, ob `sensor.kassensturz_kontostand`
  noch da ist, und schreibt alle Sensoren sofort neu, wenn Home Assistant ihn nicht mehr kennt. Bisher fehlten sie bis
  zum nächsten Abgleich, bis zu 15 Minuten lang, und Dashboards zeigten so lange „nicht verfügbar“. Ist Home Assistant
  nicht erreichbar, wartet Kassensturz wie bisher.

## 0.3.102

- Kassenbon lesen: Neue Adresse `POST /api/v1/receipts/scan` für die App (Fähigkeit `receipts.scan`). Liest Endsumme,
  Datum und Geschäft aus einem Foto oder PDF und nennt Buchungen über genau diesen Betrag nahe dem Datum, ohne Beleg
  zuerst. Die Texterkennung läuft lokal mit Tesseract (deutsch), das Foto wird dabei nicht gespeichert. Das Image
  enthält dafür `tesseract-ocr` und `tesseract-ocr-deu`; das Update dauert deshalb einmalig etwas länger.

## 0.3.101

- Eingangsordner: Liest jetzt auch die Advanzia-Abrechnung als PDF. Sie landet auf dem Konto, dessen Name oder
  Abrechnungstext „Advanzia“ enthält, und wird wie beim Hochladen gegen die Salden der Abrechnung geprüft.

## 0.3.100

- Wochenrückblick: Sonntags ab 18 Uhr eine Benachrichtigung mit den Ausgaben der Woche ohne feste Zahlungen, dem
  Vergleich zum Schnitt der acht Wochen davor, den größten Kategorien und Budgets ab 80 %. Neue Option
  `notify_week_review` (Standard: an).
- Warum mehr als sonst? Der Monatsabschluss nennt je auffälliger Kategorie die Empfänger mit dem größten Mehr (neu
  oder „sonst …“), auf der Budgetseite und in der App (`review.why` in `/api/v1/stats`).

## 0.3.99

- Für die Handy-App: Neue Leseadresse `GET /api/v1/payee?name=…` mit allem bei einem Empfänger: Summe im Monat, im
  Jahr und im Vorjahr (auch bis zum selben Tag), zwölf Monate, Schnitt je Monat und je Zahlung, die letzten 30
  Buchungen. Namensvarianten wie „REWE Markt GmbH“ und „Rewe Markt“ gelten als derselbe Empfänger; Umbuchungen
  zwischen eigenen Konten zählen nicht. Neue Fähigkeit `payee`, auch für Kinderhandys (nur das eigene Konto).

## 0.3.98

- Tausenderpunkt in Beträgen: „1.200“ in einem Eingabefeld sind jetzt 1.200 €. Bisher wurden daraus 1,20 €, ein so
  geändertes Budget stand danach als „1 €“ da und sah aus, als wäre die Änderung nicht gespeichert. Gilt für alle
  Betragsfelder der Weboberfläche.

## 0.3.97

- Zwei Adressen für die Handy-App: Neue Option `mobile_server_url_intern` für eine HTTPS-Adresse im Heimnetz. Sie
  steht zusätzlich im QR-Code zum Koppeln. Die App nimmt im WLAN die interne und über mobile Daten die externe
  Adresse und wechselt selbst, wenn eine nicht antwortet. In der App lässt sie sich unter *Mehr* auch von Hand
  eintragen.

## 0.3.96

- Kalendermonat oder Gehaltsmonat: Neuer Schalter unter *Einstellungen → Monat rechnen nach*. Im Gehaltsmonat läuft
  ein Monat von Gehaltseingang zu Gehaltseingang; das Gehalt vom 30. November zählt mit den Ausgaben bis zum nächsten
  Gehalt zum Dezember. Gilt für Auswertung, Budgets (auch der Plan-Strich), Monatsabschluss und Monatsbericht, in
  Home Assistant und in der App. Standard bleibt der Kalendermonat.
- Gehalt zum Monatsende: Kommt ein Eingang meist in den letzten Tagen des Monats, erwartet Kassensturz den nächsten
  am letzten Bankarbeitstag des Folgemonats (Wochenende, Feiertage, Heiligabend und Silvester ausgenommen). Bisher
  rückte der Termin von Monat zu Monat vor: nach dem 27. Februar (Freitag) wurde der 27. März erwartet. Das gilt für
  Prognose, „bis zum nächsten Gehalt“ und das Überfällig-Melden. Kam das Gehalt einmal früher, bleibt es beim
  Monatsende.
- VL zum Monatsende: Ohne Datum beginnt die Sparrate eines VL-Vertrags am Monatsletzten statt am Ersten des
  nächsten Monats, weil der Arbeitgeber sie vom Gehalt abzieht. Steht der Termin auf dem Monatsletzten, bleibt er
  dort (30. November, 31. Dezember, 31. Januar, 28. Februar). Ein Depot-Sparplan beginnt weiter am Ersten.

## 0.3.95

- PIN-Sperre für die Weboberfläche: Unter *Einstellungen → PIN-Sperre und Privatmodus* lässt sich eine PIN aus 4 bis 12
  Ziffern einrichten. Danach zeigt Kassensturz erst nach der PIN Daten, auch wenn Home Assistant angemeldet bleibt.
  Ohne Bedienung sperrt die Oberfläche nach einer wählbaren Zeit von selbst (Standard 5 Minuten), das Schloss oben
  sperrt sofort. Der Server speichert nur einen scrypt-Hash mit Salz und gibt ohne Entsperren keine Daten heraus;
  nach fünf falschen PINs ist fünf Minuten Pause. Neue Option `web_pin_reset` für eine vergessene PIN.
- Privatmodus: Das Auge oben ersetzt alle Beträge durch „••• €“, auch in fertigen Sätzen vom Server. Gedacht zum
  Vorführen. Gilt nur im jeweiligen Browser und bleibt dort gespeichert.
- Am Handy steht in der Kopfzeile nur noch das Zahnrad ohne das Wort „Einstellungen“, damit Auge und Schloss Platz haben.

## 0.3.94

- Löschen fragt überall auf dieselbe Art nach: Der erste Tipp macht den Knopf rot („Wirklich entfernen?“), der zweite
  führt aus, nach vier Sekunden springt er zurück. Das galt schon für Konten, Sparziele und Personen. Ohne Nachfrage
  und ohne Weg zurück gingen bisher: eine Regel entfernen, Gelerntes vergessen (beides ordnet Buchungen neu zu), einen
  Beleg entfernen und einen selbst angelegten Vertrag löschen.
- „Vorgang abbrechen“ bei einer Kündigung nutzt denselben zweiten Tipp statt eines Browserfensters.
- Fehlt eine Eingabe (Betrag, Tag, Kategorie, Kontaktangabe), springt der Cursor in das Feld, das Feld ist rot umrandet,
  bis man tippt, und die Meldung erscheint als Fehler. Bisher kam nur eine neutrale Meldung am unteren Rand.

## 0.3.93

- Sparplan mit mehreren Fonds: Bucht ein Sparplan am selben Tag zweimal ab (250 € und 25 €) und gelten die Käufe als
  Umbuchung ins Depot, fiel die Rate aus der Prognose, weil sie nicht „genau einmal im Monat“ kam. Überträge an
  dasselbe Ziel zählen jetzt nach ihrer Höhe getrennt; beide Raten stehen als Zahlung in der Prognose.

## 0.3.92

- Sparrate für Depot und VL: Am Konto stehen *Sparrate im Monat* und *Nächste Einzahlung am*. Am Termin wächst der
  Wert um die Sparrate und steht im Verlauf, danach jeden Monat am selben Tag. Verpasste Termine holt Kassensturz
  nach, höchstens zwölf. Ein von Hand eingetragener Wert gilt weiter; liegt er am Termin oder danach, ist die
  Einzahlung darin schon enthalten. Kurs, Zinsen und Zulagen kennt Kassensturz nicht. Kontostand, Prognose und
  Budgets ändern sich durch die Sparrate nicht.

## 0.3.91

- Sonderzahlung ist kein neues Gehalt: Kam nach lauter gleichen Eingängen einmal deutlich mehr (Weihnachtsgeld, eine
  Nachzahlung), erwartete die Prognose diesen Betrag auch im nächsten Monat und meldete eine Änderung. Weicht der
  letzte Eingang um mehr als ein Viertel ab, zählt weiter der übliche Betrag. Bleibt es beim neuen Betrag, gilt er
  ab dem zweiten Monat.

## 0.3.90

- Überweisungen zwischen den eigenen Konten sind Umbuchungen, auch wenn Kassensturz für den eigenen Namen etwas anderes
  gelernt hat. Bisher gewann das Gelernte: Der Übertrag vom Giro- aufs Zweitkonto zählte auf der einen Seite als
  Ausgabe, auf der anderen als Einnahme, hob den Alltag in der Prognose und galt als „nächstes Gehalt“. Der Bestand
  wird beim Start einmal neu zugeordnet; von Hand gesetzte Kategorien bleiben.
- Gehalt und Kleinbetrag vom selben Absender: Überweist der Arbeitgeber neben dem Gehalt einmal eine Erstattung,
  erwartete die Prognose im nächsten Monat die Erstattung statt des Gehalts. Eingänge, die weniger als ein Drittel
  oder mehr als das Dreifache des üblichen Betrags sind, gehören nicht mehr zur Reihe.
- Datei-Import: Der Umsatz-Export der 1822direkt wird gelesen (Betrag in „Soll/Haben“, Verwendungszweck in Vwz.0 bis
  Vwz.17), in der Weboberfläche und vom Handy.
- Datei-Import: Erkennt Kassensturz in einer CSV keine Kopfzeile, steht das jetzt im Fenster. Bisher blieb es leer.

## 0.3.89

- Der Alltag in der Prognose lässt sich nachlesen: *So setzt sich das zusammen* unter „frei verfügbar“ zeigt die letzten
  vollen Monate mit ihrer Summe und den Monat, mit dem gerechnet wird, den Schnitt je Kategorie und die Empfänger mit den
  größten Summen. Bisher stand dort nur eine Zahl.
- Empfänger herausnehmen: Gehört ein Empfänger nicht zum Alltag (eine Geldanlage, eine Anschaffung in Raten, Geld an die
  Familie), nimmt *Herausnehmen* ihn aus der Prognose. Im Kontostand und in den Budgets zählt er weiter; *Wieder
  mitzählen* macht es rückgängig. Der Name eines Empfängers führt zu seinen Umsätzen.
- Sensor `prognose_monatsende` trägt die Rechnung dahinter: `alltag_pro_monat`, `alltag_monate`, `alltag_kategorien`,
  `einzelausgaben` und `ausgenommene_empfaenger`. Empfänger stehen dort nicht.
- FinTS: Kennt die Bank die Produkt-ID noch nicht (Code 9078), nennt die Meldung, was bis dahin geht: Open Banking oder
  Datei-Import.

## 0.3.88

- Behoben: Die Suche in *Bank verbinden* und in der Kategorienauswahl einer Buchung blendete nichts aus. Die Liste blieb
  vollständig stehen, egal was im Suchfeld stand.

## 0.3.87

- Kartenzahlungen zählen nicht mehr doppelt: Ein Kartenkonto aus dem Finanzguru-Export oder aus der Handy-App hatte
  keinen Abrechnungstext. Die Zahlung vom Girokonto an die Karte galt deshalb als Ausgabe, und die Einkäufe mit der Karte
  zählten noch einmal. Heißt ein Konto nach einer bekannten Karte oder einem Bezahldienst (Advanzia, American Express,
  Barclays, Hanseatic Bank, TF Bank, Bank Norwegian, Consors Finanz, PayPal, Klarna), trägt Kassensturz den Text jetzt
  einmalig nach und ordnet den Bestand neu zu. Ein solches Konto, das als Girokonto ohne IBAN angelegt war, wird zur
  Kreditkarte. Wer den Text unter *Konten → Konto bearbeiten* wieder leert, behält seine Entscheidung.
- Neue Konten mit einem dieser Namen bekommen den Abrechnungstext gleich beim Anlegen, in der Weboberfläche, in der
  Handy-App und beim Import aus Finanzguru.

## 0.3.86

- Wie alt die Zahlen sind: Hat ein Konto zu lange nichts bekommen, steht es unter dem Kontostand mit seinem Tag
  („Stand: Kreditkarte vom 6. Nov.“). Bisher sah eine Summe aus alten Ständen aus wie eine von heute.
- Die Übersicht meldet, wenn eine Bank nicht mehr abgerufen wird: Schlüssel für Enable Banking fehlt, Anmeldung per FinTS
  abgelehnt, seit drei oder mehr Tagen kein Abruf. Das kommt auch als Benachrichtigung, höchstens einmal pro Woche. Ein
  Konto ohne Bankabruf bekommt nach 35 Tagen ohne neuen Stand einen Hinweis.
- Fehlt der Schlüssel für Enable Banking, zeigt *Konten → Open Banking* die verbundenen Banken mit „wartet auf Schlüssel“
  und den Knopf *Schlüssel hochladen*, statt so auszusehen, als wäre nie etwas eingerichtet gewesen. Nach dem Hochladen
  fragt Kassensturz nicht mehr nach einer neuen Bank.
- Alltag ohne Ausreißer: Eine einzelne Ausgabe ab 500 €, die kein Vertrag ist und sich bei diesem Empfänger nicht
  wiederholt, zählt nicht mehr in „so viel gibst du sonst im Alltag aus“, in der Prognose und in den Budget-Vorschlägen.
  Bisher hoben eine Küche oder eine Anzahlung die Prognose für Monate. *Ohne N große Einzelausgaben* listet sie auf.
- Regelmäßige Überträge auf eigene Konten außerhalb der Prognose (Sparrate aufs Tagesgeld, Monatsrate an eine Kreditkarte)
  zählen als feste Abbuchung und stehen in „Als Nächstes“. Bisher fehlten sie in „frei verfügbar“.
- Kreditkarte in Raten: Zählt eine Karte mit einem Minus in der Prognose, das deutlich größer ist als ihre Einkäufe der
  letzten sechs Wochen, fragt Kassensturz, ob sie aus der Prognose soll. Außerhalb der Prognose steht ihr Minus bei den
  Schulden statt bei den Rücklagen.
- Hinweise zum Nachlesen stehen in der Übersicht unter der Rechnung; über ihr steht nur noch, was Handeln verlangt.
- Sensoren `kontostand` und `frei_verfuegbar` tragen `aeltester_stand` und `veraltete_konten`.
- Kategorien: rund 20 weitere Händler und Begriffe erkannt (unter anderem Zahnarzt- und Hausarztpraxen, Cinestar, Rituals,
  OMV, Müllgebühren, Kirchensteuer). Der Bestand wird einmal neu zugeordnet; von Hand Gesetztes bleibt.

## 0.3.85

- Schneller: Die Schriftdateien kommen 30 Tage lang ohne Nachfrage aus dem Zwischenspeicher des Browsers. Bisher fragte
  jeder Aufruf der Oberfläche für jede der sechs geladenen Schriftdateien beim Server nach, ob sie sich geändert hat. Skripte und Stil werden weiter bei
  jedem Aufruf geprüft, damit nach einem Update nichts Altes bleibt.

## 0.3.84

- Einstellungen: Jede der fünf Gruppen (Du & Haushalt, Verbindungen, Kategorien & Regeln, Steuer & Garantien, Daten &
  Verlauf) ist jetzt eine eigene Unterseite statt eines Abschnitts auf einer langen Seite. Die Leiste oben wechselt
  zwischen ihnen und zeigt, wo du bist; die Adresse merkt sich die Unterseite.
- Schneller: Skripte, Stil und Listen werden komprimiert übertragen (Oberfläche rund 290 KB → 75 KB), und der Browser
  fordert alle Module der Oberfläche sofort an, statt sie nacheinander zu entdecken.
- Beim ersten Aufruf steht „Kassensturz lädt …“, falls das Laden länger als einen Augenblick dauert, statt einer leeren Seite.
- Übersicht auf dem Handy: Die Links im Kopf von „Budgets“ und „Konten“ stehen in einer Zeile unter der Überschrift
  statt umgebrochen daneben.

## 0.3.83

- Pflege aus der App (ab App 0.3.48): Projekte anlegen und ändern, Sparziele anlegen, ändern und löschen, Kategorien
  anlegen und umbenennen, Gelerntes ansehen und vergessen. Ein Sparziel vom Handy gehört der Person des Geräts; fremde
  Sparziele bleiben unerreichbar. Nicht für Kinderhandys. Jede Änderung steht im Änderungsprotokoll.

## 0.3.82

- Konten aus der App (ab App 0.3.47): Die App legt Konten jeder Art ohne Bankabruf an (Giro, Tagesgeld, Kreditkarte,
  Depot, Kredit und weitere), benennt Konten um, blendet sie aus und setzt Sollzins und Monatsrate eines Kredits.
  Taschengeld-Konten und das Einblenden bleiben in der Weboberfläche. Jede Änderung steht im Änderungsprotokoll.

## 0.3.81

- Bankabruf: Fehlt der private Schlüssel für Enable Banking (etwa nach einer Wiederherstellung oder einem Umzug), stehen
  die Banken jetzt trotzdem im Stand des Abrufs, mit dem Hinweis auf den fehlenden Schlüssel. Bisher fehlten sie dort
  einfach, und der Abruf wurde still übersprungen.
- Der Stand des Abrufs nennt je Bank, seit wie vielen Tagen nichts abgerufen wurde, sobald es drei oder mehr sind.

## 0.3.80

- Kontoauszug vom Handy: Die App (ab 0.3.45) schickt eine Datei direkt an Kassensturz, ohne Umweg über Home Assistant.
  Gelesen werden die Advanzia-Abrechnung als PDF, CAMT, MT940, CSV-Exporte bekannter Banken und jedes Format, das in der
  Weboberfläche schon einmal zugeordnet wurde. Findet Kassensturz das Konto nicht von selbst, fragt die App danach.
  Ein unbekanntes CSV-Format und der Finanzguru-Export bleiben in der Weboberfläche.
- Prognose: Eine geplante Ausgabe, die heute oder früher fällig war und noch offen ist, zählt jetzt auch dann in „Frei
  verfügbar“, wenn der Zeitraum heute endet (letzter Tag des Monats, Tag vor dem Gehalt).

## 0.3.79

- Open Banking: Antwortet die Bank nicht, verlangt sie eine Aktion von dir oder gibt sie ein Konto nicht heraus, sagt Kassensturz das jetzt verständlich auf Deutsch statt mit der englischen Meldung von Enable Banking. Ist Enable Banking nicht erreichbar, steht dort ein kurzer Hinweis statt der langen technischen Meldung.
- Open Banking: Meldet die Bank ihr Tageslimit mit eigenem Fehlercode, fragt Kassensturz nicht mehr gleich ein zweites Mal nach.
- Startet Home Assistant neu, steht im Protokoll eine Warnung statt einer für jeden Sensor.
- Anleitung: Alle Optionen in der Tabelle, Klarna und Advanzia in der Liste der Datei-Importe.
- Abhängigkeiten aktualisiert: uvicorn 0.55.0, pypdf 7.2.0.

## 0.3.78

- Weboberfläche auf schmalen Handys: Die Übersicht war immer mindestens 375 px breit. Auf 360-px-Handys liefen Beträge, „Prüfen“ und das Diagramm über den Rand. Jetzt passt sie ab 320 px.
- Textknöpfe wie „Hinzufügen“, „Bank abrufen“ oder „Übernehmen“ haben mindestens 24 px Tippfläche.
- Screenreader: Die Übersicht hat eine Überschrift, die Monatspfeile in der Planung nennen den sichtbaren Monat („Okt (Vormonat)“).

## 0.3.77

- Navigation: „Budgets“ heißt jetzt „Planung“ wie in der Handy-App, die Reihenfolge ist Übersicht, Umsätze, Planung, Konten, Verträge. Die Handy-App nennt „Heute“ jetzt ebenfalls „Übersicht“. Die alte Adresse `#/budgets` funktioniert weiter.
- Einstellungen in fünf Gruppen mit Sprungleiste: Du & Haushalt, Verbindungen, Kategorien & Regeln, Steuer & Garantien, Daten & Verlauf.
- Übersicht: „Bank abrufen“ und „Datei importieren“ direkt bei den Konten, „Projekte“ springt in der Planung zu den Projekten.

## 0.3.76

- Weboberfläche: Fehlermeldungen sind rot und werden von Screenreadern sofort vorgelesen; Bestätigungen bleiben dunkel.

## 0.3.75

- Weboberfläche: Ohne Verbindung zum Add-on erscheint ein verständlicher Hinweis statt „Failed to fetch“.
- Ein offenes Fenster hält die Tab-Taste bei sich, und die Seite dahinter scrollt nicht mehr mit. Ein Seitenwechsel
  schließt offene Fenster.
- Knöpfe mit Rückfrage („Wirklich löschen?“) färben sich beim ersten Klick rot und lassen sich während der Aktion
  nicht doppelt auslösen; Fehler erscheinen als Meldung.
- Längere Meldungen bleiben länger stehen.
- „Mit Beispieldaten ausprobieren“ bleibt nach einem Fehler nicht ausgegraut.

## 0.3.74

- Eigenständiger Betrieb (Docker ohne Home Assistant): Die Weboberfläche lässt sich über einen HTTPS-Proxy auf
  demselben Server erreichen, zum Beispiel Tailscale Serve. Dafür gibt es eine Anmeldung mit Benutzername und
  Passwort (`KASSENSTURZ_WEB_USER`, `KASSENSTURZ_WEB_PASSWORD`); der Proxy steht in `KASSENSTURZ_TRUSTED_PROXIES`.
  Ohne HTTPS gibt es keine Anmeldung, nach fünf falschen Versuchen ist die Adresse fünf Minuten gesperrt, und
  schreibende Anfragen von fremden Seiten werden abgelehnt. Der Dienst lauscht weiter nur auf `127.0.0.1`.
- Im eigenständigen Betrieb gehen Sensoren, Benachrichtigungen und Events mit `KASSENSTURZ_HA_API` und
  `KASSENSTURZ_HA_TOKEN` an Home Assistant.
- Das Änderungsprotokoll nennt bei Änderungen über die angemeldete Weboberfläche den Benutzernamen.
- Fertiges Image für amd64 und arm64 unter `ghcr.io/uekala/kassensturz`.
- Als Home-Assistant-App ändert sich nichts.

## 0.3.73

- Advanzia-Kreditkarte (gebührenfrei.de): Die Monatsabrechnung als PDF lässt sich unter *Konten → Datei importieren*
  hochladen. Kassensturz liest jede Umsatzzeile und prüft die Summe an altem und neuem Saldo der Abrechnung; das
  Ergebnis steht im Dialog. Andere PDFs werden abgelehnt. Neue Abhängigkeit `pypdf` (reines Python).
- Abgleich mit Finanzguru: Ein Konto, das per Datei gepflegt wird, ist kein Hindernis mehr; verglichen wird bis zur
  letzten importierten Buchung.

## 0.3.72

- Abgleich mit Finanzguru genauer:
  - Erwartete Buchungen mit Datum in der Zukunft (Finanzguru Plus schreibt sie in den Export) zählen nicht mehr; sie
    verschoben bisher den Kontostand-Vergleich.
  - Das PayPal-Konto aus Finanzguru (mit E-Mail statt IBAN) findet das einzige PayPal-Konto in Kassensturz.
  - Konten, die Finanzguru nur von Hand kennt (etwa Bargeld), müssen nicht abgerufen werden; fehlen sie, steht der
    Hinweis auf „Nicht übernehmen“ dabei.
  - Statt „letzte Buchung älter als 10 Tage“ zählt, ob Finanzguru Neueres hat: Verglichen wird bis zur jüngsten
    Buchung in Finanzguru, die mindestens zwei Tage alt ist. Ein ruhiges Tagesgeld ist kein Fehler mehr, ein hängender
    Abruf wird mit Datum genannt.

## 0.3.71

- *Konten → Mit Finanzguru abgleichen*: liest einen frischen Finanzguru-Export und ändert nichts. Je Konto: gibt es
  es in Kassensturz, ruft Kassensturz es selbst ab, wie alt ist die letzte eigene Buchung, welche Buchungen aus
  Finanzguru fehlen im gemeinsamen Zeitraum (gleicher Betrag, höchstens drei Tage auseinander), passt der letzte
  Kontostand. Oben steht, ob du Finanzguru kündigen kannst. Im Umzugsdialog gibt es dafür *Nur abgleichen*.

## 0.3.70

- Berichte als PDF für die App: `GET /api/v1/report/month?period=JJJJ-MM` und `GET /api/v1/report/year?period=JJJJ`,
  nur aus den Konten, die die Person sieht, auch mit `part`. Neue Fähigkeit `report`, nicht für Kinderhandys.

## 0.3.69

- Berichte als PDF: *Budgets → Monatsbericht als PDF* (Kennzahlen, Vergleich mit den Monaten davor, Kategorien,
  größte Einzelausgaben, Kontostände am Monatsende) und *Jahresrückblick → Als PDF* (mit Monatstabelle und Balken).
  Kassensturz schreibt die PDF-Datei selbst, ohne neue Abhängigkeit. `GET /api/report/month.pdf?month=JJJJ-MM`,
  `GET /api/report/year.pdf?year=JJJJ`.

## 0.3.68

- Tilgungsplan mit Abgleich der gebuchten Raten: Abbuchungen über genau die Monatsrate seit der eingetragenen
  Restschuld (häufigster Empfänger). Fehlt eine Rate, nennt der Plan den Monat und die Restschuld nach den gebuchten
  Raten; andere Zahlungen an denselben Empfänger werden als mögliche Sondertilgung genannt. Am Handy nur aus Konten,
  die die Person sieht. Feld `booked` im Tilgungsplan.

## 0.3.67

- Jahresrückblick für die App: `GET /api/v1/year?year=JJJJ` mit Summen, Monaten, Hauptkategorien samt Vorjahr und den
  größten Einzelausgaben, auch nach *Ich* und *Gemeinsam* (`part`). Neue Fähigkeit `year`, nicht für Kinderhandys.

## 0.3.66

- *Budgets → Jahresrückblick*: Einnahmen, Ausgaben, Sparquote, Überschuss je Monat, bester und schwächster Monat,
  Ausgaben nach Hauptkategorie, Anteil fester Zahlungen und die größten Einzelausgaben eines Jahres. Mit Vergleich zum
  Vorjahr, im laufenden Jahr bis zum selben Tag. Neue Leseadresse `GET /api/year?year=JJJJ`.

## 0.3.65

- *Einstellungen → Zustand → Wiederherstellung proben*: Kassensturz öffnet die jüngste Sicherungskopie in einem
  getrennten Ordner so wie beim Start, bringt sie auf das aktuelle Schema, rechnet Salden und Übersicht und vergleicht
  Konten und Buchungen mit dem laufenden Bestand. Dazu der Hinweis, was nicht in der Kopie steckt (Belegdateien,
  gespeicherte PINs, Enable-Banking-Schlüssel). Der laufende Bestand bleibt unverändert, die Probe-Kopie wird gelöscht.

## 0.3.64

- Laden, Fehler aus 0.3.62 behoben: Kassensturz nahm beim Import die Spalte „Netto“ als abgebuchten Betrag. Das ist
  in Ladecockpit der Betrag ohne Mehrwertsteuer, darum passte keine Abbuchung, und der Preis je kWh war zu niedrig.
  Jetzt zählt wieder „Summe“. Importiere den Export einmal neu: Bekannte Ladevorgänge bekommen dann den richtigen
  Betrag und werden neu zugeordnet.

## 0.3.63

- Laden: Die Zuordnung findet mehr. Mit „Tesla“ oder dem Namen eines Ladenetzes (IONITY, EnBW und andere) im Text
  sucht sie bis fünf Wochen nach dem Laden, für Kreditkarten. Fasst die Bank mehrere Ladevorgänge zu einer Abbuchung
  zusammen, erkennt sie das an der Summe.
- Offene Ladevorgänge lassen sich unter *Übersicht → Laden → Alle Monate* antippen und von Hand einer Abbuchung
  zuordnen. Ein Hinweis sagt, ob es überhaupt freie Abbuchungen mit passendem Text gibt.

## 0.3.62

- Ladecockpit-Import: Der Server erkennt den Export jetzt selbst, auch wenn die Oberfläche ihn nicht vorab erkennt.
  Die Dateiauswahl filtert nicht mehr nach Dateiart: Android graute heruntergeladene CSV- und XLSX-Dateien
  sonst teils aus. Was die Datei ist, prüft der Server.
- Ist die Datei eine gespeicherte Webseite oder Fehlermeldung statt eines Exports (etwa nach dem Herunterladen in
  der Home-Assistant-App), sagt die Meldung das und was zu tun ist.
- Der Export lässt sich auch in den Eingangsordner legen.

## 0.3.61

- Laden mit Ladecockpit: Kassensturz liest Ladevorgänge aus dem Sensor von Ladecockpit und aus dessen CSV-Export und
  hängt kWh, Preis je kWh und Ort an die passende Abbuchung der Bank. Neue Buchungen entstehen dabei nicht.
- Übersicht: Abschnitt *Laden* mit diesem und dem vorigen Monat, unter *Alle Monate* jeder Monat mit kWh, Kosten und
  Preis je kWh, dazu Ladevorgänge ohne passende Abbuchung.
- Datenbank: neue Tabelle für Ladevorgänge (Schema 15); bestehende Daten bleiben unverändert.
- App (ab Version 0.3.40): Die Ladedaten stehen an der Buchung und in der Auswertung. Neue Schnittstellen
  `/api/v1/charging` und `/api/v1/transactions/{id}/charging`, Fähigkeit `charging`.

## 0.3.60

- FinTS: Lehnt die Bank die Anmeldung ab (etwa Code 9900, falsche PIN, Zugang gesperrt), ruft Kassensturz für
  diesen Bankzugang nicht mehr von selbst ab, weder täglich noch über die App. Bisher hätte der tägliche Abruf es mit
  der gespeicherten PIN jeden Tag erneut versucht, und nach wenigen Fehlversuchen sperrt die Bank den Zugang.
  Weiter geht es mit einem Abruf in Home Assistant mit eingegebener PIN, die gespeichert wird, oder nach einer
  Änderung von Anmeldename, Bankleitzahl oder Server. Unter *Konten* steht dann „automatischer Abruf angehalten“.
- Code 9900 bekommt eine eigene Meldung: Die Produkt-ID hat die Bank dann angenommen, abgelehnt hat sie
  Anmeldename oder PIN.

## 0.3.59

- Bank verbinden: Der Hinweis unter der Bankliste nannte Advanzia als Beispiel für Luxemburg. Enable Banking führt
  Advanzia dort nicht; der Hinweis und die Dokumentation verweisen jetzt auf den Datei-Import.

## 0.3.58

- App (ab Version 0.3.39): Verlangt eine FinTS-Bank beim Abruf aus der App eine TAN, eine Freigabe in der
  Banking-App oder die Wahl des TAN-Verfahrens, zeigt die App die Rückfrage und gibt die Antwort zurück. Bisher
  endete der Abruf dann mit einem Hinweis auf Home Assistant.
- Die PIN kommt weiterhin nie vom Handy: Das geht nur für Bankzugänge, deren PIN in Home Assistant gespeichert ist.
  Kinderhandys sehen keine Rückfragen. Der Abstand von 30 Minuten zwischen Abrufen aus der App bleibt; der tägliche
  Abruf läuft unverändert ohne Rückfragen. Im Änderungsprotokoll steht, dass geantwortet wurde, nie die TAN.

## 0.3.57

- App (ab Version 0.3.37): Der heutige Wert von Depot, Festgeld, VL und Immobilie und die Restschuld eines Kredits
  lassen sich am Handy eintragen. Nur für Konten ohne Bankabruf, die die Person sieht; nicht für Kinderhandys. Der
  Eintrag steht im Änderungsprotokoll.

## 0.3.56

- App (ab Version 0.3.35): Eine Bankfreigabe über Enable Banking lässt sich am Handy erneuern, sobald sie in
  höchstens 14 Tagen abläuft oder abgelaufen ist. Über diesen Weg lässt sich nur eine bestehende Freigabe erneuern,
  keine neue Bank verbinden. Kinderhandys können das nicht. Das Erneuern löst keinen Bankabruf aus.

## 0.3.55

- Umsätze in Home Assistant: Buchungen ohne Kategorie lassen sich der Reihe nach zuordnen, wie in der App. Die
  größten zuerst, mit Vorschlag aus ähnlichen Buchungen, wenn es einen gibt; überspringen geht auch. Der Link
  steht über der Liste, solange es solche Buchungen gibt.

## 0.3.54

- Budgets in Home Assistant: neuer Abschnitt *Vorschläge*, wie in der App. Aus den Ausgaben der letzten vollen Monate,
  aufgerundet; einzeln oder alle auf einmal übernehmen. Gezählt werden die gemeinsamen Konten, wie bei den Budgets
  des Haushalts. Kategorien, deren Budget schon passt, erscheinen nicht.

## 0.3.53

- App (ab Version 0.3.33): Umsätze und Auswertung lassen sich auf „Ich“ (nur die eigenen Konten) oder „Gemeinsam“
  (nur die gemeinsamen) einschränken. Kinderhandys und Geräte ohne Person bekommen das nicht.

## 0.3.52

- Enable Banking: Gibt die Bank bei der Freigabe keine Konten frei, wird nichts gespeichert, und die Meldung sagt,
  woran es meist liegt und was zu tun ist. Bisher blieb eine leere Bankverbindung zurück. Beim Erneuern einer
  Freigabe bleibt die alte in dem Fall bestehen.

## 0.3.51

- Eigene Budgets warnen jetzt wie die gemeinsamen: Ist eines überschritten, kommt ein Hinweis an die Person, der es
  gehört (an ihren Benachrichtigungsdienst, sonst an den üblichen). Am Handy sieht ihn nur sie.
- Das Ereignis `kassensturz_budget_schwelle` kommt auch für eigene Budgets, bei 80 % und 100 %, und trägt dann
  `person` und `person_id`. Die Ereignisse der gemeinsamen Budgets bleiben, wie sie waren.

## 0.3.50

- App (ab Version 0.3.32): *Konten → Wer hat was geändert?* zeigt das Änderungsprotokoll. Jede Person sieht nur
  Einträge zu Konten, die sie sieht, und zum ganzen Haushalt; eigene Budgets anderer Personen stehen dort nicht.
- Der Eintrag „Konto gelöscht“ hängt jetzt am Konto und erscheint darum am Handy nicht mehr bei Personen, die das
  Konto nie gesehen haben.
- Zahlungskalender: Auf dem Home Assistant Green kommt Home Assistant mit derselben Adresse wie der Tailscale-Proxy.
  Der Kalender lehnte darum auch Home Assistant ab. Jetzt entscheidet, ob ein Proxy die Anfrage weitergereicht hat;
  übers Tailnet bleibt der Kalender gesperrt.

## 0.3.49

- App (ab Version 0.3.31): Projekte ansehen, mit Gesamtkosten, Rest im Rahmen, Kosten je Kategorie und Monat und den
  Buchungen; an einer Buchung das Projekt wählen.
- App: Tilgungsplan eines Kredits mit Restschuld, Enddatum, Zinsen, Plan je Jahr und Sondertilgung.
- Die App sieht in einem Projekt nur die Buchungen der Konten, die die Person sieht.

## 0.3.48

- App (ab Version 0.3.30): Hinweise lassen sich am Handy erledigen. Eine Auffälligkeit als geprüft ausblenden, eine
  geplante Ausgabe als bezahlt oder entfallen abhaken, einen erwarteten Eingang als angekommen.
- App: Geplante Ausgaben und erwartete Eingänge stehen auf der Startseite. Eine geplante Ausgabe lässt sich nach
  *Kann ich mir das leisten?* vormerken, an einer Ausgabe *Geld kommt zurück* anmerken.
- Abhaken und Anlegen geht nur für Konten und Buchungen, die die Person sieht; ein Kinderhandy liest nur.

## 0.3.47

- Nach einem Update lädt die Oberfläche sicher die neue Fassung. Bisher zeigten Skript und Stil seit 0.3.22 dieselbe
  Version in der Adresse; ein Browser konnte so eine alte Fassung behalten.
- Technik: Die Oberfläche ist in Module aufgeteilt, die Schnittstelle des Servers in Bereiche. An Funktionen und
  Adressen ändert sich nichts.

## 0.3.46

- Zahlungskalender: Kommende Abbuchungen, Eingänge, geplante Ausgaben, letzte Tage zum Kündigen, Fälligkeiten und das
  Ende der Bankfreigaben als Kalender in Home Assistant, ein Jahr im Voraus.
  - Unter *Einstellungen → Zahlungskalender* die Adresse erstellen und in Home Assistant mit der Integration
    *Remote Calendar* eintragen.
  - Der Kalender ist aus, bis du die Adresse erstellst. Die Adresse ist nur im internen Netz von Home Assistant
    erreichbar und lässt sich jederzeit ersetzen oder abschalten.

## 0.3.45

- Änderungsprotokoll: Unter *Einstellungen → Änderungen* steht, wer im Haushalt wann was geändert hat, in Home
  Assistant oder am Handy.
  - Bei Buchungen, Budgets, Konten und Ausgleichszahlungen mit den Einzelheiten, sonst mit einem kurzen Satz.
  - Filter nach Person oder Gerät.
  - Hintergrundläufe und Inhalte von Formularen (PINs, Schlüssel, TANs) stehen nie darin. Einträge bleiben gut ein
    Jahr.

## 0.3.44

- Kredite mit Tilgungsplan: Am Konto der Art *Kredit* lassen sich Sollzins und Monatsrate eintragen.
  - Der Tilgungsplan zeigt die geschätzte Restschuld heute, den Monat der letzten Rate, die restlichen Zinsen und
    den Plan je Jahr.
  - Sondertilgung: Betrag eintragen und sehen, wie viel früher der Kredit fertig ist und wie viel Zinsen das spart.
  - Die geschätzte Restschuld ändert das Vermögen erst, wenn du sie übernimmst.

## 0.3.43

- Projekte: Buchungen quer zu Kategorien bündeln und sehen, was etwas insgesamt gekostet hat.
  - Unter *Budgets → Projekte* anlegen, auf Wunsch mit einem Rahmen in Euro.
  - Zuordnen an der Buchung, oder in den Umsätzen suchen und *Alle Treffer einem Projekt zuordnen*. So wird aus
    einem Tag aus Finanzguru ein Projekt.
  - Das Projekt zeigt Gesamtkosten, Rest im Rahmen, Ausgaben je Kategorie, Kosten je Monat und die Buchungen. Die
    Umsätze lassen sich nach Projekt filtern.
- Bankabruf per FinTS: Kennt die Bank die Produkt-ID noch nicht (Code 9078), erklärt die Meldung die Wartezeit.

## 0.3.42

- 1822direkt per FinTS: Kassensturz meldet sich jetzt so an, wie die Bank es erwartet.
  - Steht im Bankzugang die Bankleitzahl aus der IBAN (50050201), nimmt Kassensturz die der 1822direkt für FinTS
    (50050222).
  - Der Anmeldename geht in Großbuchstaben an die Bank; ein Eintrag im Feld Kunden-ID wird für diese Bank nicht
    mitgeschickt. Beides führte zu „Benutzer für Kunden nicht bevollmächtigt“ (Code 9210).
- Meldet eine Bank Code 9210, sagt Kassensturz, was im Bankzugang zu prüfen ist. Das Feld „Kundennummer, falls
  abweichend“ heißt jetzt „Kunden-ID (fast immer leer lassen)“.

## 0.3.41

- Bankabruf per FinTS: Nimmt die Bank die Anmeldung nicht an, steht jetzt ihr Grund in der Meldung (Text und Code der
  Bank). Bisher hieß es nur „Could not find system_id“. Die Antworten der Bank stehen auch im Protokoll der App.

## 0.3.40

- Geplante Ausgaben: Eine einmalige Ausgabe, die schon feststeht, zählt in der Prognose mit.
  - In der Übersicht mit Bezeichnung, Betrag, Tag und Konto eintragen, oder nach *Kann ich mir das leisten?* vormerken.
  - Bis sie bezahlt ist, mindert sie „frei verfügbar“ und den Verlauf der Prognose ab dem geplanten Tag. Sie steht
    unter *Als Nächstes*, auch in der App.
  - Kommt genau eine Abbuchung über genau den Betrag, hakt Kassensturz sie von selbst ab. Was nicht eindeutig ist,
    steht zur Auswahl. Ist der Tag vorbei und nichts gebucht, fragt Kassensturz einmal nach.
  - Eine abgehakte Ausgabe hebt die übliche Tagesrate für den Alltag nicht.
- Behoben: Das Ergebnis von *Kann ich mir das leisten?* brach auf schmalen Bildschirmen nach jedem Wort um.

## 0.3.39

- Erwartete Eingänge: Geld, das zurückkommen soll, bleibt offen, bis es da ist.
  - An einer Ausgabe mit *Geld kommt zurück* anmerken, etwa bei einer Retoure. Oder für sich allein anlegen, etwa
    für Auslagen.
  - Die Übersicht zeigt, was aussteht. Nach drei Wochen erinnert Kassensturz einmal.
  - Geht derselbe Betrag vom selben Absender auf demselben Konto ein, hakt Kassensturz den Eingang von selbst ab und
    meldet „Geld ist da“. Was nicht eindeutig ist, steht zur Auswahl.

## 0.3.38

- Auffälligkeiten: Kassensturz weist auf Buchungen der letzten zwei Wochen hin, die einen zweiten Blick lohnen.
  - Doppelt abgebucht: derselbe Empfänger, derselbe Betrag, höchstens drei Tage auseinander.
  - Erste Lastschrift eines Gläubigers, mit dem letzten Tag, an dem du sie bei der Bank zurückgeben kannst.
  - Ungewöhnlich hoher Betrag: mindestens dreimal so viel wie je zuvor bei diesem Empfänger.
- Die Hinweise stehen in der Übersicht und in der App und kommen einmal als Benachrichtigung. In der Übersicht lässt
  sich eine Buchung als geprüft ausblenden.
- Neues Ereignis `kassensturz_auffaelligkeit` für Automationen.

## 0.3.37

- Umstieg von Finanzguru, Nachtrag nach einem Blick auf die Kopfzeile eines echten Exports:
  - Notizen aus Finanzguru stehen als Notiz an der Buchung; Tags hängen als Text daran („Tags: …“).
  - Aufgeteilte Buchungen zählen nicht mehr doppelt. Finanzguru schreibt die Buchung („Original“) und darunter ihre
    Teile („Teilbuchung“, „Restbetrag“); übernommen wird nur die Buchung selbst. Ergeben die Teile genau ihren
    Betrag, bleibt sie aufgeteilt, sonst kommt sie ohne Aufteilung.
- Haushalt: Das Handy eines Kindes bekommt die Budgets des Haushalts nicht mehr. Bisher standen dort die Limits und
  was davon ausgegeben ist.

## 0.3.36

- Umstieg von Finanzguru: Der Excel- oder CSV-Export lässt sich unter *Konten → Datei importieren* übernehmen.
  - Ein Dialog ordnet die Konten des Exports zu: vorhandenes Konto, neues Konto oder nicht übernehmen.
  - Hat ein Konto schon Buchungen aus Bankabruf oder Datei, füllt der Export nur die Zeit davor auf. So entsteht
    nichts doppelt.
  - Kategorien aus Finanzguru lassen sich einer Kategorie von Kassensturz zuordnen oder neu anlegen. Zugeordnete
    Buchungen behalten ihre Kategorie; Umbuchungen bleiben Umbuchungen.
  - Auf Wunsch lernt Kassensturz daraus: Empfänger, die in Finanzguru verlässlich in einer Kategorie lagen, gelten
    auch für vorhandene und künftige Buchungen. Eigene Korrekturen haben Vorrang.
- Der Selbsttest des Kontostands zählt nachgetragene alte Buchungen nicht als neu.
- Excel-Dateien werden nur als Finanzguru-Export gelesen; der Eingangsordner zeigt einen solchen Export zum Zuordnen an.

## 0.3.35

- Haushalt, vierte Stufe: Kinder und Taschengeld.
  - Eine Person lässt sich unter *Einstellungen → Haushalt* als Kind kennzeichnen. Ein Kind trägt von geteilten
    Ausgaben zunächst nichts.
  - Neue Kontoart „Taschengeld": Du legst Betrag und Rhythmus fest (jede Woche oder jeden Monat) und wem das Konto
    gehört. Kassensturz schreibt das Taschengeld von selbst gut; Ausgaben trägst du von Hand ein.
  - Alle Erwachsenen sehen die Taschengeld-Konten in der App und können dort Ausgaben eintragen.
  - Ein Kind kann sein eigenes Handy koppeln. Es sieht nur sein Taschengeld-Konto und kann nichts ändern.
- Taschengeld ist eine Abmachung, kein Bankguthaben: Das Konto zählt nicht zum Vermögen, nicht zur Prognose und
  nicht zur Auswertung des Haushalts. Die Gutschrift ist als Umbuchung markiert.

## 0.3.34

- Haushalt: Sparziele je Person. Im Sparziel wählst du unter „Gehört" eine Person oder „Allen gemeinsam".
  Ein eigenes Ziel sieht in der App nur diese Person, gemeinsame sehen alle.
- Hängen ein eigenes und ein gemeinsames Ziel am selben Konto, wird dessen Stand weiter der Reihe nach verteilt,
  egal wer zuschaut.

## 0.3.33

- Haushalt: Geteilte Ausgaben zählen anteilig. In der Auswertung und in den eigenen Budgets einer Person zählt
  von einer geteilten Ausgabe nur ihr Teil – beim Zahler der eigene, bei den anderen ihrer.
- Das gilt für die Zahlen je Person: Auswertung und Monatsabschluss in der App, eigene Budgets, und die Ansicht
  einer Person unter *Budgets* in Home Assistant.
- Unverändert bleibt, was wirklich vom Konto abging: Buchungen, Kontostände, Prognose und die Zahlen des Haushalts.

## 0.3.32

- Haushalt: eigene Budgets je Person neben den gemeinsamen.
  - Die bisherigen Budgets gelten für den Haushalt. Gibt es eigene Konten, zählen sie nur noch die Ausgaben von
    den gemeinsamen Konten.
  - Jede Person kann zusätzlich eigene Budgets setzen. Sie zählen nur die Ausgaben von ihren eigenen Konten.
  - In Home Assistant wählst du unter *Budgets* zwischen „Haushalt" und den Personen. In der Mobile-App stehen die
    eigenen Budgets ab 0.3.26 unter „Nur für dich".
- Warnungen und Ereignisse zu Budgets beziehen sich weiter auf die Budgets des Haushalts.
- Ohne eigene Konten ändert sich nichts.

## 0.3.31

- Haushalt: Benachrichtigungen je Person. Unter *Einstellungen → Haushalt* trägst du bei jeder Person ihren
  Benachrichtigungsdienst ein, zum Beispiel `notify.mobile_app_handy`.
  - Neue Buchungen auf einem eigenen Konto gehen nur an die Person, der es gehört.
  - Neue Buchungen auf gemeinsamen Konten gehen an alle.
  - Hat eine Person keinen eigenen Dienst, gilt für ihre Konten weiter der Dienst aus der Konfiguration.
- Warnungen, Monatsabschluss, Sensoren und Ereignisse gelten weiter für den ganzen Haushalt und gehen an den Dienst
  aus der Konfiguration.

## 0.3.30

- Haushalt, zweite Stufe: Ausgaben teilen und ausgleichen.
  - Hat jemand etwas für den Haushalt vom eigenen Konto bezahlt, öffnest du die Buchung und wählst „Mit dem Haushalt
    teilen". Die anderen schulden dem Zahler dann ihren Anteil.
  - Geteilt wird zu gleichen Teilen oder nach dem Anteil, den du je Person unter *Einstellungen → Haushalt*
    einstellst, zum Beispiel 60 und 40. Mit 0 trägt eine Person nichts mit.
  - Unter *Einstellungen → Haushalt → Ausgleich* steht, wer wem wie viel schuldet. Eine Überweisung oder Barzahlung
    trägst du dort als Zahlung ein.
  - Die Mobile-App zeigt ab 0.3.23, was zwischen dir und den anderen offen ist.
- Von einer geteilten Buchung sehen die anderen Datum, Empfänger, Betrag und ihren Teil, sonst nichts vom Konto.
- Kassensturz bucht beim Teilen und Ausgleichen nichts um. Kontostände, Auswertung und Budgets bleiben, wie sie sind.

## 0.3.29

- Haushalt: Die Übersicht für die App nennt je Konto, ob es ein eigenes oder ein gemeinsames ist, und wer angemeldet
  ist. Die Mobile-App zeigt das ab 0.3.22 auf der Kontenseite.

## 0.3.28

- Haushalt für Paare und Familien, erste Stufe:
  - Unter *Einstellungen → Haushalt* legst du an, wer mitmacht.
  - Jedes Konto gehört einer Person oder allen gemeinsam. Das stellst du im Konto unter „Gehört" ein.
  - Jedes Handy wird beim Koppeln einer Person zugeordnet; bei schon gekoppelten Handys geht das nachträglich
    unter *Mobile Geräte*.
  - In der App sieht jede Person ihre eigenen Konten und die gemeinsamen – mit allem, was daran hängt: Buchungen,
    Belege, Verträge, Sparziele, Auswertung, Prognose und Vermögen. Fremde Konten lassen sich von dort auch nicht
    ändern.
  - Ein Bargeld-Konto, das jemand in der App anlegt, gehört dieser Person.
- Die Oberfläche in Home Assistant bleibt die Verwaltung des Haushalts und zeigt alles. Sensoren und
  Benachrichtigungen gelten weiter für den ganzen Haushalt.
- Solange kein Konto einer Person gehört, ändert sich nichts.

## 0.3.27

- Kassensturz ordnet mehr Buchungen von selbst zu:
  - Das Wörterbuch kennt gut 400 weitere Händler und Begriffe des Alltags, von Bäckerei über Krankenkasse bis
    Fahrschule.
  - Gelernt wird nicht mehr nur am Namen, sondern auch an Gläubiger-ID und IBAN. Wer unter wechselnden Namen
    abbucht, wird trotzdem wiedererkannt.
  - Steht nur PayPal, Klarna oder SumUp als Empfänger da, zählt der Händler aus dem Verwendungszweck. Damit lassen
    sich auch diese Buchungen lernen.
- Vorschläge beim Zuordnen: Kommt ein Wort bei mindestens drei verschiedenen Empfängern vor und gehört fast immer
  zur selben Kategorie, schlägt Kassensturz sie für neue Empfänger mit diesem Wort vor (in der Mobile-App ab 0.3.21).
- Nach dem Update werden alle nicht von Hand gesetzten Buchungen einmal neu zugeordnet.

## 0.3.26

- Die Erinnerung an eine ablaufende Bankfreigabe kommt früher und dreimal: 14, 7 und 2 Tage vorher, jeweils in der
  Übersicht und als Mitteilung.
- Für die Mobile-App (ab 0.3.20): Vermögensverlauf der letzten Monate.

## 0.3.25

- Für die Mobile-App (ab 0.3.19): neue Buchungen seit dem letzten Besuch je Gerät, dazu die Steuerübersicht und die
  Garantien zum Ansehen.

## 0.3.24

- Für die Mobile-App (ab 0.3.18): Liste der Buchungen ohne richtige Kategorie, die größten zuerst, und
  Budget-Vorschläge aus den Ausgaben der letzten vollen Monate.

## 0.3.23

- Die Mobile-App zeigt den Stand des Bankabrufs und kann ihn anstoßen (ab App 0.3.17): Enable Banking mit laufender
  Freigabe und FinTS-Zugänge mit gespeicherter PIN, höchstens alle 30 Minuten. Braucht eine Bank eine TAN, bleibt
  der Abruf der Oberfläche in Home Assistant vorbehalten.

## 0.3.22

- Vollständige Sicherung: *Einstellungen → Daten → Vollständige Sicherung* lädt Datenbank und Belege als eine
  ZIP-Datei, mit Prüfsumme für jede Datei. Eine leere Installation übernimmt sie beim Start aus dem Eingangsordner.
- Neuer Abschnitt *Einstellungen → Zustand*: Datenbank, Sicherungskopien und Belege auf einen Blick. „Jüngste
  Sicherung prüfen“ öffnet die Kopie und kontrolliert sie vollständig.
- Die Datenbank wird bei jedem Start geprüft. Ein Fehler erscheint als Hinweis in der Übersicht und als Mitteilung.
- Die Datenbank trägt jetzt eine Versionsnummer ihres Aufbaus. Eine ältere App warnt, wenn die Daten von einer
  neueren stammen.
- Hinweis, wenn zu einem Beleg die Datei fehlt.

## 0.3.21

- Die Mobile-App kann ein Konto für Bargeld anlegen (ab App 0.3.16). Andere Kontoarten bleiben der Oberfläche in
  Home Assistant vorbehalten.
- Neue Kontoart „Bargeld“.

## 0.3.20

- Garantie an Käufen: In jeder Ausgabe lässt sich „Garantie bis“ setzen, mit 2, 3 oder 5 Jahren ab Kauf oder einem
  eigenen Datum. Auch in der Mobile-App (ab 0.3.15).
- Neue Übersicht unter *Einstellungen → Garantien*: laufende Garantien nach Ablauf sortiert, dazu die zuletzt
  abgelaufenen.
- Erinnerung 30 Tage vor dem Ende, in der Übersicht und als Mitteilung, mit Hinweis, wenn der Beleg fehlt.

## 0.3.19

- Die Mobile-App kann Buchungen für die Steuererklärung markieren und Belege anhängen, ansehen und entfernen
  (ab App 0.3.14).

## 0.3.18

- Neues Zeichen: ein K mit Pfeil nach oben, in App-Icon, Logo, Kopfzeile und als Symbol im Browser-Tab.

## 0.3.17

- Buchungen lassen sich für die Steuererklärung markieren (Handwerkerleistung, haushaltsnahe Dienstleistung,
  Arbeitsmittel, Spende, Versicherung, Krankheitskosten, Kinderbetreuung, Sonstiges).
- Neue Übersicht unter *Einstellungen → Steuer*: Summen je Art und Jahr, Hinweis auf fehlende Belege, Export als CSV.
- Belege an Buchungen: Fotos und PDF bis 10 MB, zehn je Buchung. Der Dateityp wird am Inhalt geprüft.

## 0.3.16

- Neue Sensoren für Home Assistant: Vermögen mit seinen Teilen, Ersparnisse, Schulden, Rücklage für Jahreskosten
  und ein Sensor je Sparziel.
- Kontostand, Konten, Vermögen, Ersparnisse und Schulden führen eine Langzeitstatistik in Home Assistant.
- Ereignisse für Automationen: `kassensturz_neue_buchungen`, `kassensturz_gehalt_eingegangen`,
  `kassensturz_grosse_abbuchung` und `kassensturz_budget_schwelle` (80 % und 100 %, je einmal im Monat).
  Beispiele stehen in der Dokumentation.
- Neue Optionen `events` (Standard: an) und `large_transaction` (Standard: 500 €).

## 0.3.15

- Sparziele: Name, Zielbetrag, optional Datum und Konto. Mit Konto zählt dessen Stand als gespart, mehrere Ziele am
  selben Konto teilen ihn der Reihe nach; ohne Konto pflegst du den Betrag selbst. Mit Datum zeigt Kassensturz die
  nötige Monatsrate. Anlegen und ändern auf der Budgetseite.
- Jahreskosten: Viertel-, halb- und jährliche Verträge werden über ihren Abstand verteilt. Die Budgetseite zeigt, was
  dafür heute zurückgelegt sein sollte und was das im Monat ausmacht.
- Neue Einstellung „Rücklage … von frei verfügbar abziehen“ (Standard aus): zieht diesen Betrag von „frei verfügbar“ ab
  und wirkt damit auch auf „Kann ich mir das leisten?“.
- Der Monatsabschluss in Worten erscheint nur noch für abgeschlossene Monate.
- Mobile-Schnittstelle: Die Übersicht enthält `goals` und `forecast.reserve`; Fähigkeit `goals`.

## 0.3.14

- „Kann ich mir das leisten?“ auf der Übersicht: Betrag eingeben, Kassensturz sagt „Ja“, „Knapp“ oder „Nein“ und
  zeigt, was bis zum Gehalt pro Tag bleibt. Gerechnet wird mit Kontostand, festen Abbuchungen, dem üblichen
  Alltagsverbrauch und der Warnschwelle.
- Monatsabschluss in Worten auf der Budgetseite: gespart, Sparquote, Abweichung vom Schnitt der letzten drei Monate,
  auffällige Kategorien, größte Einzelausgabe.
- In der ersten Woche des Monats kommt der Abschluss des Vormonats als Benachrichtigung (abschaltbar mit
  `notify_month_review`).
- Mobile-Schnittstelle: `GET /api/v1/afford`, die Auswertung enthält den Monatsabschluss; Fähigkeiten `afford` und
  `review`.
- Budgetseite: Die Summenzeile „Überschuss“ steht wieder sauber in einer Zeile; dort erschien fälschlich „FREI VERFÜGBAR“.

## 0.3.13

- Selbsttest des Kontostands: Nach jedem Bankabruf prüft Kassensturz, ob sich der Stand der Bank genau um die neu
  abgerufenen Buchungen geändert hat. Bleibt über mindestens drei Tage ein Rest, erscheint der Hinweis „Kontostand …
  passt nicht“ mit dem Betrag, auch als Benachrichtigung. Vorgemerkte Umsätze gleichen sich beim Buchen aus und lösen
  nichts aus.
- Das betroffene Konto trägt die Marke „passt nicht“; im Konto lässt sich der Hinweis nach der Prüfung ausblenden.

## 0.3.12

- Neue Kontoarten: Sparkonto, Festgeld, VL / Bausparen, Immobilie und Kredit. Festgeld, VL, Immobilie und Kredit
  führst du wie das Depot über eingetragene Werte, jeder Eintrag bleibt erhalten. Alle zählen zum Vermögen, aber nicht
  zu „frei verfügbar“ und zur Prognose.
- Kredite: Du trägst die Restschuld ein, sie zählt im Vermögen als Minus. Die Kontenseite zeigt, um wie viel sie seit
  dem letzten Eintrag gesunken ist.
- Festgeld und Kredit mit Datum („Fällig am“, „Läuft bis“); 30 Tage vorher erscheint ein Hinweis, auch als
  Benachrichtigung.
- Vermögen nach Alltag, Rücklagen, Depots, Immobilien und Krediten, dazu eine Verlaufslinie über bis zu zwölf Monate.
  Der Verlauf beginnt erst, wenn für alle Konten Daten vorliegen, damit ein neu erfasstes Konto nicht wie ein Sprung
  aussieht.

## 0.3.11

- Kassensturz lernt aus Korrekturen: Änderst du bei einer Buchung die Kategorie, merkt es sich den Empfänger und ordnet
  alle ähnlichen Buchungen genauso zu, alte wie künftige. Eine neuere Korrektur ersetzt die ältere, Einnahmen und
  Ausgaben werden getrennt gelernt. Eigene Regeln haben Vorrang. Zahlungsdienste wie PayPal oder Klarna als Empfänger
  werden nicht gelernt, weil dahinter viele Händler stehen.
- Einstellungen → „Gelernt“ zeigt die gemerkten Empfänger; „Vergessen“ nimmt einen Eintrag zurück.
- Gilt auch für Änderungen aus der Mobile-App (Fähigkeit `categories.learn`); mit `learn: false` bleibt es bei der
  einen Buchung.

## 0.3.10

- Verträge aus der Mobile-App ändern: `PATCH /api/v1/contracts/{schlüssel}` mit `status` (erkannt, bestätigt,
  gekündigt, ausgeblendet) oder `price_change_ack: true`. Beim Status „gekündigt“ wird das Datum gesetzt.
- Kündigungsschreiben für die App: `POST /api/v1/contracts/{schlüssel}/letter` mit `mode` (`ordentlich`, `sonder`,
  `termin` mit Datum). Es ist dasselbe Schreiben wie in der Web-Oberfläche, mit Name und Anschrift aus den
  Einstellungen; gespeichert oder verschickt wird nichts.
- Die Vertragsliste der Mobile-Schnittstelle enthält die Preisänderung und ob der Vertrag von Hand angelegt ist,
  weiterhin ohne Kundennummer, Anschrift und Notizen. Neue Fähigkeit `contracts.write`, höchstens 30 Änderungen pro
  Minute.

## 0.3.9

- Budgets aus der Mobile-App setzen, ändern und entfernen: `PUT /api/v1/budgets/{kategorie}` mit `limit_cents`
  (0,01 € bis 100.000 €, `null` entfernt). Nur für Ausgabenkategorien, nur mit gekoppeltem Gerät, höchstens 60
  Änderungen pro Minute. Neue Fähigkeit `budgets.write`.
- Kategorienliste der Mobile-Schnittstelle enthält das Budget je Kategorie.

## 0.3.8

- Depot als Kontoart: Du trägst den Gesamtwert ein, jeder Eintrag bleibt erhalten (einer je Tag). Die Kontenseite zeigt
  Wert, Stand und Veränderung seit dem letzten Eintrag. Depots zählen nicht zu „frei verfügbar“ und zur Prognose.
- Kontenseite mit „Vermögen“: alle Konten mit bekanntem Stand, aufgeteilt in Alltag, Rücklagen und Depots.
- Neue Konten werden hinten einsortiert; Tagesgeld und Depot starten außerhalb der Prognose.
- Mobile-Schnittstelle: Konten melden zusätzlich `in_forecast` und beim Depot den vorherigen Wert.

## 0.3.7

- Mitteilung bei neuen Buchungen: Was der tägliche Abruf (FinTS, Open Banking) oder der Eingangsordner neu bringt,
  meldet Kassensturz über Home Assistant, eine Meldung je Abruf mit bis zu fünf Buchungen. Selbst importierte oder
  angelegte Buchungen werden nicht gemeldet, ebenso wenig der Bestand beim ersten Start. Abschaltbar mit
  `notify_new_transactions`.
- Beispieldaten: Die Netflix-Preiserhöhung wird jetzt an jedem Tag des Monats erkannt, bisher nur bis zum 11.

## 0.3.6

- Umzug in eine andere Installation, etwa von der lokalen App zur Installation über GitHub: *Einstellungen → Daten →
  Datenbank für Umzug* lädt eine vollständige Kopie herunter. Eine neue Installation ohne Konten und Umsätze übernimmt
  sie beim Start aus dem Eingangsordner (`umzug/kassensturz-umzug.sqlite`) und löscht die Datei danach. Eine
  Installation mit Daten wird nie überschrieben. PINs und der Enable-Banking-Schlüssel ziehen nicht mit um.

## 0.3.5

- Web-Oberfläche im selben Stil wie die Mobile-App („Klar“): Weiß, Tinte, ein Blau, keine grauen Flächen und keine
  Schatten. Schriften Inter und Space Grotesk statt Archivo. Hell und dunkel. Aufbau und Verhalten sind unverändert.
- Reiterleiste am Handy als flache Leiste am unteren Rand.

## 0.3.4

- Beim Beenden meldet die App jetzt den Rückgabewert 0. Bisher schloss sie zwar sauber, endete aber mit 143, und
  Home Assistant schrieb bei jedem Stopp „SIGTERM nicht behandelt“ ins Protokoll.
- Web-Oberfläche am Handy: Kopfzeile mit Schriftzug und Einstellungen ist wieder sichtbar, die Reiterleiste sitzt
  unten. Bisher lag die Leiste oben über der Kopfzeile, die Einstellungen waren am Handy nicht erreichbar.
  Der Zugang zu den Einstellungen ist dort jetzt beschriftet.
- Wird ein Konto gelöscht, verschwinden jetzt auch seine erkannten Verträge, selbst wenn sie bestätigt oder mit
  einer Notiz versehen waren. Bisher blieben sie ohne Konto stehen und ließen sich nicht entfernen. Von Hand
  angelegte Verträge bleiben erhalten.
- Bankvorlage für 1822direkt (eigene BLZ 50050222 für FinTS).
- Übersicht: kein doppelter Punkt mehr hinter dem Gehaltsdatum.

## 0.3.3

- Mobile App: neue Schnittstelle für die Auswertung – Ausgaben eines Monats nach Kategorie, Einnahmen und Ausgaben
  der letzten zwölf Monate und der Verlauf des Kontostands mit Prognose. Es verlassen nur Namen und Beträge den Server.

## 0.3.2

- Mobile App: Umsätze lassen sich durchsuchen (Empfänger, Verwendungszweck, Notiz) und auf Einnahmen oder Ausgaben
  einschränken. Umbuchungen zwischen eigenen Konten zählen dabei wie in der Web-Oberfläche nicht mit.

## 0.3.1

- **Überwachung:** Antwortet die App nicht mehr oder steht der Zeitplan für Abruf und Eingangsordner länger als
  15 Minuten, startet Home Assistant sie neu (Watchdog über `/healthz`, nur lokal erreichbar, ohne Finanzdaten).
- **Eigene Sicherungskopien:** Einmal am Tag und vor dem ersten Start einer neuen Version legt die App eine in sich
  stimmige Kopie der Datenbank in `/data/backups` ab. Aufbewahrt werden die letzten 7 Tageskopien und die letzten
  3 Kopien vor einem Versionswechsel.
- **Konsistente Home-Assistant-Backups:** Home Assistant hält die App während einer Sicherung kurz an (`backup: cold`).
  Vorher wurde die SQLite-Datenbank im laufenden Betrieb gesichert; im WAL-Modus konnten Datenbankdatei und
  Schreibprotokoll dabei zu unterschiedlichen Zeitpunkten kopiert werden.
- Beim Beenden schreibt die App das Schreibprotokoll in die Datenbank und schließt sie. Offene Anfragen bekommen dafür
  höchstens 5 Sekunden, weniger als die 10 Sekunden, nach denen Home Assistant eine App hart beendet.
- Getestet mit Python 3.15, der Version im Add-on-Image.

## 0.3.0

- Mobile App: Konten, Kategorien und Verträge direkt vom Server; die App führt keine eigenen Bestände mehr.
- Mobile App: Umsätze von Hand anlegen, ändern und löschen – auf Konten ohne Bankabruf (zum Beispiel Bargeld).
  Bei Bankumsätzen lassen sich Kategorie und Notiz ändern; löschen lassen sie sich nicht.
- Kein doppeltes Buchen: Wird eine Anfrage nach einem Verbindungsabbruch wiederholt, legt der Server den Umsatz
  nur einmal an. Ein späterer Datei-Import desselben Umsatzes erkennt die von Hand angelegte Buchung als vorhanden.
- Mobile App: Geht die Antwort beim Erneuern der Anmeldung durch einen Verbindungsabbruch verloren, darf das Gerät
  es genau einmal wiederholen – höchstens zehn Minuten nach dem ersten Versuch – und bleibt gekoppelt.
- Sicherheit: Jede weitere Wiederverwendung eines ersetzten Anmelde-Tokens sperrt das Gerät und entwertet alle
  seine Tokens. Das gilt auch, wenn ein durch die Wiederholung ungültig gewordenes Token vorgelegt wird. Ein
  gesperrtes Gerät wird in den Einstellungen unter „Mobile Geräte“ neu gekoppelt.
- Abgelaufene Anmelde-Tokens werden einen Tag nach Ablauf aus der Datenbank gelöscht.
- Mobile App: verständliche Fehlermeldung, wenn die Anfrage aus einem nicht freigegebenen Netz kommt.
- Datenbank: eine zusätzliche Spalte für die Anfragekennung; bestehende Buchungen bleiben unverändert.
- Einstellungen der App: Beschreibungen für die drei Optionen der Mobile-Verbindung ergänzt.

## 0.2.1

- Kündigungsassistent: Anbieter-Kontakt suchen und nach Prüfung übernehmen, Kündigungs-E-Mail vor dem Versand
  bearbeiten, Versand und Anbieterbestätigung ausdrücklich bestätigen, Verlauf je Vertrag, Kündigung abbrechen.
- Kündigungsfristen: anstehende Fristen in der Vertragsübersicht, gestaffelte Erinnerungen in Home Assistant mit
  einstellbaren Abständen, Erinnerung an nicht bestätigte Kündigungen und zentrale Liste offener Kündigungen.
- Mobile App koppeln: Einmal-QR-Code in den Einstellungen für die konfigurierte HTTPS-Adresse, Geräteverwaltung und
  lesender Zugriff auf Übersicht und Buchungen.
- CSV-Export enthält aufgeteilte Buchungen und ist gegen Tabellen-Formeln abgesichert.
- Vertragserkennung fasst Zahlungen vom selben Tag nicht mehr zusammen; exakte Zuordnung beim Import korrigiert.
- Oberfläche überarbeitet: neues Farbschema und besseres Layout auf breiten Bildschirmen.
- Sicherheit: Upload- und ZIP-Grenzen, Secret-Dateien mit eingeschränkten Rechten, Prüfung des Open-Banking-Rückrufs.

## 0.2.0

- Open Banking über Enable Banking: Banken ohne FinTS (zum Beispiel N26) automatisch abrufen, täglich und von Hand,
  mit Erinnerung vor Ablauf der Freigabe und Erneuern ohne neue Konten.
- Eingangsordner `/share/kassensturz`: Kontoauszug-Dateien werden automatisch erkannt, dem richtigen Konto zugeordnet und
  importiert; unklare Dateien lassen sich in der Oberfläche zuordnen.
- „Bank verbinden“ führt jetzt zur Wahl zwischen Open Banking und FinTS.
- Begriffe an Home Assistant angepasst (App statt Add-on).

## 0.1.0

- Erste Version: FinTS-Abruf mit TAN-Dialog, Datei-Import (CSV, CAMT, MT940), Kategorien und Regeln, Aufteilen von
  Buchungen, Vertragserkennung, Budgets, Prognose, Kündigungsschreiben, Sensoren und Benachrichtigungen in Home Assistant.
