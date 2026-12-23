"""Kassenbon nach Artikeln aufteilen: Zeilen des Bons lesen, Kategorien vorschlagen, die Buchung danach verteilen.

Gelesen wird ein Beleg, der schon an der Buchung hängt, mit derselben lokalen Texterkennung wie ``receipt_scan``. Eine
Kategorie kommt zuerst aus dem, was für denselben Artikel schon einmal gewählt wurde, sonst aus einer kurzen Wortliste.
Was keine bekommt, bleibt bei der Kategorie der Buchung. Gespeichert wird eine gewöhnliche Aufteilung (``splits``) mit
den Artikeln als Notiz und je Artikel die gewählte Kategorie, nicht der Bon als Text.
"""
from __future__ import annotations

import re

from . import mobile_write, papers, receipt_scan
from .db import Database, now_iso
from .util import norm

MAX_ITEMS = 200
MAX_NAME = 60
MAX_CENTS = 10_000_000

# Ab hier kommen Summe, Zahlung und Steuer.
_END = ("summe", "gesamtsumme", "zu zahlen", "zuzahlen", "endbetrag", "gesamtbetrag", "gesamt", "total")
_SKIP = ("zwischensumme", "mwst", "ust", "steuer", "gegeben", "rueckgeld", "kartenzahlung", "girocard", "ec-karte", "punkte",
         "datum", "uhrzeit", "tel", "telefon", "bon-nr", "beleg-nr", "filiale")
# Rückgeld für Pfand ist kein Rabatt auf den Artikel davor.
_REFUND = ("leergut", "pfandrueck", "pfandbon", "pfand rueck")
_DISCOUNT = ("rabatt", "nachlass", "coupon", "gutschein", "preisvorteil", "aktionspreis")
# Wörter, die nur Menge oder Einzelpreis beschreiben: „2 Stk x 0,99“, „0,532 kg x 1,99 EUR/kg“.
_QUANTITY = frozenset(("stk", "st", "stueck", "x", "kg", "g", "l", "a", "je", "eur", "euro", "preis", "menge", "handeingabe", "ew"))

# Kategorie nach Wortteilen, die erste passende gilt. Steht am Anfang ein Leerzeichen, muss das Wort so beginnen.
_WORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("gesundheit", ("ibuprofen", "paracetamol", "pflaster", "vitamin", "magnesium", "nasenspray", "hustensaft", "kompresse")),
    ("drogerie", ("shampoo", "zahnpasta", "zahncreme", "zahnbuerst", "zahnseide", "mundspuel", "mundwasser", "duschgel", "dusche",
                  " seife", "handseife", "deospray", " deo", "deoroller", "rasier", "handcreme", "gesichtscreme", "sonnencreme",
                  "sonnenmilch", "koerpermilch", "bodylotion", "windel", "tampon", "binden", "wattestaeb", "wattepad",
                  "toilettenp", "toipap", "klopapier", "taschentuch", "taschentuech", "feuchttuch", "feuchttuech", "kuechenrolle",
                  "waschmittel", "waschpulver", "weichspuel", "spuelmittel", "spuelmaschin", "geschirrsp", "reiniger", "muellbeutel",
                  "allzwecktuch", "schwammtuch", "schwaemme", "entkalker", "haarspray", "haargel", "make-up", "mascara", "nagellack")),
    ("presse", ("zeitung", "zeitschrift", "magazin ")),
    ("kleidung", ("socken", "t-shirt", "strumpfhose", " hose", "jeans", "pullover", "unterhemd", "unterhose", "jacke ", "handschuhe")),
    ("elektronik", ("ladekabel", "usb", "kopfhoerer", "hdmi", "netzteil", "speicherkarte")),
    ("haushalt", ("batterie", "gluehbirne", " led ", "leuchtmittel", " kerze", "teelicht", "pfanne ", "kochtopf", "handtuch",
                  "bettwaesche", "blumenerde", "frischhaltefolie", "alufolie", "backpapier", "servietten", "gefrierbeutel")),
    ("supermarkt", ("milch", "brot", "broetchen", "butter", "kaese", "joghurt", "jogurt", "quark", "eier", "mehl", "zucker", "nudel",
                    "spaghetti", " reis", "kartoffel", "tomate", "gurke", "paprika", "zwiebel", "salat", "apfel", "aepfel", "banane",
                    "wurst", "schinken", "haehnchen", "hackfleisch", "kaffee", "wasser", " saft", "orangensaft", "apfelsaft", "cola",
                    "bier", " wein", "schoko", "chips", "keks", "pizza")),
)


class BonError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status
        self.message = message


# --- Zeilen lesen ------------------------------------------------------------------------

def _amounts(line: str) -> list[tuple[int, int]]:
    """Beträge einer Zeile als (Anfang, Cent), mit Minus davor oder dahinter."""
    plain = receipt_scan._DATE.sub(lambda m: " " * len(m.group()), line)
    out = []
    for m in receipt_scan._AMOUNT.finditer(plain):
        cents = receipt_scan._cents(m)
        minus = re.search(r"[-−–]\s?$", plain[:m.start()]) or re.match(r"\s?[-−–](?!\d)", plain[m.end():])
        out.append((m.start(), -cents if minus else cents))
    return out


def _name(text: str) -> str:
    # Artikelnummern vorn, Mengen und Währung hinten gehören nicht zum Namen.
    text = re.sub(r"^\W*(?:\d{4,}\s+|\d+\s?[x*]\s+)?", "", " ".join(text.split()))
    text = re.sub(r"(?:\s+(?:EUR|€|\d+\s?[xX*]|[xX*]))+\s*$", "", text)
    return text.strip(" *-−–=_|:.,")[:MAX_NAME]


def _is_quantity(text: str) -> bool:
    return not [w for w in re.findall(r"[a-z]+", norm(text)) if w not in _QUANTITY]


def _has(line: str, words: tuple[str, ...]) -> bool:
    return any(receipt_scan._has_word(line, word) for word in words)


def parse_items(text: str) -> list[dict]:
    """Artikel mit Preis in der Reihenfolge des Bons. Rabatt und Pfand stecken im Artikel davor."""
    items: list[dict] = []
    waiting = ""  # Name ohne Preis; der steht dann in der nächsten Zeile
    for raw in text.splitlines():
        line = norm(raw)
        if not line:
            continue
        if _has(line, _END):
            if items:
                break
            continue
        if _has(line, _SKIP):
            waiting = ""
            continue
        amounts = _amounts(raw)
        if not amounts:
            waiting = _name(raw) if sum(c.isalpha() for c in raw) >= 3 else ""
            continue
        head, cents = raw[:amounts[0][0]], amounts[-1][1]
        if _is_quantity(head):
            # „2 x 0,99  1,98“ unter einem Namen ohne Preis; sonst nur die Erklärung zum Artikel davor.
            if waiting and cents > 0:
                items.append({"name": waiting, "cents": cents})
            waiting = ""
            continue
        waiting = ""
        name = _name(head)
        previous = items[-1] if items else None
        refund = any(word in line for word in _REFUND)
        if cents > 0 and any(word in line for word in _DISCOUNT):
            cents = -cents
        if refund:
            cents = -abs(cents)
        elif previous and (line.startswith("pfand") or cents < 0) and previous["cents"] + cents > 0:
            previous["cents"] += cents
            continue
        if cents and abs(cents) <= MAX_CENTS and len(items) < MAX_ITEMS:
            items.append({"name": name, "cents": cents})
    return items


def read_items(data: bytes, total: int) -> list[dict]:
    """Zeile für Zeile lesen, damit Artikel und Preis beisammenbleiben. Ergibt das nicht den gebuchten Betrag, noch
    einmal nach Spalten; es gilt, was näher herankommt."""
    best: list[dict] = []
    for layout in ("6", "4"):
        items = parse_items(receipt_scan.read_text(data, layout))
        if items and (not best or abs(sum(i["cents"] for i in items) - total) < abs(sum(i["cents"] for i in best) - total)):
            best = items
        if best and sum(i["cents"] for i in best) == total:
            break
    return best


# --- Kategorien --------------------------------------------------------------------------

def item_key(name: str) -> str:
    """Der Artikel ohne Mengen und Zahlen: „Milch 1,5% 1L“ und „MILCH 3,5%“ sind derselbe."""
    return " ".join(w for w in re.findall(r"[a-z]+", re.sub(r"\d+(?:[.,]\d+)?\s?(?:kg|g|ml|cl|l|er|st|stk)?\b", " ", norm(name))) if len(w) > 1)


def _guess(name: str) -> str | None:
    text = f" {norm(name)} "
    return next((key for key, words in _WORDS if any(word in text for word in words)), None)


def _suggest(db: Database, items: list[dict]) -> list[dict]:
    learned = {r["key"]: r["category_id"] for r in db.query("SELECT key, category_id FROM receipt_items")}
    builtin = {r["builtin_key"]: r["id"] for r in db.query("SELECT id, builtin_key FROM categories WHERE builtin_key IS NOT NULL")}
    out = []
    for item in items:
        key = item_key(item["name"])
        # 0 heißt: bewusst bei der Kategorie der Buchung gelassen.
        category = (learned[key] or None) if key in learned else builtin.get(_guess(item["name"]) or "") if item["cents"] > 0 else None
        out.append({**item, "category_id": category, "learned": key in learned})
    return out


# --- Für eine Buchung --------------------------------------------------------------------

def _booking(view, tx_id: int) -> dict:
    tx = view.one("SELECT t.*, c.name AS category_name FROM transactions t LEFT JOIN categories c ON c.id = t.category_id "
                  "WHERE t.id = ?", (tx_id,))
    if tx is None:
        raise BonError("Buchung nicht gefunden.", 404)
    if tx["amount_cents"] >= 0 or tx["is_transfer"]:
        raise BonError("Nach Artikeln aufteilen lässt sich nur eine Ausgabe.", 409)
    return tx


def read(db: Database, view, tx_id: int) -> dict:
    """Artikel vom jüngsten lesbaren Beleg der Buchung, mit Vorschlägen."""
    tx = _booking(view, tx_id)
    receipts = view.query("SELECT id FROM receipts WHERE tx_id = ? ORDER BY id DESC", (tx_id,))
    if not receipts:
        raise BonError("An der Buchung hängt noch kein Beleg.", 409)
    items, failure = [], None
    for receipt in receipts:
        found = papers.receipt_file(db, receipt["id"])
        if not found:
            continue
        try:
            items = read_items(found[1].read_bytes(), -tx["amount_cents"])
        except receipt_scan.ScanError as error:
            failure = error
        if items:
            break
    if not items:
        raise BonError(failure.message if failure else "Auf dem Beleg waren keine Artikel mit Preis zu lesen.",
                       failure.status if failure else 422)
    return {"amount_cents": tx["amount_cents"], "category": {"id": tx["category_id"], "name": tx["category_name"]} if tx["category_id"] else None,
            "items": _suggest(db, items), "sum_cents": sum(i["cents"] for i in items),
            "has_splits": bool(view.scalar("SELECT 1 FROM splits WHERE tx_id = ?", (tx_id,)))}


def _clean(db: Database, payload) -> list[dict]:
    raw = payload.get("items") if isinstance(payload, dict) and set(payload) == {"items"} else None
    if not isinstance(raw, list) or not 0 < len(raw) <= MAX_ITEMS:
        raise BonError("Ungültige Anfrage.")
    known = {r["id"] for r in db.query("SELECT id FROM categories WHERE kind != 'transfer'")}
    out = []
    for item in raw:
        if not isinstance(item, dict) or set(item) != {"name", "cents", "category_id"} or not isinstance(item["name"], str) \
                or type(item["cents"]) is not int or not 0 < abs(item["cents"]) <= MAX_CENTS:
            raise BonError("Ungültige Anfrage.")
        category = item["category_id"]
        if category is not None and (type(category) is not int or category not in known):
            raise BonError("Die Kategorie ist unbekannt.")
        out.append({"name": " ".join(item["name"].split())[:MAX_NAME], "cents": item["cents"], "category_id": category})
    return out


def apply(db: Database, view, tx_id: int, payload) -> dict:
    """Verteilt die Buchung nach den gewählten Kategorien und merkt sich die Wahl je Artikel."""
    tx = _booking(view, tx_id)
    items = _clean(db, payload)
    groups: dict[int, list[dict]] = {}
    for item in items:
        if item["category_id"] and item["category_id"] != tx["category_id"]:
            groups.setdefault(item["category_id"], []).append(item)
    parts = [{"amount_cents": -cents, "category_id": category, "note": _note(group)}
             for category, group in groups.items() if (cents := sum(i["cents"] for i in group)) > 0]
    if -sum(p["amount_cents"] for p in parts) > -tx["amount_cents"]:
        raise BonError("Die Artikel ergeben zusammen mehr als die Buchung. Prüf die Beträge.")
    with db.tx(immediate=True):
        try:
            result = mobile_write.set_splits(db, tx_id, parts)
        except mobile_write.MobileWriteError as error:
            raise BonError(error.message, error.status) from None
        for item in items:
            key = item_key(item["name"])
            if len(key) >= 3 and (item["category_id"] or _guess(item["name"])):
                db.execute("INSERT INTO receipt_items(key, category_id, updated) VALUES(?, ?, ?) "
                           "ON CONFLICT(key) DO UPDATE SET category_id = excluded.category_id, updated = excluded.updated",
                           (key, item["category_id"] or 0, now_iso()))
    return result


def _note(group: list[dict]) -> str:
    text = ", ".join(i["name"] for i in group if i["name"])
    limit = mobile_write.MAX_SPLIT_NOTE
    return text if len(text) <= limit else text[:limit - 2].rsplit(",", 1)[0] + " …"
