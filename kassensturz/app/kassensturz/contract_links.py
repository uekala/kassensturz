"""Buchungen von Hand einem Vertrag zuordnen, auch wenn sie von einem anderen Konto kommen.

Die Erkennung erkennt eine Reihe am Mandat oder am Namen des Empfängers. Wechselt das Konto, gibt es oft ein neues
Mandat, und der Anbieter bucht unter anderem Namen ab: Aus einem Vertrag werden zwei, oder die einzelne Zahlung steht
ganz ohne Vertrag da. Hier sagt der Nutzer, was zusammengehört; ``contracts.detect`` hält sich daran.

Zugeordnet wird entweder nur diese eine Buchung oder die ganze Reihe: alle Buchungen desselben Empfängers oder Mandats
mit ähnlichem Betrag, auch künftige.
"""
from __future__ import annotations

from . import contracts
from .db import Database, now_iso

# Bucht ein Empfänger ganz verschiedene Beträge ab (PayPal, Amazon), gehört nur fast derselbe Betrag zur Reihe.
MIXED_SPREAD = 0.04

_TX = ("SELECT id, account_id, booking_date, amount_cents, counterparty, purpose, creditor_id, mandate_ref, contract_key, "
       "is_transfer FROM transactions")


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


def _series(db, tx: dict) -> tuple[str | None, int, list[dict]]:
    """Schlüssel der Reihe, erlaubte Abweichung beim Betrag und alle Buchungen der Reihe samt dieser."""
    key = contracts._group_key(tx)
    if not key:
        return None, 0, []
    same = [t for t in db.query(f"{_TX} WHERE is_transfer = 0 AND amount_cents * ? > 0 ORDER BY booking_date, id",
                                (1 if tx["amount_cents"] > 0 else -1,)) if contracts._group_key(t) == key]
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
