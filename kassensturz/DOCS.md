# Kassensturz

Kassensturz ist ein Haushaltsbuch für Home Assistant. Es sammelt die Umsätze deiner Konten, ordnet sie Kategorien zu,
erkennt Verträge und Abos und rechnet aus, wie viel bis zum nächsten Gehalt noch frei ist. Alle Daten bleiben auf deinem
Home-Assistant-Gerät.

![Kassensturz: Übersicht](https://raw.githubusercontent.com/uekala/kassensturz/main/docs/screenshot.png)

## Erste Schritte

1. App starten, unter *Info* „In der Seitenleiste anzeigen“ einschalten und **Kassensturz** öffnen.
2. Eine Bank per Open Banking oder FinTS verbinden, eine Kontoauszug-Datei importieren oder erst einmal die Beispieldaten laden.
3. Für Konten ohne Saldo in der Datei (zum Beispiel Kreditkarten) einmal den aktuellen Kontostand eintragen.

Nach etwa drei Monaten Umsätzen erkennt Kassensturz die meisten Verträge von selbst.

## Was die Übersicht zeigt

Oben steht die Rechnung, die der App den Namen gibt: Kontostand heute, minus feste Abbuchungen bis zum nächsten
Gehalt, ergibt den Betrag, der für den Alltag frei ist. Darunter der Verlauf der letzten 30 Tage mit Prognose für die nächsten
45 Tage. Die Prognose rechnet erkannte Verträge zum jeweiligen Termin ein und für alles andere deine typischen Alltagsausgaben
der letzten drei Monate.

In die Summe fließen alle Konten ein, bei denen „Zählt zum Kontostand und zur Prognose“ aktiv ist. Tagesgeldkonten sind
standardmäßig ausgenommen.

**Wie alt die Zahlen sind:** Jede Summe ist nur so aktuell wie das älteste Konto darin. Hat ein Konto zu lange nichts
bekommen, steht es unter dem Kontostand mit seinem Tag („Stand: Kreditkarte vom 6. Nov.“): ein Konto mit Bankabruf nach
drei Tagen ohne Abruf, ein von Hand gepflegtes nach einer Woche. Dazu kommen Hinweise:

- *Bankabruf steht: Schlüssel fehlt* – der private Schlüssel von Enable Banking ist nicht mehr da (nach einer
  Wiederherstellung oder Neuinstallation). Der Hinweis öffnet das Hochladen; die Freigaben der Banken bleiben.
- *… seit N Tagen kein Abruf* – der tägliche Abruf scheitert oder ist nicht gelaufen. Der Grund steht unter *Konten* beim
  Bankzugang. Eine einzelne verpasste Nacht meldet Kassensturz nicht.
- *… wird nicht mehr abgerufen* – die Bank hat die Anmeldung per FinTS abgelehnt; Kassensturz versucht es nicht von selbst
  wieder, damit der Zugang nicht gesperrt wird.
- *…: Stand vom …* – ein Konto ohne Bankabruf hat seit mehr als 35 Tagen nichts bekommen, also länger als einen
  Abrechnungsmonat. Tippen öffnet das Eintragen des Stands.

Die ersten drei kommen auch als Benachrichtigung, höchstens einmal pro Woche. Ein Konto ohne Guthaben, auf dem seit 90
Tagen nichts gebucht wurde, gilt als ruhend und wird nicht genannt. Bargeld und Taschengeld zählen hier nicht.

**Alltag ohne Ausreißer:** „Für den Alltag gibst du sonst rund … im Monat aus“ und die Prognose rechnen mit deinen
gewöhnlichen Ausgaben. Hast du den Alltag selbst festgelegt oder ausgeschaltet, steht das stattdessen da. Eine einzelne Ausgabe ab 500 €, die kein Vertrag ist und sich bei diesem Empfänger in keinem
anderen Monat des letzten halben Jahres wiederholt (die Küche, die Anzahlung fürs Auto), bleibt dabei außen vor. Sie steht
weiter im Kontostand und in den Budgets des Monats; *Ohne N große Einzelausgaben* unter dem Betrag listet sie auf. Die
Budget-Vorschläge lassen sie ebenfalls weg. Steht so etwas noch bevor, gehört es zu den geplanten Ausgaben.

**Woraus der Alltag besteht:** *So setzt sich das zusammen* unter dem Betrag öffnet die Rechnung: die letzten vollen
Monate (bis zu sechs) mit ihrer Summe, je Kategorie den üblichen Monat (den mittleren Wert dieser Monate; zusammen
ergeben sie die Zahl der Prognose) und die zwölf Empfänger mit den größten Summen im Schnitt. Was nur in einem Monat
anfällt, etwa eine Jahresversicherung, zählt so nicht im Alltag. Sieht so eine Zahlung nach Jahresbeitrag aus, bietet
die Prognose eines Girokontos an, sie als jährlichen Vertrag anzulegen. Ein Konto, das du nur von Hand auffüllst,
rechnet in seiner eigenen Prognose ohne Alltagsausgaben, nur mit den festen Zahlungen. Passt die Zahl nicht, liegt es fast immer an
einem dieser Empfänger:

- Es ist ein Übertrag auf ein eigenes Konto: in den Umsätzen der Kategorie „Umbuchung“ zuordnen.
- Es kommt regelmäßig: Dann gehört es zu den Verträgen und steht mit seinem Tag in der Prognose.
- Es ist kein Alltag (eine Geldanlage, eine Anschaffung in Raten, Geld an die Familie): *Herausnehmen*. Der Empfänger
  zählt weiter im Kontostand und in den Budgets, aber nicht mehr in der Prognose. Unter „Nicht mitgezählt“ steht er mit
  *Wieder mitzählen*.

**Überträge auf eigene Konten außerhalb der Prognose** zählen als feste Abbuchung: die Sparrate aufs Tagesgeld oder die
Monatsrate an eine Kreditkarte, die nicht in der Prognose steht. Erkannt wird, was in mindestens zwei der letzten drei
vollen Monate genau einmal und in ähnlicher Höhe kam und zuletzt im Vormonat oder schon in diesem Monat. In „Als Nächstes“
heißt die Zeile „Übertrag an …“. Zwischen Konten, die beide in der Prognose zählen, bleibt es eine Umbuchung.

**Kreditkarte in Raten:** Eine Kreditkarte in der Prognose zählt mit ihrem ganzen Minus gegen „frei verfügbar“, als würde
alles bis zum nächsten Gehalt eingezogen. Für Karten, die jeden Monat ganz abgerechnet werden, stimmt das. Ist das Minus
deutlich größer als alles, was in den letzten sechs Wochen mit der Karte bezahlt wurde, fragt Kassensturz nach: *Aus der
Prognose nehmen* oder *So lassen*. Außerhalb der Prognose steht das Minus der Karte bei den Schulden im Vermögen, und
nur deine regelmäßige Zahlung an die Karte zählt als feste Abbuchung. Einkäufe mit der Karte zählen weiter in den Budgets.

**Dispokredit:** Beim Girokonto öffnet der Knopf „Dispo“ den Dispo-Rahmen und den Dispozins (ab 0.3.178, App 0.3.113;
beim Anlegen eines Kontos stehen beide im Formular). Liefert deine Bank den Rahmen beim Abruf mit, trägt Kassensturz ihn
ein; per Open Banking fragt es höchstens alle 7 Tage danach. Was du von Hand einträgst, überschreibt der Abruf nie.
Leerst du das Feld, gilt beim nächsten Abruf wieder der Wert der Bank. Den Zinssatz liefert der Abruf nicht, er steht im
Kontoauszug oder im Online-Banking. „Zinssatz suchen“ schlägt Sätze von der Website deiner Bank vor, mit Link und Zitat:
An die Suchmaschine DuckDuckGo geht dabei nur der Name der Bank, danach ruft Kassensturz die gefundenen Seiten der Bank
ab. Gespeichert wird erst mit „Speichern“; es gilt der Satz im Kontoauszug. Das Konto zeigt dann, was bis zum Ende des Rahmens noch geht und was
ein Minus ungefähr an Zinsen im Monat kostet; die Bank rechnet taggenau und bucht meist zum Quartalsende ab. Zusätzlich
zur Warnung für alle Konten zusammen rechnet Kassensturz für jedes Girokonto in der Prognose eine eigene Prognose:
Verträge und geplante Ausgaben dieses Kontos, regelmäßige Überträge (auch zwischen eigenen Konten) und seine
Alltagsausgaben, bis zum nächsten Gehalt (mindestens eine Woche). Rutscht es ins Minus oder über den Rahmen, gibt es
einen Hinweis mit Datum und tiefstem Stand. „Überziehung droht“ heißt: Ein Dispo-Rahmen ist eingetragen, oder schon
die festen Zahlungen ziehen das Konto ins Minus. „Rechnerisch knapp“ ist nur ein Hinweis: Erst die üblichen
Alltagsausgaben des Kontos ziehen es ins Minus, etwa bei einem Konto, das du ab und zu von Hand auffüllst. Beim Konto
lässt sich die Warnung abschalten. Ist ein Girokonto heute schon im Minus, kommt der Hinweis immer. Verträge ohne Konto zählen in dieser Rechnung nicht. Ein Klick auf den Hinweis oder „Prognose“ beim Konto zeigt, woraus
sich die Rechnung zusammensetzt. Trifft die Automatik die Ausgaben eines Kontos nicht, trägst du beim Konto „Ausgaben im
Monat“ von Hand ein (0 für keine). Käufe in „Sparen & Investieren“ und Raten ohne erkannten Vertrag stehen dort als
„Sparen und Raten“ getrennt vom Alltag; sie zählen weiter in der Prognose. Ein Minus bleibt im Vermögen unter „Alltag“; in der App steht der
genutzte Dispo zusätzlich bei den Krediten.

## Bankabruf per Open Banking

Banken müssen in der EU eine Schnittstelle für Kontoumsätze anbieten (PSD2) – auch Banken wie C24, N26 und Revolut, die kein
FinTS haben. Für sie ist Open Banking der einzige automatische Weg; *Bank verbinden → FinTS* klappt dort nie. Nutzen dürfen sie nur lizenzierte Dienste. Kassensturz verwendet dafür [Enable Banking](https://enablebanking.com):
Im „eingeschränkten Produktivmodus“ ist der Dienst für eigene Konten und private Nutzung kostenlos.

**Einmalig bei Enable Banking:**

1. Registrieren und im Control Panel unter *API applications* eine neue App anlegen: Umgebung *Production*, Redirect-URL
   `https://enablebanking.com/`, Schlüssel im Browser erzeugen lassen. Der Browser lädt eine `.pem`-Datei herunter.
2. Bei der App *Activate by linking accounts* wählen und deine Konten einmal verknüpfen. Nur so verknüpfte Konten lassen
   sich später abrufen.

**In Kassensturz:** *Konten → Open Banking einrichten*, App-ID und `.pem`-Datei eintragen. Danach *Bank verbinden*, Bank
auswählen, bei der Bank freigeben. Du landest anschließend auf der Seite von Enable Banking – die komplette Adresse aus der
Adresszeile kopierst du zurück in Kassensturz. Die Konten werden angelegt oder, wenn schon ein Konto mit derselben IBAN
existiert (etwa aus einem Datei-Import), mit diesem verknüpft.

**Abruf:** bis zu dreimal am Tag (ab der eingestellten Uhrzeit alle sechs Stunden, Option `syncs_per_day`) und jederzeit von
Hand. Lehnt eine Bank die zusätzlichen Abrufe ab, bleibt es bei dem, was sie erlaubt; das gilt nicht als Fehler. Beim ersten Abruf holt Kassensturz bis zu ein Jahr
Umsätze, sofern die Bank das erlaubt, sonst die letzten 89 Tage. Ohne dein Zutun erlauben Banken nur wenige Abrufe pro Tag.

**Freigabe erneuern:** Je nach Bank gilt die Freigabe bis zu 180 Tage. Eine Woche vor Ablauf erscheint ein Hinweis (auch als
Benachrichtigung); *Erneuern* führt durch dieselben Schritte, die Konten bleiben verknüpft.

**C24 Bank:** Anmeldung mit der Telefonnummer aus der C24-App und deiner C24-PIN, bestätigt wird in der C24-App. Die
Konten vorher auch bei Enable Banking unter *Link accounts* verknüpfen (Schritt 2 oben). Ein Tagesgeld-Pocket meldet C24
ohne eigene IBAN als Girokonto; Kassensturz erkennt es am Namen und legt es als Tagesgeld an. Andere Pockets bleiben
Girokonten, die Kontoart lässt sich jederzeit ändern.

Welche Banken Enable Banking anbindet, siehst du in der Bankauswahl. Manche stehen unter dem Land ihres Sitzes, PayPal
etwa unter Luxemburg. Für Banken, die dort fehlen, bleibt der Datei-Import; für Advanzia siehe unten.

**Klarna:** Enable Banking führt Klarna nur unter Schweden. Mit einem deutschen Klarna-Zugang klappt die Anmeldung
dort nicht (E-Mail und Postleitzahl werden abgelehnt), und auch sonst liefert diese Schnittstelle nur das Klarna-Konto,
nicht die Käufe auf Rechnung oder Raten. Klarna kommt deshalb per CSV-Import (siehe Tabelle unten).

Der private Schlüssel liegt nur auf dem Gerät und ist von Backups ausgenommen; nach einer
Wiederherstellung lädst du ihn einfach neu hoch.

**Schlüssel fehlt:** Ohne den Schlüssel ruft Kassensturz keine dieser Banken ab. Die Übersicht meldet das, und unter
*Konten → Open Banking* stehen die verbundenen Banken mit „wartet auf Schlüssel“. *Schlüssel hochladen* nimmt dieselbe
`.pem`-Datei wie bei der Einrichtung; die App-ID ist noch eingetragen, die Freigaben gelten weiter. Ist die Datei verloren,
legst du bei Enable Banking eine neue App an und gibst die Banken einmal neu frei.

## Bankabruf per FinTS

FinTS (früher HBCI) ist die Schnittstelle, über die auch Programme wie StarMoney oder Hibiscus Umsätze abrufen.
Sparkassen, Volks- und Raiffeisenbanken, ING, DKB, comdirect und viele weitere bieten sie an.

**Produkt-ID:** Seit 2019 akzeptieren Banken nur registrierte Programme. Die Registrierung bei der Deutschen Kreditwirtschaft
ist kostenlos (Formular auf [fints.org](https://www.fints.org/de/hersteller/produktregistrierung)); die Zuteilung kann bis zu
zwei Wochen dauern. Die erhaltene ID trägst du in der Konfiguration der App unter `fints_product_id` ein. Ohne Home Assistant
(Docker, Unraid) setzt du sie als Umgebungsvariable `KASSENSTURZ_FINTS_PRODUCT_ID`; sie hat Vorrang vor `options.json`.

**Bankzugang anlegen:** Unter *Konten → Bank verbinden → FinTS*. Du brauchst die Bankleitzahl (Stelle 5 bis 12 deiner IBAN),
deinen Anmeldenamen aus dem Online-Banking und die FinTS-Serveradresse deiner Bank. Für ING, DKB, comdirect und die
Volksbanken ist die Adresse vorbelegt. Sparkassen nennen sie auf ihrer Website unter „HBCI“ oder „FinTS“.

**TAN:** Beim ersten Abruf fragt Kassensturz nach deinem TAN-Verfahren. Bei App-Verfahren (pushTAN, SecureGo plus,
Banking to go, DKB-App, photoTAN-Push) bestätigst du einfach in der App; Kassensturz wartet darauf. chipTAN mit Flickercode
und photoTAN-Grafiken werden direkt angezeigt.

Startest du den Abruf in der Mobile-App, erscheinen dieselben Rückfragen dort in der Karte *Bankabruf*. Die PIN gibst du
nie am Handy ein; das geht nur für Zugänge mit gespeicherter PIN.

**Automatischer Abruf:** Wenn du beim Abruf „PIN speichern“ wählst, ruft Kassensturz täglich zur eingestellten Uhrzeit ab.
Die PIN liegt dann in `/data/secrets.json` auf dem Gerät – nicht verschlüsselt, aber von Home-Assistant-Backups ausgenommen.
Die meisten Banken verlangen alle 90 bis 180 Tage eine neue TAN-Freigabe; dann meldet sich Kassensturz per Benachrichtigung
und du startest den Abruf einmal von Hand.

## Datei-Import

Für Konten, die weder Open Banking noch FinTS abdecken, und als Alternative für alle anderen. Erkannt werden:

| Bank | Format | Wo zu finden (meist) |
|---|---|---|
| Sparkasse | CSV-CAMT, CSV-MT940, CAMT (XML/ZIP), MT940 | Umsätze → Export |
| Volksbank / Raiffeisenbank | CSV | Umsätze → Export |
| ING | CSV | Umsätze → Download |
| DKB | CSV | Umsätze → Export |
| comdirect | CSV | Umsätze → Export |
| 1822direkt | CSV | Umsätze → Export (CSV) |
| N26 | CSV | Web-App → Downloads |
| Revolut | CSV | Konto → Kontoauszug → Excel/CSV |
| PayPal | CSV | Aktivitäten → Kontoauszüge → Benutzerdefiniert |
| American Express | CSV | Umsätze → Herunterladen |
| Klarna | CSV | Dateiname mit „klarna“, Spalten lassen sich im Import zuordnen |
| Advanzia | PDF-Monatsabrechnung | siehe Abschnitt „Advanzia-Kreditkarte“ unten |
| Trade Republic | CSV (Transaktionsexport) | siehe Abschnitt „Trade Republic“ unten |
| alle anderen | CSV mit Datum und Betrag | Spalten lassen sich im Import zuordnen |

Kassensturz merkt sich die Spaltenzuordnung je Dateiformat. Überlappende Zeiträume sind kein Problem: Pro Tag und Betrag wird nur
übernommen, was noch fehlt – auch wenn dasselbe Konto mal per Datei und mal per FinTS gefüllt wird.

Bei Kreditkarten stehen Ausgaben in manchen Exporten ohne Minus. Kassensturz weist darauf hin; die Option
„Vorzeichen umkehren“ steht in der Spaltenzuordnung.

## Advanzia-Kreditkarte (gebührenfrei.de)

Advanzia hat kein FinTS und steht nicht in der Bankauswahl von Enable Banking (Stand Dezember 2026). Advanzia bietet
auch keinen CSV-Export. Kassensturz liest deshalb die Monatsabrechnung als PDF: im Portal von gebührenfrei.de
herunterladen und unter *Konten → Datei importieren* hochladen. Kassensturz nimmt jede Zeile mit Datum, Text und Betrag
als Umsatz und prüft die Summe an den Salden der Abrechnung (alter Saldo plus Umsätze gleich neuer Saldo). Passt sie,
steht ein Haken im Dialog; sonst steht dort die Abweichung, und du vergleichst die Buchungen mit der PDF, bevor du
importierst. Eine Abrechnung zweimal hochzuladen, fügt nichts hinzu.

In der Handy-App geht dasselbe unter *Konten → Kontoauszug importieren*: Datei wählen, fertig. Die App zeigt, wie viele
Buchungen neu sind und ob die Summe zur Abrechnung passt. Das gilt auch für CAMT, MT940 und CSV-Exporte, die Kassensturz
kennt oder die du in der Weboberfläche schon einmal zugeordnet hast. Die Datei wird dabei nicht in der App gespeichert.

Gut zu wissen: Andere PDFs liest Kassensturz nicht. Eine gescannte Abrechnung ohne Text geht nicht, ebenso eine mit
Passwort. Im Abgleich mit Finanzguru gilt ein so gepflegtes Konto als „per Datei gepflegt“; verglichen wird bis zur
letzten importierten Abrechnung.

**Erinnerung an die Rechnung:** Advanzia bucht den Rechnungsbetrag nicht ab; wer ihn nicht bis zur Frist überweist,
zahlt Zinsen. Beim Import merkt sich Kassensturz den neuen Saldo und die Frist aus der Abrechnung (steht keine darin,
rechnet es mit drei Wochen nach dem Rechnungsdatum und schreibt „geschätzt“ dazu). Fünf Tage vorher, am Tag davor und
am Tag selbst kommt ein Hinweis, danach einer als überfällig. Erledigt ist die Rechnung, sobald genug Geld angekommen
ist: eine Gutschrift auf dem Kartenkonto oder eine Überweisung von einem anderen Konto, in deren Empfänger oder
Verwendungszweck Advanzia oder gebührenfrei.de steht. Teilzahlungen zählen mit, der Hinweis nennt dann den Rest.

## Trade Republic

Trade Republic hat kein FinTS. Über Open Banking (Enable Banking) ist nur das Konto zu bekommen, und auch das nur mit
Betrag und Datum, ohne Empfänger und Verwendungszweck; das Depot gar nicht (Stand Dezember 2026). Seit April 2026
gibt es in der Trade-Republic-App aber einen **Transaktionsexport** als CSV: Profil oben rechts → *Kontoauszüge* →
*Transaktionsexport* → Zeitraum wählen → *Erstellen* und die Datei teilen. Kassensturz erkennt ihn von selbst, beim
Hochladen im Web, in der Handy-App und im Eingangsordner.

- **Kontobuchungen** (Einzahlungen, Überweisungen, Kartenzahlungen, Zinsen, Dividenden, Käufe und Verkäufe mit Gebühr
  und Steuer) gehen auf das Konto, das du wählst; beim ersten Mal legt Kassensturz „Trade Republic“ an. Gegenseite
  und Verwendungszweck sind dabei, die Kategorien greifen also wie bei jeder Bank.
- **Depot:** Jeder Kauf, Verkauf, Sparplan und Saveback mit Stückzahl landet im Depot „Trade Republic“. Gibt es schon
  ein Depot mit „Trade Republic“ im Namen, nimmt Kassensturz das; sonst legt es „Trade Republic Depot“ an. Die
  Stückzahl je Wertpapier ist die Summe aller Bewegungen, der Einstand folgt den Käufen (Verkäufe mindern ihn
  anteilig). Eine von Hand angelegte Position mit derselben ISIN wird übernommen. Den Kurs holt Kassensturz wie bei
  Positionen von Hand aus dem Netz. Positionen aus dem Export ändern sich nur mit dem nächsten Import.
- **Wichtig beim ersten Mal:** Wähle den Zeitraum ab Kontoeröffnung, sonst fehlen frühere Käufe und die Stückzahlen
  sind zu klein. Danach reicht jeweils der letzte Monat; überlappende Exporte zählen nichts doppelt.

Nicht übernommen werden Buchungen eines Junior-Depots und Buchungen in fremder Währung. Den Kontostand nennt der
Export nicht; trag ihn einmal von Hand ein, danach rechnet Kassensturz mit den Buchungen weiter.

## Umstieg von Finanzguru

Der Export aus Finanzguru bringt deine Historie und deine bisherigen Kategorien mit. Finanzguru schreibt alle Buchungen in
eine Excel-Datei (Funktion von Finanzguru Plus, zu finden bei den Buchungen). Diese Datei lädst du unter *Konten → Datei
importieren* hoch. Die CSV-Fassung desselben Exports geht genauso.

Der Dialog fragt zwei Dinge:

- **Konten:** Jedes Konto aus dem Export landet in einem vorhandenen Konto, in einem neuen oder gar nicht. Konten mit
  gleicher IBAN sind vorausgewählt. Hat das Zielkonto schon Buchungen aus Bankabruf oder Datei, füllt der Export nur die
  Zeit davor auf; ab dem ersten vorhandenen Umsatz bleibt die Bank die Quelle. So entsteht nichts doppelt, auch wenn
  Finanzguru eine Buchung einen Tag früher oder mit anderem Text führt.
- **Kategorien:** Zu jeder Kategorie aus Finanzguru wählst du eine von Kassensturz, legst sie neu an oder lässt
  Kassensturz selbst zuordnen. Was du zuordnest, behält seine Kategorie; in der Buchung steht dann „aus Finanzguru
  übernommen“. Mit *Automatisch zuordnen* gibst du eine einzelne Buchung wieder frei. Umbuchungen aus Finanzguru bleiben
  Umbuchungen.

Mit *Daraus lernen* merkt sich Kassensturz Empfänger, die in Finanzguru mindestens zweimal und fast immer in derselben
Kategorie lagen. Das wirkt wie eine eigene Korrektur: Es gilt für vorhandene und künftige Buchungen und steht unter
*Einstellungen → Gelernt*. Was du in Kassensturz schon selbst korrigiert hast, bleibt.

### Vor dem Kündigen abgleichen

*Konten → Mit Finanzguru abgleichen* liest einen frischen Export und ändert nichts. Je Konto aus Finanzguru prüft
Kassensturz:

- ob es das Konto in Kassensturz gibt und ob Kassensturz es selbst bei der Bank abruft (Open Banking oder FinTS),
- ob Kassensturz alles hat, was Finanzguru bis vor zwei Tagen gebucht hat (sonst hängt der Abruf),
- ob im Zeitraum, in dem beide Buchungen haben, jede Buchung aus Finanzguru auch in Kassensturz steht (gleicher Betrag,
  höchstens drei Tage auseinander); was fehlt, steht mit Tag, Betrag und Empfänger da,
- ob der letzte Kontostand aus dem Export zum Stand in Kassensturz am selben Tag passt (nur wenn die Spalte „Kontostand“
  mitläuft).

Erwartete Buchungen mit Datum in der Zukunft, die Finanzguru Plus mit exportiert, zählen nicht. Konten, die du in
Finanzguru von Hand führst (etwa Bargeld), muss Kassensturz nicht abrufen.

Steht oben „Kassensturz hat alles, was Finanzguru hat“, kannst du kündigen. Ordnet Kassensturz ein Konto falsch oder gar
nicht zu, öffnest du die Datei über *Datei importieren*, wählst beim Konto das Ziel oder *Nicht übernehmen* und tippst
auf *Nur abgleichen*. Tipp: Nach dem Kündigen bleibt Finanzguru Plus meist bis zum Ende des bezahlten Zeitraums; ohne
Plus zeigt Finanzguru nur noch drei Monate Historie. Den letzten vollständigen Export also vorher ziehen.

Gut zu wissen:

- Der Kontostand vorhandener Konten ändert sich nicht. Ein neues Konto bekommt den letzten Stand aus dem Export nur, wenn
  die Spalte „Kontostand“ nachweislich von Buchung zu Buchung mitläuft; sonst trägst du ihn einmal ein.
- Dieselbe Datei ein zweites Mal zu übernehmen, fügt nichts hinzu.
- Für die alten Buchungen kommt keine Mitteilung, und der Selbsttest des Kontostands zählt sie nicht als neu.
- Neue Konten gehören zunächst allen im Haushalt. Den Besitzer stellst du danach im Konto ein.
- Verträge erkennt Kassensturz aus den Buchungen selbst; mit mehr Historie werden es meist mehr.
- Buchungen in fremder Währung überspringt der Import, wie bei anderen Dateien auch.
- Notizen aus Finanzguru stehen danach als Notiz an der Buchung. Tags hängt der Import als Text an die Notiz an
  („Tags: …“), damit sie nicht verloren gehen.
- Aufgeteilte Buchungen: Finanzguru schreibt die Buchung („Original“) und darunter ihre Teile („Teilbuchung“,
  „Restbetrag“). Übernommen wird nur die Buchung selbst, damit nichts doppelt zählt. Ergeben die Teile zusammen genau
  ihren Betrag, bleibt sie aufgeteilt; sonst kommt sie ohne Aufteilung. Der Dialog nennt beides.

Liegt der Export im Eingangsordner, importiert Kassensturz ihn nicht von selbst. Er erscheint unter *Konten →
Eingangsordner* mit dem Knopf *Zuordnen*, der denselben Dialog öffnet.

## Eingangsordner

Damit Dateien nicht von Hand hochgeladen werden müssen, überwacht Kassensturz den Ordner `/share/kassensturz`
(Option `import_folder`). Was dort landet, wird innerhalb einer Minute importiert und danach nach `importiert/` verschoben.
Das gilt für CSV, CAMT, MT940, den Transaktionsexport von Trade Republic und die Monatsabrechnung der
Advanzia-Kreditkarte als PDF.

- **iPhone:** Export in der Bank-App teilen → *In Dateien sichern* → Server `homeassistant.local`, Freigabe `share`, Ordner
  `kassensturz`. Den Server fügst du einmal in der Dateien-App unter *Mit Server verbinden* hinzu (Samba-App in Home
  Assistant nötig).
- **Android:** am einfachsten über die Kassensturz-App: In der Bank-App oder unter *Downloads* die Datei *Teilen* →
  *Kassensturz*. Die App schickt sie direkt an den Server, wie *Konten → Kontoauszug importieren*. Sonst mit einer
  Datei-App, die SMB kann, oder einer Sync-App, die in die Freigabe schreibt.
- **Rechner:** per Samba nach `\\homeassistant.local\share\kassensturz` kopieren.

Das Konto erkennt Kassensturz an der IBAN in der Datei, an einer früheren Zuordnung desselben Dateiformats oder am Format
(PayPal, Amex, N26 …), wenn es genau ein passendes Konto gibt. Kann es nicht zuordnen, bleibt die Datei liegen und erscheint
unter *Konten → Eingangsordner* mit dem Knopf *Zuordnen*. Ab dann geht dasselbe Format ohne Rückfrage.

## Vermögen: Depot, Festgeld, VL, Immobilie, Fahrzeug, Kredit

Was Vermögen ist, aber keine abrufbaren Umsätze hat, legst du unter *Konten → Konto ohne Import anlegen* mit der passenden
Art an: Depot, Festgeld, VL / Bausparen, Immobilie, Fahrzeug oder Kredit. Statt Buchungen trägst du über *Wert eintragen* den aktuellen
Wert ein. Jeder Eintrag bleibt erhalten, die Kontenseite zeigt die Veränderung seit dem vorherigen Wert.

- **Kredit:** Du trägst die Restschuld ein, zum Beispiel vom Jahreskontoauszug. Sie zählt im Vermögen als Minus. Die
  monatliche Rate erkennt Kassensturz weiterhin als Vertrag auf dem Girokonto.
- **Depot und VL / Bausparen** können eine Sparrate haben: *Sparrate im Monat* und *Nächste Einzahlung am*. Am Termin
  wächst der Wert um die Sparrate, danach jeden Monat am selben Tag, vom Monatsletzten aus immer am Monatsletzten.
  Ohne Datum beginnt VL zum Monatsende, weil der Arbeitgeber sie vom Gehalt abzieht, ein Depot am Ersten des
  nächsten Monats. Das zählt die Einzahlungen, nicht den Kurs: Trag ab und zu den echten Wert ein, die nächste Einzahlung
  kommt obendrauf. Die Abbuchung des Sparplans bleibt auf dem Girokonto ein Vertrag, die VL zahlt der Arbeitgeber
  direkt; Kontostand und Prognose ändert die Sparrate nicht.
- **Sparrate aus einem anderen Konto** (ab 0.3.217): Liegt das Geld schon beim Broker, wähl beim Depot unter *Kommt aus*
  das Konto, aus dem der Sparplan zahlt. Am Termin sinkt sein Wert um die Sparrate, höchstens bis null, und das
  Vermögen bleibt gleich. Zur Wahl stehen Depot, Festgeld und VL mit eingetragenem Wert. Bei einem Konto mit Buchungen
  ist das nicht nötig, dort kommt die Abbuchung mit dem Bankabruf. Hast du nach dem Termin einen neuen Wert
  eingetragen, gilt der.
- **Fahrzeug** (ab 0.3.119, auch für andere Sachwerte): Trag den heutigen Wert ein und auf Wunsch einen *Wertverlust in %
  pro Jahr*, etwa 15 %. Der Wert sinkt dann jeden Monat am Tag des letzten Eintrags um ein Zwölftel davon (nach einem Jahr
  fehlen genau die 15 %), und jeder Schritt steht im Verlauf. Ein neu eingetragener Wert gilt, ab dann geht es von ihm aus
  weiter. In der App legst du ein Fahrzeug unter *Konten → Konto anlegen* mit Wert und Wertverlust an.
- **Marktwert-Schätzung** (ab 0.3.121): Gib Fahrzeug oder Immobilie eine *Beschreibung für die Marktwert-Schätzung*
  (etwa „VW Golf 8, Baujahr 2022, 35.000 km“) und verknüpfe den Kredit unter *Sachwert dahinter*. Der Sensor
  `sensor.kassensturz_sachwerte` nennt dann alle Sachwerte. Eine geplante Aufgabe (etwa Claude, vierteljährlich)
  recherchiert Vergleichsangebote und schreibt die Schätzung in den Helfer `input_text.kassensturz_marktwerte` im Format
  `id:wert_heute_cent:wert_kreditende_cent:wertverlust`, mehrere mit Semikolon getrennt. Der Wertverlust (ab 0.3.125)
  ist der recherchierte Verlust pro Jahr in Tausendstel Prozent (12000 = 12 %, bei Immobilien negativ für eine
  Wertsteigerung); Wert am Kreditende und Wertverlust dürfen fehlen (`12:1850000::12000`). Beim nächsten Abruf trägt
  Kassensturz den Wert ein und übernimmt den Wertverlust, der von dort weiterrechnet. Ohne Angabe bleibt der
  eingetragene Wertverlust. Kassensturz selbst liest keine Portale aus.
- **Immobilie im Ausland** (ab 0.3.204): Wähle im Konto die *Landeswährung*, etwa Türkische Lira. Unter dem Euro-Wert
  steht dann der umgerechnete Betrag, auf ganze Einheiten gerundet, mit dem Tag des Wechselkurses. Eingetragen,
  gespeichert und gerechnet wird weiter in Euro; Vermögen und Prognose ändern sich nicht. Den Kurs holt Kassensturz alle
  sechs Stunden über Yahoo Finance, hinaus geht nur das Währungskürzel. Klappt das nicht, bleibt der letzte Kurs stehen.
- **Depot mit Positionen** (ab 0.3.127): Tipp im Konto auf *Positionen*. Ein Depot, das per FinTS abgerufen wird (etwa ING,
  comdirect, Sparkasse), bekommt seinen Bestand beim normalen Bankabruf: Wertpapier, Stückzahl, Kurs, Wert und, wenn die
  Bank ihn meldet, den Einstand. Kassensturz legt das Depot dabei selbst an. Hast du es vorher von Hand angelegt,
  archiviere oder lösche das alte. Für Trade Republic gibt es den Transaktionsexport (Abschnitt „Trade Republic“). Für andere Depots
  ohne FinTS (etwa Scalable) und für Krypto trägst du die
  Positionen selbst ein: Wertpapier nach ISIN, WKN oder Name suchen oder Kryptowährung wählen, Stückzahl und auf Wunsch
  den Einstand angeben. Den Kurs holt Kassensturz alle sechs Stunden und auf Knopfdruck aus dem Netz (*Kurse abrufen* neben dem
  Bankabruf unter *Konten*, in der Übersicht, in der App oder in den Positionen selbst), Wertpapiere über
  Yahoo Finance (Kurse in fremder Währung umgerechnet in Euro), Krypto über CoinGecko. Dabei gehen nur die Kürzel hinaus,
  keine Stückzahlen, Beträge oder Kontodaten. Krypto legst du am besten in ein eigenes Konto der Art Depot, etwa
  „Krypto“. Der Wert des Depots ist dann die Summe der Positionen, jeden Tag im Verlauf; *Wert eintragen* und die
  Sparrate entfallen. Kauf oder Verkauf trägst du über die Stückzahl nach. Ist ein Kurs nicht zu bekommen, bleibt der
  letzte stehen und die Position nennt den Grund. In der App: Tipp auf das Depot.
- **VL-Vertrag mit Fonds und Sparrate bei Positionen** (ab 0.3.128): Auch ein Konto der Art VL / Bausparen kann
  Positionen haben, etwa der Fonds eines VL-Sparplans bei der FNZ Bank. Die FNZ Bank nennt für StarMoney einen Zugang per PIN/TAN
  (Bankleitzahl 99931300, Anmeldung mit Depotnummer und einem eigenen Zugangscode, nicht der Online-PIN), aber keine
  öffentliche FinTS-Adresse; ohne die bleibt der Fonds von Hand mit Kursen aus dem Netz. Hat ein Depot oder
  VL-Vertrag genau eine von Hand gepflegte Position und eine Sparrate, kauft die Sparrate am Termin Anteile zum letzten
  Kurs: Stückzahl und Einstand wachsen mit. Das ist eine Schätzung ohne Ausführungskurs und Gebühren; trag die echte
  Stückzahl vom Auszug ab und zu nach. Bei mehreren Positionen bleibt die Sparrate ohne Wirkung.
- **Depot per FinTS neben Open Banking** (ab 0.3.128): Läuft das Girokonto einer Bank über Open Banking, kannst du für
  das Depot derselben Bank zusätzlich einen FinTS-Zugang anlegen (etwa DKB). Der FinTS-Abruf lässt Konten aus, die
  ihre Umsätze schon über Open Banking bekommen, und holt nur den Depotbestand.
- **Festgeld und Kredit** haben ein Datum für Fälligkeit bzw. Laufzeitende. 30 Tage vorher erscheint ein Hinweis.
- **Sparkonto** verhält sich wie Tagesgeld und kann Umsätze haben.

Alle diese Konten zählen zum Vermögen, aber nicht zu „frei verfügbar“ und zur Prognose. Die Kontenseite teilt das Vermögen
in Alltag, Rücklagen, Depots, Immobilien, Sachwerte und Kredite und zeigt den Verlauf der letzten Monate. Einzelne Wertpapiere und
Kurse zeigt ein Depot unter *Positionen*; für Kredite gibt es einen Tilgungsplan (siehe *Kredite mit Tilgungsplan*).

## Haushalt: zu zweit oder als Familie

Kassensturz lässt sich von mehreren Personen nutzen. Jede hat die App auf ihrem Handy und sieht dort ihre eigenen
Konten und die gemeinsamen.

1. Unter *Einstellungen → Haushalt* die Personen anlegen.
2. Unter *Konten* jedes Konto öffnen und bei „Gehört" eine Person oder „Allen gemeinsam" wählen. Neue Konten sind
   gemeinsam.
3. Unter *Einstellungen → Mobile Geräte* bei „Das nächste Handy gehört" die Person wählen und das Handy koppeln.
   Schon gekoppelte Handys ordnest du in der Geräteliste zu.

Was eine Person nicht sehen darf, kommt bei ihrem Handy gar nicht an: keine Buchungen, Belege, Verträge und
Sparziele fremder Konten, und Summen, Prognose und Vermögen rechnen nur mit dem Sichtbaren. Ein Handy ohne Person
sieht nur die gemeinsamen Konten. Solange kein Konto einer Person gehört, sieht jedes Handy alles.

Gut zu wissen:

- Die Oberfläche in Home Assistant ist die Verwaltung und zeigt immer alles. Wer Home Assistant verwaltet, kommt
  ohnehin an die Datenbank und die Sicherungen. Getrennt ist also, was die Handys sehen – nicht, was die
  Verwaltung sieht.
- Neue Buchungen meldet Kassensturz je Person: Trage bei jeder Person unter *Einstellungen → Haushalt* ihren
  Benachrichtigungsdienst ein (etwa `notify.mobile_app_handy`). Buchungen auf eigenen Konten gehen dann nur an sie,
  Buchungen auf gemeinsamen Konten an alle. Ohne eigenen Dienst gilt der aus der Konfiguration.
- Warnungen, Monatsabschluss, Sensoren und Ereignisse gelten für den ganzen Haushalt und enthalten auch eigene
  Konten. Sie gehen an den Dienst aus der Konfiguration.
- Sparziele gehören wie Konten einer Person oder allen. Ein eigenes Ziel sieht in der App nur diese Person.
- Kategorien sind gemeinsam. Budgets gibt es zweifach: Die Budgets des Haushalts zählen die Ausgaben von den
  gemeinsamen Konten. Zusätzlich kann jede Person eigene Budgets setzen, die nur ihre eigenen Konten zählen – in der
  App unter „Nur für dich", in Home Assistant unter *Budgets* über die Auswahl der Person. Ist ein eigenes Budget überschritten,
  geht der Hinweis an diese Person.
- Eine Person lässt sich erst entfernen, wenn ihr keine Konten und Handys mehr zugeordnet sind. So wird ein
  eigenes Konto nicht versehentlich zu einem gemeinsamen.

### Ausgaben teilen und ausgleichen

Bezahlt jemand etwas für alle vom eigenen Konto, lässt sich die Buchung teilen: Buchung öffnen, „Mit dem Haushalt
teilen". Die anderen schulden dem Zahler dann ihren Anteil. Gezahlt hat immer, wem das Konto gehört; was vom
gemeinsamen Konto abgeht, ist schon gemeinsam bezahlt und lässt sich nicht teilen.

- **Anteile:** Unter *Einstellungen → Haushalt* hat jede Person einen Anteil. Gleiche Zahlen teilen zu gleichen
  Teilen, 60 und 40 im Verhältnis 60 zu 40. Mit 0 trägt eine Person nichts mit. Was beim Runden übrig bleibt, trägt
  der Zahler.
- **Ausgleich:** Dort steht auch, wer wem wie viel schuldet. Hat jemand überwiesen oder bar bezahlt, trägst du das
  mit „Zahlung eintragen" ein. Gerechnet wird je Paar, nicht über Dritte.
- **Was die anderen sehen:** von einer geteilten Buchung Datum, Empfänger, Betrag und ihren Teil. Alles andere auf
  dem Konto bleibt verborgen.
- **Anteilig gezählt:** In der Auswertung und in den eigenen Budgets einer Person zählt von einer geteilten
  Ausgabe nur ihr Teil – beim Zahler der eigene, bei den anderen ihrer. Je Person stimmt die Summe auf den Cent.
- **Was sich nicht ändert:** Kassensturz bucht dabei nichts um. Buchungen, Kontostände und Prognose zeigen, was
  wirklich vom Konto abging. Die Zahlen des Haushalts und der Verwaltung zählen die Buchung ganz.

Wird ein eigenes Konto zum gemeinsamen, zählen die Teilungen seiner Buchungen nicht mehr. Eine Person lässt sich
erst entfernen, wenn mit ihr nichts mehr offen ist.

### Kinder und Taschengeld

Kennzeichne ein Kind unter *Einstellungen → Haushalt* in der Person als „Kind". Lege dann unter *Konten* mit „Konto
ohne Import anlegen" ein Konto der Art „Taschengeld" an: Betrag, Rhythmus (jede Woche oder jeden Monat) und bei
„Gehört" das Kind.

- **Gutschrift:** Die erste kommt sofort, danach im gewählten Rhythmus. War der Server länger aus, werden bis zu
  zwölf ausgefallene Termine nachgeholt. Eine Änderung des Betrags gilt ab dem nächsten Termin.
- **Ausgaben:** trägst du von Hand ein, in Home Assistant oder in der App wie auf einem Bargeld-Konto.
- **Wer es sieht:** alle Erwachsenen des Haushalts. Das Kind selbst, wenn du sein Handy koppelst und ihm zuordnest;
  es sieht dann nur dieses Konto und kann nichts ändern. Budgets und Ausgaben des Haushalts bekommt es nicht.
- **Was es nicht ist:** Bankguthaben. Das Geld liegt weiter auf euren Konten und ist dort schon gezählt. Deshalb
  zählt das Taschengeld-Konto nicht zum Vermögen, nicht zur Prognose und nicht zur Auswertung des Haushalts, und
  seine Ausgaben lassen sich nicht teilen.

## Lernen aus Korrekturen

Änderst du bei einer Buchung die Kategorie, merkt sich Kassensturz den Empfänger. Alle anderen Buchungen dieses Empfängers,
alte wie künftige, bekommen dieselbe Kategorie; von Hand gesetzte bleiben. Das Gelernte steht unter *Einstellungen →
Gelernt* und lässt sich dort einzeln vergessen. Eigene Regeln haben Vorrang vor Gelerntem, Gelerntes vor der eingebauten
Erkennung. Gelernt wird nur aus deinen eigenen Daten auf deinem Gerät. Taucht derselbe Empfänger später in anderer
Schreibweise auf („Beispielmarkt Krefeld“ statt „Beispielmarkt“), übernimmt er die gelernte Kategorie, solange kein
eingebauter Begriff passt.

**Für alle Buchungen auf einmal:** Drücke die Kategorie lange, unter *Zuordnen* oder beim Ändern einer Buchung. Sie gilt
dann für alle Buchungen dieses Empfängers oder Absenders samt ähnlichen Schreibweisen, auch für künftige. Einnahmen und
Ausgaben bleiben getrennt: Eine Erstattung ändert die Einkäufe beim selben Händler nicht. Sind Buchungen darunter, die
schon fest eine andere Kategorie haben (von dir gewählt oder aus Finanzguru), fragt Kassensturz einmal, ob auch sie sich
ändern sollen. Aufgeteilte Buchungen und Überträge zwischen eigenen Konten bleiben, wie sie sind. Steht als Empfänger nur
„Kartenzahlung“ oder „PayPal“ ohne Händler, gilt die Wahl nur für diese eine Buchung.

## Kann ich mir das leisten?

Auf der Übersicht trägst du einen Betrag ein. Kassensturz rechnet, als würdest du ihn heute ausgeben:

- **Ja:** Danach bleibt bis zum nächsten Gehalt mindestens so viel, wie du sonst im Alltag ausgibst.
- **Knapp:** Es reicht für die festen Abbuchungen, aber für den Alltag bleibt weniger als üblich, oder die Prognose fällt
  unter deine Warnschwelle.
- **Nein:** Der Betrag ist höher als das, was nach den festen Abbuchungen frei ist.

Die Antwort ist eine Rechnung aus deinen bisherigen Zahlen, keine Beratung.

## Mehrere Einkommen

Jeder regelmäßige Eingang ist ein eigenes Einkommen: zwei Arbeitgeber, ein Nebenjob, eine Rente. Kassensturz erkennt
sie pro Absender. Ein Eingang in der Kategorie Gehalt ist schon nach zwei Monaten erkannt und darf schwanken (Stunden,
Zulagen); erwartet wird dann die Mitte der letzten drei Eingänge.

In der App stehen alle unter *Planung → Einkommen*. Dort trägst du auch einen Eingang selbst ein, den Kassensturz
noch nicht kennt, etwa einen neuen Arbeitgeber. Mit dem Absender, wie er in der Buchung steht, findet Kassensturz die
Eingänge danach selbst; eine schon erkannte Reihe derselben Buchungen zählt dann nicht mehr doppelt.

Darüber steht der Verlauf der letzten zwölf Monate. Gezählt wird nach dem Buchungstag: Kommt ein Gehalt schon am letzten
Tag des Vormonats, zählt es dort.

Einer davon ist das **Hauptgehalt**, ohne Wahl der größte Eingang ab 200 €. Nach ihm richten sich „frei bis zum
nächsten Gehalt“ und „Kann ich mir das leisten?“. Die anderen Eingänge beenden diesen Zeitraum nicht, sondern zählen
darin als feste Einnahme mit. Ein anderes Hauptgehalt wählst du in der App oder im Web unter Verträge, wenn du
auf den Eingang tippst.

## Kalendermonat oder Gehaltsmonat

Unter *Einstellungen → Monat rechnen nach* wählst du, wie ein Monat in Auswertung, Budgets, Monatsabschluss und
Monatsbericht zählt, in Home Assistant und in der App:

- **Automatisch** (Standard): Gehaltsmonat, sobald in den letzten zwei Monaten ein Gehaltseingang gebucht ist,
  sonst Kalendermonat. So steht mitten im Monat nicht „Einnahmen 0 €“, nur weil das Gehalt erst am Monatsende kommt.
- **Kalendermonat:** vom 1. bis zum Monatsletzten.
- **Gehaltsmonat:** von Gehaltseingang zu Gehaltseingang. Kommt das Gehalt am 30. November, beginnt damit der
  Gehaltsmonat Dezember und läuft bis zum Tag vor dem nächsten Gehalt. So stehen das Gehalt und die Ausgaben, die
  davon bezahlt werden, im selben Monat. Als Gehaltseingang zählt eine Gutschrift ab 200 € in der Kategorie Gehalt
  (oder aus einem erkannten monatlichen Eingang dieser Höhe) zwischen dem 15. des Vormonats und dem 5. des Monats.
  Ist noch keins da, gilt der letzte Bankarbeitstag des Vormonats. Kommt das Gehalt einmal früher, etwa vor
  Weihnachten, beginnt der neue Monat an diesem Tag.

Prognose, Jahresrückblick und Durchschnittswerte rechnen immer in Kalendermonaten.

## Monatsabschluss

Die Budgetseite fasst jeden Monat in Worten zusammen: wie viel du gespart hast, die Sparquote, ob die Ausgaben über oder
unter dem Schnitt der letzten drei Monate lagen, welche Kategorien auffallen und was die größte Einzelausgabe war. In der
ersten Woche des neuen Monats kommt der Abschluss des Vormonats als Benachrichtigung.

**Warum mehr als sonst?** Kostet eine Kategorie mindestens 30 € mehr als im Schnitt der drei Monate davor, nennt
Kassensturz die Empfänger, bei denen es am meisten mehr war (höchstens drei), mit Betrag und „sonst“ oder „neu“. In der
App steht das unter *Auswertung* als eigener Abschnitt, im laufenden Monat schon, sobald eine Kategorie über dem
üblichen ganzen Monat liegt.

## Wochenrückblick

Sonntags ab 18 Uhr kommt eine kurze Benachrichtigung: was du seit Montag ausgegeben hast (ohne Umbuchungen und ohne
Verträge, also der Alltag), verglichen mit dem Schnitt der acht Wochen davor, die zwei größten Kategorien und Budgets,
die bei 80 % oder mehr stehen. Sie geht an `notify_service` und kommt einmal je Woche. Abschalten mit
`notify_week_review: false`.

## Zwölf Monate voraus

Unter *Planung → Zwölf Monate voraus* und in der App über die gleichnamige Kachel steht der voraussichtliche Kontostand
für jeden Tag der nächsten zwölf Monate: Verträge und Einkommen an ihren Terminen, Kreditraten bis zur letzten Rate und
der Betrag, den auch die Prognose für den Alltag rechnet. Unter jedem Monat siehst du, was hereinkommt und hinausgeht.

**Was wäre, wenn** rechnet Änderungen hinzu, ohne deine Daten anzufassen: eine einmalige Zahlung, eine monatliche Zahlung
mit oder ohne Ende, einen neuen Betrag für einen Vertrag oder ein Einkommen (0 heißt, er endet) oder andere Ausgaben im
Alltag. Der Verlauf mit Änderungen steht neben dem ohne. Jede Änderung lässt sich abschalten und bleibt gespeichert, je
Person getrennt. Je weiter der Tag weg ist, desto ungenauer ist die Schätzung.

## Jahresrückblick

„Jahresrückblick“ oben auf der Budgetseite zeigt ein ganzes Jahr: Einnahmen, Ausgaben, Überschuss und Sparquote, den
Überschuss je Monat mit bestem und schwächstem Monat, wofür das Geld ging (die acht größten Hauptkategorien), wie viel
davon feste Zahlungen aus Verträgen waren, und die fünf größten Einzelausgaben ohne Verträge. Gibt es Buchungen aus dem
Vorjahr, steht jeder Wert neben dem Vorjahr, dazu die Kategorien, die sich um mindestens 100 € verändert haben. Im
laufenden Jahr wird nur bis zum selben Tag des Vorjahres verglichen. Umbuchungen zwischen eigenen Konten zählen nicht.

## Berichte als PDF

Zum Ablegen oder Ausdrucken gibt es zwei Berichte als PDF-Datei (A4):

- **Monatsbericht** (*Budgets → Monatsbericht als PDF*, für den angezeigten Monat): Einnahmen, Ausgaben, Saldo und
  Sparquote, der Vergleich mit den Monaten davor, alle Kategorien mit dem üblichen Betrag, die zehn größten
  Einzelausgaben ohne Verträge und die Kontostände am Monatsende.
- **Jahresrückblick** (*Budgets → Jahresrückblick → Als PDF*): alles aus dem Jahresrückblick, dazu eine Tabelle je
  Monat.

Die Berichte in Home Assistant umfassen den ganzen Haushalt. In der App (ab 0.3.43) gibt es beide unter
*Auswertung → Monatsbericht als PDF* und im Jahresrückblick oben rechts; sie zeigen nur die Konten, die die Person
sieht, und beachten *Ich / Gemeinsam*. Die App zeigt die Datei nur an und speichert sie nicht. Kassensturz schreibt die Datei selbst, ohne Dienst im Internet.

## Erfolge

In der App unter *Erfolge*, für jede Person getrennt und dort auch abschaltbar:

- **Monatsmedaille:** Am dritten Tag nach dem Monatswechsel zählt Kassensturz, wie viele Budgets im letzten Monat gehalten
  haben. Gold gibt es für alle, Silber ab drei Vierteln, Bronze ab der Hälfte. Die Medaille bleibt, auch wenn du ein Budget
  später änderst. Es zählt der Auswertungsmonat, also auch der Gehaltsmonat.
- **Glückwunsch:** Ein erreichtes Sparziel wird einmal gefeiert. Ziele, die beim ersten Öffnen schon erreicht waren,
  zählen nur für die Abzeichen.
- **Abzeichen:** zwölf Stück, etwa für das erste Sparziel, einen Monat ohne Dispo oder alle Buchungen zugeordnet. Wofür es
  eines gibt, steht dabei.
- **Wochen-Challenge:** sieben Tage ab heute mit einem Limit in einer Kategorie samt Unterkategorien. Kassensturz schlägt
  Kategorien aus deinen letzten acht Wochen vor. Das Ergebnis kommt drei Tage nach dem Ende, weil Banken nachbuchen.

Nicht geschafftes meldet Kassensturz nicht. Kinderhandys zeigen keine Erfolge.

## Weniger ausgeben: Shopping-Bremse und Wunschliste

**Shopping-Bremse:** Taucht ein neuer Kauf in einer Kategorie mit Budget auf, meldet die App, was übrig ist und für wie
viele Tage, zum Beispiel „Shopping: noch 210,00 € für 12 Tage“. Von Anfang an gilt das für *Shopping* und seine
Unterkategorien, sobald dort ein Budget steht. Beim Bearbeiten eines Budgets schaltest du es für jede Kategorie ein oder aus.
Nötig sind die Benachrichtigungen direkt von der App. Die Meldung kommt nach dem nächsten Bankabruf und nicht schon an
der Kasse, weil Kassensturz den Kauf erst dann kennt.

**Wunschliste:** Auf der Budgetseite oder in der App schreibst du auf, was du haben willst, mit Preis und Bedenkzeit
(1 bis 30 Tage, vorgeschlagen sind 7). Danach fragt Kassensturz nach: *Doch nicht*, *Gekauft* oder *Noch warten*. Mit
Kategorie steht dabei, was im Budget noch übrig ist. Was du nicht kaufst, zählt als „nicht ausgegeben“. Prognose und
Budgets ändert die Liste nicht. In der App siehst du deine und die gemeinsamen Wünsche, im Web stehen alle. Kinderhandys
zeigen keine Wunschliste.

## Sparziele und Jahreskosten

**Sparziele** legst du auf der Budgetseite an: wofür, wie viel, optional bis wann und auf welchem Konto das Geld liegt. Mit
Konto zählt dessen Stand als gespart; hängen mehrere Ziele am selben Konto, wird er in der Reihenfolge verteilt, in der du
die Ziele angelegt hast. Ohne Konto trägst du den gesparten Betrag selbst ein. Mit Datum zeigt Kassensturz, wie viel du im
Monat zurücklegen musst.

**Jahreskosten** sind Verträge, die viertel-, halb- oder jährlich abgebucht werden. Kassensturz verteilt jede Zahlung über
ihren Abstand: Eine Versicherung über 600 € im Jahr braucht 50 € im Monat, sechs Monate nach der letzten Abbuchung sollten
also 300 € da sein. Die Budgetseite zeigt die Summe und jeden Vertrag einzeln.

Unter *Einstellungen* kannst du diese Rücklage von „frei verfügbar“ abziehen lassen. Lass das aus, wenn du dafür schon Geld
auf einem Tagesgeld- oder Sparkonto zurücklegst, sonst zählt es doppelt.

## Zahlungskalender in Home Assistant

Kassensturz stellt kommende Termine als Kalender bereit, ein Jahr im Voraus, als ganztägige Einträge:

- Abbuchungen und Eingänge aus Verträgen, mit Betrag
- geplante Ausgaben und erwartete Eingänge
- letzte Tage zum Kündigen (bei Verträgen mit Vertragsende und Kündigungsfrist)
- Fälligkeit von Festgeld und Ende von Krediten, Zieltage von Sparzielen
- Ablauf der Bankfreigaben über Open Banking

**Einrichten:**

1. In Kassensturz unter *Einstellungen → Zahlungskalender* auf *Kalender-Adresse erstellen*.
2. *Adresse kopieren*.
3. In Home Assistant *Einstellungen → Geräte & Dienste → Integration hinzufügen → Remote Calendar*, einen Namen
   wählen (etwa „Kassensturz“) und die Adresse einfügen.

Danach gibt es eine Kalender-Entität. Sie erscheint im Kalender von Home Assistant und kann Automationen auslösen,
etwa mit einem Kalender-Auslöser und Versatz: eine Benachrichtigung einen Tag vor jeder Abbuchung über 500 €.

Die Integration kann sich nicht anmelden. Darum steckt ein langer Zufallsschlüssel in der Adresse, und die Adresse ist
nur im internen Netz von Home Assistant erreichbar: nicht über Tailscale, nicht aus dem Heimnetz, nicht von außen.
Wer Home Assistant bedienen darf, sieht die Termine mit Beträgen. *Neue Adresse* macht die alte ungültig,
*Ausschalten* schaltet den Kalender ganz ab. Bis jemand die Adresse erstellt, ist der Kalender aus.

## Änderungsprotokoll

Unter *Einstellungen → Änderungen* steht, wer wann was geändert hat: in Home Assistant oder an einem gekoppelten Handy.
*Alle ansehen* zeigt jeden Eintrag und filtert nach Person oder Gerät.

- **Wer:** in Home Assistant der angemeldete Benutzer, am Handy die Person, der das Handy gehört, sonst sein Name.
- **Was:** ein Satz, bei Buchungen, Budgets, Konten und Ausgleichszahlungen mit den Einzelheiten, etwa
  „REWE, −23,40 € am 12.11.2026: Kategorie „Lebensmittel““ oder „Budget „Freizeit“: 250,00 € statt 200,00 €“.
- **Nicht darin:** was Kassensturz von selbst erledigt (Bankabruf, Taschengeld, automatische Zuordnung), bloßes
  Ansehen, und nie der Inhalt von Formularen: PINs, Schlüssel und TANs landen nicht im Protokoll.

Einträge bleiben gut ein Jahr, höchstens 20.000 Stück; Ältere löscht Kassensturz von selbst.

In der App (ab 0.3.32) steht das Protokoll unter *Konten → Wer hat was geändert?*. Dort sieht jede Person nur
Einträge zu Konten, die sie sieht, und zum ganzen Haushalt; eigene Budgets anderer Personen stehen dort nicht.

## Kredite mit Tilgungsplan

Ein Kredit ist ein Konto der Art *Kredit* mit einer von Hand eingetragenen Restschuld. Trägst du am Konto auch
**Sollzins** und **Monatsrate** ein, rechnet Kassensturz den Tilgungsplan (*Konten → Kredit öffnen → Tilgungsplan*):

- **Restschuld heute:** von der zuletzt eingetragenen Restschuld Monat für Monat weitergerechnet. *Geschätzte
  Restschuld übernehmen* trägt sie als neuen Wert ein; erst dann ändert sich das Vermögen.
- **Gebuchte Raten:** Kassensturz sucht seit der eingetragenen Restschuld nach Abbuchungen über genau die Monatsrate
  (bei mehreren Empfängern zählt der häufigste). Fehlt in einem Monat die Rate, nennt der Plan den Monat und die
  Restschuld nach den wirklich gebuchten Raten. Andere Zahlungen an denselben Empfänger, etwa eine Sondertilgung,
  werden genannt, aber nicht verrechnet; trag danach die Restschuld neu ein. Zahlst du die Rate von einem Konto, das
  Kassensturz nicht kennt, findet es keine Abbuchung und rechnet weiter mit allen Raten.
- **Fertig:** Monat der letzten Rate und die Zeit bis dahin.
- **Noch Zinsen:** was bis zum Ende an Zinsen anfällt, und die Summe aller restlichen Zahlungen.
- **Sondertilgung:** Betrag eintragen, *Rechnen*. Kassensturz zeigt, wie viel früher der Kredit fertig wäre und wie
  viel Zinsen du sparst, wenn du den Betrag heute tilgst und die Rate gleich bleibt.
- **Plan je Jahr:** gezahlt, davon Zinsen, Restschuld am Jahresende.

Gerechnet wird wie bei Raten- und Baukrediten üblich: jeden Monat Zinsen auf den Rest, die Rate tilgt, was übrig
bleibt. Das ist eine Schätzung. Die Bank rechnet taggenau und kennt Zinsbindung, Gebühren und Sondertilgungen, die
hier nicht vorkommen; verbindlich ist ihr Auszug. Trag deshalb ab und zu die Restschuld aus dem Jahresauszug ein.
Deckt die Rate die Zinsen nicht, sagt Kassensturz das, statt ein Enddatum zu nennen.

In der App (ab 0.3.31) öffnet ein Tipp auf den Kredit unter *Konten* den Tilgungsplan, mit Sondertilgung.

Ab App 0.3.66 (mit Kassensturz 0.3.117) gibt es unter *Konten → Kredite* alle Kredite auf einer Seite: Restschuld
gesamt, Raten im Monat, die Zinsen bis zum Ende und je Kredit, was seit der ersten eingetragenen Restschuld getilgt
ist, wann er fertig ist und ob eine Rate fehlt. *Kredit anlegen* legt dort einen Kredit mit Restschuld, Sollzins und
Monatsrate in einem Schritt an; Zins und Rate lassen sich im Tilgungsplan ändern. Der Tilgungsplan zeigt den
**Verlauf** der Restschuld: eingetragen und bis heute geschätzt durchgezogen, der Plan bis zum Ende gestrichelt.
Ohne App trägst du Zins, Rate und Restschuld hier am Konto ein.

**Rate verknüpfen** (App 0.3.67, Kassensturz 0.3.118): Öffne in der App eine Abbuchung der Rate und wähle unter
*Rate für Kredit* den Kredit. Dann zählt jede Abbuchung an diesen Empfänger als Rate, auch wenn der Betrag schwankt,
und die Restschuld rechnet mit den wirklich gebuchten Raten statt mit der Schätzung. Ist keine Monatsrate eingetragen,
gilt die letzte Abbuchung als Rate. *Lösen* im Tilgungsplan hebt die Verknüpfung auf.

**Kredit laut Vertrag** (App 0.3.69, Kassensturz 0.3.120): Trag Kreditbetrag, Kreditbeginn und auf Wunsch die
Anzahlung und das Laufzeitende ein. Ohne eingetragene Restschuld rechnet Kassensturz dann vom Kreditbeginn bis heute; eine
eingetragene Restschuld gilt weiter, weil sie genauer ist. Der Balken „getilgt“ misst sich am Kreditbetrag, und der Plan
nennt die Laufzeit laut Vertrag und wie viel davon um ist.

**Kreditbeginn aus der ersten Rate** (App 0.3.71, Kassensturz 0.3.122): Ist die Rate mit einem Empfänger verknüpft,
aber kein Kreditbeginn eingetragen, schlägt der Tilgungsplan die erste gefundene Abbuchung an ihn als Beginn vor. Liegt
sie am Anfang der Buchungen ihres Kontos, reichen die Daten wohl nicht bis zum echten Beginn zurück; dann steht ein
Hinweis dabei, und der Beginn laut Vertrag ist besser.

**Ballonkredit** (App 0.3.67, Kassensturz 0.3.118): Trag am Kredit die Schlussrate laut Vertrag und das Laufzeitende
ein. Kassensturz rechnet die Monatsraten bis zum Laufzeitende und zeigt, was dann als Schlussrate offen ist; weicht das
vom Vertrag ab, steht beides da. Eine Sondertilgung senkt die Schlussrate. Ein endfälliger Kredit (Rate deckt nur die
Zinsen) ist ein Ballonkredit, dessen Schlussrate die ganze Schuld ist.

## Schulden gemeinsam planen

*Planung → Schuldenplan* (auch bei den Krediten unter *Konten* und in der App als Kachel) rechnet alles zusammen, was du
abbezahlst: Kredite mit Sollzins und Rate, einen genutzten Dispo, Kreditkarten und offene Käufe mit PayPal „Später
bezahlen“. Trag ein, was du zusätzlich im Monat oder einmalig übrig hast. Kassensturz zeigt dann, wann welche Schuld weg
ist, wann du schuldenfrei bist und wie viel Zinsen das gegenüber den festen Raten allein spart.

- **Höchster Zins zuerst** spart am meisten. **Kleinste Schuld zuerst** bringt schneller den ersten Erfolg.
- Ist eine Schuld weg, fließt ihre Rate in die nächste.
- **Kreditkarte:** Ohne Zinssatz gilt sie als jeden Monat ganz bezahlt und zählt nicht mit. Zahlst du in Raten, trag Zins
  und Betrag im Schuldenplan ein.
- **Dispo:** Den Zins trägst du am Girokonto ein. Er hat keine Rate; gib an, wie viel du im Monat zurückführst.
- **PayPal-Raten** laufen fest mit. Ihre Zinsen stecken schon in der Rate. Raten ohne bekannten Kauf fehlen im Plan.
- Darf ein Kredit keine Sondertilgung bekommen, schalte das bei ihm aus. Eine Vorfälligkeitsentschädigung rechnet
  Kassensturz nicht ein.

Der Plan ist eine Schätzung und bezahlt nichts. Jede Person hat ihren eigenen.

## Projekte

Was hat der Urlaub, das Auto oder die Renovierung insgesamt gekostet? Ein Projekt sammelt Buchungen aus allen
Kategorien und Monaten und zeigt die Summe.

- **Anlegen:** unter *Budgets → Projekte → Projekt anlegen*, mit Name und, wenn du magst, einem Rahmen in Euro.
- **Einzeln zuordnen:** Buchung öffnen, unter *Projekt* wählen, speichern.
- **Viele auf einmal:** in den *Umsätzen* suchen oder filtern, dann *Alle Treffer einem Projekt zuordnen*. So wird
  aus einem Tag aus Finanzguru ein Projekt: nach dem Tag suchen (er steht in der Notiz als „Tags: …“) und alle
  Treffer übernehmen.
- **Ansehen:** Das Projekt zeigt die Gesamtkosten, den Rest im Rahmen, die Ausgaben je Kategorie, die Kosten je
  Monat und die Buchungen. *Alle Buchungen ansehen* öffnet die Umsätze, gefiltert nach dem Projekt.
- **Abschließen** legt ein Projekt ab, ohne etwas zu löschen. *Löschen* entfernt nur das Projekt; die Buchungen
  bleiben.

In der App (ab 0.3.31) stehen die Projekte unter *Planung → Projekte*; an einer Buchung lässt sich dort das
Projekt wählen. Anlegen und Ändern von Projekten geht nur hier.

Eine Buchung gehört zu höchstens einem Projekt. Erstattungen im Projekt mindern die Kosten, Umbuchungen zählen nicht.
An Kategorie, Budget und Auswertung der Buchung ändert ein Projekt nichts. Im Haushalt sieht jede Person in einem
Projekt nur die Buchungen der Konten, die sie sehen darf; die Namen der Projekte sehen alle.

## Geplante Ausgaben

Eine einmalige Ausgabe, die schon feststeht, zählt in der Prognose mit: die Handwerkerrechnung, die Anzahlung für
den Urlaub, die neue Waschmaschine.

- **Anlegen:** in der Übersicht unter *Geplante Ausgaben → Hinzufügen*, mit Bezeichnung, Betrag, Tag und Konto. Oder
  nach *Kann ich mir das leisten?* über *Als geplante Ausgabe vormerken*; der Betrag ist dann vorbelegt.
- **Wirkung:** Liegt der Tag vor dem nächsten Gehalt (oder Monatsende), zieht Kassensturz den Betrag von „frei
  verfügbar“ ab und weist ihn in der Rechnung als *geplante Ausgaben* aus. Der Verlauf der Prognose fällt ab dem
  geplanten Tag um den Betrag; damit stimmen auch der tiefste Stand und die Warnschwelle. Unter *Als Nächstes* und in
  der App steht die Ausgabe zwischen den festen Zahlungen.
- **Ändern:** Betrag, Tag, Konto und Notiz lassen sich ändern, solange die Ausgabe offen ist.

**Von selbst abgehakt** wird nur, was eindeutig ist: genau eine Abbuchung über genau den geplanten Betrag auf diesem
Konto, gebucht nach dem Eintragen und frühestens zehn Tage vor dem geplanten Tag. Abbuchungen aus Verträgen und
Umbuchungen zählen nie. Alles andere schlägt Kassensturz nur vor: In der geplanten Ausgabe stehen Abbuchungen in der
Größenordnung des Betrags zur Auswahl. *Ist bezahlt* hakt ohne Buchung ab, etwa bei Bargeld; *Entfällt* streicht sie.

Ist der geplante Tag vorbei und nichts Passendes gebucht, fragt Kassensturz einmal nach. Bis du antwortest, zählt die
Ausgabe weiter mit. Eine Ausgabe auf einem Konto, das nicht in der Prognose zählt (Tagesgeld, Depot), ist nur ein
Merkzettel. Eine abgehakte Ausgabe zählt nicht zu den üblichen Alltagsausgaben, hebt also die Tagesrate nicht.

## Erwartete Eingänge

Geld, das zurückkommen soll, bleibt offen, bis es da ist: eine Retoure, eine Erstattung, Auslagen für die Firma oder
für Freunde.

- **Zu einer Ausgabe:** Buchung öffnen, *Geld kommt zurück*. Der Betrag ist vorbelegt; kommt nur ein Teil zurück, trag
  den Teil ein.
- **Für sich allein:** in der Übersicht unter *Erwartete Eingänge → Hinzufügen*, mit Bezeichnung, Betrag und dem Konto,
  auf dem das Geld ankommen soll.

Die Übersicht zeigt, was aussteht und wie viel es zusammen ist. Ab dem Tag unter *Erinnern ab* (Standard: drei Wochen)
erinnert Kassensturz einmal per Benachrichtigung und zeigt einen Hinweis, auch in der App.

**Von selbst abgehakt** wird nur, was eindeutig ist: ein Eingang über genau den erwarteten Betrag, vom selben Absender
wie bei der Ausgabe, auf demselben Konto, gebucht nach der Ausgabe. Dann kommt die Mitteilung „Geld ist da“. Alles
andere schlägt Kassensturz nur vor: Im erwarteten Eingang stehen Eingänge mit gleichem Betrag oder vom selben Absender
zur Auswahl. *Anders angekommen* hakt ohne Buchung ab, etwa bei Bargeld; *Kommt nicht mehr* legt ihn ab. Umbuchungen
zwischen eigenen Konten gelten nie als Erstattung.

An Kontostand, Prognose und Auswertung ändert ein erwarteter Eingang nichts; er ist ein Merkzettel, kein Geld.

In der App (ab 0.3.30) stehen offene erwartete Eingänge und geplante Ausgaben auf der Startseite; ein Tipp hakt
sie ab. *Geld kommt zurück* gibt es dort an jeder Ausgabe, *Als geplante Ausgabe vormerken* unter *Kann ich mir das
leisten?*. Auffälligkeiten lassen sich in der App als geprüft ausblenden.

## Laden mit Ladecockpit

Läuft die App Ladecockpit in Home Assistant, hängt Kassensturz an jede Abbuchung eines Ladevorgangs die Daten dazu:
kWh, Preis je kWh, Ort und Zeit. In der Übersicht steht dann ein Abschnitt *Laden* mit diesem und dem vorigen Monat,
unter *Alle Monate* die Monate einzeln.

- **Neue Ladevorgänge** liest Kassensturz aus dem Sensor `sensor.ladecockpit_last_charge`, höchstens alle fünf
  Minuten. Dafür muss in Ladecockpit „Sensoren in Home Assistant anlegen“ an sein.
- **Ältere Ladevorgänge** kommen über den Export *CSV – alle Ladungen* aus Ladecockpit. Importiere die Datei unter
  *Konten → Datei importieren* oder leg sie in den Eingangsordner; Kassensturz erkennt sie. Lade den Export in einem
  Browser herunter: Die Home-Assistant-App speichert beim Herunterladen teils nur die Anmeldeseite.
- **Keine neuen Buchungen:** Die Abbuchung kommt von deiner Bank. Kassensturz sucht
  - eine Buchung mit genau diesem Betrag, gebucht einen Tag vor bis sieben Tage nach dem Laden (bei mehreren gewinnt
    die mit „Tesla“ oder dem Namen des Ladenetzes im Text),
  - mit „Tesla“ oder dem Ladenetz im Text auch bis fünf Wochen danach, für Kreditkarten,
  - eine solche Buchung, deren Betrag genau die Summe aufeinanderfolgender Ladevorgänge der 40 Tage davor ist.
  Bleibt es unklar, ordnet Kassensturz nichts zu. Dann tippst du unter *Übersicht → Laden → Alle Monate* auf den
  Ladevorgang und wählst die Abbuchung selbst; Vorschläge sind Buchungen mit gleichem Betrag oder passendem Text.

## Auffälligkeiten

Kassensturz weist auf Buchungen der letzten zwei Wochen hin, auf die sich ein zweiter Blick lohnt:

- **Doppelt abgebucht?** Derselbe Empfänger bucht denselben Betrag vom selben Konto, höchstens drei Tage auseinander.
  Beträge unter 10 € zählen nicht; Brötchen kauft man öfter.
- **Erste Lastschrift von …** Jemand bucht zum ersten Mal per Lastschrift ab. Eine Lastschrift kannst du acht Wochen
  lang bei deiner Bank zurückgeben; der Hinweis nennt den letzten Tag. Erkannt wird der Gläubiger an seiner
  Gläubiger-ID, sonst am Namen. Auf einem Konto, das erst seit weniger als 60 Tagen Buchungen hat, bleibt der Hinweis
  aus, weil dort jede Lastschrift die erste wäre.
- **Ungewöhnlich hoher Betrag.** Mindestens dreimal so viel wie je zuvor bei diesem Empfänger im letzten Jahr und
  mindestens 50 € mehr, bei wenigstens vier früheren Buchungen. Bei Verträgen meldet sich stattdessen die
  Preisänderung.

Die Hinweise stehen in der Übersicht und in der App und kommen einmal als Benachrichtigung; bei einem eigenen Konto
geht sie an die Person, der es gehört. In der Übersicht öffnet ein Hinweis die Einzelheiten. *Passt, ausblenden*
markiert die Buchung als geprüft, danach kommt zu ihr kein Hinweis mehr. Ohne dein Zutun verschwindet er nach zwei
Wochen.

Nicht gemeldet wird, was du selbst angelegt oder aus Finanzguru nachgetragen hast, und Lastschriften, deren Kategorie
du schon von Hand gesetzt hast. Die nachgetragene Historie zählt aber mit: Wer dort schon abgebucht hat, gilt als
bekannt.

Eine Grenze: Bucht ein Händler am selben Tag zweimal denselben Betrag ab und liefert die Bank die zweite Buchung erst
mit einem späteren Abruf, hält Kassensturz sie für schon vorhanden. Dann meldet sich nach drei Tagen der Selbsttest
des Kontostands.

## Selbsttest des Kontostands

Nach jedem Abruf per FinTS oder Open Banking vergleicht Kassensturz, ob sich der Kontostand der Bank genau um die neu
abgerufenen Buchungen geändert hat. Bleibt über mindestens drei Tage ein Rest, fehlt vermutlich eine Buchung oder eine ist
doppelt. Dann erscheint ein Hinweis mit dem Betrag. Der angezeigte Kontostand stammt immer von der Bank und stimmt;
betroffen sind Auswertung und Budgets. Hast du die Ursache gefunden oder ist sie dir egal, blendest du den Hinweis im Konto
über *Geprüft, Hinweis ausblenden* aus. Der erste Abruf eines Kontos legt nur den Ausgangspunkt fest. Für Konten ohne
Bankabruf gibt es keinen Selbsttest.

An Wochenenden und Feiertagen buchen manche Banken sofort, nennen als Buchungstag aber erst den nächsten Bankarbeitstag.
Solche Buchungen stehen in der Liste mit dem späteren Datum, im Kontostand der Bank sind sie schon enthalten. Kassensturz
zählt sie deshalb nicht noch einmal dazu.

## Umbuchungen und doppelte Ausgaben

Ein Einkauf über PayPal taucht zweimal auf: als Abbuchung „PayPal Europe“ auf dem Girokonto und als Zahlung an den Händler im
PayPal-Konto. Kassensturz wertet die Abbuchung als Umbuchung, sobald du das PayPal-Konto ebenfalls importierst. Gleiches gilt
für Kreditkartenabrechnungen, Klarna und Überweisungen zwischen eigenen Konten (erkannt an der IBAN). Steuern lässt sich das je
Konto über das Feld „Abbuchungen auf anderen Konten, die dieses Konto ausgleichen“.

Heißt ein Konto nach einer bekannten Karte oder einem Bezahldienst (Advanzia, American Express, Barclays, Hanseatic Bank,
TF Bank, Bank Norwegian, Consors Finanz, PayPal, Klarna), trägt Kassensturz dieses Feld beim Anlegen selbst ein. Für
andere Karten gehört dort hinein, was die Bank bei der Abbuchung in den Text schreibt, zum Beispiel
„Kreditkartenabrechnung“. Bleibt das Feld leer, zählt die Zahlung an die Karte als Ausgabe und die Einkäufe mit der Karte
zählen noch einmal.

### PayPal später bezahlen

Unter *Konten → PayPal später bezahlen* (im Web unter *Konten*) stehen Käufe mit „Bezahlung nach 30 Tagen“ und Ratenzahlung:
was offen ist, wie viele Raten noch kommen und wann PayPal abbucht. Diese Beträge zählen auch in der Prognose und im
Zahlungskalender, denn der Kauf ist zwar gebucht, das Geld geht aber erst später vom Bankkonto.

Welche Käufe das sind, steht nur im Aktivitätsbericht von PayPal (CSV); der Bankabruf liefert sie nicht. Importier ihn ab und
zu in dein PayPal-Konto. Überschneidungen schaden nicht. Dazwischen kannst du einen Kauf von Hand eintragen, der nächste
Bericht ersetzt den Eintrag. Trag das echte Kaufdatum und den Kaufpreis ohne Zinsen ein, dann erkennt Kassensturz auch schon
gezahlte Raten und zeigt, wie viel Zinsen darin stecken. Beides lässt sich später ändern.

Die Zahlungen an PayPal nennen den Kauf nicht. Kassensturz ordnet sie nach Betrag und Tag zu: eine Zahlung über den ganzen
Betrag (auch mit kleiner Gebühr) oder 3, 6, 12 oder 24 gleiche Raten um den Tag des Kaufs. Die Zuordnung ist also geschätzt.
Ohne erkannte Raten gilt ein neuer Kauf als nach 30 Tagen ganz fällig. Fehlt danach eine passende Zahlung, steht er unter
„Unklar“ und zählt nicht in der Prognose: Trag dann Rate und Anzahl ein oder tippe auf „Ist bezahlt“. Gleiche
Monatsraten ohne bekannten Kauf laufen in der Prognose weiter, bis eine ausbleibt.

**Regelmäßige Umbuchungen in der Prognose:** Überweist du jeden Monat von einem eigenen Konto auf ein anderes, erkennt
Kassensturz das aus den Buchungen und rechnet es in der Prognose je Konto mit. Unter Konten → „Umbuchungen“ (App:
Prognose eines Girokontos → „Regelmäßige Umbuchungen“) siehst du alle erkannten Reihen und kannst sie bestätigen,
ausschließen oder eine eigene anlegen (von, an, Betrag, Tag, Rhythmus) – etwa für ein Konto, das du ab jetzt fest
auffüllst. Eine eigene Regel zwischen denselben Konten ersetzt die erkannte Reihe, damit nichts doppelt zählt.

## Suchen und mehrere Buchungen zuordnen

Die Suche in der App und in der Weboberfläche findet Empfänger, Verwendungszweck und Notiz, und auch Beträge: „12,99“
zeigt alle Buchungen über genau 12,99 €, Ausgaben wie Einnahmen, „12“ alles von 12,00 bis 12,99 €.

In der App wählt langes Drücken auf einen Umsatz ihn aus; weitere Tipps nehmen Umsätze dazu oder wieder heraus. Oben
stehen dann *Kategorie* und *Projekt*, um alle ausgewählten auf einmal zuzuordnen. Als Umbuchung markierst du sie mit
der Kategorie „Umbuchung“. Eine Kategorie lernt Kassensturz dabei wie beim einzelnen Ändern.

Unter *Filter* wählst du in der App einen Monat, ein Konto oder eine Kategorie. Der Monat folgt der Einstellung
Kalender- oder Gehaltsmonat, wie die Auswertung. Eine Kategorie umfasst ihre Unterkategorien und aufgeteilte Teile
anderer Buchungen. In der *Auswertung* öffnet ein Tipp auf eine Kategorie direkt ihre Buchungen in diesem Monat.

## Kategorien und Regeln

Über 1.500 Suchbegriffe für deutsche Händler, Versicherer, Energie- und Telefonanbieter sind eingebaut. Wenn du bei einer Buchung
die Kategorie änderst, schlägt Kassensturz eine Regel vor („Auch künftig so zuordnen, wenn … vorkommt“) und zeigt, wie viele
Buchungen sie betrifft. Eigene Regeln gehen den eingebauten vor und stehen unter *Einstellungen*. Buchungen lassen sich auf
mehrere Kategorien aufteilen, in der Weboberfläche und in der App: In der App öffnest du die Buchung und tippst unter der
Kategorie auf *Auf mehrere Kategorien aufteilen*. Je Teil wählst du Kategorie und Betrag; was übrig bleibt, behält die
Kategorie der Buchung. Auswertung und Budgets rechnen mit den Teilen.

**Eigene Kategorien** legst du in der App unter *Kategorien* oder im Web unter *Einstellungen → Kategorien & Regeln* an.
Dort lassen sie sich auch umbenennen, unter eine andere Oberkategorie verschieben und löschen. Beim Verschieben behalten
alle Buchungen ihre Kategorie und zählen in Auswertung und Budgets bei der neuen Oberkategorie. Beim Löschen gehen sie
samt Regeln an die Oberkategorie, ohne eine an „Sonstiges“. Die eingebauten Kategorien lassen sich nur umbenennen.

In der App stehen die eigenen Regeln unter *Mehr → Kategorien, Regeln, Gelerntes*: anlegen (Suchbegriff, Kategorie,
für alle Buchungen, nur Ausgaben oder nur Einnahmen), mit dem Schalter aus- und wieder einschalten oder löschen. Nach
jeder Änderung ordnet Kassensturz neu zu und sagt, wie viele Buchungen sich geändert haben.

**Erstattungen.** Ordnest du eine Gutschrift einer Ausgaben-Kategorie zu, etwa die Retoure beim Modehändler unter
*Kleidung*, mindert sie die Ausgaben dieser Kategorie, statt als Einnahme zu zählen. Das gilt für Auswertung, Budgets,
Wochen-, Monats- und Jahresrückblick. Eine Kategorie fällt dabei höchstens auf null; lag der Kauf im Monat davor, zählt
der Rest als Einnahme. Bleibt die Gutschrift in *Erstattungen* oder einer anderen Einnahmen-Kategorie, ist sie wie
bisher eine Einnahme. Kassensturz merkt sich die Zuordnung für Gutschriften getrennt von Ausgaben: Die nächste Retoure
beim selben Händler landet von selbst in derselben Kategorie.

## Verträge und Kündigungen

Wiederkehrende Zahlungen werden über Gläubiger-ID und Mandatsreferenz erkannt, sonst über Name und Rhythmus (wöchentlich bis
jährlich). Steigt der Betrag, erscheint ein Hinweis mit den Mehrkosten pro Jahr. Zu jedem Vertrag kannst du Kundennummer,
Vertragsende und Kündigungsfrist hinterlegen; Kassensturz erinnert dann rechtzeitig vor Fristende.

**Vertrag aus einer Buchung anlegen** (Web ab 0.3.218, App ab 0.3.143): Öffne die Buchung und tippe unter „Vertrag“ auf
*Neuen Vertrag daraus machen*. Name, Betrag, Rhythmus, nächste Zahlung, Konto und Kategorie sind ausgefüllt. Darunter
stehen die ähnlichen Buchungen desselben Anbieters; angehakt sind die, die vermutlich dazugehören. Den Rhythmus schlägt
Kassensturz aus ihren Abständen vor, bei nur einer Buchung „jährlich“. Künftige Abbuchungen erkennt Kassensturz an einer
Nummer im Verwendungszweck, die in allen angehakten und in keiner anderen Buchung steht, etwa der Vertragsnummer. Gibt
es keine, zählt der Betrag, und zwar höchstens bis zur Mitte zum nächsten anderen Betrag dieses Anbieters. So bleiben
zwei Versicherungen über 100 € und 98 € getrennt. Hat eine nicht angehakte Buchung denselben Betrag, ordnet Kassensturz
nur die angehakten zu und sagt das im Formular. Betrag und Termin aus dem Formular gelten bis zur nächsten Abbuchung.
Bleibt sie länger als eineinhalb Zeiträume aus, gilt der Vertrag als beendet; kommt doch noch eine, läuft er weiter.
Löschst du ihn, sind seine Buchungen wieder frei.

**Buchung einem Vertrag zuordnen** (ab 0.3.177, App 0.3.112): Bucht ein Anbieter von einem anderen Konto, mit neuem Mandat
oder unter anderem Namen ab, erkennt Kassensturz das nicht immer als denselben Vertrag. Öffne die Buchung und wähle unter
„Vertrag“ den richtigen; zur Wahl stehen alle Verträge, auch beendete und die anderer Konten. Mit dem Haken gilt das auch
für alle Buchungen des Empfängers mit ähnlichem Betrag, auch für künftige. Zwei getrennt erkannte Verträge werden so
wieder einer. Laufen beide Zahlungen gleichzeitig, lehnt Kassensturz das Zusammenlegen ab, weil die Prognose sonst nur
noch eine davon erwarten würde. Eine Nachzahlung mit deutlich anderem Betrag ändert den erwarteten Betrag nicht.
„Zuordnung aufheben“ überlässt die Buchung wieder der Erkennung.

„Kündigung schreiben“ erzeugt ein Kündigungsschreiben (fristgerecht, zu einem Datum oder als Sonderkündigung bei
Preiserhöhung) inklusive Widerruf des SEPA-Mandats. Es lässt sich als E-Mail öffnen, kopieren oder als PDF drucken.
Dafür einmal unter *Einstellungen* Name und Anschrift eintragen. Die Schreiben sind Vorlagen, keine Rechtsberatung.

**Verlauf** (App 0.3.140): *Planung → Verträge* zeigt die letzten zwölf Monate. Gezählt wird, was an dem Tag wirklich
abgebucht wurde, auch für beendete Verträge. Ein Jahresbeitrag steht deshalb ganz in seinem Monat, während „Fixkosten pro
Monat“ ihn auf zwölf Monate verteilt. Auch *Planung → Budgets* hat einen Verlauf: die Ausgaben von den gemeinsamen Konten
in allen Kategorien, die heute ein Budget haben. Die Linie ist die Summe deiner heutigen Budgets; frühere Beträge
speichert Kassensturz nicht. Hat eine Oberkategorie ein Budget, sind ihre Unterkategorien darin enthalten und zählen
nicht noch einmal.

## Steuer und Belege

In jeder Buchung gibt es den Abschnitt „Steuer und Belege“.

**Kassenbon fotografieren** (Handy-App: Plus-Knopf → Kamera-Symbol, oder lange auf das App-Symbol drücken; im Web unter
Umsätze → *Kassenbon lesen* mit einem Foto oder PDF): Kassensturz
liest Betrag, Datum und Geschäft vom Bon und sucht Buchungen über genau diesen Betrag zwei Tage vor bis sechs Tage nach dem
Datum des Bons (Kartenzahlungen bucht die Bank oft später). Ein Tipp hängt das Foto als Beleg an. Gibt es keine passende
Buchung, trägt *Als Bar-Ausgabe eintragen* den Bon mit Betrag, Datum und Geschäft auf ein Konto ohne Bankabruf ein, mit
dem Foto als Beleg. Die Texterkennung (Tesseract, deutsch) läuft auf deinem Server; das Foto wird nur gespeichert, wenn du
es anhängst. Gelesen wird die Endsumme (*Summe*, *Zu zahlen*, *Gesamt* …); bei einem unscharfen oder schiefen Foto
lieber neu fotografieren.

**Nach Artikeln aufteilen** steht unter den Belegen einer Ausgabe und beim Lesen eines Bons zur Auswahl. Kassensturz liest
die Artikel mit Preis und schlägt Kategorien vor: zuerst, was du für denselben Artikel schon einmal gewählt hast, sonst aus
einer kurzen Wortliste, etwa Shampoo zu Drogerie. Rabatt und Pfand stecken im Artikel davor. Du kannst Kategorie und Betrag
je Artikel ändern; was keine eigene Kategorie bekommt oder nicht gelesen wurde, bleibt bei der Kategorie der Buchung.
Gespeichert wird eine normale Aufteilung mit den Artikeln als Notiz, höchstens zehn Kategorien. Ergeben die gelesenen
Artikel nicht den gebuchten Betrag, steht das dabei. Je gerader und schärfer das Foto, desto besser.

**Für die Steuererklärung** markiert die Buchung mit einer Art: Handwerkerleistung, haushaltsnahe Dienstleistung,
Arbeitsmittel und Werbungskosten, Spende, Versicherung und Vorsorge, Krankheitskosten, Kinderbetreuung oder Sonstiges.
Unter *Einstellungen → Steuer* sammelt Kassensturz die markierten Buchungen je Jahr, zeigt die Summe je Art und wie
viele davon noch keinen Beleg haben. „Als CSV“ lädt die Liste für die Steuererklärung oder den Steuerberater herunter.
Kassensturz markiert nichts von selbst und rechnet keine Steuer aus; die Liste ist eine Sammlung, keine Steuerberatung.

**Vorschläge** zeigen Ausgaben des Jahres, die noch nicht markiert sind und zählen könnten: weil du denselben Empfänger
schon einmal markiert hast, weil Name oder Verwendungszweck passt oder wegen der Kategorie (Gesundheit, Versicherungen).
Anfangs ist nichts angekreuzt. Die Art lässt sich vor dem Übernehmen ändern, danach in der Buchung. „Nicht mehr
vorschlagen“ gilt für den Empfänger und für alle Jahre. Barzahlungen fehlen bei Handwerkern und Haushaltshilfen, weil das
Finanzamt sie dort nicht anerkennt.

**Freistellungsaufträge** trägst du je Bank mit Betrag und zugehörigen Konten ein; die Banken melden sie nicht, und
Kassensturz schickt nichts an sie. Verbraucht ist, was auf diesen Konten im Jahr an Zinsen, Dividenden und Ausschüttungen
gebucht wurde. Verkaufsgewinne und die Vorabpauschale stehen in keiner Buchung und fehlen, und hat die Bank schon Steuer
abgezogen, zählt nur der ausgezahlte Rest. Genau ist deshalb immer die Angabe der Bank.

**Vorabpauschale** ist die Steuer auf Fonds und ETFs, die Erträge ansammeln. Die Bank zieht sie Anfang Januar für das
Vorjahr vom Konto ein, wenn der Freistellungsauftrag nicht reicht. Kassensturz schätzt sie für jeden Fonds in deinen
Positionen: Wert am Jahresanfang mal Basiszins (2026: 3,20 %) mal 70 %, höchstens der Zuwachs des Jahres, abzüglich der
Ausschüttungen. Davon ist bei Aktienfonds 30 % steuerfrei; für andere Fonds wählst du die Art selbst. Der Betrag steht in
der Prognose, bis ihn die Bank bucht, spätestens bis Ende Januar.

Zwei Angaben machen die Schätzung besser: der Freistellungsauftrag mit seinen Konten, und bei Fonds, die du im Jahr
dazugekauft hast, die Stückzahl vom 1. Januar. Ohne sie zählen alle Anteile für das ganze Jahr, und die Schätzung ist zu
hoch. Bei Trade Republic kommen die Käufe aus dem Transaktionsexport. Einzelne Aktien und Krypto sind nicht betroffen.
Eingeplant wird die Steuer nur, wenn Kassensturz das Konto der Bank findet: aus dem Freistellungsauftrag oder weil Konto
und Depot dieselbe Bank haben.

**Belege** hängst du als Foto (JPEG, PNG, WebP) oder PDF an, bis 10 MB je Datei und zehn je Buchung. Am Handy
bietet die Dateiauswahl je nach Browser auch die Kamera an. Die Dateien liegen im Datenordner der App unter `belege/` und sind damit
in der Sicherung von Home Assistant enthalten. Wird eine Buchung oder ihr Konto gelöscht, verschwinden auch ihre
Belege. In der Mobile-App geht dasselbe in der Buchung: Steuerart wählen, Rechnung fotografieren oder ein Foto aus
der Galerie nehmen. Beim Umzug kommen die Belege mit, wenn du die vollständige Sicherung nimmst; „Nur Datenbank“ enthält
sie nicht.

**Garantie bis** gibt es bei jeder Ausgabe: zwei, drei oder fünf Jahre ab Kaufdatum oder ein eigenes Datum. Unter
*Einstellungen → Garantien* stehen die laufenden Garantien, die nächste zuerst. 30 Tage vor dem Ende erinnert
Kassensturz in der Übersicht und per Mitteilung und sagt dazu, wenn noch kein Beleg hinterlegt ist. Als Name erscheint
die Notiz der Buchung, sonst der Händler; eine Notiz wie „Waschmaschine“ macht die Erinnerung also verständlicher.
Kündigungsfristen von Verträgen meldet Kassensturz schon länger, siehe Verträge.

## Home Assistant

Mit `sensors: true` legt Kassensturz diese Sensoren an und aktualisiert sie alle 15 Minuten sowie nach jedem Import.
Nach einem Neustart von Home Assistant sind sie spätestens nach einer Minute wieder da. Sollen keine Kontostände nach
Home Assistant, die Marktwert-Schätzung aber weiterlaufen: `sensors: false` und `sensor_assets: true`, dann gibt es nur
`sensor.kassensturz_sachwerte`. Schon angelegte Sensoren verschwinden erst mit dem nächsten Neustart von Home Assistant.

| Sensor | Inhalt |
|---|---|
| `sensor.kassensturz_kontostand` | Summe der Konten in der Prognose, Einzelstände als Attribut `konten`; `aeltester_stand` und `veraltete_konten` (siehe unten) |
| `sensor.kassensturz_frei_verfuegbar` | frei bis zum nächsten Gehalt, Attribute `bis` und `pro_tag`; `aeltester_stand` und `veraltete_konten` |
| `sensor.kassensturz_prognose_monatsende` | erwarteter Stand am Monatsende; Attribute `alltag_pro_monat`, `alltag_monate`, `alltag_kategorien`, `einzelausgaben`, `ausgenommene_empfaenger` |
| `sensor.kassensturz_tiefster_stand` | tiefster erwarteter Stand der nächsten 45 Tage, Attribut `datum` |
| `sensor.kassensturz_fixkosten_monat` | Summe aller laufenden Verträge pro Monat |
| `sensor.kassensturz_ausgaben_monat` | Ausgaben im laufenden Monat |
| `sensor.kassensturz_naechste_zahlung` | nächste feste Abbuchung, Attribute `empfaenger`, `datum` und `naechste` (die nächsten fünf) |
| `sensor.kassensturz_konto_*` | ein Sensor je Konto |
| `sensor.kassensturz_budget_*` | Restbudget je Kategorie mit Budget |
| `sensor.kassensturz_vermoegen` | alles zusammen, Kredite abgezogen; Attribute `alltag`, `ruecklagen`, `depots`, `immobilien`, `kredite` |
| `sensor.kassensturz_ersparnisse` | Rücklagen und Depots |
| `sensor.kassensturz_schulden` | Restschuld aller Kredite, dazu das Minus von Kreditkarten außerhalb der Prognose |
| `sensor.kassensturz_ruecklage_jahreskosten` | was für Jahreskosten zurückgelegt sein sollte, Attribut `pro_monat` |
| `sensor.kassensturz_sparziel_*` | gesparter Betrag je Sparziel, Attribute `ziel`, `rest`, `prozent`, `bis`, `pro_monat` |

Kontostand, Konten, Vermögen, Ersparnisse und Schulden führen eine Langzeitstatistik. Damit zeigt die
Statistik-Karte ihren Verlauf über Monate und Jahre.

`aeltester_stand` ist der Tag des ältesten Kontos in der Summe, `veraltete_konten` die Liste der Konten, die schon zu
lange nichts bekommen haben (leer, wenn alles aktuell ist). Damit lässt sich eine Karte ausgrauen oder eine Automation
bauen, die nur mit frischen Zahlen arbeitet:

```yaml
condition: template
value_template: "{{ state_attr('sensor.kassensturz_frei_verfuegbar', 'veraltete_konten') | count == 0 }}"
```

Benachrichtigungen gibt es, wenn die Prognose unter `warn_threshold` fällt, ein Vertrag teurer wird, eine Kündigungsfrist naht,
ein Budget überschritten ist, der tägliche Abruf eine TAN braucht, eine Bank seit Tagen nicht mehr abgerufen wird oder neue Buchungen eingegangen sind
(abschaltbar mit `notify_new_transactions`). Ohne `notify_service` landen sie als persistente
Benachrichtigung in Home Assistant, mit zum Beispiel `notify.mobile_app_pixel` direkt auf dem Handy.

### Benachrichtigungen direkt von der App

In der App unter *Einstellungen → Benachrichtigungen* (Android). Sie kommen dann von der Kassensturz-App statt aus Home
Assistant:

- Die App fragt etwa alle 15 Minuten deinen Server, auch wenn sie geschlossen ist. Android verschiebt das, wenn das Handy
  lange ruht. Google oder ein anderer Dienst ist nicht beteiligt. Unterwegs muss der Server erreichbar sein, bei Tailscale
  also die Verbindung laufen; sonst kommen die Meldungen nach, sobald er es wieder ist (bis zu drei Tage alte).
- Home Assistant schickt an `notify_service` nichts mehr, sobald ein Handy selbst meldet. Der eigene Dienst einer Person
  schweigt, sobald ihr Handy selbst meldet. Sensoren und Ereignisse für Automationen bleiben.
- Jede Person bekommt nur Meldungen zu ihren eigenen und den gemeinsamen Konten, auch Warnungen und Rückblicke.
- Öffnest du die App 30 Tage nicht, endet wie die Anmeldung auch das, und Home Assistant übernimmt wieder.
- Auf derselben Seite lassen sich neue Buchungen, Warnungen und Rückblicke einzeln ausschalten, für jedes Handy getrennt.
- **Kategorie gleich wählen** (App 0.3.129, Kassensturz 0.3.195): Findet Kassensturz für eine neue Buchung keine
  Kategorie, fragt eine eigene Mitteilung danach und bietet bis zu drei an: zuerst den Hinweis aus deinen Buchungen, dann
  die in den letzten 180 Tagen häufigsten. Ein Tipp genügt, die App bleibt zu. Ist der Server gerade nicht erreichbar,
  versucht es das Handy später noch einmal. Je Abruf kommen höchstens drei solche Fragen, für die größten Beträge.
- Ein Tippen öffnet, worum es geht: die Umsätze, den Vertrag, die Budgets, die Auswertung oder die Übersicht.
- Die Schalter `notify_new_transactions`, `notify_month_review` und `notify_week_review` gelten auch hier.

### Fertige Karte fürs Dashboard

Eine Karte mit allem Wichtigen: frei verfügbar, Kontostand, Prognose und Ausgaben des Monats, die Budgets mit Ampel,
die nächsten fünf Abbuchungen, ob alle Konten aktuell sind, und der Kontostand der letzten 90 Tage. Sie braucht nur die
Sensoren oben, keine Zusatzkarten. Zum Einfügen: Dashboard bearbeiten → *Karte hinzufügen* → *Manuell* → den Text
einfügen → *Speichern*. Dieselbe Datei liegt im Repository unter `kassensturz/dashboard/finanzen-karte.yaml`.

```yaml
# Kassensturz: fertige Karte für ein Dashboard in Home Assistant.
# Einfügen: Dashboard bearbeiten → Karte hinzufügen → „Manuell“ → diesen Text einfügen → Speichern.
# Braucht nur die Sensoren, die Kassensturz mit `sensors: true` anlegt; keine Zusatzkarten aus HACS.
type: vertical-stack
cards:
  - type: heading
    heading: Finanzen
    icon: mdi:wallet-outline
  - type: grid
    columns: 2
    square: false
    cards:
      - type: tile
        entity: sensor.kassensturz_frei_verfuegbar
        name: Frei bis zum Gehalt
      - type: tile
        entity: sensor.kassensturz_kontostand
        name: Kontostand
      - type: tile
        entity: sensor.kassensturz_prognose_monatsende
        name: Prognose Monatsende
      - type: tile
        entity: sensor.kassensturz_ausgaben_monat
        name: Ausgaben diesen Monat
  - type: markdown
    title: Budgets
    content: |
      {%- set ns = namespace(rows=[]) %}
      {%- for s in states.sensor if s.entity_id.startswith('sensor.kassensturz_budget_') %}{% set ns.rows = ns.rows + [s] %}{% endfor %}
      {%- for s in ns.rows | sort(attribute='attributes.prozent', reverse=true) %}
      {%- set rest = s.state | float(0) %}
      - {{ '🔴' if rest < 0 else '🟠' if (s.attributes.prozent | int(0)) >= 80 else '🟢' }} **{{ s.name | replace('Kassensturz Budget ', '') }}**: {{ 'über' if rest < 0 else 'noch' }} {{ '%.2f' | format(rest | abs) | replace('.', ',') }} € von {{ '%.2f' | format(s.attributes.budget | float(0)) | replace('.', ',') }} € ({{ s.attributes.prozent }} %)
      {% else %}
      Noch keine Budgets angelegt.
      {% endfor %}
  - type: markdown
    title: Nächste Abbuchungen
    content: |
      {%- set coming = state_attr('sensor.kassensturz_naechste_zahlung', 'naechste') or [] %}
      {%- for p in coming %}
      - {{ as_timestamp(p.datum) | timestamp_custom('%d.%m.') }} · **{{ p.empfaenger }}** · {{ '%.2f' | format(p.betrag | float(0)) | replace('.', ',') }} €
      {% else %}
      In den nächsten Wochen steht keine feste Abbuchung an.
      {% endfor %}
  - type: markdown
    title: Bankabruf
    content: |
      {%- set stale = state_attr('sensor.kassensturz_kontostand', 'veraltete_konten') or [] %}
      {%- set oldest = state_attr('sensor.kassensturz_kontostand', 'aeltester_stand') %}
      {%- if states('sensor.kassensturz_kontostand') in ['unknown', 'unavailable'] %}
      ⚪ Kassensturz hat noch keine Zahlen geschickt.
      {%- elif stale | count == 0 %}
      🟢 Alle Konten sind aktuell{% if oldest %}, ältester Stand vom {{ as_timestamp(oldest) | timestamp_custom('%d.%m.%Y') }}{% endif %}.
      {%- else %}
      🟠 Lange nichts Neues: {{ stale | join(', ') }}. Abruf oder Import in Kassensturz prüfen.
      {%- endif %}
  - type: statistics-graph
    title: Kontostand, 90 Tage
    entities:
      - entity: sensor.kassensturz_kontostand
        name: Kontostand
    stat_types:
      - state
    period: day
    days_to_show: 90
    chart_type: line
```

Die nächsten Abbuchungen stehen als Liste im Attribut `naechste` von `sensor.kassensturz_naechste_zahlung`, jede mit
`empfaenger`, `datum` und `betrag`.

Die Sensoren werden über die API gesetzt und haben deshalb keine eindeutige ID; Name und Symbol lassen sich in der
Oberfläche nicht ändern. Nach einem Neustart von Home Assistant sind sie spätestens nach einer Minute wieder da.

### Ereignisse für Automationen

Mit `events: true` feuert Kassensturz Ereignisse, auf die Automationen reagieren können:

| Ereignis | Wann | Daten |
|---|---|---|
| `kassensturz_neue_buchungen` | der automatische Abruf oder der Eingangsordner hat Buchungen geliefert | `anzahl`, `konten`, `summe` |
| `kassensturz_gehalt_eingegangen` | eine neue Buchung der Kategorie Gehalt ab 200 € | `betrag`, `konto`, `von`, `datum` |
| `kassensturz_grosse_abbuchung` | eine neue Abbuchung ab `large_transaction` Euro, Umbuchungen ausgenommen | `betrag`, `konto`, `an`, `datum` |
| `kassensturz_budget_schwelle` | ein Budget erreicht 80 % oder 100 %, je Schwelle einmal im Monat | `kategorie`, `schwelle`, `prozent`, `budget`, `ausgegeben`, `rest`, `monat`; bei eigenen Budgets dazu `person` und `person_id` |
| `kassensturz_auffaelligkeit` | eine Auffälligkeit, je Buchung einmal | `art` (`doppelt`, `erste_lastschrift`, `hoher_betrag`), `empfaenger`, `betrag`, `konto`, `datum`, `rueckgabe_bis` |

Wie bei den Mitteilungen zählen nur Buchungen, die ohne dein Zutun ankommen. Je Abruf gibt es höchstens zehn
Gehalts- und zehn Abbuchungs-Ereignisse.

Beispiel: Ansage, wenn das Gehalt da ist.

```yaml
triggers:
  - trigger: event
    event_type: kassensturz_gehalt_eingegangen
actions:
  - action: notify.mobile_app_pixel
    data:
      title: Gehalt ist da
      message: "{{ trigger.event.data.betrag }} € auf {{ trigger.event.data.konto }}"
```

Beispiel: Hinweis, sobald ein Budget zu 80 % verbraucht ist.

```yaml
triggers:
  - trigger: event
    event_type: kassensturz_budget_schwelle
    event_data:
      schwelle: 80
actions:
  - action: notify.mobile_app_pixel
    data:
      message: "{{ trigger.event.data.kategorie }}: noch {{ trigger.event.data.rest }} € übrig"
```

## Optionen

| Option | Bedeutung |
|---|---|
| `fints_product_id` | Produkt-ID für den Bankabruf |
| `sync_time` | Uhrzeit des ersten Abrufs am Tag (HH:MM) |
| `syncs_per_day` | Abrufe am Tag über Open Banking, 1 bis 3, im Abstand von sechs Stunden und nur bis Mitternacht (Standard: 3). FinTS bleibt bei einem Abruf am Tag, weil jeder eine TAN verlangen kann |
| `backup_folder`, `backup_password` | Zweite, verschlüsselte Sicherung an einem anderen Ort, siehe *Wiederherstellung* |
| `sensors` | Sensoren in Home Assistant anlegen |
| `sensor_assets` | Nur `sensor.kassensturz_sachwerte` anlegen, wenn `sensors` aus ist (Standard: aus) |
| `notify_service` | z. B. `notify.mobile_app_pixel`, leer für persistente Benachrichtigungen |
| `notify_new_transactions` | Meldung bei neuen Buchungen aus dem automatischen Abruf und dem Eingangsordner (Standard: an) |
| `notify_month_review` | Monatsabschluss des Vormonats in der ersten Woche des Monats (Standard: an) |
| `notify_week_review` | Wochenrückblick sonntags ab 18 Uhr: Ausgaben der Woche ohne feste Zahlungen, verglichen mit dem Schnitt der acht Wochen davor, dazu die größten Kategorien und Budgets ab 80 % (Standard: an) |
| `events` | Ereignisse für Automationen senden (Standard: an) |
| `large_transaction` | Betrag in Euro, ab dem eine Abbuchung als groß gilt (Standard: 500, 0 schaltet ab) |
| `warn_threshold` | Warnung, wenn die Prognose unter diesen Betrag in Euro fällt |
| `cancellation_reminder_days` | Tage vor Ende einer Kündigungsfrist, an denen Kassensturz erinnert, kommagetrennt (Standard: `45,21,7`, erlaubt 1 bis 365) |
| `import_folder` | Eingangsordner, Standard `/share/kassensturz`; leer lässt ihn aus |
| `trusted_proxies` | Nur für die Handy-App: IP-Adressen oder Netze der Proxys, über die sie per HTTPS kommt, z. B. `172.30.32.1/32` für den Tailscale-Service (Standard: leer) |
| `mobile_client_networks` | Nur für die Handy-App: private Netze, aus denen Geräte die App direkt per HTTPS erreichen dürfen (Standard: leer) |
| `mobile_server_url` | Nur für die Handy-App: HTTPS-Adresse ohne Pfad für den QR-Code zum Koppeln; leer schaltet den QR-Code ab |
| `web_pin_reset` | Nur bei vergessener PIN: einschalten und neu starten entfernt die PIN der Weboberfläche; danach wieder ausschalten (Standard: aus) |

## PIN-Sperre und Privatmodus

**PIN-Sperre.** Unter *Einstellungen → Sicherheit* lässt sich eine PIN aus 4 bis 12 Ziffern einrichten. Danach zeigt die
Oberfläche erst nach der PIN Daten, auch wenn Home Assistant angemeldet bleibt, etwa auf einem Tablet in der Küche.
Nach einer wählbaren Zeit ohne Bedienung (Standard: 5 Minuten) sperrt sie von selbst; *Jetzt sperren* oben rechts
sperrt sofort. Die PIN liegt nur als Hash (scrypt mit Salz) in der Datenbank. Nach fünf falschen PINs ist die Eingabe
fünf Minuten gesperrt; ein Neustart der App sperrt ebenfalls. Ändern oder entfernen lässt sich die PIN nur mit ihr
selbst. PIN vergessen: Option `web_pin_reset` einschalten, die App neu starten, die Option wieder ausschalten.

Die Handy-App hat ihre eigene Sperre (Fingerabdruck, Gesicht oder die PIN des Handys) unter *Einstellungen → App-Sperre*.

**Privatmodus.** Das Auge oben rechts (im Web wie in der Handy-App) ersetzt alle Beträge durch „•••“. Das ist zum
Vorführen gedacht: Man sieht, wie Kassensturz aussieht, aber keine Summen. Kontonamen, Buchungstexte und die Form der
Diagramme bleiben sichtbar. Der Schalter gilt nur auf dem Gerät, auf dem er umgelegt wurde, und bleibt dort gespeichert.

## Datenschutz

- Die Oberfläche ist nur über Home Assistant (Ingress) erreichbar, es wird kein Port nach außen geöffnet.
- Verbindungen gibt es nur zu deiner Bank (FinTS), zu Enable Banking (falls eingerichtet) und zu Home Assistant selbst. Die Schrift ist
  eingebettet, es werden keine externen Ressourcen geladen.
- Daten liegen in `/data/kassensturz.sqlite` und sind Teil der Home-Assistant-Backups; gespeicherte PINs und der
  Enable-Banking-Schlüssel nicht. Während einer Sicherung hält Home Assistant die App für wenige Sekunden an, damit die
  Datenbank vollständig und in sich stimmig gesichert wird.
- Zusätzlich legt die App einmal am Tag und vor dem ersten Start einer neuen Version eine Kopie der Datenbank in
  `/data/backups` ab (die letzten 7 Tageskopien, die letzten 3 vor einem Versionswechsel). Diese Kopien sind nicht Teil
  der Home-Assistant-Backups, weil dort die Datenbank selbst enthalten ist.
- Antwortet die App nicht mehr, startet Home Assistant sie über den Watchdog neu.
- *Einstellungen → Alle Buchungen als CSV* exportiert alles in einer Datei.

## Wiederherstellung

Unter *Einstellungen → Zustand* steht, ob die Datenbank in Ordnung ist, wie alt die jüngste Sicherungskopie ist und ob
alle Belegdateien da sind. „Jüngste Sicherung prüfen“ öffnet die Kopie nur lesend, prüft sie vollständig und nennt,
wie viele Buchungen sie enthält. „Wiederherstellung proben“ geht einen Schritt weiter: Kassensturz kopiert die
jüngste Kopie in einen getrennten Ordner, öffnet sie dort wie beim Start, bringt sie auf das aktuelle Schema, rechnet
Salden und Übersicht und vergleicht Konten und Buchungen mit dem laufenden Bestand. Der laufende Bestand bleibt dabei
unverändert, der Ordner wird danach gelöscht. Kassensturz prüft die Datenbank außerdem bei jedem Start und meldet
einen Fehler in der Übersicht.

Drei Wege zurück, vom einfachsten zum aufwendigsten:

1. **Backup von Home Assistant einspielen.** *Einstellungen → System → Backups*, das Backup wählen, nur die App
   „Kassensturz“ anhaken, wiederherstellen. Das bringt Datenbank und Belege auf den Stand des Backups. Gespeicherte
   PINs und der Enable-Banking-Schlüssel sind nicht enthalten; die Bankzugänge musst du danach neu freigeben.
2. **Vollständige Sicherung in eine leere Installation.** Die ZIP-Datei aus *Einstellungen → Daten → Vollständige
   Sicherung* wie beim Umzug in den Eingangsordner legen, siehe unten. Geht nur, solange die Installation noch keine
   Konten und Buchungen hat; vorhandene Daten überschreibt Kassensturz nie.
3. **Tageskopie von Hand.** Unter `/data/backups` liegen die letzten sieben Tageskopien und drei Kopien von vor einem
   Versionswechsel. Dafür brauchst du Zugriff auf das Dateisystem der App: App stoppen, die gewünschte Kopie als
   `/data/kassensturz.sqlite` ablegen, die Dateien `kassensturz.sqlite-wal` und `-shm` löschen, App starten. Diese
   Kopien enthalten keine Belege.

Lade die vollständige Sicherung ab und zu herunter und heb sie außerhalb des Geräts auf. Sie enthält alle Buchungen
und Belege unverschlüsselt.

### Zweite Sicherung

Die Tageskopien liegen neben der Datenbank und enthalten keine Belege. Geht die Platte kaputt, sind sie mit weg. Deshalb
kann Kassensturz einmal am Tag Datenbank und Belege in eine verschlüsselte Datei an einem anderen Ort schreiben, etwa auf
eine andere Platte oder in einen Ordner, der in die Cloud wandert.

- **Einrichten in Home Assistant:** Optionen `backup_folder` (etwa `/share/kassensturz-sicherung`, der Ordner muss
  existieren) und `backup_password`.
- **Einrichten in Docker oder Unraid:** den Ordner als `/sicherung` einbinden und `KASSENSTURZ_BACKUP_PASSWORD` setzen.
- **Passwort:** mindestens 10 Zeichen. Bewahre es außerhalb des Servers auf; ohne das Passwort ist die Sicherung wertlos.
  Ältere Dateien behalten das Passwort, mit dem sie geschrieben wurden.
- **Was bleibt:** die letzten 14 Sicherungen und die jeweils letzte der letzten sechs Monate. Andere Dateien im Ordner fasst
  Kassensturz nicht an. Jede Datei wird nach dem Schreiben probeweise entschlüsselt.
- **Zustand:** *Einstellungen → Zustand* zeigt, wie alt die jüngste ist, und schreibt sie auf Knopfdruck. Klappt es länger
  als zwei Tage nicht, erscheint ein Hinweis in der Übersicht.
- **Zurückholen:** die Datei `kassensturz-sicherung-JJJJ-MM-TT.ksb` unverändert in den Eingangsordner unter `umzug/` einer
  leeren Installation legen, dort dasselbe Passwort einstellen und starten. Von Hand entschlüsseln geht im Container mit
  `python -m kassensturz.sicherung DATEI.ksb ZIEL.zip`.

PINs und der Enable-Banking-Schlüssel sind wie bei der vollständigen Sicherung nicht enthalten.

## Umzug in eine andere Installation

So ziehen alle Daten um, zum Beispiel von der lokalen App zur Installation über GitHub oder auf ein anderes Gerät:

1. In der alten Installation ein Home-Assistant-Backup anlegen.
2. *Einstellungen → Daten → Vollständige Sicherung* wählen. Der Browser lädt `kassensturz-sicherung.zip` herunter. Die
   Datei enthält alle Konten, Umsätze und Belege; behandle sie wie einen Ordner Kontoauszüge. „Nur Datenbank“ lädt
   stattdessen `kassensturz-umzug.sqlite` ohne Belege.
3. Die alte Installation stoppen, damit nicht zwei Instanzen dieselben Konten abrufen.
4. Die neue Installation einrichten, aber noch nicht starten. Die Datei unverändert in den Eingangsordner unter
   `umzug/` legen (Standard: `/share/kassensturz/umzug/`).
5. Die neue Installation starten. Im Protokoll steht „Daten aus der vollständigen Sicherung übernommen“ mit der Zahl
   der Belege, die Datei wird danach gelöscht. Optionen der App, PINs und den Enable-Banking-Schlüssel trägst du neu
   ein.
6. Stimmt alles, die alte Installation entfernen.

Die Übernahme findet nur statt, solange die neue Installation keine Konten und keine Umsätze hat. Hat sie schon Daten,
bleibt die Datei liegen und im Protokoll steht ein Hinweis. Passt bei der vollständigen Sicherung eine Prüfsumme nicht
oder enthält sie fremde Dateien, wird nichts übernommen.
