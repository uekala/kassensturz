"""Depot-Positionen: Wertpapiere, ETFs und Krypto mit Stückzahl und Kurs.

Zwei Quellen:

* **Bank** (``source = 'bank'``): Beim FinTS-Abruf fragt Kassensturz bei Depots den Bestand ab (HKWPD).
  Stückzahl, Kurs und Wert kommen dann von der Bank, bei jedem Abruf neu. Ändern lassen sie sich nicht.
* **Von Hand** (``source = 'hand'``): für Depots ohne FinTS und für Krypto.
* **Aus der Datei** (``source = 'datei'``): aus dem Transaktionsexport von Trade Republic (``traderepublic.py``);
  Stückzahl und Einstand ergeben sich aus den Käufen und Verkäufen, den Kurs holt Kassensturz wie von Hand.
  Du trägst Wertpapier und Stückzahl ein; den Kurs holt Kassensturz alle paar Stunden aus dem Netz:
  Wertpapiere über die Kurssuche von Yahoo Finance, Krypto über CoinGecko. Dabei gehen nur die Kürzel
  hinaus (etwa ``EUNL.DE`` oder ``bitcoin``), keine Stückzahlen, Beträge oder Kontodaten.

Hat ein Depot Positionen, ist sein Wert ihre Summe: Kassensturz trägt ihn als Wert des Tages ein, so
entsteht der Verlauf wie bei einem von Hand eingetragenen Wert. Die Sparrate gilt dann nicht mehr, denn
die Stückzahl kennt sie nicht.
"""
from __future__ import annotations

import logging
import re
from datetime import UTC, date, datetime

import requests

from . import ledger
from .db import Database, now_iso

log = logging.getLogger("kassensturz.holdings")

KINDS = ("wertpapier", "krypto")
# Quellen, deren Kurse Kassensturz selbst holt: von Hand gepflegt und aus einem Transaktionsexport (traderepublic.py)
PRICED_SOURCES = ("hand", "datei")
# Depot und VL-Vertrag (etwa ein Fondssparplan bei der FNZ Bank)
ACCOUNT_KINDS = ("depot", "vl")
MAX_QUANTITY = 1e12
MAX_NAME = 80
MAX_COST_CENTS = 10_000_000_000  # 100 Mio. €
# So oft werden Kurse von Hand gepflegter Positionen höchstens geholt.
PRICE_INTERVAL_SECONDS = 6 * 3600
PRICES_AT_KEY = "holdings_prices_at"

YAHOO_SEARCH = "https://query2.finance.yahoo.com/v1/finance/search"
YAHOO_CHART = "https://query2.finance.yahoo.com/v8/finance/chart/{symbol}"
COINGECKO = "https://api.coingecko.com/api/v3"
TIMEOUT = (3.05, 10)
USER_AGENT = "Mozilla/5.0 (compatible; Kassensturz)"
# Börsen in Euro zuerst: Xetra, Frankfurt, Tradegate und die deutschen Regionalbörsen, dann Euro-Länder.
EURO_EXCHANGES = ("GER", "FRA", "TDG", "STU", "MUN", "BER", "DUS", "HAM", "HAN", "AMS", "PAR", "MIL", "BRU", "VIE", "MCE")
SECURITY_TYPES = ("EQUITY", "ETF", "MUTUALFUND", "INDEX", "FUTURE", "BOND", "MONEYMARKET")

_ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
_SYMBOL = re.compile(r"^[A-Za-z0-9.\-=^_]{1,40}$")


class HoldingError(ValueError):
    """Eine Angabe zur Position passt nicht. ``status`` ist der HTTP-Status für die Antwort."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status
        self.message = message


class PriceError(RuntimeError):
    """Der Kurs ließ sich nicht holen."""


# --- Netz --------------------------------------------------------------------------------

def _get_json(url: str, params: dict | None = None):
    """Holt JSON aus dem Netz. Tests ersetzen diese Funktion."""
    try:
        response = requests.get(url, params=params, timeout=TIMEOUT,
                                headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    except requests.RequestException as error:
        raise PriceError("Der Kursdienst ist nicht erreichbar.") from error
    if response.status_code == 429:
        raise PriceError("Der Kursdienst bittet um eine Pause. Später geht es wieder.")
    if response.status_code >= 400:
        raise PriceError(f"Der Kursdienst antwortet mit Fehler {response.status_code}.")
    try:
        return response.json()
    except ValueError as error:
        raise PriceError("Der Kursdienst hat keine lesbaren Daten geliefert.") from error


def is_isin(value: str | None) -> bool:
    return bool(value) and bool(_ISIN.fullmatch(value))


def search(query: str, kind: str) -> list[dict]:
    """Sucht Wertpapiere (nach ISIN, WKN, Name oder Kürzel) oder Kryptowährungen. Höchstens acht Treffer."""
    query = " ".join((query or "").split())[:60]
    if len(query) < 2:
        raise HoldingError("Bitte mindestens zwei Zeichen eingeben.")
    if kind not in KINDS:
        raise HoldingError("Unbekannte Art.")
    if kind == "krypto":
        data = _get_json(f"{COINGECKO}/search", {"query": query})
        coins = data.get("coins") if isinstance(data, dict) else None
        return [{"symbol": str(c["id"]), "name": str(c.get("name") or c["id"])[:MAX_NAME],
                 "code": str(c.get("symbol") or "").upper()[:12], "exchange": None, "isin": None}
                for c in (coins or [])[:8] if isinstance(c, dict) and c.get("id")]
    data = _get_json(YAHOO_SEARCH, {"q": query, "quotesCount": 12, "newsCount": 0, "listsCount": 0})
    quotes = data.get("quotes") if isinstance(data, dict) else None
    found = []
    for q in quotes or []:
        if not isinstance(q, dict) or not q.get("symbol") or q.get("quoteType") not in SECURITY_TYPES:
            continue
        found.append({"symbol": str(q["symbol"])[:40], "name": str(q.get("longname") or q.get("shortname") or q["symbol"])[:MAX_NAME],
                      "code": str(q["symbol"])[:40], "exchange": q.get("exchDisp") or q.get("exchange"),
                      "isin": query.upper() if is_isin(query.upper()) else None, "_ex": q.get("exchange")})
    # Euro-Börsen zuerst, sonst die Reihenfolge der Suche.
    found.sort(key=lambda f: EURO_EXCHANGES.index(f["_ex"]) if f["_ex"] in EURO_EXCHANGES else len(EURO_EXCHANGES))
    for f in found:
        f.pop("_ex", None)
    return found[:8]


def _fx_per_euro(currency: str) -> float:
    """Wie viele Einheiten der Währung ein Euro kostet."""
    data = _get_json(YAHOO_CHART.format(symbol=f"EUR{currency}=X"), {"range": "5d", "interval": "1d"})
    rate = _chart_meta(data).get("regularMarketPrice")
    if not isinstance(rate, (int, float)) or rate <= 0:
        raise PriceError(f"Kein Wechselkurs für {currency}.")
    return float(rate)


def _chart_meta(data) -> dict:
    try:
        meta = data["chart"]["result"][0]["meta"]
    except (KeyError, IndexError, TypeError) as error:
        raise PriceError("Für dieses Kürzel gibt es keinen Kurs.") from error
    return meta if isinstance(meta, dict) else {}


def security_price(symbol: str) -> tuple[float, str]:
    """Kurs in Euro je Stück und Tag des Kurses."""
    meta = _chart_meta(_get_json(YAHOO_CHART.format(symbol=symbol), {"range": "5d", "interval": "1d"}))
    price = meta.get("regularMarketPrice")
    if not isinstance(price, (int, float)) or isinstance(price, bool) or price <= 0:
        raise PriceError("Für dieses Kürzel gibt es keinen Kurs.")
    currency = str(meta.get("currency") or "EUR")
    price = float(price)
    if currency in ("GBp", "GBX"):  # Londoner Kurse in Pence
        price, currency = price / 100, "GBP"
    elif currency == "ZAc":
        price, currency = price / 100, "ZAR"
    if currency.upper() != "EUR":
        price = price / _fx_per_euro(currency.upper())
    stamp = meta.get("regularMarketTime")
    day = (datetime.fromtimestamp(stamp, tz=UTC).date() if isinstance(stamp, (int, float)) else date.today())
    return price, day.isoformat()


def crypto_prices(ids: list[str]) -> dict[str, tuple[float, str]]:
    """Kurse in Euro für CoinGecko-IDs; fehlende IDs fehlen im Ergebnis."""
    if not ids:
        return {}
    data = _get_json(f"{COINGECKO}/simple/price", {"ids": ",".join(sorted(set(ids))), "vs_currencies": "eur",
                                                   "include_last_updated_at": "true"})
    out = {}
    for cid in ids:
        entry = data.get(cid) if isinstance(data, dict) else None
        price = entry.get("eur") if isinstance(entry, dict) else None
        if isinstance(price, (int, float)) and not isinstance(price, bool) and price > 0:
            stamp = entry.get("last_updated_at")
            day = datetime.fromtimestamp(stamp, tz=UTC).date() if isinstance(stamp, (int, float)) else date.today()
            out[cid] = (float(price), day.isoformat())
    return out


# --- Lesen ---------------------------------------------------------------------------------

def _public(row: dict) -> dict:
    gain = None
    if row.get("cost_cents") and row.get("value_cents") is not None:
        gain = row["value_cents"] - row["cost_cents"]
    return {"id": row["id"], "account_id": row["account_id"], "source": row["source"], "kind": row["kind"],
            "isin": row["isin"], "symbol": row["symbol"], "name": row["name"], "quantity": row["quantity"],
            "price": row["price"], "price_date": row["price_date"], "value_cents": row["value_cents"],
            "cost_cents": row["cost_cents"], "gain_cents": gain, "error": row["error"], "updated": row["updated"]}


def for_account(db, account_id: int) -> dict:
    """Positionen eines Depots, größte zuerst, mit Summe."""
    rows = db.query("SELECT * FROM holdings WHERE account_id = ? ORDER BY COALESCE(value_cents, 0) DESC, name",
                    (account_id,))
    items = [_public(r) for r in rows]
    total = sum(i["value_cents"] or 0 for i in items)
    cost = [i for i in items if i["cost_cents"] and i["value_cents"] is not None]
    return {"account_id": account_id, "items": items, "total_cents": total,
            "gain_cents": sum(i["gain_cents"] for i in cost) if cost else None,
            "cost_cents": sum(i["cost_cents"] for i in cost) if cost else None,
            "from_bank": any(i["source"] == "bank" for i in items),
            "prices_at": db.get_setting(PRICES_AT_KEY) if any(i["source"] in PRICED_SOURCES for i in items) else None}


def has_holdings(db, account_id: int) -> bool:
    return bool(db.scalar("SELECT 1 FROM holdings WHERE account_id = ? LIMIT 1", (account_id,)))


def counts(db) -> dict[int, int]:
    return {r["account_id"]: r["n"] for r in db.query("SELECT account_id, COUNT(*) AS n FROM holdings GROUP BY account_id")}


# --- Wert des Depots -----------------------------------------------------------------------

def revalue(db: Database, account_id: int, on: str | None = None) -> int | None:
    """Setzt den Wert des Depots auf die Summe seiner Positionen und hält ihn im Verlauf fest."""
    if not has_holdings(db, account_id):
        return None
    total = int(db.scalar("SELECT COALESCE(SUM(value_cents), 0) FROM holdings WHERE account_id = ?", (account_id,)) or 0)
    on = on or date.today().isoformat()
    acc = db.one("SELECT balance_cents, balance_date FROM accounts WHERE id = ?", (account_id,))
    if not acc:
        return None
    if acc["balance_cents"] != total or acc["balance_date"] != on:
        ledger.set_balance_anchor(db, account_id, total, on)
        ledger.record_valuation(db, account_id, total, on)
    return total


# --- Von der Bank --------------------------------------------------------------------------

def _num(value) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None


def from_fints(holding) -> dict | None:
    """Eine Position aus python-fints (``Holding``) als Zeile; ``None``, wenn nichts Brauchbares drinsteht."""
    get = (lambda k: holding.get(k)) if isinstance(holding, dict) else (lambda k: getattr(holding, k, None))
    isin = (get("ISIN") or "").strip().upper() or None
    name = " ".join(str(get("name") or "").replace("|", " ").split())[:MAX_NAME] or isin
    pieces = _num(get("pieces"))
    price = _num(get("market_value"))
    total = _num(get("total_value"))
    if not name or pieces is None:
        return None
    if total is None and price is not None:
        total = pieces * price
    day = get("valuation_date")
    acq = _num(get("acquisitionprice"))
    return {"isin": isin if is_isin(isin) else None, "name": name, "quantity": pieces, "price": price,
            "price_date": day.isoformat() if hasattr(day, "isoformat") else None,
            "value_cents": round(total * 100) if total is not None else None,
            "cost_cents": round(acq * pieces * 100) if acq and pieces else None}


def store_bank(db: Database, account_id: int, items: list[dict]) -> int:
    """Ersetzt die von der Bank gemeldeten Positionen eines Depots und setzt seinen Wert."""
    stamp = now_iso()
    with db.tx():
        db.execute("DELETE FROM holdings WHERE account_id = ? AND source = 'bank'", (account_id,))
        for item in items:
            db.insert("holdings", {"account_id": account_id, "source": "bank", "kind": "wertpapier", "isin": item.get("isin"),
                                   "symbol": None, "name": item["name"], "quantity": item["quantity"], "price": item.get("price"),
                                   "price_date": item.get("price_date"), "value_cents": item.get("value_cents"),
                                   "cost_cents": item.get("cost_cents"), "updated": stamp, "created": stamp})
    if items:
        revalue(db, account_id)
    return len(items)


# --- Von Hand ------------------------------------------------------------------------------

def _depot(db: Database, account_id) -> dict:
    if isinstance(account_id, bool) or not isinstance(account_id, int):
        raise HoldingError("Konto fehlt.")
    acc = db.one("SELECT id, kind, archived FROM accounts WHERE id = ?", (account_id,))
    if not acc:
        raise HoldingError("Konto nicht gefunden.", 404)
    if acc["kind"] not in ACCOUNT_KINDS:
        raise HoldingError("Positionen gibt es nur bei einem Depot oder VL-Vertrag.")
    return acc


def _quantity(value) -> float:
    q = _num(value)
    if q is None or not 0 < q <= MAX_QUANTITY or q != q:
        raise HoldingError("Bitte eine Stückzahl größer als 0 eintragen.")
    return q


def _cost(value) -> int | None:
    if value in (None, ""):
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_COST_CENTS:
        raise HoldingError("Der Einstand ist kein gültiger Betrag.")
    return value or None


def _name(value, fallback: str | None = None) -> str:
    name = " ".join(str(value or "").split())[:MAX_NAME]
    if not name and fallback:
        name = fallback[:MAX_NAME]
    if not name:
        raise HoldingError("Name fehlt.")
    return name


def add(db: Database, account_id, data: dict, fetch: bool = True) -> dict:
    """Legt eine Position von Hand an. Bei einer ISIN ohne Kürzel sucht Kassensturz das Kürzel selbst."""
    _depot(db, account_id)
    kind = data.get("kind") or "wertpapier"
    if kind not in KINDS:
        raise HoldingError("Art muss Wertpapier oder Krypto sein.")
    symbol = str(data.get("symbol") or "").strip()
    isin = str(data.get("isin") or "").strip().upper().replace(" ", "") or None
    if isin and not is_isin(isin):
        raise HoldingError("Die ISIN hat nicht das richtige Format (zwei Buchstaben, neun Zeichen, eine Ziffer).")
    if kind == "krypto":
        isin = None
        symbol = symbol.lower()
    if not symbol and isin:
        try:
            hits = search(isin, "wertpapier")
        except PriceError as error:
            raise HoldingError(f"Das Wertpapier ließ sich nicht nachschlagen: {error}", 502) from error
        if not hits:
            raise HoldingError("Zu dieser ISIN hat die Kurssuche nichts gefunden. Such nach dem Namen.")
        symbol = hits[0]["symbol"]
        data.setdefault("name", hits[0]["name"])
    if not symbol or not _SYMBOL.fullmatch(symbol):
        raise HoldingError("Bitte ein Wertpapier aus der Suche wählen." if kind == "wertpapier" else "Bitte eine Kryptowährung aus der Suche wählen.")
    stamp = now_iso()
    hid = db.insert("holdings", {"account_id": account_id, "source": "hand", "kind": kind, "isin": isin, "symbol": symbol,
                                 "name": _name(data.get("name"), symbol), "quantity": _quantity(data.get("quantity")),
                                 "cost_cents": _cost(data.get("cost_cents")), "updated": stamp, "created": stamp})
    if fetch:
        _price_one(db, hid)
    return get(db, hid)


def get(db, holding_id: int) -> dict:
    row = db.one("SELECT * FROM holdings WHERE id = ?", (holding_id,))
    if not row:
        raise HoldingError("Position nicht gefunden.", 404)
    return _public(row)


def _own(db: Database, holding_id) -> dict:
    if isinstance(holding_id, bool) or not isinstance(holding_id, int):
        raise HoldingError("Position nicht gefunden.", 404)
    row = db.one("SELECT * FROM holdings WHERE id = ?", (holding_id,))
    if not row:
        raise HoldingError("Position nicht gefunden.", 404)
    if row["source"] == "datei":
        raise HoldingError("Diese Position kommt aus dem Transaktionsexport und ändert sich beim nächsten Import.", 409)
    if row["source"] != "hand":
        raise HoldingError("Diese Position kommt von der Bank und ändert sich beim nächsten Abruf.", 409)
    return row


def update(db: Database, holding_id, data: dict) -> dict:
    row = _own(db, holding_id)
    changes = {}
    if "quantity" in data:
        changes["quantity"] = _quantity(data["quantity"])
        if row["price"]:
            changes["value_cents"] = round(changes["quantity"] * row["price"] * 100)
    if "name" in data:
        changes["name"] = _name(data["name"])
    if "cost_cents" in data:
        changes["cost_cents"] = _cost(data["cost_cents"])
    if changes:
        changes["updated"] = now_iso()
        db.update("holdings", "id", row["id"], changes)
        revalue(db, row["account_id"])
    return get(db, row["id"])


def delete(db: Database, holding_id) -> int:
    row = _own(db, holding_id)
    db.execute("DELETE FROM holdings WHERE id = ?", (row["id"],))
    if has_holdings(db, row["account_id"]):
        revalue(db, row["account_id"])
    return row["account_id"]


# --- Kurse -----------------------------------------------------------------------------------

def _set_price(db: Database, row: dict, price: float, day: str) -> None:
    db.update("holdings", "id", row["id"], {"price": price, "price_date": day, "error": None, "updated": now_iso(),
                                            "value_cents": round(row["quantity"] * price * 100)})


def _price_one(db: Database, holding_id: int) -> None:
    row = db.one("SELECT * FROM holdings WHERE id = ?", (holding_id,))
    try:
        if row["kind"] == "krypto":
            got = crypto_prices([row["symbol"]]).get(row["symbol"])
            if not got:
                raise PriceError("Für diese Kryptowährung gibt es keinen Kurs.")
        else:
            got = security_price(row["symbol"])
        _set_price(db, row, *got)
    except PriceError as error:
        db.update("holdings", "id", row["id"], {"error": str(error)[:200]})
    revalue(db, row["account_id"])


def update_prices(db: Database) -> dict:
    """Holt die Kurse aller von Hand gepflegten Positionen und setzt die Werte der Depots neu."""
    # Positionen aus einem Export, deren Kürzel beim Import nicht zu finden war: noch einmal suchen.
    from .traderepublic import _lookup_symbol

    for r in db.query("SELECT id, kind, isin FROM holdings WHERE source = 'datei' AND symbol IS NULL AND isin IS NOT NULL"):
        found = _lookup_symbol(r["isin"], r["kind"])
        if found:
            db.update("holdings", "id", r["id"], {"symbol": found, "error": None})
    rows = db.query("SELECT h.* FROM holdings h JOIN accounts a ON a.id = h.account_id "
                    "WHERE h.source IN ('hand', 'datei') AND h.symbol IS NOT NULL AND a.archived = 0")
    done, failed = 0, 0
    crypto = [r for r in rows if r["kind"] == "krypto"]
    if crypto:
        try:
            got = crypto_prices([r["symbol"] for r in crypto])
        except PriceError as error:
            got, problem = {}, str(error)
        else:
            problem = "Für diese Kryptowährung gibt es keinen Kurs."
        for r in crypto:
            if r["symbol"] in got:
                _set_price(db, r, *got[r["symbol"]])
                done += 1
            else:
                db.update("holdings", "id", r["id"], {"error": problem[:200]})
                failed += 1
    cache: dict[str, tuple[float, str] | PriceError] = {}
    for r in rows:
        if r["kind"] == "krypto":
            continue
        if r["symbol"] not in cache:
            try:
                cache[r["symbol"]] = security_price(r["symbol"])
            except PriceError as error:
                cache[r["symbol"]] = error
        got = cache[r["symbol"]]
        if isinstance(got, PriceError):
            db.update("holdings", "id", r["id"], {"error": str(got)[:200]})
            failed += 1
        else:
            _set_price(db, r, *got)
            done += 1
    for account_id in {r["account_id"] for r in rows}:
        revalue(db, account_id)
    if rows:
        db.set_setting(PRICES_AT_KEY, now_iso())
    if failed:
        log.info("Kurse: %s geholt, %s nicht", done, failed)
    return {"updated": done, "failed": failed}


def price_state(db) -> dict:
    """Wie viele Positionen Kurse aus dem Netz bekommen und wann sie zuletzt geholt wurden; für die Knöpfe beim Bankabruf."""
    count = int(db.scalar("SELECT COUNT(*) FROM holdings h JOIN accounts a ON a.id = h.account_id "
                          "WHERE h.source IN ('hand', 'datei') AND a.archived = 0") or 0)
    return {"count": count, "prices_at": db.get_setting(PRICES_AT_KEY) if count else None}


def prices_due(db: Database, now: datetime | None = None) -> bool:
    """Ob es von Hand gepflegte Positionen gibt und ihre Kurse älter als ein paar Stunden sind."""
    if not db.scalar("SELECT 1 FROM holdings WHERE source IN ('hand', 'datei') LIMIT 1"):
        return False
    last = db.get_setting(PRICES_AT_KEY)
    if not isinstance(last, str) or not last:
        return True
    try:
        then = datetime.fromisoformat(last)
    except ValueError:
        return True
    return ((now or datetime.now()) - then).total_seconds() >= PRICE_INTERVAL_SECONDS


# --- Sparrate ------------------------------------------------------------------------------

# So viele ausgefallene Termine werden höchstens nachgeholt.
MAX_SAVING_CATCH_UP = 12


def apply_savings(db: Database, today: date | None = None, start: dict[int, tuple[int, str | None]] | None = None) -> int:
    """Sparrate eines Depots oder VL-Vertrags mit genau einer von Hand gepflegten Position.

    Am Termin kauft die Sparrate Anteile zum letzten bekannten Kurs: Die Stückzahl wächst, der Einstand auch.
    Das ist eine Schätzung (Ausführungskurs und Gebühren kennt Kassensturz nicht); die echte Stückzahl vom
    Auszug trägst du ab und zu nach. Bei mehreren Positionen oder Positionen von der Bank passiert nichts.
    Gibt die Zahl der Einzahlungen zurück."""
    from .sparrate import _step, starting_values, take

    today = today or date.today()
    start = starting_values(db) if start is None else start
    due = db.query("SELECT id FROM accounts WHERE archived = 0 AND saving_cents > 0 AND saving_next IS NOT NULL "
                   "AND saving_next <= ? AND id IN (SELECT account_id FROM holdings)", (today.isoformat(),))
    added = 0
    for found in due:
        with db.tx(immediate=True):
            account = db.one("SELECT saving_cents, saving_next, saving_from FROM accounts WHERE id = ?", (found["id"],))
            rows = db.query("SELECT * FROM holdings WHERE account_id = ?", (found["id"],))
            if (not account or not account["saving_cents"] or not account["saving_next"]
                    or account["saving_next"] > today.isoformat()):
                continue
            try:
                first = date.fromisoformat(account["saving_next"])
            except ValueError:
                first = today
            only = rows[0] if len(rows) == 1 and rows[0]["source"] == "hand" and rows[0]["price"] else None
            quantity, cost = (only["quantity"], only["cost_cents"]) if only else (0.0, None)
            step, day, bought = 0, first, []
            while day <= today:
                if only and step < MAX_SAVING_CATCH_UP:
                    quantity += account["saving_cents"] / 100 / only["price"]
                    cost = cost + account["saving_cents"] if cost else cost
                    bought.append(day)
                step += 1
                day = _step(first, step)
            db.update("accounts", "id", found["id"], {"saving_next": day.isoformat()})
            if only and bought:
                db.update("holdings", "id", only["id"], {"quantity": round(quantity, 6), "cost_cents": cost, "updated": now_iso(),
                                                         "value_cents": round(quantity * only["price"] * 100)})
                added += len(bought)
                take(db, account["saving_from"], account["saving_cents"], bought, start)
        if only and bought:
            revalue(db, found["id"])
    return added
