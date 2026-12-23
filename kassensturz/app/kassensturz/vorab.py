"""Vorabpauschale: Steuer auf Fonds und ETFs, die die Bank Anfang des Folgejahres einzieht, als Schätzung.

Für jeden Fonds rechnet Kassensturz nach § 18 InvStG: Wert am Jahresanfang × Basiszins × 70 %, höchstens der
Wertzuwachs des Jahres samt Ausschüttungen, abzüglich der Ausschüttungen. Anteile aus dem laufenden Jahr zählen
nur für die Monate ab dem Kauf. Davon bleibt je nach Fondsart ein Teil steuerfrei (Aktienfonds 30 %). Sie gilt am
ersten Werktag des Folgejahres als zugeflossen; was der Freistellungsauftrag nicht deckt, bucht die Bank ab.

Die Kurse des Jahres und die Ausschüttungen kommen vom selben Kursdienst wie die Kurse der Positionen; hinaus
gehen nur Kürzel oder ISIN. Gerechnet wird mit Verhältnissen (Jahresanfang zu heute), deshalb braucht es keine
Umrechnung; bei Fonds in fremder Währung fehlt dadurch die Änderung des Wechselkurses.
"""
from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta

from . import holdings, steuer
from .db import Database
from .util import is_bank_day, norm

log = logging.getLogger("kassensturz.vorab")

# Basiszins der Bundesbank je Jahr in Hundertstel Prozent, veröffentlicht vom Bundesfinanzministerium.
BASE_RATES = {2023: 255, 2024: 229, 2025: 253, 2026: 320}
FUND_TYPES = ("ETF", "MUTUALFUND")
# Teilfreistellung je Fondsart: Aktien, Mischfonds, sonstige, Immobilien, Auslandsimmobilien.
EXEMPT_CHOICES = (30, 15, 0, 60, 80)
CHURCH_CHOICES = (0, 8, 9)
QUOTES_KEY, OPTIONS_KEY, CHURCH_KEY = "vorab_quotes", "vorab_options", "vorab_church"
QUOTE_MAX_AGE_DAYS, RETRY_DAYS = 7, 1
# Bis Ende Februar geht es um das Vorjahr; bis Ende Januar rechnet die Prognose noch mit der Abbuchung.
LAST_MONTH = 2
MIN_TAX_CENTS = 1


class VorabError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status
        self.message = message


def tax_year(today: date) -> int:
    return today.year - 1 if today.month <= LAST_MONTH else today.year


def due_date(year: int) -> date:
    """Erster Bankarbeitstag nach dem Jahr."""
    day = date(year + 1, 1, 2)
    while not is_bank_day(day):
        day += timedelta(days=1)
    return day


def tax_rate(church: int) -> float:
    """Abgeltungsteuer mit Solidaritätszuschlag und, wenn angegeben, Kirchensteuer."""
    k = church / 100
    return 0.25 / (1 + 0.25 * k) * (1.055 + k)


# --- Kurse des Jahres --------------------------------------------------------------------

def _code(row: dict) -> str | None:
    return row["isin"] or row["symbol"]


def position_key(row: dict) -> str:
    return f"{row['account_id']}:{_code(row)}"


def _positions(db) -> list[dict]:
    return [r for r in db.query("SELECT h.*, a.name AS account, a.bank AS bank FROM holdings h JOIN accounts a ON a.id = h.account_id "
                                "WHERE h.kind = 'wertpapier' AND h.quantity > 0 AND h.value_cents > 0 AND a.archived = 0 "
                                "ORDER BY h.value_cents DESC") if _code(r)]


def _quotes(db) -> dict:
    raw = db.get_setting(QUOTES_KEY, {})
    return raw if isinstance(raw, dict) else {}


def fetch_quote(symbol: str, year: int) -> dict:
    """Art des Wertpapiers, erster und letzter Kurs des Jahres, Summe der Ausschüttungen je Anteil."""
    start = datetime(year, 1, 1, tzinfo=UTC)
    end = datetime(year + 1, 1, 1, tzinfo=UTC)
    data = holdings._get_json(holdings.YAHOO_CHART.format(symbol=symbol), {
        "period1": int(start.timestamp()), "period2": int(end.timestamp()), "interval": "1d", "events": "div"})
    meta = holdings._chart_meta(data)
    result = data["chart"]["result"][0]
    try:
        closes = result["indicators"]["quote"][0].get("close") or []
    except (KeyError, IndexError, TypeError, AttributeError):
        closes = []
    closes = [float(c) for c in closes if isinstance(c, (int, float)) and not isinstance(c, bool) and c > 0]
    if not closes:
        raise holdings.PriceError("Für dieses Jahr gibt es keine Kurse.")
    events = result.get("events") if isinstance(result.get("events"), dict) else {}
    paid = events.get("dividends") if isinstance(events.get("dividends"), dict) else {}
    div = sum(float(e["amount"]) for e in paid.values()
              if isinstance(e, dict) and isinstance(e.get("amount"), (int, float)) and e["amount"] > 0)
    return {"type": str(meta.get("instrumentType") or ""), "start": closes[0], "end": closes[-1], "div": round(div, 6)}


def _stale(entry, year: int, today: date) -> bool:
    if not isinstance(entry, dict) or entry.get("year") != year:
        return True
    try:
        age = (today - date.fromisoformat(entry.get("on") or "")).days
    except ValueError:
        return True
    if today.year > year and date.fromisoformat(entry["on"]).year == year:
        return True  # Jahr ist zu Ende: einmal den Jahresschluss holen.
    return age >= (RETRY_DAYS if entry.get("error") else QUOTE_MAX_AGE_DAYS)


def due(db: Database, today: date | None = None) -> bool:
    today = today or date.today()
    known = _quotes(db)
    return any(_stale(known.get(_code(r)), tax_year(today), today) for r in _positions(db))


def refresh(db: Database, today: date | None = None, force: bool = False) -> int:
    """Holt die Jahreskurse, die fehlen oder älter als eine Woche sind. Gibt die Zahl der Anfragen zurück."""
    today = today or date.today()
    year = tax_year(today)
    known, rows = _quotes(db), {}
    for r in _positions(db):
        rows.setdefault(_code(r), r)
    # Verkaufte Positionen fallen heraus.
    fresh = {code: known[code] for code in rows if code in known}
    done = 0
    for code, row in rows.items():
        old = known.get(code)
        if not force and not _stale(old, year, today):
            continue
        symbol = row["symbol"] or (old or {}).get("symbol")
        entry = {"year": year, "on": today.isoformat()}
        try:
            if not symbol:
                hits = holdings.search(code, "wertpapier")
                if not hits:
                    raise holdings.PriceError("Zu dieser ISIN hat die Kurssuche nichts gefunden.")
                symbol = hits[0]["symbol"]
            entry.update(fetch_quote(symbol, year), symbol=symbol)
        except (holdings.PriceError, holdings.HoldingError) as error:
            # Ein älterer Stand desselben Jahres ist besser als keiner.
            entry.update({k: old[k] for k in ("type", "start", "end", "div") if old and old.get("year") == year and k in old},
                         symbol=symbol, error=str(error)[:200])
        fresh[code] = entry
        done += 1
    if done or fresh.keys() != known.keys():
        db.set_setting(QUOTES_KEY, fresh)
    return done


# --- Rechnen -----------------------------------------------------------------------------

def _options(db) -> dict:
    raw = db.get_setting(OPTIONS_KEY, {})
    return raw if isinstance(raw, dict) else {}


def _month_share(month: int) -> float:
    """Anteil des Jahres für einen Kauf in diesem Monat: je vollem Monat davor ein Zwölftel weniger."""
    return (13 - month) / 12


def weighted_quantity(db, row: dict, year: int, start_quantity: float | None) -> tuple[float, str]:
    """Stückzahl, auf das Jahr gerechnet, und woher sie kommt.

    Aus dem Transaktionsexport sind die Käufe bekannt (Verkäufe gehen zuerst an die ältesten Anteile). Sonst gilt die
    eingetragene Stückzahl vom Jahresanfang, der Rest als gleichmäßig über das Jahr gekauft. Ohne Angabe zählen alle
    Anteile für das ganze Jahr: Das ist die obere Grenze."""
    if row["source"] == "datei":
        lots: list[list[float]] = []
        for t in db.query("SELECT on_date, shares FROM depot_trades WHERE account_id = ? AND symbol = ? AND on_date <= ? "
                          "ORDER BY on_date, id", (row["account_id"], _code(row), f"{year}-12-31")):
            if t["shares"] > 0:
                lots.append([t["shares"], 1.0 if t["on_date"][:4] < str(year) else _month_share(int(t["on_date"][5:7]))])
                continue
            left = -t["shares"]
            while left > 1e-9 and lots:
                used = min(left, lots[0][0])
                lots[0][0] -= used
                left -= used
                if lots[0][0] <= 1e-9:
                    lots.pop(0)
        if lots:
            return sum(q * share for q, share in lots), "trades"
    if start_quantity is not None:
        first = min(start_quantity, row["quantity"])
        return first + (row["quantity"] - first) * sum(_month_share(m) for m in range(1, 13)) / 12, "entered"
    return row["quantity"], "all"


def _position(db, row: dict, quote: dict | None, option: dict, year: int) -> dict | None:
    """Vorabpauschale einer Position; ``None``, wenn es kein Fonds ist."""
    out = {"key": position_key(row), "name": row["name"], "account_id": row["account_id"], "account": row["account"],
           "value_cents": row["value_cents"], "quantity": row["quantity"], "exempt_percent": option.get("exempt", EXEMPT_CHOICES[0]),
           "start_quantity": option.get("start_quantity"), "vorab_cents": None, "taxable_cents": 0, "basis": None, "error": None}
    if not quote or quote.get("year") != year or "start" not in quote:
        return {**out, "error": (quote or {}).get("error") or "Die Kurse des Jahres sind noch nicht abgerufen."}
    if quote["type"] not in FUND_TYPES:
        return None
    quantity, out["basis"] = weighted_quantity(db, row, year, out["start_quantity"])
    price = row["value_cents"] / row["quantity"] / quote["end"]  # Cent je Einheit des Kurses
    base = quote["start"] * _base_rate(year)[0] / 10_000 * 0.7
    per_share = max(0.0, min(base, quote["end"] - quote["start"] + quote["div"]) - quote["div"])
    vorab = per_share * price * quantity
    out["vorab_cents"] = round(vorab)
    out["taxable_cents"] = round(vorab * (100 - out["exempt_percent"]) / 100)
    return out


def _base_rate(year: int) -> tuple[int, bool]:
    """Basiszins und ob er für das Jahr schon bekannt ist; sonst gilt vorläufig der letzte."""
    if year in BASE_RATES:
        return BASE_RATES[year], True
    return BASE_RATES[max(BASE_RATES)], False


def _payer(accounts: list[dict], ids: set[int], bank: str | None) -> int | None:
    """Konto, von dem die Bank die Steuer einzieht: ein Konto des Auftrags, sonst eines derselben Bank."""
    cash = [a for a in accounts if a["kind"] in ("giro", "tagesgeld", "sparkonto")]
    cash.sort(key=lambda a: a["kind"] != "giro")
    for a in cash:
        if a["id"] in ids:
            return a["id"]
    name = norm(bank or "")
    return next((a["id"] for a in cash if name and norm(a["bank"] or "") == name), None)


def overview(db: Database, view, today: date | None = None) -> dict:
    """Schätzung je Bank: steuerpflichtig, vom Freistellungsauftrag gedeckt, voraussichtlich abgebucht."""
    today = today or date.today()
    year = tax_year(today)
    day = due_date(year)
    quotes, options = _quotes(db), _options(db)
    church = db.get_setting(CHURCH_KEY, 0)
    church = church if church in CHURCH_CHOICES else 0
    rate = tax_rate(church)
    items = [i for r in _positions(view) if (i := _position(view, r, quotes.get(_code(r)), options.get(position_key(r)) or {}, year))]
    accounts = view.query("SELECT id, name, kind, bank FROM accounts WHERE archived = 0 ORDER BY sort, name")
    by_id = {a["id"]: a for a in accounts}
    orders = {i: o for o in steuer._visible_orders(db, view) for i in o["account_ids"]}
    groups: dict[str, dict] = {}
    for item in items:
        order = orders.get(item["account_id"])
        account = by_id[item["account_id"]]
        key = f"order:{order['id']}" if order else f"account:{account['id']}"
        group = groups.setdefault(key, {
            "bank": order["bank"] if order else account["bank"] or account["name"], "order_cents": order["cents"] if order else 0,
            "has_order": bool(order), "taxable_cents": 0, "_ids": set(order["account_ids"]) if order else {account["id"]},
            "_bank": account["bank"]})
        group["taxable_cents"] += item["taxable_cents"]
    booked: dict[int, int] = {}
    for t in view.query("SELECT account_id, amount_cents, booking_text, purpose, counterparty FROM transactions "
                        "WHERE booking_date >= ? AND booking_date <= ? AND amount_cents < 0", (f"{year + 1}-01-01", f"{year + 1}-04-30")):
        if "vorabpauschale" in norm(f"{t['booking_text'] or ''} {t['purpose'] or ''} {t['counterparty'] or ''}").replace(" ", ""):
            booked[t["account_id"]] = booked.get(t["account_id"], 0) - t["amount_cents"]
    out = []
    for key, g in groups.items():
        payer = _payer(accounts, g.pop("_ids"), g.pop("_bank"))
        paid = booked.get(payer)
        g.update(key=key, payer_id=payer, payer=by_id[payer]["name"] if payer else None, booked_cents=paid,
                 covered_cents=min(g["taxable_cents"], g["order_cents"]),
                 tax_cents=round(max(0, g["taxable_cents"] - g["order_cents"]) * rate))
        out.append(g)
    out.sort(key=lambda g: (-g["tax_cents"], g["bank"]))
    base, known = _base_rate(year)
    return {"year": year, "due": day.isoformat(), "base_rate": base, "base_rate_known": known, "church": church,
            "taxable_cents": sum(g["taxable_cents"] for g in out), "covered_cents": sum(g["covered_cents"] for g in out),
            "tax_cents": sum(g["tax_cents"] for g in out), "groups": out, "items": items,
            "upper_limit": any(i["basis"] == "all" for i in items), "exempt_choices": list(EXEMPT_CHOICES)}


def upcoming(db: Database, account_ids: list[int], start: date, end: date, today: date | None = None) -> list[dict]:
    """Voraussichtliche Abbuchungen für Prognose und Kalender. Ohne passendes Konto keine, statt eines falschen."""
    today = today or date.today()
    day = due_date(tax_year(today))
    if day > end or today > date(day.year, 1, 31) or not _quotes(db):
        return []
    out = []
    for g in overview(getattr(db, "parent", db), db, today)["groups"]:
        if g["payer_id"] in account_ids and g["tax_cents"] >= MIN_TAX_CENTS and g["booked_cents"] is None:
            out.append({"key": f"vorab:{day.year}:{g['key']}", "name": f"Steuer auf Fonds ({g['bank']}, geschätzt)",
                        "amount_cents": -g["tax_cents"], "kind": "tax", "account_id": g["payer_id"], "interval": "jährlich",
                        "date": max(day, start).isoformat(), "overdue": day < start})
    return out


# --- Angaben -----------------------------------------------------------------------------

def set_position(db: Database, view, payload) -> None:
    if not isinstance(payload, dict) or set(payload) != {"key", "exempt_percent", "start_quantity"}:
        raise VorabError("Ungültige Anfrage.")
    rows = {position_key(r): r for r in _positions(view)}
    if not isinstance(payload["key"], str) or payload["key"] not in rows:
        raise VorabError("Position nicht gefunden.", 404)
    if type(payload["exempt_percent"]) is not int or payload["exempt_percent"] not in EXEMPT_CHOICES:
        raise VorabError("Diese Teilfreistellung gibt es nicht.")
    first = payload["start_quantity"]
    if first is not None and (isinstance(first, bool) or not isinstance(first, (int, float)) or not 0 <= first <= holdings.MAX_QUANTITY):
        raise VorabError("Die Stückzahl passt nicht.")
    with db.tx(immediate=True):
        options = _options(db)
        options[payload["key"]] = {"exempt": payload["exempt_percent"], "start_quantity": first}
        db.set_setting(OPTIONS_KEY, options)


def set_church(db: Database, value) -> None:
    if type(value) is not int or value not in CHURCH_CHOICES:
        raise VorabError("Die Kirchensteuer beträgt 8 oder 9 %.")
    db.set_setting(CHURCH_KEY, value)
