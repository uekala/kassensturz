"""Regelmäßige Umbuchungen zwischen eigenen Konten für die Prognose: von Hand, bestätigt oder ausgeschlossen.

Kassensturz erkennt regelmäßige Überträge selbst (``analytics.standing_transfers``). Das reicht nicht immer:
Ein neuer Dauerauftrag hat noch keine zwei Monate, ein Betrag schwankt zu stark, oder eine Reihe ist gar keine.
Darum gibt es hier Regeln:

- ``active``: Die Umbuchung zählt in der Prognose so, wie sie hier steht (Quelle, Ziel, Betrag, Tag, Rhythmus,
  Beginn, Ende). Für dasselbe Paar aus Quelle und Ziel zählt die Erkennung dann nicht mehr; so zählt nichts doppelt.
  Eine bestätigte Erkennung ist eine solche Regel mit ``detected_key``.
- ``excluded``: Die erkannte Reihe mit diesem ``detected_key`` zählt nicht.
"""
from __future__ import annotations

import calendar
from datetime import date

from .db import Database, now_iso
from .util import add_months, euro

MAX_CENTS = 100_000_000
# Rhythmus in Monaten: monatlich, vierteljährlich, halbjährlich, jährlich
MONTHS = (1, 3, 6, 12)
STATUSES = ("active", "excluded")


class TransferError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def rules(db: Database, status: str | None = None) -> list[dict]:
    sql = "SELECT * FROM transfer_rules" + (" WHERE status = ?" if status else "") + " ORDER BY id"
    return db.query(sql, (status,) if status else ())


def occurrences(rule: dict, start: date, end: date) -> list[date]:
    """Termine einer Regel zwischen start und end (inklusive)."""
    first = date.fromisoformat(rule["start_on"])
    last = date.fromisoformat(rule["end_on"]) if rule.get("end_on") else None
    out = []
    cursor = date(first.year, first.month, 1)
    step = int(rule.get("months") or 1)
    while cursor <= end:
        due = date(cursor.year, cursor.month, min(int(rule["day"]), calendar.monthrange(cursor.year, cursor.month)[1]))
        if due >= first and (last is None or due <= last) and start <= due <= end:
            out.append(due)
        if last is not None and cursor > last:
            break
        cursor = add_months(cursor, step)
    return out


def apply(db: Database, detected: list[dict], account_ids: list[int], start: date, end: date) -> list[dict]:
    """Erkannte Überträge der Prognose mit den Regeln zusammenführen.

    Wie bei ``standing_transfers`` zählen Umbuchungen aus ``account_ids`` hinaus (negativ, mit ``target_id``),
    dazu von Hand angelegte Umbuchungen von außen herein (positiv, mit ``source_id``)."""
    try:
        all_rules = rules(db)
    except Exception:  # ältere Datenbank ohne Tabelle: nur die Erkennung
        return detected
    if not all_rules:
        return detected
    excluded = {r["detected_key"] for r in all_rules if r["status"] == "excluded" and r["detected_key"]}
    active = [r for r in all_rules if r["status"] == "active"]
    pairs = {(r["source_id"], r["target_id"]) for r in active}
    out = [t for t in detected if t["key"] not in excluded and (t["account_id"], t.get("target_id")) not in pairs]
    ids = set(account_ids)
    names = {a["id"]: a["name"] for a in db.query("SELECT id, name FROM accounts")}
    for r in active:
        inside, outside = r["source_id"] in ids, r["target_id"] in ids
        if inside == outside:
            continue
        for due in occurrences(r, start, end):
            if inside:
                out.append({"key": f"rule:{r['id']}", "rule": r["id"], "name": f"Übertrag an {names.get(r['target_id'], '?')}",
                            "amount_cents": -int(r["cents"]), "kind": "transfer", "account_id": r["source_id"],
                            "target_id": r["target_id"], "interval": _interval(r), "day": r["day"],
                            "detected_key": r["detected_key"], "date": due.isoformat(), "overdue": False})
            else:
                out.append({"key": f"rule:{r['id']}", "rule": r["id"], "name": f"Übertrag von {names.get(r['source_id'], '?')}",
                            "amount_cents": int(r["cents"]), "kind": "transfer", "account_id": r["target_id"],
                            "source_id": r["source_id"], "interval": _interval(r), "day": r["day"],
                            "detected_key": r["detected_key"], "date": due.isoformat(), "overdue": False})
    out.sort(key=lambda x: (x["date"], x["amount_cents"]))
    return out


def _interval(rule: dict) -> str:
    return {1: "monatlich", 3: "vierteljährlich", 6: "halbjährlich", 12: "jährlich"}.get(int(rule.get("months") or 1), "monatlich")


def _visible(db: Database, account_id) -> dict | None:
    if isinstance(account_id, bool) or not isinstance(account_id, int):
        return None
    return db.one("SELECT id, name, kind FROM accounts WHERE id = ? AND archived = 0", (account_id,))


def clean(db: Database, payload: dict, existing: dict | None = None) -> dict:
    """Prüft eine Regel. ``db`` ist die Sicht der Person: Beide Konten muss sie sehen."""
    data = {**(existing or {}), **{k: v for k, v in payload.items() if k in
                                    ("source_id", "target_id", "cents", "day", "months", "start_on", "end_on", "note")}}
    source, target = _visible(db, data.get("source_id")), _visible(db, data.get("target_id"))
    if not source or not target:
        raise TransferError(404, "Konto nicht gefunden.")
    if source["id"] == target["id"]:
        raise TransferError(400, "Quelle und Ziel müssen verschiedene Konten sein.")
    cents = data.get("cents")
    if isinstance(cents, bool) or not isinstance(cents, int) or not 0 < cents <= MAX_CENTS:
        raise TransferError(400, "Der Betrag ist ungültig.")
    day = data.get("day", 1)
    if isinstance(day, bool) or not isinstance(day, int) or not 1 <= day <= 31:
        raise TransferError(400, "Der Tag muss zwischen 1 und 31 liegen.")
    months = data.get("months", 1)
    if months not in MONTHS or isinstance(months, bool):
        raise TransferError(400, "Der Rhythmus ist ungültig.")
    try:
        start = date.fromisoformat(data.get("start_on") or date.today().isoformat())
        end = date.fromisoformat(data["end_on"]) if data.get("end_on") else None
    except (TypeError, ValueError):
        raise TransferError(400, "Das Datum ist ungültig.") from None
    if end and end < start:
        raise TransferError(400, "Das Ende liegt vor dem Beginn.")
    note = data.get("note")
    return {"source_id": source["id"], "target_id": target["id"], "cents": cents, "day": day, "months": months,
            "start_on": start.isoformat(), "end_on": end.isoformat() if end else None,
            "note": " ".join(str(note).split())[:120] if note else None}


def create(db: Database, view: Database, payload: dict) -> dict:
    data = clean(view, payload)
    key = payload.get("detected_key")
    if key is not None and (not isinstance(key, str) or not key.startswith("transfer:")):
        raise TransferError(400, "Die erkannte Umbuchung ist ungültig.")
    rid = db.insert("transfer_rules", {**data, "status": "active", "detected_key": key, "created": now_iso()})
    return get(db, rid)


def update(db: Database, view: Database, rule_id: int, payload: dict) -> dict:
    row = db.one("SELECT * FROM transfer_rules WHERE id = ? AND status = 'active'", (rule_id,))
    if not row or not _visible(view, row["source_id"]) or not _visible(view, row["target_id"]):
        raise TransferError(404, "Umbuchung nicht gefunden.")
    db.update("transfer_rules", "id", rule_id, clean(view, payload, row))
    return get(db, rule_id)


def exclude(db: Database, view: Database, payload: dict) -> dict:
    """Eine erkannte Reihe aus der Prognose nehmen."""
    key = payload.get("detected_key")
    if not isinstance(key, str) or not key.startswith("transfer:"):
        raise TransferError(400, "Die erkannte Umbuchung ist ungültig.")
    parts = key.split(":")
    try:
        source, target = int(parts[1]), int(parts[2])
    except (IndexError, ValueError):
        raise TransferError(400, "Die erkannte Umbuchung ist ungültig.") from None
    if not _visible(view, source) or not _visible(view, target):
        raise TransferError(404, "Konto nicht gefunden.")
    old = db.one("SELECT id FROM transfer_rules WHERE status = 'excluded' AND detected_key = ?", (key,))
    if old:
        return get(db, old["id"])
    rid = db.insert("transfer_rules", {"source_id": source, "target_id": target, "cents": 0, "day": 1, "months": 1,
                                       "start_on": date.today().isoformat(), "status": "excluded", "detected_key": key,
                                       "created": now_iso()})
    return get(db, rid)


def delete(db: Database, view: Database, rule_id: int) -> dict:
    row = db.one("SELECT * FROM transfer_rules WHERE id = ?", (rule_id,))
    if not row or not _visible(view, row["source_id"]) or not _visible(view, row["target_id"]):
        raise TransferError(404, "Umbuchung nicht gefunden.")
    db.execute("DELETE FROM transfer_rules WHERE id = ?", (rule_id,))
    return row


def get(db: Database, rule_id: int) -> dict:
    row = db.one("SELECT * FROM transfer_rules WHERE id = ?", (rule_id,))
    names = {a["id"]: a["name"] for a in db.query("SELECT id, name FROM accounts")}
    return _dto(row, names)


def _dto(row: dict, names: dict) -> dict:
    return {"id": row["id"], "status": row["status"], "source_id": row["source_id"], "target_id": row["target_id"],
            "source": names.get(row["source_id"]), "target": names.get(row["target_id"]), "cents": row["cents"],
            "day": row["day"], "months": row["months"], "interval": _interval(row), "start_on": row["start_on"],
            "end_on": row["end_on"], "detected_key": row["detected_key"], "note": row["note"]}


def overview(view: Database, today: date | None = None) -> dict:
    """Was die Person sieht: Regeln und erkannte Reihen, jede mit ihrem Stand."""
    from datetime import timedelta

    from . import analytics, ledger

    today = today or date.today()
    visible = {a["id"]: a for a in ledger.accounts_with_balance(view)}
    names = {i: a["name"] for i, a in visible.items()}
    all_rules = [r for r in rules(view.parent if hasattr(view, "parent") else view)
                 if r["source_id"] in visible and r["target_id"] in visible]
    excluded = {r["detected_key"]: r["id"] for r in all_rules if r["status"] == "excluded"}
    confirmed = {r["detected_key"]: r["id"] for r in all_rules if r["status"] == "active" and r["detected_key"]}
    pairs = {(r["source_id"], r["target_id"]): r["id"] for r in all_rules if r["status"] == "active"}
    detected, seen = [], set()
    end = today + timedelta(days=62)
    for source in [i for i, a in visible.items() if a.get("in_forecast")]:
        for t in analytics.standing_transfers(view, [source], today + timedelta(days=1), end, today, raw=True):
            if t["key"] in seen or t.get("target_id") not in visible:
                continue
            seen.add(t["key"])
            state = ("excluded" if t["key"] in excluded else "confirmed" if t["key"] in confirmed
                     else "replaced" if (source, t["target_id"]) in pairs else "counted")
            detected.append({"key": t["key"], "source_id": source, "target_id": t["target_id"], "source": names[source],
                             "target": names[t["target_id"]], "cents": -int(t["amount_cents"]), "day": int(t["date"][8:10]),
                             "next": t["date"], "state": state, "rule_id": excluded.get(t["key"]) or confirmed.get(t["key"])})
    return {"rules": [_dto(r, names) for r in all_rules if r["status"] == "active"],
            "detected": detected,
            "text": "Regelmäßige Umbuchungen zwischen deinen Konten zählen in der Prognose je Konto. Eine selbst "
                    "angelegte oder bestätigte ersetzt die Erkennung für dasselbe Paar aus Quelle und Ziel."}


def describe(rule: dict) -> str:
    return f"{rule['source']} an {rule['target']}, {euro(rule['cents'])} {rule['interval']} am {rule['day']}."
