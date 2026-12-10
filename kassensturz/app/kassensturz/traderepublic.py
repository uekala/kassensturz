"""Transaktionsexport von Trade Republic (CSV aus der App: Einstellungen → Kontoauszüge → Transaktionsexport).

Trade Republic bietet kein FinTS, und über Open Banking (PSD2) kommen nur Betrag und Datum des Kontos,
das Depot gar nicht. Der Transaktionsexport enthält dagegen alles: Kontobuchungen mit Gegenseite und
Verwendungszweck sowie jeden Kauf, Verkauf und Sparplan mit ISIN und Stückzahl.

Kassensturz liest daraus zweierlei:

* **Kontobuchungen** (Betrag + Gebühr + Steuer ≠ 0) gehen wie bei jeder Bank-CSV auf das gewählte Konto.
* **Wertpapierbewegungen** (Zeilen mit Stückzahl) landen in ``depot_trades`` am Depot „Trade Republic“
  und ergeben dort die Positionen: Stückzahl je ISIN ist die Summe aller Bewegungen. Die Transaktions-ID
  verhindert, dass eine Bewegung doppelt zählt, wenn sich zwei Exporte überschneiden. Den Kurs holt
  Kassensturz wie bei von Hand gepflegten Positionen alle paar Stunden aus dem Netz.

Damit die Stückzahlen stimmen, muss der erste Export ab Kontoeröffnung reichen; danach genügen kurze Zeiträume.

Aufbau laut veröffentlichten Exporten (Trade Republic dokumentiert ihn nicht): Komma, alles in
Anführungszeichen, Punkt als Dezimalzeichen; ``amount`` ohne Gebühr und Steuer, Ausgänge negativ;
``shares`` bei Verkäufen negativ; ``symbol`` ist bei Wertpapieren die ISIN, bei Krypto das Kürzel.
"""
from __future__ import annotations

import logging
from collections import Counter
from decimal import Decimal, InvalidOperation

from .db import Database, now_iso
from .util import parse_date

log = logging.getLogger("kassensturz.traderepublic")

# Woran der Export zu erkennen ist; die übrigen Spalten sind willkommen, aber nicht nötig.
REQUIRED = {"datetime", "date", "account_type", "category", "type", "amount", "currency", "transaction_id"}

LABEL = "Trade Republic (Transaktionsexport)"
DEPOT_NAME = "Trade Republic Depot"

# Buchungsart in Klartext; Unbekanntes bleibt im Original stehen.
TYPE_LABELS = {
    "BUY": "Kauf", "SELL": "Verkauf", "SAVINGS_PLAN": "Sparplan", "DIVIDEND": "Dividende",
    "DISTRIBUTION": "Ausschüttung", "INTEREST_PAYMENT": "Zinsen", "CARD_TRANSACTION": "Kartenzahlung",
    "CARD_TRANSACTION_INTERNATIONAL": "Kartenzahlung Ausland", "CARD_REFUND": "Kartenerstattung",
    "CARD_ORDERING_FEE": "Kartengebühr", "BENEFITS_SAVEBACK": "Saveback", "BENEFITS_ROUND_UP": "Round-up",
    "CUSTOMER_INBOUND": "Einzahlung", "CUSTOMER_INPAYMENT": "Einzahlung", "CUSTOMER_OUTBOUND": "Auszahlung",
    "TRANSFER_IN": "Überweisung Eingang", "TRANSFER_OUT": "Überweisung Ausgang", "TAX_OPTIMIZATION": "Steuerausgleich",
    "EARNINGS": "Ertrag", "SPLIT": "Aktiensplit", "SPIN_OFF": "Abspaltung", "FREE_RECEIPT": "Einbuchung",
    "GIFT": "Geschenk", "BONUS": "Bonus",
}

MAX_NAME = 80


def _norm(h: str) -> str:
    return (h or "").strip().strip('"').lower()


def header_index(table: list[list[str]]) -> int:
    """Zeile mit den Spaltennamen des Exports oder -1."""
    for i, row in enumerate(table[:5]):
        if {_norm(c) for c in row} >= REQUIRED:
            return i
    return -1


def _dec(value: str) -> Decimal | None:
    s = (value or "").strip()
    if not s:
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def _cents(value: Decimal | None) -> int:
    return int(((value or Decimal(0)) * 100).quantize(Decimal("1")))


def parse(table: list[list[str]], start: int) -> dict:
    """Liest den Export ab der Kopfzeile ``start``.

    Gibt ``rows`` (Kontobuchungen im üblichen Format), ``trades`` (Wertpapierbewegungen) und
    ``skipped`` (Zähler übersprungener Zeilen) zurück."""
    cols = {_norm(c): i for i, c in enumerate(table[start])}

    def cell(row: list[str], name: str) -> str:
        i = cols.get(name)
        return row[i].strip() if i is not None and i < len(row) else ""

    rows: list[dict] = []
    trades: list[dict] = []
    skipped: Counter = Counter()
    for raw in table[start + 1:]:
        if not any(c.strip() for c in raw):
            continue
        day = parse_date(cell(raw, "date")) or parse_date(cell(raw, "datetime")[:10])
        if not day:
            skipped["ohne Datum"] += 1
            continue
        account_type = cell(raw, "account_type").upper()
        if account_type not in ("", "DEFAULT"):
            # Etwa ein Junior-Depot: gehört nicht auf dieses Konto.
            skipped["anderes Konto (" + account_type.lower()[:20] + ")"] += 1
            continue
        kind = cell(raw, "type").upper()
        label = TYPE_LABELS.get(kind, kind.replace("_", " ").capitalize() or "Buchung")
        name = " ".join(cell(raw, "name").split())[:MAX_NAME]
        symbol = cell(raw, "symbol").upper().replace(" ", "")
        tid = cell(raw, "transaction_id")[:80]
        asset = cell(raw, "asset_class").upper()

        shares = _dec(cell(raw, "shares"))
        if shares and symbol:
            trades.append({"id": tid or None, "date": day.isoformat(), "symbol": symbol, "name": name or symbol,
                           "kind": "krypto" if asset == "CRYPTO" else "wertpapier", "shares": float(shares),
                           # Was der Kauf gekostet hat (positiv) oder der Verkauf gebracht hat (negativ), in Cent
                           "cost_cents": -_cents(_dec(cell(raw, "amount"))), "type": kind})

        currency = (cell(raw, "currency") or "EUR").upper()
        if currency != "EUR":
            skipped["Fremdwährung"] += 1
            continue
        effect = _cents(_dec(cell(raw, "amount"))) + _cents(_dec(cell(raw, "fee"))) + _cents(_dec(cell(raw, "tax")))
        if effect == 0:
            if not shares:
                skipped["Betrag 0"] += 1
            continue
        counterparty = cell(raw, "counterparty_name") or name or cell(raw, "description")
        purpose_bits = [cell(raw, "payment_reference")]
        if shares and symbol:
            purpose_bits.append(f"{label} {abs(float(shares)):g} Stk. {symbol}")
        elif not cell(raw, "payment_reference"):
            purpose_bits.append(cell(raw, "description"))
        iban = cell(raw, "counterparty_iban").replace(" ", "").upper()
        rows.append({
            "booking_date": day.isoformat(),
            "value_date": day.isoformat(),
            "amount_cents": effect,
            "currency": "EUR",
            "counterparty": counterparty[:140] or None,
            "counterparty_iban": iban if len(iban) >= 15 and iban[:2].isalpha() else None,
            "purpose": " · ".join(b for b in purpose_bits if b)[:400] or None,
            "booking_text": label[:80],
            "creditor_id": None,
            "mandate_ref": None,
            "end_to_end": tid or None,
            "balance_cents": None,
            "own_iban": None,
        })
    return {"rows": rows, "trades": trades, "skipped": dict(skipped)}


# --- Depot -----------------------------------------------------------------------------------

def depot_for(db: Database, cash_account_id: int) -> int:
    """Das Depot zu den Wertpapierbewegungen: ein vorhandenes Depot mit „Trade Republic“ im Namen, sonst ein neues."""
    hits = db.query("SELECT id FROM accounts WHERE kind = 'depot' AND archived = 0 AND LOWER(name) LIKE '%trade republic%' "
                    "ORDER BY id")
    if hits:
        return hits[0]["id"]
    acc = db.one("SELECT owner_person_id FROM accounts WHERE id = ?", (cash_account_id,)) or {}
    return db.insert("accounts", {"name": DEPOT_NAME, "kind": "depot", "in_forecast": 0, "created": now_iso(),
                                  "owner_person_id": acc.get("owner_person_id")})


def record(db: Database, cash_account_id: int, trades: list[dict] | None, lookup: bool = True) -> dict | None:
    """Übernimmt die Wertpapierbewegungen eines Imports und baut die Positionen des Depots neu.

    ``lookup`` sucht für neue Positionen das Kürzel für den Kursabruf (geht ins Netz)."""
    if not trades:
        return None
    depot_id = depot_for(db, cash_account_id)
    added = 0
    stamp = now_iso()
    with db.tx():
        for t in trades:
            key = t["id"] or f"{t['date']}|{t['symbol']}|{t['shares']}|{t['cost_cents']}"
            if db.one("SELECT 1 FROM depot_trades WHERE account_id = ? AND source_id = ?", (depot_id, key)):
                continue
            db.insert("depot_trades", {"account_id": depot_id, "source_id": key, "on_date": t["date"], "kind": t["kind"],
                                       "symbol": t["symbol"], "name": t["name"], "shares": t["shares"],
                                       "cost_cents": t["cost_cents"], "created": stamp})
            added += 1
    changed = rebuild(db, depot_id, lookup=lookup)
    return {"depot_id": depot_id, "added": added, **changed}


def _positions(db: Database, depot_id: int) -> dict[str, dict]:
    """Stückzahl und Einstand je Wertpapier, nach Durchschnittskosten (Verkäufe mindern den Einstand anteilig)."""
    out: dict[str, dict] = {}
    for t in db.query("SELECT * FROM depot_trades WHERE account_id = ? ORDER BY on_date, id", (depot_id,)):
        p = out.setdefault(t["symbol"], {"kind": t["kind"], "name": t["name"], "quantity": 0.0, "cost": 0.0})
        if t["name"]:
            p["name"] = t["name"]
        if t["shares"] > 0:
            p["cost"] += max(t["cost_cents"] or 0, 0)
        elif p["quantity"] > 0:
            p["cost"] *= max(0.0, 1 + t["shares"] / p["quantity"])
        p["quantity"] += t["shares"]
    for p in out.values():
        p["quantity"] = round(p["quantity"], 8)
    return out


def _lookup_symbol(isin_or_code: str, kind: str) -> str | None:
    from . import holdings

    try:
        if kind == "krypto":
            hits = holdings.search(isin_or_code, "krypto")
            exact = [h for h in hits if h.get("code") == isin_or_code.upper()]
            return (exact or hits or [{}])[0].get("symbol")
        hits = holdings.search(isin_or_code, "wertpapier")
        return hits[0]["symbol"] if hits else None
    except (holdings.PriceError, holdings.HoldingError) as error:
        log.info("Kürzel für %s nicht gefunden: %s", isin_or_code, error)
        return None


def rebuild(db: Database, depot_id: int, lookup: bool = True) -> dict:
    """Setzt Stückzahl und Einstand der Positionen aus den Bewegungen. Positionen bleiben von Hand
    änderbar, doch der nächste Import überschreibt die Stückzahl wieder. Gibt Zähler zurück."""
    from . import holdings

    positions = _positions(db, depot_id)
    stamp = now_iso()
    created = updated = removed = 0
    for code, p in positions.items():
        is_isin = p["kind"] == "wertpapier" and holdings.is_isin(code)
        col = "isin" if is_isin else "symbol"
        match_code = code if is_isin else code.lower()
        existing = db.query(f"SELECT * FROM holdings WHERE account_id = ? AND source != 'bank' AND kind = ? AND UPPER({col}) = ?",
                            (depot_id, p["kind"], code)) if is_isin else []
        if not is_isin:
            existing = [r for r in db.query("SELECT * FROM holdings WHERE account_id = ? AND source = 'datei' AND kind = ?",
                                            (depot_id, p["kind"])) if (r["isin"] or "").upper() == code]
        if p["quantity"] <= 0:
            for r in existing:
                db.execute("DELETE FROM holdings WHERE id = ?", (r["id"],))
                removed += 1
            continue
        cost = round(p["cost"]) or None
        if existing:
            keep, *extra = existing
            for r in extra:  # doppelte Hand-Positionen derselben ISIN ersetzt die aus der Datei
                db.execute("DELETE FROM holdings WHERE id = ?", (r["id"],))
            value = round(p["quantity"] * keep["price"] * 100) if keep["price"] else None
            db.update("holdings", "id", keep["id"], {"quantity": p["quantity"], "cost_cents": cost, "value_cents": value,
                                                     "source": "datei", "updated": stamp})
            updated += 1
            continue
        symbol = _lookup_symbol(code, p["kind"]) if lookup else None
        db.insert("holdings", {"account_id": depot_id, "source": "datei", "kind": p["kind"],
                               # Bei Krypto steht das Kürzel aus dem Export als Kennung in isin, das CoinGecko-Kürzel in symbol.
                               "isin": code if is_isin else match_code.upper(), "symbol": symbol,
                               "name": (p["name"] or code)[:MAX_NAME], "quantity": p["quantity"], "cost_cents": cost,
                               "error": None if symbol else "Kurs noch nicht gefunden.", "updated": stamp, "created": stamp})
        created += 1
    # Positionen aus früheren Importen, die es nicht mehr gibt (alles verkauft), fallen weg.
    known = {c.upper() for c in positions}
    for r in db.query("SELECT id, isin FROM holdings WHERE account_id = ? AND source = 'datei'", (depot_id,)):
        if (r["isin"] or "").upper() not in known:
            db.execute("DELETE FROM holdings WHERE id = ?", (r["id"],))
            removed += 1
    holdings.revalue(db, depot_id)
    return {"positions_created": created, "positions_updated": updated, "positions_removed": removed}
