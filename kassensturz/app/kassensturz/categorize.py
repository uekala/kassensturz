"""Kategorien, eingebaute Regeln, Umbuchungserkennung."""
from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from .db import Database, now_iso
from .util import counterparty_key, norm

# (key, Name, Eltern-key, Art)
DEFAULT_CATEGORIES = [
    ("einnahmen", "Einnahmen", None, "income"),
    ("gehalt", "Gehalt", "einnahmen", "income"),
    ("erstattungen", "Erstattungen", "einnahmen", "income"),
    ("sonstige_einnahmen", "Sonstige Einnahmen", "einnahmen", "income"),
    ("wohnen", "Wohnen", None, "expense"),
    ("miete", "Miete & Nebenkosten", "wohnen", "expense"),
    ("energie", "Strom & Gas", "wohnen", "expense"),
    ("internet", "Internet & Telefon", "wohnen", "expense"),
    ("rundfunk", "Rundfunkbeitrag", "wohnen", "expense"),
    ("haushalt", "Haushalt & Einrichtung", "wohnen", "expense"),
    ("lebensmittel", "Lebensmittel & Drogerie", None, "expense"),
    ("supermarkt", "Supermarkt", "lebensmittel", "expense"),
    ("drogerie", "Drogerie", "lebensmittel", "expense"),
    ("mobilitaet", "Mobilität", None, "expense"),
    ("laden", "Laden & Tanken", "mobilitaet", "expense"),
    ("auto", "Auto", "mobilitaet", "expense"),
    ("oepnv", "Bahn & ÖPNV", "mobilitaet", "expense"),
    ("parken", "Parken & Maut", "mobilitaet", "expense"),
    ("versicherungen", "Versicherungen", None, "expense"),
    ("abos", "Abos & Medien", None, "expense"),
    ("streaming", "Streaming & Musik", "abos", "expense"),
    ("software", "Software & Cloud", "abos", "expense"),
    ("presse", "Zeitungen & Magazine", "abos", "expense"),
    ("shopping", "Shopping", None, "expense"),
    ("online", "Online-Shopping", "shopping", "expense"),
    ("kleidung", "Kleidung & Schuhe", "shopping", "expense"),
    ("elektronik", "Elektronik", "shopping", "expense"),
    ("freizeit", "Freizeit", None, "expense"),
    ("restaurant", "Restaurants & Lieferdienste", "freizeit", "expense"),
    ("hobby", "Hobby & Sport", "freizeit", "expense"),
    ("reisen", "Reisen", "freizeit", "expense"),
    ("gesundheit", "Gesundheit", None, "expense"),
    ("bildung", "Bildung", None, "expense"),
    ("finanzen", "Finanzen", None, "expense"),
    ("bargeld", "Bargeld", "finanzen", "expense"),
    ("gebuehren", "Gebühren & Zinsen", "finanzen", "expense"),
    ("steuern", "Steuern", "finanzen", "expense"),
    ("sparen", "Sparen & Investieren", "finanzen", "expense"),
    ("kredite", "Kredite & Raten", "finanzen", "expense"),
    ("spenden", "Spenden & Geschenke", None, "expense"),
    ("sonstiges", "Sonstiges", None, "expense"),
    ("umbuchung", "Umbuchung", None, "transfer"),
    # Spätere Ergänzungen ans Ende: Die Reihenfolge (sort) der übrigen hängt an ihrer Stelle in dieser Liste.
    ("versand", "Versandkosten", "shopping", "expense"),
]

# (Kategorie-key, Vorzeichen, Suchbegriffe). Reihenfolge = Priorität.
BUILTIN_RULES: list[tuple[str, str, list[str]]] = [
    ("gehalt", "in", ["lohn", "gehalt", "bezuege", "besoldung", "entgelt", "rente", "salary", "payroll", "kindergeld", "familienkasse", "bundesagentur fuer arbeit", "elterngeld", "arbeitslosengeld", "buergergeld", "wohngeld", "versorgungsbezuege", "verguetung", "honorar", "krankengeld"]),
    ("erstattungen", "in", ["erstattung", "rueckerstattung", "refund", "rueckzahlung", "storno", "retoure", "rueckbuchung", "cashback", "steuererstattung", "gutschrift retoure", "ruecksendung"]),
    ("auto", "out", ["kfz-steuer", "kfz steuer", "kraftfahrzeugsteuer", "atu", "pitstop", "reifen", "werkstatt", "adac", "tuev", "dekra", "autowaesche", "waschstrasse", "autohaus", "carglass", "euromaster", "vergoelst", "autoteile", "kfzteile24", "waschpark", "mr. wash", "zulassungsstelle", "strassenverkehrsamt", "hauptuntersuchung", "kfz-werkstatt", "reifenservice", "autolackierer", "a.t.u"]),
    ("laden", "out", ["supercharger", "tesla", "ionity", "ladestrom", "allego", "fastned", "aral pulse", "enbw mobility", "maingau", "elli", "plugsurfing", "chargepoint", "shell recharge", "ewe go", "electra", "aral", "shell", "esso", "jet tankstelle", "total energies", "totalenergies", "avia", "star tankstelle", "tankstelle", "agip", "orlen", "tank & rast", "hem tankstelle", "westfalen tank", "ladesaeule", "ladestation", "tesla charging", "eon drive", "e.on drive", "mer germany", "pfalzwerke", "lichtblick emobility", "kraftstoff", "omv"]),
    ("oepnv", "out", ["db vertrieb", "deutsche bahn", "db fernverkehr", "deutschlandticket", "d-ticket", "flixbus", "flixtrain", "rheinbahn", "vrr", "swk mobil", "kvb", "bvg", "mvg", "hvv", "uber", "bolt", "free now", "freenow", "tier", "lime", "voi", "dott", "bahn.de", "db bahn", "nextbike", "call a bike", "miles mobility", "share now", "sixt share", "taxi", "moia", "nahverkehr", "verkehrsbetriebe", "verkehrsverbund", "vrs", "fahrkarte", "ticket bahn"]),
    ("parken", "out", ["parken", "parkhaus", "easypark", "parkster", "apcoa", "contipark", "park now", "parkandjoy", "mobilet", "maut", "toll", "parkgebuehr", "parkautomat", "parkschein", "q-park", "parkraum", "paybyphone"]),
    ("energie", "out", ["stadtwerke", "e.on", "eon energie", "rwe", "vattenfall", "enbw", "tibber", "lichtblick", "eprimo", "octopus energy", "yello", "naturstrom", "polarstern", "swk energie", "rheinenergie", "gasag", "entega", "fernwaerme", "enercity", "mainova", "n-ergie", "ewe vertrieb", "ostrom", "1komma5", "heizoel", "wasserwerk", "stadtentwaesserung", "abwasser", "abfallgebuehr", "muellabfuhr", "abschlag strom", "abschlag gas", "stromabschlag", "gasabschlag", "energieversorgung"]),
    ("internet", "out", ["telekom", "vodafone", "telefonica", "o2", "1&1", "1und1", "congstar", "freenet", "pyur", "netcologne", "deutsche glasfaser", "fraenk", "drillisch", "mobilcom", "klarmobil", "winsim", "simyo", "ortel", "aldi talk", "lidl connect", "unitymedia", "m-net", "sim.de", "blau.de", "blau mobilfunk", "otelo", "lebara", "lycamobile", "ay yildiz", "sipgate", "easybell", "ewe tel", "starlink", "handyvertrag", "mobilfunk", "festnetz"]),
    ("rundfunk", "out", ["rundfunk", "beitragsservice", "ard zdf"]),
    ("miete", "out", ["miete", "kaltmiete", "warmmiete", "nebenkosten", "hausgeld", "wohnungsbau", "vonovia", "leg wohnen", "wohnungsgesellschaft", "grundsteuer", "pacht", "wohnungsgenossenschaft", "wohnstaette", "hausverwaltung", "immobilienverwaltung", "wohnbau", "betriebskosten", "weg-verwaltung", "stellplatz", "garagenmiete", "deutsche wohnen", "abfallwirtschaft", "abfallgebuehr*", "muellabfuhr"]),
    ("versicherungen", "out", ["versicherung", "allianz", "huk-coburg", "huk24", "huk coburg", "ergo", "axa", "generali", "devk", "signal iduna", "debeka", "provinzial", "r+v", "ruv", "zurich", "gothaer", "cosmosdirekt", "hansemerkur", "barmenia", "lvm", "wgv", "verti", "da direkt", "haftpflicht", "techniker krankenkasse", "aok", "barmer", "dak", "ikk", "bkk", "ottonova", "wuestenrot", "continentale", "nuernberger", "alte leipziger", "vhv", "arag", "roland rechtsschutz", "krankenkasse", "dak-gesundheit", "knappschaft", "hallesche", "wuerttembergische", "die bayerische", "advocard", "getsafe", "hausrat", "rechtsschutz", "lebensversicherung", "unfallversicherung", "kfz-versicherung", "zahnzusatz"]),
    ("streaming", "out", ["netflix", "spotify", "disney plus", "disney+", "disneyplus", "prime video", "amazon prime", "primevideo", "dazn", "sky deutschland", "wow tv", "rtl+", "rtl plus", "joyn", "youtube premium", "audible", "deezer", "tidal", "paramount", "apple music", "crunchyroll", "magentatv", "waipu", "apple tv", "magenta tv", "zattoo", "twitch", "nintendo", "playstation", "xbox", "steamgames", "steam purchase", "epic games", "blizzard", "kindle unlimited", "storytel", "bookbeat", "kindle"]),
    ("software", "out", ["google storage", "google one", "google *", "icloud", "apple.com/bill", "apple services", "microsoft", "adobe", "dropbox", "github", "openai", "chatgpt", "anthropic", "claude.ai", "proton", "1password", "bitwarden", "nordvpn", "mullvad", "jetbrains", "nabu casa", "hetzner", "ionos", "strato", "all-inkl", "netcup", "cloudflare", "notion", "canva", "playstation", "xbox", "nintendo", "steam", "steamgames", "google workspace", "google cloud", "amazon web services", "digitalocean", "figma", "zoom.us", "atlassian", "tailscale", "shopify", "godaddy", "namecheap", "lastpass", "malwarebytes", "kaspersky", "midjourney", "perplexity"]),
    ("presse", "out", ["zeit verlag", "spiegel", "faz", "sueddeutsche", "rheinische post", "handelsblatt", "heise", "golem", "readly", "tagesspiegel", "welt plus", "bild plus", "westdeutsche zeitung", "zeit online", "zeit.de"]),
    ("supermarkt", "out", ["rewe", "edeka", "e center", "aldi", "lidl", "kaufland", "netto", "penny", "globus", "tegut", "norma", "marktkauf", "nahkauf", "denns", "alnatura", "hit markt", "famila", "combi", "picnic", "flink", "knuspr", "getir", "metro", "baeckerei", "backwerk", "metzgerei", "kamps", "trinkgut", "getraenkemarkt", "getraenke hoffmann", "backhaus", "back-factory", "fleischerei", "wochenmarkt", "biomarkt", "bio company", "reformhaus", "feinkost", "hofladen", "hellofresh", "bofrost", "eismann", "asia markt", "supermarkt", "lebensmittel"]),
    ("drogerie", "out", ["dm-drogerie", "dm drogerie", "dm fil", "rossmann", "mueller handels", "budni", "douglas", "flaconi", "dm drogeriemarkt", "dm-drogeriemarkt", "drogerie", "parfuemerie", "friseur", "frisoer", "barbershop", "kosmetikstudio", "nagelstudio", "rituals"]),
    ("restaurant", "out", ["lieferando", "wolt", "uber eats", "ubereats", "mcdonald", "burger king", "starbucks", "kfc", "subway", "vapiano", "dominos", "domino's", "pizza", "restaurant", "gaststaette", "cafe", "bistro", "imbiss", "doener", "sushi", "too good to go", "dean&david", "l'osteria", "losteria", "block house", "mcdonalds", "nordsee", "hans im glueck", "peter pane", "five guys", "dunkin", "pizzeria", "trattoria", "ristorante", "kebab", "kebap", "eiscafe", "eisdiele", "brauhaus", "kneipe", "kantine", "mensa", "lieferservice", "steakhouse", "burgerme", "baeckerei cafe", "coffee", "haferkater"]),
    ("hobby", "out", ["decathlon", "fitness", "mcfit", "fitx", "urban sports", "john reed", "clever fit", "kino", "cinemaxx", "uci kinowelt", "eventim", "ticketmaster", "thalia", "hugendubel", "bambu lab", "prusa", "conrad", "baumarkt-hobby", "lego", "intersport", "sportscheck", "bike", "fahrrad", "rose bikes", "bergfreunde", "globetrotter", "fitnessstudio", "schwimmbad", "sauna", "therme", "zoo", "museum", "theater", "konzert", "bowling", "kletterhalle", "sportverein", "vereinsbeitrag", "mitgliedsbeitrag", "tanzschule", "musikschule", "thomann", "spielwaren", "smyths", "bambulab", "3djake", "filament", "angelsport", "fahrrad xxl", "cinestar", "kinopolis", "mydays", "jochen schweizer"]),
    ("reisen", "out", ["booking.com", "airbnb", "lufthansa", "eurowings", "ryanair", "condor", "tui", "expedia", "hotel", "hrs", "trivago", "easyjet", "wizz air", "holidaycheck", "check24 reise", "ferienwohnung", "jugendherberge", "sixt", "europcar", "hertz", "avis", "flughafen", "airport", "airline", "turkish airlines", "pegasus", "sunexpress", "klm", "air france", "british airways", "vueling", "hostel", "motel one", "ibis", "mercure", "hilton", "marriott", "campingplatz", "faehre", "reisebuero", "getyourguide", "omio", "trainline", "kreuzfahrt", "enterprise rent", "mietwagen"]),
    ("kleidung", "out", ["h&m", "c&a", "primark", "zara", "deichmann", "snipes", "peek & cloppenburg", "p&c", "tk maxx", "uniqlo", "bonprix", "tchibo", "kik", "jack & jones", "s.oliver", "esprit", "nike", "adidas", "puma", "new yorker", "vero moda", "bershka", "pull&bear", "tom tailor", "gerry weber", "takko", "ernstings", "ernsting's family", "hunkemoeller", "calzedonia", "foot locker", "jd sports", "asos", "breuninger", "galeria", "karstadt", "kaufhof", "goertz", "levis", "hugo boss", "calvin klein", "tommy hilfiger", "lacoste", "juwelier", "pandora", "swarovski", "accessoires", "schuhhaus"]),
    ("elektronik", "out", ["mediamarkt", "media markt", "saturn", "cyberport", "notebooksbilliger", "alternate", "mindfactory", "reichelt", "berrybase", "apple store", "gravis", "caseking", "tink", "galaxus", "euronics", "medimax", "coolblue", "computeruniverse", "pollin", "voelkner", "arlt", "bechtle", "ubiquiti", "shelly", "handyshop"]),
    ("online", "out", ["amazon", "amzn", "otto", "zalando", "ebay", "temu", "shein", "aliexpress", "etsy", "about you", "idealo", "kleinanzeigen", "vinted", "wish", "amazon.de", "amzn mktp", "amazon marketplace", "alibaba", "banggood", "joom", "qvc", "baur", "mytoys", "babymarkt"]),
    ("haushalt", "out", ["ikea", "obi", "hornbach", "bauhaus", "toom", "hagebau", "poco", "xxxlutz", "roller", "action", "tedi", "depot", "jysk", "dehner", "home24", "westwing", "butlers", "nanu-nana", "kodi", "baumarkt", "moebel", "hoeffner", "segmueller", "moemax", "daenisches bettenlager", "kuechenstudio", "wmf", "gartencenter", "pflanzen koelle", "floristik", "blumenhaus", "schluesseldienst", "waescherei", "malerbetrieb", "sanitaer", "elektriker", "schornsteinfeger", "woolworth", "euroshop", "thomas philipps", "maec geiz", "fressnapf", "zooplus", "futterhaus", "tierarzt", "tierbedarf"]),
    ("gesundheit", "out", ["apotheke", "arzt", "zahnarzt", "praxis", "optiker", "fielmann", "apollo optik", "docmorris", "shop apotheke", "physiotherapie", "krankenhaus", "klinik", "labor", "medpex", "sanitaetshaus", "aerztin", "zahnaerztin", "kieferorthopaedie", "hautarzt", "orthopaedie", "heilpraktiker", "osteopathie", "psychotherapie", "logopaedie", "ergotherapie", "hoergeraete", "amplifon", "mister spex", "sanicare", "aponeo", "aerztliche verrechnungsstelle", "pvs", "zuzahlung", "massagepraxis", "impfung", "zahnarzt*", "arztpraxis", "hausarzt*", "dr. med", "gemeinschaftspraxis"]),
    ("bildung", "out", ["udemy", "coursera", "volkshochschule", "vhs", "schulgeld", "kita", "kindergarten", "studiengebuehr", "semesterbeitrag", "fernuni", "ihk", "linkedin learning", "skillshare", "nachhilfe", "studienkreis", "schuelerhilfe", "universitaet", "hochschule", "fahrschule", "buecherei", "bibliothek", "babbel", "duolingo", "weiterbildung", "pruefungsgebuehr", "klassenfahrt", "offene ganztagsschule", "elternbeitrag", "tagespflege", "schulbuch"]),
    ("bargeld", "out", ["geldautomat", "bargeldauszahlung", "bargeld", "auszahlung gaa", "gaa", "atm", "cash withdrawal", "barauszahlung", "bargeldausz", "geldautomaten"]),
    ("steuern", "out", ["finanzamt", "bundeskasse", "steuerberater", "lohnsteuerhilfe", "zollamt", "steuerverwaltung", "landeshauptkasse", "hauptzollamt", "einkommensteuer", "est-vorauszahlung", "umsatzsteuer", "taxfix", "wiso steuer", "smartsteuer", "stadtkasse", "kreiskasse", "bussgeld", "verwarngeld", "ordnungsamt", "gebuehrenbescheid", "bussgeld*", "kirchensteuer"]),
    ("sparen", "out", ["trade republic", "scalable capital", "sparplan", "wertpapier", "flatex", "smartbroker", "bitpanda", "coinbase", "kraken", "consorsbank depot", "onvista", "justtrade", "finanzen.net zero", "bausparkasse", "bausparvertrag", "schwaebisch hall", "lbs", "etf", "union investment", "deka", "dws", "fondsdepot", "fnz bank", "ebase", "growney", "quirion", "weltsparen", "raisin", "vermoegenswirksame", "riester", "ruerup", "binance", "bison app"]),
    ("kredite", "out", ["darlehen", "kredit", "tilgung", "finanzierung", "santander consumer", "targobank", "creditplus", "auxmoney", "smava", "ratenkauf", "leasing", "ratenzahlung", "consors finanz", "easycredit", "teambank", "bmw bank", "mercedes-benz bank", "volkswagen bank", "vw leasing", "tesla financial", "ikano bank", "kreditrate"]),
    ("spenden", "out", ["spende", "unicef", "wwf", "aerzte ohne grenzen", "caritas", "diakonie", "gofundme", "betterplace", "sos-kinderdorf", "greenpeace", "nabu", "drk", "deutsches rotes kreuz", "spendenkonto", "aktion deutschland hilft", "misereor", "brot fuer die welt", "tierschutz", "tierheim", "wikimedia", "patreon", "ko-fi", "moschee", "ditib", "zakat", "sadaka", "kirchengemeinde", "fleurop", "blume 2000"]),
    ("gebuehren", "out", ["entgelt", "entgeltabschluss", "kontofuehrung", "kontoentgelt", "gebuehr", "zinsen", "abschluss", "rechnungsabschluss", "jahresgebuehr", "kartenpreis", "auslandseinsatz", "fremdwaehrung", "kontofuehrungsgebuehr", "sollzinsen", "ueberziehungszinsen", "dispozinsen", "mahngebuehr", "notar", "rechtsanwalt", "inkasso", "schufa", "buergeramt", "einwohnermeldeamt"]),
]

# Wortteile, die auch mitten in einem zusammengesetzten Namen eindeutig sind: „Adlerapotheke“, „Stadtbäckerei“,
# „Friseursalon“. Ein Stern vorn erlaubt Buchstaben davor, einer hinten Buchstaben danach. Nur Wörter, die
# als Teil eines anderen Worts nichts anderes heißen („burger“ steckt in „Hamburger Straße“, darum fehlt es).
COMPOUND_TERMS: dict[str, list[str]] = {
    "auto": ["autowerkstatt", "*autoservice", "autopflege", "autoglas", "*autohaus", "*waschanlage", "*kfz-service",
             "*reifendienst", "*abschleppdienst"],
    "laden": ["*tankstelle", "*tankcenter"],
    "parken": ["*parkhaus", "*tiefgarage"],
    "supermarkt": ["*baeckerei", "*backstube", "*metzgerei", "*fleischerei", "*getraenke*", "kiosk*", "*kiosk",
                   "*backshop", "*obsthof", "*hofladen", "*bioladen", "*frischemarkt"],
    "drogerie": ["friseur*", "*friseur", "frisoer*", "*frisoer", "coiffeur*", "barber*", "*kosmetik*", "*nagelstudio"],
    "restaurant": ["*restaurant", "*pizzeria", "pizza*", "*imbiss", "*grillhaus", "grillhaus*",
                   "*doener*", "*kebab*", "*kebap*", "*bistro", "*cafe", "*eiscafe", "*gaststaette", "*brauhaus",
                   "*steakhouse", "*sushi*", "*lieferservice", "*kantine", "*backcafe"],
    "hobby": ["*fitness*", "*kino", "*schwimmbad", "*hallenbad", "*freibad", "*therme", "*kletterhalle",
              "*sportverein", "*tanzschule", "*musikschule", "*fahrradladen", "*radsport"],
    "reisen": ["*hotel", "hotel*", "*ferienwohnung", "*reisebuero", "*autovermietung"],
    "haushalt": ["*baumarkt", "*moebel*", "*gartencenter", "*blumenladen", "*blumenhaus", "*floristik", "*tierarzt*", "*tierklinik",
                 "*tierpraxis", "hundesalon", "*hundeschule", "*hundesalon", "*schluesseldienst", "*reinigung"],
    "gesundheit": ["*apotheke", "apotheke*", "*arztpraxis", "*praxis", "physio*", "*physio", "*therapie", "optik*",
                   "*optik", "*optiker", "*klinik", "*klinikum", "*zahnarzt*", "*hoerakustik", "*sanitaetshaus",
                   "*orthopaedie*", "*kieferorthopaed*"],
    "bildung": ["*fahrschule", "*nachhilfe", "*volkshochschule", "*buchhandlung"],
}

# Weitere Händler, Versicherer und Anbieter, deren Name überall eindeutig ist, auch im Verwendungszweck.
MORE_TERMS: dict[str, list[str]] = {
    "auto": ["autodoc", "reifendirekt", "reifen.com", "motointegrator", "oponeo", "cleancar", "imo car wash",
             "pv automotive", "ace auto club", "driver center"],
    "laden": ["wirelane", "compleo", "circle k", "sprint tank", "oil! tankstelle", "aral ag", "incharge"],
    "oepnv": ["bogestra", "blablacar", "stadtmobil", "oebb", "ns groep", "ruhrbahn", "dsw21", "ueestra",
              "sbb mobile"],
    "parken": ["goldbeck parking", "parkdepot", "wemolo", "peter park", "asfinag", "parkmobile", "toll collect",
               "tollcollect", "park control", "yellowbrick"],
    "energie": ["gelsenwasser", "new niederrhein", "badenova", "suewag", "innogy", "westenergie", "extraenergie",
                "gruenwelt", "enpal", "rabot energy", "rabot charge", "voltego", "e wie einfach", "montana energie",
                "techem", "brunata", "ista deutschland", "immergruen energie", "octopus energy germany", "enni energie"],
    "internet": ["premiumsim", "simplytel", "simon mobile", "fonic", "netzclub", "ayyildiz", "netaachen",
                 "wilhelm.tel", "tele columbus", "dns:net", "unsere gruene glasfaser", "discotel", "crash tarife",
                 "airalo", "holafly", "handyvertrag.de"],
    "versicherungen": [
        "*versicherung", "versicherungs-ag", "haftpflichtkasse", "hannoversche leben", "versicherungskammer",
        "basler sach", "baloise", "janitos", "ammerlaender", "interlloyd", "interrisk", "itzehoer", "mecklenburgische",
        "swiss life", "stuttgarter leben", "volkswohl bund", "canada life", "admiraldirekt", "friday insurance",
        "wefox", "mhplus", "viactiv", "big direkt gesund", "petolo", "petplan", "uelzener", "hepster", "wertgarantie",
        "assurant", "neodigital", "lv 1871", "deurag", "oerag", "ks auxilia", "bavariadirekt", "nexible",
        "kaufmaennische krankenkasse", "hanseatische krankenkasse", "siemens-betriebskrankenkasse", "helvetia vers*",
        "concordia vers*", "dialog lebensvers*", "rechtsschutzvers*", "haftpflichtvers*", "krankenvers*", "agila haustier*"],
    "streaming": ["rtl interactive", "youtubepremium", "google youtube", "soundcloud", "blinkist", "nextory",
                  "hbo max", "wowtv"],
    "software": ["protonmail", "surfshark", "expressvpn", "cyberghost", "deepl", "grammarly", "evernote", "todoist",
                 "mcafee", "avira", "cursor ai", "anysphere", "unraid", "lime technology", "filen cloud",
                 "meshy", "x.ai", "norton lifelock", "nortonlifelock"],
    "presse": ["rp digital", "funke medien", "axel springer", "bildplus", "stiftung warentest", "pressreader",
               "substack", "kicker online", "olympia-verlag", "neue zuercher zeitung"],
    "supermarkt": ["flaschenpost", "durstexpress", "bringmeister", "wasgau", "feneberg", "tante enso", "eurogida",
                   "superbiomarkt", "ebl naturkost", "vollcorner", "mix markt", "hit handelsgruppe", "albert heijn",
                   "carrefour", "delhaize", "dirk van den broek", "jumbo supermarkten", "marley spoon", "every foods",
                   "motatos", "go asia", "sb-warenhaus", "e neukauf", "cap markt", "cap-markt", "migros", "spar markt",
                   "eurospar", "interspar", "back werk", "back-werk", "helal market", "sueper market", "suepermarket",
                   "korodrogerie", "koro handels"],
    "drogerie": ["budnikowsky", "notino", "sephora", "parfumdreams", "haarstudio", "haarwerk", "haarsalon", "essanelle",
                 "yves rocher", "the body shop", "mueller drogerie*", "mueller ltd", "dm drogerie*", "dm-drogerie*",
                 "pieper stadt-parfuemerie"],
    "restaurant": ["takeaway.com", "sausalitos", "maredo", "brasserie", "osteria", "taverna", "lokanta", "ocakbasi",
                   "kumpir", "cigkoefte", "bar celona", "espresso house", "autogrill", "serways", "dean & david",
                   "lecrobag", "yormas", "ditsch", "gasthof", "gasthaus", "ramen", "poke bowl", "tank & rast gastro*",
                   "doener*"],
    "hobby": ["egym", "wellpass", "rsg group", "mayersche", "uci kino", "phantasialand", "movie park", "europa-park",
              "sea life", "legoland", "louis motorrad", "detlev louis", "polo motorrad", "games workshop",
              "canyon bicycles", "westlotto", "lotto24", "toto-lotto", "tipico", "bwin", "freizeitpark", "fitness first",
              "easyfitness"],
    "reisen": ["corendon", "agoda", "hostelworld", "trip.com", "opodo", "fluege.de", "kiwi.com", "alltours", "dertour",
               "aida cruises", "msc cruises", "center parcs", "landal", "roompot", "premier inn", "holiday inn",
               "vrbo", "fewo-direkt", "secret escapes", "urlaubsguru", "qatar airways", "emirates", "ajet",
               "austrian airlines", "swiss international air", "interrail", "b&b hotels"],
    "kleidung": ["best secret", "bestsecret", "zalando lounge", "mister lady", "orsay", "hallhuber", "engelhorn sports", "engelhorn gmbh",
                 "tamaris", "peek cloppenburg", "peek und cloppenburg", "defshop", "ulla popken", "wellensteyn",
                 "marc o'polo", "marc o polo", "nkd", "levi's", "jack jones", "modehaus"],
    "elektronik": ["back market", "backmarket", "refurbed", "xiaomi", "lenovo", "asgoodasnew", "grover", "ugreen",
                   "samsung electronics", "dell gmbh", "dell products", "anker innovations", "expert techno*"],
    "online": ["limango", "baby walz", "babyone", "tausendkind", "jako-o", "hse24", "home shopping europe", "klingel gmbh"],
    "haushalt": ["raiffeisen markt", "raiffeisenmarkt", "einrichtungshaus ostermann", "ostermann trends", "zurbrueggen", "maec-geiz",
                 "pfennigpfeiffer", "jawoll", "lampenwelt", "emma matratzen", "bett1", "wayfair",
                 "maisons du monde", "flying tiger", "nanu nana", "contorion", "toolineo", "vorwerk deutschland", "vorwerk vertrieb", "miele & cie"],
    "gesundheit": ["redcare", "apodiscounter", "brillen.de", "eyes + more", "smile eyes", "bfs health finance",
                   "mediserv", "deutsche verrechnungsstelle", "buedingen dental", "health coevo", "alexianer",
                   "dentaprime", "mediclin", "radiologie*", "dermatologie", "mvz", "augenarzt", "kinderarzt", "augenaerzte",
                   "dialyse*", "frauenarzt", "geers hoer*"],
    "bildung": ["fernuniversitaet", "iu internationale", "sofatutor", "simpleclub", "preply", "lingoda", "masterclass"],
    "sparen": ["bitvavo", "etoro", "interactive brokers", "depotuebertrag"],
    "kredite": ["bank11", "ald automotive", "leaseplan", "ayvens", "hyundai capital", "stellantis financial",
                "swk bank", "toyota kreditbank", "toyota leasing", "fca bank", "rci banque", "psa bank", "ca auto bank",
                "santander consumer*"],
    "spenden": ["krebshilfe", "islamic relief", "plan international", "save the children", "sos kinderdorf",
                "sos-kinderdoerfer", "world vision", "malteser hilfsdienst", "johanniter-unfall-hilfe", "johanniter",
                "amnesty international", "dkms", "welthungerhilfe", "muslime helfen", "aktion mensch", "islamische gemeinde"],
}

# Namen, die mitten im Text etwas anderes heißen können („bp“, „jet“, „mango“). Sie zählen nur, wenn der
# Empfänger damit beginnt; „VISA“ oder „Kartenzahlung“ davor stört nicht.
NAME_TERMS: dict[str, list[str]] = {
    "auto": ["gtue", "kues", "avd", "first stop", "premio"],
    "laden": ["bp", "jet", "hem", "bft", "q1", "tinq", "sb tank"],
    "oepnv": ["dvg", "cambio", "miles", "sbb", "mvv", "vbb", "rmv", "vvs"],
    "energie": ["swk", "octopus", "ista", "lechwerke"],
    "internet": ["htp"],
    "versicherungen": ["vgh", "helvetia", "concordia", "dfv", "universa", "kkh", "hkk", "sbk", "sdk", "dkv", "luko",
                       "clark germany", "agila", "oeffentliche versicherung*", "oeffentliche braunschweig"],
    "streaming": ["wow", "sky"],
    "software": ["eset", "xai"],
    "presse": ["waz", "nzz", "test.de", "steady"],
    "supermarkt": ["coop", "spar", "koro", "basic ag", "yufka", "bakkal", "v-markt", "getnow", "oebel"],
    "drogerie": ["dm", "lush", "barbier"],
    "restaurant": ["wok", "ramen", "poke", "mongo's", "mongos"],
    "hobby": ["uci", "lotto"],
    "reisen": ["fti", "enterprise"],
    "kleidung": ["mango", "reserved", "olymp"],
    "elektronik": ["samsung", "dell", "anker", "expert"],
    "online": ["hse"],
    "bildung": ["sgd", "ils", "ogs"],
    "sparen": ["vivid", "bsh"],
    "kredite": ["santander", "ikano"],
    "haushalt": ["hellweg", "smidt wohncenter"],
    # Nur als Empfänger: „Versand mit DHL“ steht im Verwendungszweck vieler Käufe.
    "versand": ["dhl", "dpd", "hermes", "myhermes", "hermesworld"],
}

# Ganze Namen, in denen ein kürzerer Begriff aus einer anderen Kategorie steckt: „Uber Eats“ ist keine
# Taxifahrt, die „ADAC Versicherung“ keine Werkstatt. Sie gelten vor allen anderen Wörtern.
SPECIFIC_RULES: list[tuple[str, str, list[str]]] = [
    ("restaurant", "out", ["uber eats", "ubereats", "uber *eats", "uber * eats"]),
    ("versicherungen", "out", ["adac versicherung*", "adac autoversicherung", "kfz-versicherung", "kfz versicherung"]),
    ("supermarkt", "out", ["amazon fresh"]),
    ("streaming", "out", ["amazon video", "amazon prime*", "amzn prime*", "amazon music"]),
    ("kredite", "out", ["tesla financial*", "tesla finance"]),
    ("energie", "out", ["maingau energie"]),
    ("haushalt", "out", ["globus baumarkt", "h&m home", "zara home"]),
    ("sparen", "out", ["debeka bausparkasse", "ing depot", "comdirect depot"]),
    ("online", "out", ["kaufland.de", "lidl onlineshop"]),
]
BUILTIN_RULES = [r for r in BUILTIN_RULES if r[1] == "in"] + SPECIFIC_RULES + [
    (key, sign, terms + COMPOUND_TERMS.get(key, []) + MORE_TERMS.get(key, []))
    for key, sign, terms in BUILTIN_RULES if sign != "in"]

TRANSFER_WORDS = re.compile(r"(?<![a-z])(umbuchung|eigenuebertrag|kontouebertrag|eigene konten|own account|transfer to own)")
# Im Aktivitätsbericht von PayPal kommen dazu die Zeilen, die einen Kauf finanzieren: Kreditkarte, PayPal-Käuferkredit
# („Später bezahlen“), Währungsumrechnung, Rückbuchungen zwischen diesen Töpfen. Sie haben keinen Namen.
PAYPAL_FUNDING = re.compile(r"bankgutschrift|bankkonto|abbuchung|einzahlung|aufladung|lastschrift.*paypal|top.?up|guthaben aufladen"
                            r"|gutschrift auf kreditkarte|kaeuferkredit|waehrungsumrechnung|rueckbuchung|\bforderungen\b"
                            r"|\bverbindlichkeiten\b")
# PayPal-Ratenzahlung und „Bezahlung nach 30 Tagen“ laufen über einen Kredit von PayPal. Die Rate zieht PayPal
# direkt vom Bankkonto ein; im PayPal-Konto steht sie mit PayPal selbst als Empfänger und ohne Gegenbuchung,
# der PayPal-Kontostand bleibt unverändert. Der Kauf selbst zählt schon als Ausgabe, die Rate ist nur die
# Tilgung – also eine Umbuchung, sonst zählte der Kauf doppelt.
PAYPAL_CREDIT_PAYEE = re.compile(r"^paypal\s*\(?\s*europe")
PAYPAL_CREDIT_WORDS = re.compile(r"ratenzahlung|bezahlung nach 30 tagen|spaeter bezahlen|pay ?in ?30|pay ?later"
                                 r"|paypal credit|in 3 raten|pay in 3")
CARD_PAYMENT = re.compile(r"(?<![a-z])zahlung(?![a-z])|einzahlung|(?<![a-z])payment(?![a-z])|zahlung erhalten|zahlungseingang|besten dank|ausgleich|lastschrifteinzug|einzug|payment received|abrechnungsausgleich|ueberweisung erhalten|zahlung - danke")


# Karten und Bezahldienste, die man am Namen erkennt: (Wort im Kontonamen, Abrechnungstext, ist immer eine Kreditkarte).
# Ihre Abbuchung auf dem Girokonto ist eine Umbuchung auf das Kartenkonto. Ohne Abrechnungstext zählte sie als
# Ausgabe, und die Einkäufe mit der Karte zählten noch einmal.
KNOWN_SETTLEMENTS = [
    ("paypal", "paypal", False),
    ("american express", "american express,amex", True),
    ("amex", "american express,amex", True),
    ("klarna", "klarna", False),
    ("advanzia", "advanzia", True),
    ("gebuehrenfrei", "advanzia", True),
    ("barclays", "barclays", True),
    ("hanseatic", "hanseatic bank", True),
    ("tf bank", "tf bank", True),
    ("bank norwegian", "bank norwegian", True),
    ("consors finanz", "consors finanz", True),
]
SETTLEMENTS_FILLED_KEY = "settlements_filled"


def known_settlement(name: str | None, kind: str | None = None) -> tuple[str, bool] | None:
    """Abrechnungstext für ein Konto, das nach einer bekannten Karte oder einem Bezahldienst heißt.

    Gibt (Text, ist Kreditkarte) zurück. Rücklagen und Anlagen bekommen keinen: Ein Tagesgeld bei
    derselben Bank ist keine Karte."""
    text = norm(name)
    if not text or kind in ("tagesgeld", "sparkonto", "depot", "festgeld", "vl", "immobilie", "fahrzeug", "kredit", "taschengeld", "bargeld"):
        return None
    if "tagesgeld" in text or "sparkonto" in text:
        return None
    for word, pattern, is_card in KNOWN_SETTLEMENTS:
        if re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", text):
            return pattern, is_card
    return None


def fill_settlements(db: Database) -> list[str]:
    """Trägt bei Konten, die nach einer bekannten Karte heißen, einmalig den fehlenden Abrechnungstext nach.

    Konten aus dem Finanzguru-Export oder aus der Handy-App hatten keinen. Ein Girokonto ohne IBAN, das nach
    einer reinen Kartenbank heißt, wird dabei zur Kreditkarte. Läuft nur einmal: Wer den Text danach leert,
    behält seine Entscheidung."""
    if db.get_setting(SETTLEMENTS_FILLED_KEY):
        return []
    changed = []
    for a in db.query("SELECT id, name, kind, iban, settlement_pattern FROM accounts WHERE archived = 0"):
        if (a["settlement_pattern"] or "").strip():
            continue
        known = known_settlement(a["name"], a["kind"])
        if not known:
            continue
        data = {"settlement_pattern": known[0]}
        if known[1] and a["kind"] == "giro" and not (a["iban"] or "").strip():
            data["kind"] = "kreditkarte"
        db.update("accounts", "id", a["id"], data)
        changed.append(a["name"])
    db.set_setting(SETTLEMENTS_FILLED_KEY, True)
    return changed


def _compile(term: str) -> re.Pattern:
    """Suchbegriff als ganzes Wort. Ein Stern vorn oder hinten erlaubt dort weitere Buchstaben (Wortteil)."""
    t = norm(term)
    head = r"(?<![a-z0-9])"
    if t.startswith("*") and len(t) > 1:
        head, t = "", t[1:].lstrip()
    if t.endswith("*"):
        return re.compile(head + re.escape(t[:-1].rstrip()))
    return re.compile(head + re.escape(t) + r"(?![a-z0-9])")


_BUILTIN_COMPILED = [(key, sign, [_compile(t) for t in terms]) for key, sign, terms in BUILTIN_RULES]
_NAME_COMPILED = [(key, [_compile(t) for t in terms]) for key, terms in NAME_TERMS.items()]


def _by_name(tx: dict) -> str | None:
    """Kategorie (Schlüssel) zu einem Namen, der nur am Anfang des Empfängers zählt (siehe ``NAME_TERMS``)."""
    name = norm(tx.get("counterparty"))
    if "*" in name and _is_generic(counterparty_key(name.split("*", 1)[0])):
        name = name.split("*", 1)[1].strip()  # „SumUp *Mango“
    words = name.split()
    while words and words[0] in CARD_WORDS:
        words.pop(0)
    name = " ".join(words)
    for key, patterns in _NAME_COMPILED:
        if any(rx.match(name) for rx in patterns):
            return key
    return None


def ensure_categories(db: Database) -> None:
    existing = {r["builtin_key"] for r in db.query("SELECT builtin_key FROM categories WHERE builtin_key IS NOT NULL")}
    with db.tx():
        ids = {r["builtin_key"]: r["id"] for r in db.query("SELECT id, builtin_key FROM categories WHERE builtin_key IS NOT NULL")}
        for i, (key, name, parent, kind) in enumerate(DEFAULT_CATEGORIES):
            if key in existing:
                continue
            same = db.query("SELECT id, builtin_key FROM categories WHERE lower(name) = lower(?) AND kind = ?", (name, kind))
            if same:
                # Den Namen gibt es schon: keine zweite Kategorie daneben. Eine eigene wird zur eingebauten und
                # bleibt, wo sie ist; mit Unterkategorien entstünde beim Umhängen sonst eine dritte Ebene.
                if len(same) == 1 and same[0]["builtin_key"] is None:
                    db.update("categories", "id", same[0]["id"], {"builtin_key": key})
                    ids[key] = same[0]["id"]
                continue
            ids[key] = db.insert("categories", {
                "name": name, "parent_id": ids.get(parent) if parent else None,
                "kind": kind, "sort": i * 10, "builtin_key": key,
            })


@dataclass
class Context:
    cat_by_key: dict
    cat_kind: dict
    own_ibans: dict
    settlements: list
    account_kind: dict
    user_rules: list
    learned: dict
    shared: frozenset = frozenset()
    cat_key: dict = field(default_factory=dict)
    hints: dict = field(default_factory=dict)
    # Gelerntes je Gruppe ähnlicher Namen: {(Gruppe, in/out): Kategorie} und die Funktion Name -> Gruppe.
    similar: dict = field(default_factory=dict)
    canon: Callable[[str], str] = str
    # Gegenbuchungen auf eigenen Konten: (Betrag, Name) -> [(Konto, Tag)] und die Namen, die dabei vorkommen.
    mirrors: dict = field(default_factory=dict)
    own_names: frozenset = frozenset()
    # Kreditkarten mit Stand aus der Abrechnung: [(Konto, Stand in Cent, Tag des Stands)]
    card_balances: list = field(default_factory=list)


# Überweisung und Gutschrift zwischen eigenen Konten liegen höchstens so viele Tage auseinander.
PAIR_DAYS = 4
# Ohne Namen auf einer Seite gilt eine Gegenbuchung erst ab diesem Betrag (500 €).
NAMELESS_PAIR_MIN = 50_000
# Die Zahlung einer Kartenabrechnung kommt so lange nach ihrem Stand.
CARD_PAYOFF_DAYS = 45


def _day(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def mirror_index(db: Database) -> dict:
    """Alle Buchungen nach (Betrag, Name) – um die Gegenbuchung auf einem anderen eigenen Konto zu finden."""
    out: dict = {}
    for r in db.query("SELECT t.id, t.account_id, t.amount_cents, t.booking_date, t.counterparty, a.kind FROM transactions t "
                      "JOIN accounts a ON a.id = t.account_id WHERE a.archived = 0 AND t.amount_cents != 0"):
        d = _day(r["booking_date"])
        if d is not None:
            out.setdefault(r["amount_cents"], []).append(
                (r["account_id"], d, counterparty_key(r["counterparty"]), r["id"], r["kind"]))
    return out


def find_mirror(tx: dict, mirrors: dict) -> tuple[int, int, str] | None:
    """Die Gegenbuchung auf einem anderen eigenen Konto: gleicher Betrag mit anderem Vorzeichen, wenige Tage
    auseinander, und auf beiden Seiten derselbe Name (der Inhaber steht auf beiden Konten). Fehlt der Name auf
    einer Seite, reicht der Name auf der anderen – aber erst bei größeren Beträgen, damit ein Einkauf und eine
    Erstattung mit zufällig gleichem Betrag nicht zum Übertrag werden."""
    d = _day(tx.get("booking_date"))
    key = counterparty_key(tx.get("counterparty"))
    if d is None or not tx.get("amount_cents"):
        return None
    for acc, other_day, other_key, other_id, other_kind in mirrors.get(-tx["amount_cents"], ()):
        if acc == tx["account_id"] or abs((other_day - d).days) > PAIR_DAYS:
            continue
        # Auf dem Kartenkonto heißt der Ausgleich „Einzahlung“ oder „Zahlung erhalten“, nicht nach dem Inhaber.
        # Ein Betrag auf den Cent genau, der vom Girokonto abgeht und auf der Karte ankommt, ist der Ausgleich.
        if other_kind == "kreditkarte" or tx.get("kind") == "kreditkarte":
            return other_id, acc, other_kind
        if (key and other_key and key == other_key) or (bool(key) != bool(other_key) and abs(tx["amount_cents"]) >= NAMELESS_PAIR_MIN):
            return other_id, acc, other_kind
    return None


# Ab so vielen verschiedenen Händlern gilt eine IBAN oder Gläubiger-ID als geteilt.
SHARED_MIN_PAYEES = 3


def shared_ids(db: Database, keys: list[str] | None = None) -> frozenset:
    """IBANs und Gläubiger-IDs (als ``iban:``/``cid:``-Schlüssel), unter denen verschiedene Händler buchen.

    Kartenzahlungen kommen oft alle von derselben IBAN des Kartenabwicklers. Wer eine davon auf
    „Mobilität“ korrigiert, meint die Tankstelle, nicht jede Kartenzahlung. Solche Kennungen sagen
    nichts über die Kategorie; gelernt zählt dann nur der Name."""
    names: dict[str, set] = {}
    for r in db.query("SELECT counterparty, counterparty_iban, creditor_id FROM transactions "
                      "WHERE counterparty_iban IS NOT NULL OR creditor_id IS NOT NULL"):
        name = counterparty_key(r["counterparty"])
        if not name:
            continue
        iban = re.sub(r"[^A-Z0-9]", "", (r["counterparty_iban"] or "").upper())
        creditor = re.sub(r"[^a-z0-9]", "", norm(r["creditor_id"]))
        for key in ((f"iban:{iban}" if len(iban) >= 15 else None), (f"cid:{creditor}" if len(creditor) >= 8 else None)):
            if key and (keys is None or key in keys):
                names.setdefault(key, set()).add(name)
    return frozenset(k for k, v in names.items() if len(v) >= SHARED_MIN_PAYEES)


def _groups(db: Database):
    from . import payees  # payees nutzt die Namen von hier

    return payees.category_groups(db)


def _similar(learned: dict, grouping, cats: dict) -> dict[tuple[str, str], int]:
    """Was für eine Gruppe ähnlicher Namen gelernt ist, sofern alle Schreibweisen dieselbe Kategorie haben.

    Umbuchungen und „Sonstiges“ gehen nicht auf andere Namen über."""
    found: dict[tuple[str, str], set] = {}
    for (key, sign), category in learned.items():
        if ":" not in key:
            found.setdefault((grouping.canon(key), sign), set()).add(category)
    out = {}
    for group, categories in found.items():
        cat = cats.get(next(iter(categories))) if len(categories) == 1 else None
        if cat and cat["kind"] != "transfer" and cat["builtin_key"] not in ("sonstiges", "sonstige_einnahmen"):
            out[group] = cat["id"]
    return out


def build_context(db: Database) -> Context:
    cats = db.query("SELECT id, builtin_key, kind FROM categories")
    accounts = db.query("SELECT id, iban, kind, settlement_pattern FROM accounts WHERE archived = 0")
    own = {}
    for a in accounts:
        if a["iban"]:
            own[a["iban"].replace(" ", "").upper()] = a["id"]
    settlements = []
    for a in accounts:
        for p in (a["settlement_pattern"] or "").split(","):
            if p.strip():
                settlements.append((_compile(p.strip()), a["id"]))
    rules = []
    for r in db.query("SELECT * FROM rules WHERE enabled = 1 ORDER BY priority, id"):
        try:
            rx = re.compile(r["pattern"][3:], re.I) if r["pattern"].startswith("re:") else _compile(r["pattern"])
        except re.error:
            continue
        rules.append((r, rx))
    mirrors = mirror_index(db)
    # Der eigene Name: Er steht auf Überträgen zwischen eigenen Konten, erkannt an der IBAN oder an der Gegenbuchung.
    own_names = {counterparty_key(r["counterparty"]) for r in db.query(
        "SELECT counterparty FROM transactions WHERE rule_ref IN ('own-iban', 'own-pair') AND counterparty IS NOT NULL")}
    for cents, rows in mirrors.items():
        for acc, d, key, _tid, kind in rows:
            if key and kind != "kreditkarte" and key not in own_names and find_mirror(
                    {"account_id": acc, "amount_cents": cents, "booking_date": d.isoformat(), "counterparty": key,
                     "kind": kind},
                    mirrors) is not None:
                own_names.add(key)
    own_names.discard("")
    cards = []
    for a in db.query("SELECT id, balance_cents, balance_date FROM accounts WHERE archived = 0 AND kind = 'kreditkarte' "
                      "AND balance_cents < 0 AND balance_date IS NOT NULL"):
        on = _day(a["balance_date"])
        if on is not None:
            cards.append((a["id"], int(a["balance_cents"]), on))
    learned = {(r["key"], r["sign"]): r["category_id"]
               for r in db.query("SELECT key, sign, category_id FROM learned_categories")}
    grouping = _groups(db)
    return Context(
        cat_by_key={c["builtin_key"]: c["id"] for c in cats if c["builtin_key"]},
        cat_kind={c["id"]: c["kind"] for c in cats},
        own_ibans=own,
        settlements=settlements,
        account_kind={a["id"]: a["kind"] for a in accounts},
        user_rules=rules,
        learned=learned,
        similar=_similar(learned, grouping, {c["id"]: c for c in cats}),
        canon=grouping.canon,
        shared=shared_ids(db),
        cat_key={c["id"]: c["builtin_key"] for c in cats},
        hints=telling_words(db, AUTO_MIN_PAYEES, AUTO_PURITY),
        mirrors=mirrors,
        own_names=frozenset(own_names),
        card_balances=cards,
    )


def _sign_ok(sign: str, amount: int) -> bool:
    return sign == "any" or (sign == "in" and amount > 0) or (sign == "out" and amount < 0)


def classify(tx: dict, ctx: Context) -> tuple[int | None, int, str | None]:
    """Gibt (Kategorie-ID, ist_Umbuchung, Regel-Referenz) zurück."""
    amount = tx["amount_cents"]
    cp, purpose, btext = norm(tx.get("counterparty")), norm(tx.get("purpose")), norm(tx.get("booking_text"))
    full = f"{cp} | {purpose} | {btext}"
    transfer_id = ctx.cat_by_key.get("umbuchung")

    for r, rx in ctx.user_rules:
        if not _sign_ok(r["sign"], amount):
            continue
        hay = {"counterparty": cp, "purpose": purpose, "iban": (tx.get("counterparty_iban") or "").lower()}.get(r["field"], full)
        if rx.search(hay):
            is_tr = 1 if (r["mark_transfer"] or ctx.cat_kind.get(r["category_id"]) == "transfer") else 0
            return (r["category_id"] or (transfer_id if is_tr else None), is_tr, f"user:{r['id']}")

    # Geht das Geld auf ein eigenes Konto oder kommt es von dort, ist es eine Umbuchung. Das steht vor dem
    # Gelernten: Der eigene Name steht auch auf Überweisungen an andere, und was dort gelernt wurde (eine
    # Kreditrate, ein Geschenk), darf den Übertrag zwischen den eigenen Konten nicht zur Ausgabe oder zur
    # Einnahme machen.
    iban = (tx.get("counterparty_iban") or "").replace(" ", "").upper()
    if iban and iban in ctx.own_ibans and ctx.own_ibans[iban] != tx["account_id"]:
        return (transfer_id, 1, "own-iban")
    # Ohne IBAN (CSV-Export, Open Banking ohne Gegenkonto): Liegt auf einem anderen eigenen Konto die passende
    # Gegenbuchung, ist es ein Übertrag – sonst zählte er als Ausgabe und auf dem anderen Konto als Einnahme.
    mirror = find_mirror({**tx, "kind": ctx.account_kind.get(tx["account_id"])}, ctx.mirrors) if ctx.mirrors else None
    if mirror is not None:
        # Geht das Geld an eine Karte, steht sie als Ziel da wie bei der Abrechnung – so kennt die Prognose das Ziel.
        return (transfer_id, 1, f"settlement:{mirror[1]}" if mirror[2] == "kreditkarte" and amount < 0 else "own-pair")
    # Zahlung an sich selbst in Höhe einer offenen Kartenabrechnung: Das ist der Ausgleich der Karte (Advanzia
    # führt für jede Karte eine eigene IBAN auf den Namen des Inhabers). Die Einkäufe zählen schon auf der Karte.
    cp_key = counterparty_key(tx.get("counterparty"))
    if amount < 0 and cp_key and cp_key in ctx.own_names:
        d = _day(tx.get("booking_date"))
        for acc, cents, on in ctx.card_balances:
            if acc != tx["account_id"] and cents == amount and d is not None and 0 <= (d - on).days <= CARD_PAYOFF_DAYS:
                return (transfer_id, 1, f"settlement:{acc}")

    for key in learn_keys(tx):
        if key in ctx.shared:
            continue
        learned = ctx.learned.get((key, _sign_of(amount)))
        if learned in ctx.cat_kind:
            return (learned, 1 if ctx.cat_kind[learned] == "transfer" else 0, "learned")

    for rx, acc_id in ctx.settlements:
        if acc_id != tx["account_id"] and (rx.search(cp) or rx.search(purpose)):
            return (transfer_id, 1, f"settlement:{acc_id}")
    kind = ctx.account_kind.get(tx["account_id"])
    if kind == "paypal" and not cp and PAYPAL_FUNDING.search(f"{btext} {purpose}"):
        return (transfer_id, 1, "paypal-funding")
    if kind == "paypal" and amount < 0 and is_paypal_credit(tx):
        return (transfer_id, 1, "paypal-credit")
    if kind == "kreditkarte" and amount > 0 and CARD_PAYMENT.search(full):
        return (transfer_id, 1, "card-payment")
    if TRANSFER_WORDS.search(f"{cp} | {purpose}") or btext.startswith("umbuchung"):
        return (transfer_id, 1, "transfer-word")

    for key, sign, patterns in _BUILTIN_COMPILED:
        if not _sign_ok(sign, amount):
            continue
        for rx in patterns:
            if rx.search(cp) or rx.search(purpose) or rx.search(btext):
                return (ctx.cat_by_key.get(key), 0, f"builtin:{key}")

    if amount < 0:
        named = _by_name(tx)
        if named:
            return (ctx.cat_by_key.get(named), 0, f"builtin:{named}")
    else:
        refund = _refund_category(tx, ctx, cp, purpose, btext)
        if refund:
            return (refund, 0, "refund")

    # „Café Beispiel Krefeld“, wenn „Café Beispiel“ schon gelernt ist: dieselbe Gegenstelle, anders geschrieben.
    similar = ctx.similar.get((ctx.canon(payee_key(tx)), _sign_of(amount)))
    if similar is not None:
        return (similar, 0, "similar")

    hint = _hint(tx, ctx.hints)
    if hint in ctx.cat_kind and ctx.cat_kind[hint] != "transfer":
        return (hint, 0, "hint")

    fallback = "sonstige_einnahmen" if amount > 0 else "sonstiges"
    return (ctx.cat_by_key.get(fallback), 0, None)


# Geld von einem Händler, bei dem man sonst einkauft, ist fast immer eine Rückzahlung: eine Retoure, eine
# Gutschrift, ein zu viel gezahlter Abschlag. Sie kommt in die Kategorie des Händlers und mindert dort die
# Ausgaben (analytics.spend_cents). Nicht bei Kategorien, in denen Geld von dort etwas anderes heißt: Kredit
# (Auszahlung), Sparen (Verkauf), Zinsen, Miete (Mieteinnahme), Steuern (die Stadt zahlt auch Gehalt), Auto
# (Verkauf des Wagens), Spenden (Geschenk) und Bargeld.
NO_REFUND = frozenset(("kredite", "sparen", "bargeld", "gebuehren", "miete", "steuern", "auto", "spenden"))
# Dort verkauft man selbst; Geld von dort ist ein Verkauf, keine Rückzahlung.
SALES_PLATFORMS = re.compile(r"(?<![a-z])(kleinanzeigen|vinted|ebay|momox|rebuy|wirkaufens|zoxs|medimops|etsy)")


def _refund_category(tx: dict, ctx: Context, cp: str, purpose: str, btext: str) -> int | None:
    """Kategorie des Händlers, wenn Geld von einem Händler kommt, an den man sonst zahlt."""
    if SALES_PLATFORMS.search(f"{cp} | {purpose}"):
        return None
    for key in learn_keys(tx):
        if key in ctx.shared:
            continue
        learned = ctx.learned.get((key, "out"))
        if learned in ctx.cat_kind:
            if ctx.cat_kind[learned] == "expense" and ctx.cat_key.get(learned) not in NO_REFUND:
                return learned
            return None
    for key, sign, patterns in _BUILTIN_COMPILED:
        if sign != "out" or key in NO_REFUND:
            continue
        if any(rx.search(cp) for rx in patterns):
            return ctx.cat_by_key.get(key)
    named = _by_name(tx)
    return ctx.cat_by_key.get(named) if named and named not in NO_REFUND else None


# Zahlungsdienste stehen bei vielen verschiedenen Händlern als Empfänger. Von ihnen
# lässt sich nicht auf eine Kategorie schließen.
GENERIC_PAYEES = ("paypal", "klarna", "sumup", "zettle", "izettle", "stripe", "adyen", "mollie", "unzer", "payone",
                  "amazon payments", "google pay", "apple pay")


# Wörter, mit denen Banken Kartenzahlungen und Lastschriften vor den Händler schreiben („VISA REWE“,
# „Kartenzahlung“). Allein sagen sie nichts über die Kategorie: Wer „Kartenzahlung“ einmal einer Kategorie
# zuordnet, meint diesen Einkauf, nicht alle Kartenzahlungen.
CARD_WORDS = frozenset(("kartenzahlung", "kartenumsatz", "kaufumsatz", "kartenkauf", "visa", "debit", "mastercard",
                        "maestro", "girocard", "debitkarte", "kreditkarte", "ec", "karte", "card", "vpay", "pos",
                        "lastschrift", "sepa", "ueberweisung", "gutschrift", "dauerauftrag", "einkauf", "zahlung"))


def _without_card_words(key: str) -> str:
    """Name ohne vorangestellte Kartenwörter; leer, wenn er nur daraus besteht."""
    words = key.split()
    while words and words[0] in CARD_WORDS:
        words.pop(0)
    return " ".join(words)


def payee_key(tx: dict) -> str:
    """Name des Empfängers zum Wiedererkennen, ohne Rechtsform und ohne Kartenwörter davor."""
    return _without_card_words(counterparty_key(tx.get("counterparty")))


def _sign_of(amount: int) -> str:
    return "in" if amount > 0 else "out"


def _is_generic(key: str) -> bool:
    return any(key == g or key.startswith(g + " ") for g in GENERIC_PAYEES)


# „Ihr Einkauf bei …“ steht bei PayPal und anderen Zahlungsdiensten im Verwendungszweck.
_MERCHANT_IN_PURPOSE = (
    re.compile(r"pp\.\d+\.pp\s*\.?\s*([^,;|]{3,60}?)\s*,?\s*ihr einkauf"),
    re.compile(r"ihr einkauf bei\s+([^,;|]{3,60})"),
    re.compile(r"(?:einkauf|zahlung|bestellung) bei\s+([^,;|]{3,60})"),
)


def merchant_behind(tx: dict) -> str | None:
    """Der eigentliche Händler, wenn als Empfänger nur ein Zahlungsdienst steht."""
    name = tx.get("counterparty") or ""
    if "*" in name:  # „SumUp *Cafe Beispiel“
        key = counterparty_key(name.split("*", 1)[1])
        if len(key) >= 3:
            return key
    purpose = norm(tx.get("purpose"))
    for rx in _MERCHANT_IN_PURPOSE:
        m = rx.search(purpose)
        if m:
            key = counterparty_key(m.group(1))
            if len(key) >= 3 and not _is_generic(key):
                return key
    return None


def learn_keys(tx: dict) -> list[str]:
    """Woran Kassensturz eine Gegenstelle wiedererkennt, das Genaueste zuerst.

    Name des Empfängers, dann Gläubiger-ID und IBAN: Viele Firmen buchen unter
    wechselnden Namen ab, aber immer von derselben Kennung. Steht nur ein
    Zahlungsdienst als Empfänger da, zählt der Händler dahinter; Kennung und IBAN
    des Dienstes sagen nichts über die Kategorie.
    """
    full = counterparty_key(tx.get("counterparty"))
    key = _without_card_words(full)
    if _is_generic(key) or (full and not key):
        merchant = merchant_behind(tx)
        return [f"via:{merchant}"] if merchant else []
    keys = [key] if len(key) >= 3 else []
    creditor = re.sub(r"[^a-z0-9]", "", norm(tx.get("creditor_id")))
    if len(creditor) >= 8:
        keys.append(f"cid:{creditor}")
    iban = re.sub(r"[^A-Z0-9]", "", (tx.get("counterparty_iban") or "").upper())
    if len(iban) >= 15:
        keys.append(f"iban:{iban}")
    return keys


def learn_key(tx: dict) -> str | None:
    """Der wichtigste Schlüssel einer Buchung; None, wenn sie sich nicht zum Lernen eignet."""
    keys = learn_keys(tx)
    return keys[0] if keys else None


def learn(db: Database, tx: dict, category_id: int) -> str | None:
    """Merkt sich die Kategorie für diese Gegenstelle. Eine neue Korrektur ersetzt die alte."""
    if tx.get("id") and ("creditor_id" not in tx or "counterparty_iban" not in tx):
        stored = db.one("SELECT counterparty_iban, creditor_id FROM transactions WHERE id = ?", (tx["id"],)) or {}
        tx = {**stored, **tx}
    keys = learn_keys(tx)
    if not keys:
        return None
    shared = shared_ids(db, keys[1:])
    keys = [keys[0]] + [k for k in keys[1:] if k not in shared]
    label = " ".join((tx.get("counterparty") or "").split())[:60]
    if keys[0].startswith("via:"):
        label = f"{label}: {keys[0][4:]}"[:60]
    sign = _sign_of(tx["amount_cents"])
    parent = None
    for key in keys:
        db.execute(
            "INSERT INTO learned_categories(key, sign, label, category_id, updated, parent_id) VALUES(?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(key, sign) DO UPDATE SET category_id = excluded.category_id, label = excluded.label, "
            "updated = excluded.updated, parent_id = excluded.parent_id",
            (key, sign, label, category_id, now_iso(), parent),
        )
        if parent is None:
            # Kennung und IBAN hängen am Namen: Wer den Namen vergisst, vergisst sie mit.
            parent = db.scalar("SELECT id FROM learned_categories WHERE key = ? AND sign = ?", (key, sign))
    return keys[0]


def same_payee(db: Database, rows_of, tx: dict) -> list[dict]:
    """Alle Buchungen derselben Gegenstelle in derselben Richtung (Einnahme oder Ausgabe), mit ``tx`` selbst.

    ``rows_of`` ist die Sicht, aus der gelesen wird. Zur Gegenstelle zählen ähnliche Schreibweisen des Namens
    und dieselbe Gläubiger-ID oder IBAN, sofern darunter nicht verschiedene Händler buchen. Überträge zwischen
    eigenen Konten und aufgeteilte Buchungen bleiben draußen. Leer, wenn sich die Gegenstelle nicht erkennen
    lässt (nur „Kartenzahlung“ oder „PayPal“)."""
    keys = learn_keys(tx)
    if not keys:
        return []
    grouping = _groups(db)
    shared = shared_ids(db)

    def marks(row: dict) -> set[str]:
        return {k if ":" in k else f"name:{grouping.canon(k)}" for k in learn_keys(row) if k not in shared}

    wanted = marks(tx)
    out = []
    for row in rows_of.query(
            "SELECT t.*, (SELECT COUNT(*) FROM splits s WHERE s.tx_id = t.id) AS parts FROM transactions t "
            "JOIN accounts a ON a.id = t.account_id WHERE a.archived = 0 AND t.amount_cents "
            + ("> 0" if tx["amount_cents"] > 0 else "< 0")):
        if row["id"] != tx["id"]:
            moved = row["is_transfer"] and (row["rule_ref"] or "") not in ("manual", "learned", "finanzguru")
            if moved or row["parts"] or not marks(row) & wanted:
                continue
        out.append(row)
    return out


def forget(db: Database, learned_id: int) -> None:
    db.execute("DELETE FROM learned_categories WHERE id = ? OR parent_id = ?", (learned_id, learned_id))


# Wörter, die in vielen Namen stehen und nichts über die Kategorie sagen.
_COMMON_WORDS = frozenset((
    "gmbh", "und", "der", "die", "das", "fuer", "von", "bei", "mit", "shop", "store", "markt", "center", "service",
    "handel", "handels", "gesellschaft", "verwaltung", "gruppe", "international", "zentrale", "filiale", "karte",
    "kartenzahlung", "lastschrift", "ueberweisung", "dauerauftrag", "rechnung", "kunde", "kundennummer", "danke",
))
SUGGEST_MIN_PAYEES = 3
SUGGEST_PURITY = 0.9


def _words(key: str) -> set[str]:
    return {w for w in key.split() if len(w) >= 5 and w not in _COMMON_WORDS}


# Ab hier übernimmt Kassensturz den Hinweis ohne Rückfrage: mindestens vier Empfänger, und keiner davon anders.
AUTO_MIN_PAYEES = 4
AUTO_PURITY = 1.0


def telling_words(db: Database, min_payees: int = SUGGEST_MIN_PAYEES,
                  purity: float = SUGGEST_PURITY) -> dict[tuple[str, str], tuple[int, int]]:
    """Wörter in Empfängernamen, die im eigenen Bestand auf eine Kategorie hindeuten.

    Ein Wort gilt als Hinweis, wenn es bei mindestens ``min_payees`` verschiedenen Empfängern vorkommt und
    (fast) immer zur selben Kategorie gehört – etwa „Physiotherapie“ oder „Pizzeria“. Ortsnamen und Nachnamen
    fallen dabei heraus, weil sie über die Kategorien streuen. Was selbst nur über so einen Hinweis zugeordnet
    wurde, zählt nicht mit; sonst bestätigte sich ein Hinweis selbst. Gibt {(Wort, in/out): (Kategorie, Empfänger)}."""
    fallback = {r["id"] for r in db.query("SELECT id FROM categories WHERE builtin_key IN ('sonstiges', 'sonstige_einnahmen')")}
    seen: dict[tuple[str, str], dict[int, set[str]]] = {}
    for row in db.query("SELECT counterparty, amount_cents, category_id FROM transactions "
                        "WHERE is_transfer = 0 AND category_id IS NOT NULL AND counterparty IS NOT NULL "
                        "AND COALESCE(rule_ref, '') NOT IN ('hint', 'similar')"):
        if row["category_id"] in fallback:
            continue
        key = payee_key(row)
        if _is_generic(key):
            continue
        sign = _sign_of(row["amount_cents"])
        for word in _words(key):
            seen.setdefault((word, sign), {}).setdefault(row["category_id"], set()).add(key)
    telling: dict[tuple[str, str], tuple[int, int]] = {}
    for token, by_category in seen.items():
        total = sum(len(payees) for payees in by_category.values())
        category, payees = max(by_category.items(), key=lambda item: len(item[1]))
        if len(payees) >= min_payees and len(payees) / total >= purity:
            telling[token] = (category, len(payees))
    return telling


def _hint(tx: dict, telling: dict) -> int | None:
    """Die Kategorie, auf die die Wörter im Namen dieser Buchung hindeuten, sonst None."""
    if not telling:
        return None
    key = payee_key(tx)
    if _is_generic(key) or not key:
        key = merchant_behind(tx) or ""
    sign = _sign_of(tx["amount_cents"])
    hits = [telling[(w, sign)] for w in _words(key) if (w, sign) in telling]
    return max(hits, key=lambda hit: hit[1])[0] if hits else None


def suggestions(db: Database, txs: list[dict]) -> dict[int, int]:
    """Vorschläge für Buchungen ohne richtige Kategorie, aus dem eigenen Bestand (siehe ``telling_words``).

    Gibt {Buchungs-ID: Kategorie-ID} zurück."""
    if not txs:
        return {}
    telling = telling_words(db)
    out = {}
    for tx in txs:
        hint = _hint(tx, telling)
        if hint is not None:
            out[tx["id"]] = hint
    return out


# Steigt, wenn sich Wörterbuch oder Erkennung ändern. Dann wird der Bestand einmal neu zugeordnet.
RULES_VERSION = 13
RULES_VERSION_KEY = "rules_version"


def upgrade(db: Database) -> int:
    """Wendet eine neue Fassung der Regeln einmal auf den Bestand an. Von Hand Gesetztes bleibt."""
    if db.get_setting(RULES_VERSION_KEY) == RULES_VERSION:
        return 0
    filled = fill_settlements(db)
    if filled:
        logging.getLogger("kassensturz").info("Abrechnungstext nachgetragen bei: %s", ", ".join(filled))
    fix_learned_card_words(db)
    changed = recategorize(db)
    db.set_setting(RULES_VERSION_KEY, RULES_VERSION)
    return changed


def fix_learned_card_words(db: Database) -> int:
    """Gelernte Namen mit Kartenwörtern davor („visa rewe“) auf den Händler umschreiben; reine Kartenwörter
    („kartenzahlung“) vergessen. Seit Regel-Fassung 8 lernt Kassensturz den Namen ohne diese Wörter."""
    changed = 0
    for r in db.query("SELECT id, key, sign FROM learned_categories"):
        key = r["key"]
        if ":" in key:
            continue
        clean = _without_card_words(key)
        if clean == key:
            continue
        taken = db.scalar("SELECT 1 FROM learned_categories WHERE key = ? AND sign = ?", (clean, r["sign"]))
        if len(clean) < 3 or taken:
            forget(db, r["id"])
        else:
            db.execute("UPDATE learned_categories SET key = ? WHERE id = ?", (clean, r["id"]))
        changed += 1
    return changed


def recategorize(db: Database, tx_ids: list[int] | None = None) -> int:
    """Ordnet alle nicht manuell gesetzten Buchungen neu zu. Gibt Anzahl Änderungen zurück."""
    ctx = build_context(db)
    sql = ("SELECT id, account_id, amount_cents, booking_date, counterparty, counterparty_iban, creditor_id, purpose, "
           "booking_text, category_id, is_transfer, rule_ref FROM transactions WHERE category_locked = 0")
    params: tuple = ()
    if tx_ids is not None:
        if not tx_ids:
            return 0
        # Kommt die zweite Hälfte eines Übertrags später (anderes Konto, späterer Import), wird die erste mit geprüft.
        extra = set()
        for r in db.query(f"SELECT t.id, t.account_id, t.amount_cents, t.booking_date, t.counterparty, a.kind "
                          f"FROM transactions t JOIN accounts a ON a.id = t.account_id "
                          f"WHERE t.id IN ({','.join('?' * len(tx_ids))})", tuple(tx_ids)):
            other = find_mirror(r, ctx.mirrors)
            if other is not None:
                extra.add(other[0])
        tx_ids = list(dict.fromkeys([*tx_ids, *sorted(extra)]))
        sql += f" AND id IN ({','.join('?' * len(tx_ids))})"
        params = tuple(tx_ids)
    changes = []
    for tx in db.query(sql, params):
        cat, is_tr, ref = classify(tx, ctx)
        if (cat, is_tr, ref) != (tx["category_id"], tx["is_transfer"], tx["rule_ref"]):
            changes.append((cat, is_tr, ref, tx["id"]))
    if changes:
        with db.tx():
            db.executemany("UPDATE transactions SET category_id = ?, is_transfer = ?, rule_ref = ? WHERE id = ?", changes)
    return len(changes)


def suggest_pattern(tx: dict) -> str:
    """Schlägt einen Suchbegriff für 'Regel aus dieser Buchung' vor."""
    cp = norm(tx.get("counterparty"))
    if cp:
        words = [w for w in re.split(r"[^a-z0-9&+.\-]+", cp) if len(w) > 1 and not w.isdigit()]
        return " ".join(words[:3])
    purpose = norm(tx.get("purpose"))
    words = [w for w in re.split(r"[^a-z0-9&+.\-]+", purpose) if len(w) > 2 and not any(ch.isdigit() for ch in w)]
    return " ".join(words[:2])


def is_paypal_credit(tx: dict) -> bool:
    """Eine Rate an PayPal selbst (Ratenzahlung, „Bezahlung nach 30 Tagen“) im PayPal-Konto.

    Empfänger PayPal Europe genügt (im Aktivitätsbericht oft nur „Allgemeine Zahlung“). Ratenwörter
    allein nur im Empfängernamen – nicht in Verwendungszweck/Buchungstext, sonst wird ein Händlerkauf
    mit „Pay later“ fälschlich Umbuchung und fällt aus Ausgabe und Kontostand."""
    cp = norm(tx.get("counterparty"))
    return bool(PAYPAL_CREDIT_PAYEE.search(cp) or PAYPAL_CREDIT_WORDS.search(cp))
