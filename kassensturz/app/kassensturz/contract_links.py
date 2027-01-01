"""Buchungen von Hand einem Vertrag zuordnen, auch wenn sie von einem anderen Konto kommen.

Die Erkennung erkennt eine Reihe am Mandat oder am Namen des Empfängers. Wechselt das Konto, gibt es oft ein neues
Mandat, und der Anbieter bucht unter anderem Namen ab: Aus einem Vertrag werden zwei, oder die einzelne Zahlung steht
ganz ohne Vertrag da. Hier sagt der Nutzer, was zusammengehört; ``contracts.detect`` hält sich daran.

Zugeordnet wird entweder nur diese eine Buchung oder die ganze Reihe: alle Buchungen desselben Empfängers oder Mandats
mit ähnlichem Betrag, auch künftige.
"""
from __future__ import annotations

import itertools
import re
import statistics
import uuid
from collections import Counter
from datetime import date

from . import contracts
from .db import Database, now_iso
from .util import norm

# Bucht ein Empfänger ganz verschiedene Beträge ab (PayPal, Amazon), gehört nur fast derselbe Betrag zur Reihe.
MIXED_SPREAD = 0.04

_TX = ("SELECT id, account_id, booking_date, amount_cents, counterparty, purpose, creditor_id, mandate_ref, contract_key, "
       "is_transfer, category_id FROM transactions")


class LinkError(ValueError):
    """Die Angaben passen nicht; ``status`` ist der HTTP-Status dazu."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def _tx(db, tx_id: int) -> dict:
    tx = db.one(f"{_TX} WHERE id = ?", (tx_id,))
    if not tx:
        raise LinkError(404, "Buchung nicht gefunden.")
    return tx


def _group(db, tx: dict) -> list[dict]:
    """Alle Buchungen desselben Empfängers oder Mandats in derselben Richtung."""
    key = contracts._group_key(tx)
    return [t for t in db.query(f"{_TX} WHERE is_transfer = 0 AND amount_cents * ? > 0 ORDER BY booking_date, id",
                                (1 if tx["amount_cents"] > 0 else -1,)) if contracts._group_key(t) == key]


def _series(db, tx: dict) -> tuple[str | None, int, list[dict]]:
    """Schlüssel der Reihe, erlaubte Abweichung beim Betrag und alle Buchungen der Reihe samt dieser."""
    key = contracts._group_key(tx)
    if not key:
        return None, 0, []
    same = _group(db, tx)
    cents = abs(tx["amount_cents"])
    wide = max(150, round(cents * contracts.LINK_SPREAD))
    inside = [t for t in same if abs(t["amount_cents"] - tx["amount_cents"]) <= wide]
    if len(inside) * 4 >= len(same) * 3:
        return key, wide, inside
    narrow = max(50, round(cents * MIXED_SPREAD))
    return key, narrow, [t for t in same if abs(t["amount_cents"] - tx["amount_cents"]) <= narrow]


def info(db: Database, tx_id: int, view=None) -> dict:
    """Der Vertrag einer Buchung, wie er zustande kam, und was zur Auswahl steht. ``view`` ist die Sicht der Person."""
    view = view or db
    tx = _tx(view, tx_id)
    kind = "income" if tx["amount_cents"] > 0 else "expense"
    rows = [c for c in contracts.list_contracts(view) if c["kind"] == kind]
    current = next((c for c in rows if c["key"] == tx["contract_key"]), None)
    links = contracts.Links(db)
    link = "tx" if tx_id in links.by_tx else "series" if links.series_for(tx) else None
    choices = [{"key": c["key"], "name": c["name"], "amount_cents": c["amount_cents"], "interval": c["interval"],
                "account_name": c["account_name"], "active": bool(c["active"])}
               for c in rows if c["status"] != "ignored" or c is current]
    choices.sort(key=lambda c: (not c["active"], (c["name"] or "").casefold(), c["key"]))
    key, _tol, same = _series(view, tx)
    others = [t for t in same if t["id"] != tx_id and t["id"] not in links.by_tx]
    return {
        "assignable": not tx["is_transfer"],
        "contract_key": current["key"] if current else None,
        "contract_name": current["name"] if current else None,
        "link": link,
        "choices": choices,
        "series_count": len(others) if key else None,
    }


def _release(db: Database, tx: dict, links: contracts.Links) -> None:
    """Die bisherige Zuordnung dieser Buchung lösen, auch die ihrer Reihe, wenn sie daher kommt."""
    single = tx["id"] in links.by_tx
    db.execute("DELETE FROM contract_links WHERE tx_id = ?", (tx["id"],))
    ids = [tx["id"]]
    link = None if single else links.series_for(tx)
    if link:
        db.execute("DELETE FROM contract_links WHERE id = ?", (link["id"],))
        ids += [t["id"] for t in db.query(f"{_TX} WHERE contract_key = ?", (link["contract_key"],))
                if t["id"] not in links.by_tx and links.series_for(t) is link]
    # Die Erkennung setzt den Vertrag gleich neu; bei einem von Hand angelegten räumt sie ihn sonst nicht weg.
    db.executemany("UPDATE transactions SET contract_key = NULL WHERE id = ?", [(i,) for i in set(ids)])


def assign(db: Database, tx_id: int, contract_key: str | None, series: bool = False) -> dict:
    """Eine Buchung oder ihre ganze Reihe einem Vertrag zuordnen; ``None`` überlässt sie wieder der Erkennung."""
    tx = _tx(db, tx_id)
    if contract_key is None:
        with db.tx():
            _release(db, tx, contracts.Links(db))
        contracts.detect(db)
        return {"contract_key": db.scalar("SELECT contract_key FROM transactions WHERE id = ?", (tx_id,)), "count": 0}
    if tx["is_transfer"]:
        raise LinkError(400, "Eine Umbuchung gehört zu keinem Vertrag.")
    contract = db.one("SELECT * FROM contracts WHERE key = ?", (contract_key,))
    if not contract:
        raise LinkError(404, "Vertrag nicht gefunden.")
    if (contract["kind"] == "income") != (tx["amount_cents"] > 0):
        raise LinkError(400, "Einnahmen und Ausgaben gehören nicht in denselben Vertrag.")
    links = contracts.Links(db)
    key, tol, same = _series(db, tx) if series else (None, 0, [])
    if series and not key:
        raise LinkError(400, "Ohne Empfänger lässt sich nur diese eine Buchung zuordnen.")
    others = [t for t in same if t["id"] != tx_id and t["id"] not in links.by_tx]
    if series:
        ids = {t["id"] for t in same}
        rest = [t for t in db.query(f"{_TX} WHERE contract_key = ?", (contract_key,)) if t["id"] not in ids]
        double = [t for t in same if contracts.in_parallel(t, rest, contract["interval"])]
        if len(double) >= 2 and len(double) * 2 > len(same):
            raise LinkError(409, "Beide Zahlungen laufen gleichzeitig. Als ein Vertrag würde die Prognose nur noch eine davon "
                                 "erwarten. Ordne einzelne Buchungen zu oder lass es bei zwei Verträgen.")
    with db.tx():
        if series:
            _release(db, tx, links)
            # Eine ältere Zuordnung derselben Reihe gilt nicht mehr; andere Beträge desselben Empfängers bleiben.
            db.execute("DELETE FROM contract_links WHERE series_key = ? AND ABS(amount_cents - ?) <= ?",
                       (key, tx["amount_cents"], tol))
            db.insert("contract_links", {"contract_key": contract_key, "series_key": key, "amount_cents": tx["amount_cents"],
                                         "tol_cents": tol, "created": now_iso()})
            # Auch was älter als der Suchzeitraum der Erkennung ist, steht danach beim Vertrag.
            db.executemany("UPDATE transactions SET contract_key = ? WHERE id = ?",
                           [(contract_key, t["id"]) for t in (tx, *others)])
        else:
            db.execute("DELETE FROM contract_links WHERE tx_id = ?", (tx_id,))
            db.insert("contract_links", {"contract_key": contract_key, "tx_id": tx_id, "created": now_iso()})
        if contract["status"] == "detected":
            db.update("contracts", "key", contract_key, {"status": "confirmed", "updated": now_iso()})
    contracts.detect(db)
    return {"contract_key": contract_key, "count": len(others)}


def describe(db: Database, result: dict, requested: str | None) -> str:
    """Die Änderung in Worten fürs Protokoll."""
    if requested is None:
        return "Vertrag wieder automatisch"
    name = db.scalar("SELECT name FROM contracts WHERE key = ?", (requested,))
    more = f", auch {result['count']} weitere" if result["count"] else ""
    return f"Vertrag „{name}“{more}"


# --- Vertrag aus einer Buchung ---------------------------------------------------------------

# So nah beieinander liegen zwei Zahlungen desselben Vertrags nicht, auch nicht bei wöchentlichem Takt.
SAME_DUE_DAYS = 4
# Datum, Monat oder Jahr im Verwendungszweck: steht oft in allen bisherigen Buchungen und in keiner künftigen.
_DATE = re.compile(r"(?<!\d)(?:\d{1,2}[./-]\d{1,2}[./-](?:\d{4}|\d{2})|\d{4}[./-]\d{1,2}(?:[./-]\d{1,2})?|\d{1,2}[./-](?:19|20)\d{2}"
                   r"|[0-3]\d[01]\d(?:19|20)\d{2}|(?:19|20)\d{2}(?:[01]\d(?:[0-3]\d)?)?)(?!\d)")


def _numbers(text: str | None) -> set[str]:
    """Wörter mit einer Nummer, die einen Vertrag kennzeichnen können; Datumsangaben zählen nicht."""
    out = set()
    for word in norm(text).split():
        for part in (word, *re.findall(r"[a-z0-9]+", word)):
            part = re.sub(r"^[^a-z0-9]+|[^a-z0-9]+$", "", part)
            if len(part) >= 5 and len(re.sub(r"\D", "", _DATE.sub(" ", part))) >= 3:
                out.add(part)
    return out


def _latest(txs: list[dict]) -> dict:
    return max(txs, key=lambda t: (t["booking_date"], t["id"]))


def _gap(a: dict, b: dict) -> int:
    return abs((date.fromisoformat(a["booking_date"]) - date.fromisoformat(b["booking_date"])).days)


def _median_gap(txs: list[dict]) -> float | None:
    days = sorted({date.fromisoformat(t["booking_date"]) for t in txs})
    return statistics.median((b - a).days for a, b in itertools.pairwise(days)) if len(days) > 1 else None


def _belongs(tx: dict, same: list[dict]) -> set[int]:
    """Welche der ähnlichen Buchungen vermutlich zum selben Vertrag gehören wie ``tx``.

    Steht eine Nummer nur in einem Teil davon, zählt dieser Teil. Sonst gehört ein anderer Betrag nur dazu, wenn er
    davor oder danach kam, also nach einer Preisänderung aussieht, und nicht, wenn er nebenher läuft."""
    best: list[dict] = []
    for word in _numbers(tx["purpose"]):
        part = [t for t in same if word in _numbers(t["purpose"])]
        apart = all(_gap(a, b) > SAME_DUE_DAYS for a, b in itertools.pairwise(part))
        if 2 <= len(part) < len(same) and apart and len(part) > len(best):
            best = part
    if best:
        return {t["id"] for t in best}
    equal = [t for t in same if t["amount_cents"] == tx["amount_cents"]]
    picked = {t["id"] for t in equal}
    first, last = equal[0]["booking_date"], equal[-1]["booking_date"]
    for cents in {t["amount_cents"] for t in same} - {tx["amount_cents"]}:
        other = [t for t in same if t["amount_cents"] == cents]
        rhythm = _median_gap(other) or _median_gap(equal) or 25
        beside = min(_gap(a, b) for a in equal for b in other) < 0.4 * rhythm
        between = len(other) > 1 and len(equal) > 1 and any(first < t["booking_date"] < last for t in other)
        if not beside and not between:
            picked |= {t["id"] for t in other}
    return picked


def _rhythm(txs: list[dict]) -> str:
    """Der Rhythmus aus den Abständen; bei nur einer Buchung jährlich."""
    gap = _median_gap(txs)
    if gap is None:
        return "jährlich"
    return min(contracts.INTERVALS, key=lambda i: abs(gap - i[1]) / i[1])[0]


def _future(db: Database, picked: list[dict]) -> dict:
    """Woran künftige Zahlungen zu erkennen sind: ``word`` (Nummer im Zweck), ``amount`` (Betrag) oder ``none``.

    Geprüft wird gegen alle Buchungen, auch gegen die, die die Person nicht sieht."""
    last, ids = _latest(picked), {t["id"] for t in picked}
    words = set.intersection(*(_numbers(t["purpose"]) for t in picked))
    # Eine einzelne Buchung sagt nicht, ob die Nummer zum Vertrag oder nur zu dieser Rechnung gehört.
    if words and len({t["booking_date"] for t in picked}) > 1:
        others = [text for t in db.query("SELECT id, counterparty, purpose FROM transactions WHERE amount_cents * ? > 0",
                                         (1 if last["amount_cents"] > 0 else -1,))
                  if t["id"] not in ids for text in (norm(t["counterparty"]), norm(t["purpose"]))]
        for word in sorted(words, key=lambda w: (-len(w), w)):
            rx = contracts.pattern_rx(word)
            if not any(rx.search(text) for text in others):
                return {"by": "word", "pattern": word}
    key, tol, _same = _series(db, last)
    if not key:
        return {"by": "none"}
    # Auf halbem Weg zum nächsten fremden Betrag ist Schluss, sonst verschwimmen zwei Verträge beim selben Anbieter.
    near = min((abs(t["amount_cents"] - last["amount_cents"]) for t in _group(db, last) if t["id"] not in ids), default=None)
    if near == 0:
        return {"by": "none"}
    return {"by": "amount", "series_key": key, "tol_cents": tol if near is None else min(tol, (near - 1) // 2)}


def _pick(view, tx_id: int, tx_ids) -> tuple[dict, list[dict], list[dict]]:
    """Die Buchung, alle ähnlichen und die davon angehakten; ohne Angabe schlägt Kassensturz welche vor."""
    tx = _tx(view, tx_id)
    if tx["is_transfer"]:
        raise LinkError(400, "Eine Umbuchung gehört zu keinem Vertrag.")
    if not tx["amount_cents"]:
        raise LinkError(400, "Eine Buchung ohne Betrag ergibt keinen Vertrag.")
    same = _series(view, tx)[2] or [tx]
    if tx_ids is None:
        links = contracts.Links(view)
        taken = {t["id"] for t in same if links.target(t) or (t["contract_key"] or "").startswith("manual:")}
        free = [t for t in same if t["id"] == tx_id or t["id"] not in taken]
        ids = _belongs(tx, free)
    else:
        if not isinstance(tx_ids, list) or any(isinstance(i, bool) or not isinstance(i, int) for i in tx_ids):
            raise LinkError(400, "Die Auswahl der Buchungen ist ungültig.")
        ids = set(tx_ids)
        if tx_id not in ids or ids - {t["id"] for t in same}:
            raise LinkError(400, "Zum Vertrag gehören nur diese und ähnliche Buchungen.")
    return tx, same, [t for t in same if t["id"] in ids]


def parse_ids(text: str | None) -> list[int] | None:
    """Kommagetrennte Kennungen aus der Adresse; leer heißt, Kassensturz schlägt selbst vor."""
    if not text:
        return None
    try:
        return [int(part) for part in text.split(",")]
    except ValueError:
        raise LinkError(400, "Die Auswahl der Buchungen ist ungültig.") from None


def draft(db: Database, tx_id: int, view=None, tx_ids: list[int] | None = None) -> dict:
    """Der Vorschlag für einen neuen Vertrag aus dieser Buchung. ``tx_ids`` sind die angehakten Buchungen."""
    view = view or db
    tx, same, picked = _pick(view, tx_id, tx_ids)
    last, ids = _latest(picked), {t["id"] for t in picked}
    interval = _rhythm(picked)
    dates = sorted({date.fromisoformat(t["booking_date"]) for t in picked})
    due = contracts.next_after(dates[-1], interval, tx["amount_cents"] > 0 and contracts.paid_at_month_end(dates)).isoformat()
    categories = Counter(t["category_id"] for t in picked if t["category_id"])
    names = {c["key"]: c["name"] for c in view.query("SELECT key, name FROM contracts")}
    accounts = {a["id"]: a["name"] for a in view.query("SELECT id, name FROM accounts")}
    future = _future(db, picked)
    return {
        "name": contracts._pretty(last["counterparty"] or last["purpose"] or ""),
        "amount_cents": last["amount_cents"],
        "interval": interval,
        "intervals": [i[0] for i in contracts.INTERVALS],
        "next_due": due,
        "account_id": contracts._usual_account(picked),
        "category_id": categories.most_common(1)[0][0] if categories else None,
        "ended": not contracts.still_paid(last["booking_date"], interval, due),
        "future": {"by": future["by"], "pattern": future.get("pattern")},
        "transactions": [{"id": t["id"], "booking_date": t["booking_date"], "amount_cents": t["amount_cents"],
                          "counterparty": t["counterparty"], "purpose": t["purpose"], "account_name": accounts.get(t["account_id"]),
                          "contract_name": names.get(t["contract_key"]), "selected": t["id"] in ids}
                         for t in reversed(same)],
    }


def _yield_series(db: Database, picked: list[dict]) -> list[tuple[dict, str]]:
    """Andere Verträge geben die angehakten Buchungen her. Ihre Zuordnung richtet sich danach nach dem, was ihnen bleibt.

    Zurück kommen die Buchungen, die bei ihrem bisherigen Vertrag bleiben sollen."""
    links, ids = contracts.Links(db), {t["id"] for t in picked}
    cents = _latest(picked)["amount_cents"]
    touched = {link["id"]: link for t in picked if t["id"] not in links.by_tx and (link := links.series_for(t))}
    group = [t for t in _group(db, picked[0]) if t["id"] not in ids and t["id"] not in links.by_tx] if touched else []
    stay = []
    for link in touched.values():
        rest = [t for t in group if links.series_for(t) is link]
        stay += [(t, link["contract_key"]) for t in rest]
        near = abs(_latest(rest)["amount_cents"] - cents) if rest else 0
        if near:
            db.update("contract_links", "id", link["id"], {"amount_cents": _latest(rest)["amount_cents"],
                                                           "tol_cents": min(link["tol_cents"], (near - 1) // 2)})
        else:
            db.execute("DELETE FROM contract_links WHERE id = ?", (link["id"],))
    return stay


def create(db: Database, tx_id: int, payload: dict, view=None) -> dict:
    """Legt aus einer Buchung einen Vertrag an und ordnet die angehakten und künftigen Buchungen zu."""
    from . import mobile_write  # erst hier: mobile_write zieht die halbe Anwendung nach

    view = view or db
    needed = {"name", "amount_cents", "interval", "next_due", "tx_ids"}
    if needed - set(payload) or set(payload) - needed - {"account_id", "category_id"}:
        raise LinkError(400, "Erwartet werden Name, Betrag, Rhythmus, nächste Zahlung und die Buchungen.")
    tx, _same, picked = _pick(view, tx_id, payload["tx_ids"] or [])
    kind = "income" if tx["amount_cents"] > 0 else "expense"
    if isinstance(payload["amount_cents"], int) and payload["amount_cents"] * tx["amount_cents"] < 0:
        raise LinkError(400, "Eine Einnahme braucht einen positiven Betrag, eine Ausgabe einen negativen.")
    try:
        data = mobile_write._manual_fields(view, {k: payload[k] for k in payload if k not in ("tx_ids", "category_id")}, kind)
    except mobile_write.MobileWriteError as error:
        raise LinkError(error.status, error.message) from None
    category = payload.get("category_id")
    if category is not None and (isinstance(category, bool) or not isinstance(category, int)
                                 or not view.scalar("SELECT 1 FROM categories WHERE id = ?", (category,))):
        raise LinkError(400, "Die Kategorie gibt es nicht.")
    account = contracts._usual_account(picked)
    chosen = data.pop("account_id", None)
    key = "manual:" + uuid.uuid4().hex[:10]
    with db.tx():
        # Erst hier, damit ein Abruf dazwischen keine Buchung übersieht
        future = _future(db, picked)
        db.insert("contracts", {
            **data, "key": key, "kind": kind, "category_id": category, "account_id": account,
            "own_account_id": chosen if chosen != account else None, "status": "confirmed", "active": 1, "manual": 1,
            "auto_end": 1, "match_pattern": future.get("pattern"), "count": len(picked),
            "first_date": min(t["booking_date"] for t in picked), "last_date": _latest(picked)["booking_date"],
            "updated": now_iso(),
        })
        stay = _yield_series(db, picked)
        db.executemany("DELETE FROM contract_links WHERE tx_id = ?", [(t["id"],) for t in picked])
        if future["by"] == "amount":
            db.insert("contract_links", {"contract_key": key, "series_key": future["series_key"],
                                         "amount_cents": _latest(picked)["amount_cents"], "tol_cents": future["tol_cents"],
                                         "created": now_iso()})
        links = contracts.Links(db)
        found = {t["id"] for t in contracts.pattern_hits(db, links)[key]}
        # Was weder Nummer noch Betrag trifft, etwa der alte Preis, hängt einzeln am Vertrag.
        pinned = [(t, key) for t in picked if t["id"] not in found and links.target(t) != key]
        pinned += [(t, old) for t, old in stay if links.target(t) != old]
        for t, target in pinned:
            db.insert("contract_links", {"contract_key": target, "tx_id": t["id"], "created": now_iso()})
        db.executemany("UPDATE transactions SET contract_key = ? WHERE id = ?", [(key, t["id"]) for t in picked])
    contracts.detect(db)
    return {"contract_key": key, "name": data["name"], "count": len(picked),
            "future": {"by": future["by"], "pattern": future.get("pattern")}}


def created_note(result: dict) -> str:
    """Der neue Vertrag in Worten fürs Protokoll."""
    return f"Vertrag „{result['name']}“ angelegt, mit {result['count']} Buchung{'' if result['count'] == 1 else 'en'}"
