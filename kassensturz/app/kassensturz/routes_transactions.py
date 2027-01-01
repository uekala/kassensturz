"""HTTP-Routen: Buchungen, Belege, Aufteilungen. Aus main.py ausgelagert; main.py bindet sie ein."""
from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Body, File, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response

from . import (
    audit,
    categorize,
    charging,
    contract_links,
    mobile_read,
    mobile_write,
    papers,
    projects,
    receipt_scan,
)
from .db import get_db, now_iso
from .util import search_amount
from .web import _changed, _err

router = APIRouter()

# --- Buchungen ---------------------------------------------------------------------

@router.get("/api/transactions")
def transactions(q: str = "", account: int | None = None, category: int | None = None, month: str = "", kind: str = "",
                 contract: str = "", project: int | None = None, offset: int = 0, limit: int = 100):
    db = get_db()
    sql_where, params = _tx_filter(q, account, category, month, kind, contract, project)
    base = (f"FROM transactions t JOIN accounts a ON a.id = t.account_id LEFT JOIN categories c ON c.id = t.category_id "
            f"WHERE {sql_where}")
    total = db.one(f"SELECT COUNT(*) AS n, COALESCE(SUM(CASE WHEN t.amount_cents > 0 AND t.is_transfer = 0 THEN t.amount_cents END), 0) AS sin, "
                   f"COALESCE(SUM(CASE WHEN t.amount_cents < 0 AND t.is_transfer = 0 THEN t.amount_cents END), 0) AS sout {base}", tuple(params))
    items = db.query(
        f"SELECT t.*, a.name AS account_name, a.kind AS account_kind, c.name AS category_name, c.kind AS category_kind, "
        f"(SELECT project_id FROM project_tx WHERE tx_id = t.id) AS project_id {base} "
        f"ORDER BY t.booking_date DESC, t.id DESC LIMIT ? OFFSET ?",
        (*params, max(1, min(limit, 500)), max(0, offset)),
    )
    return _tx_page(db, items, total)


@router.get("/api/triage")
def triage(limit: int = 50):
    """Buchungen ohne richtige Kategorie, die größten zuerst, mit Vorschlag aus dem eigenen Bestand."""
    return mobile_read.triage(get_db(), limit=max(1, min(limit, 100)))


@router.post("/api/triage/accept")
def triage_accept(body: dict = Body(...)):
    """Die Vorschläge in „Zuordnen“ für die genannten Buchungen auf einmal übernehmen und merken."""
    db = get_db()
    try:
        result = mobile_write.accept_suggestions(db, db, body.get("ids"))
    except mobile_write.MobileWriteError as error:
        _err(error.status, error.message)
    if result["changed"]:
        _changed()
    return result


def _tx_filter(q: str = "", account: int | None = None, category: int | None = None, month: str = "", kind: str = "",
               contract: str = "", project: int | None = None) -> tuple[str, list]:
    """Die Bedingung der Buchungsliste; „Alle Treffer zuordnen“ nutzt dieselbe."""
    where = ["a.archived = 0"]
    params: list = []
    if q:
        like = f"%{q}%"
        params += [like, like, like]
        amount = search_amount(q.strip())
        if amount is None:
            where.append("(t.counterparty LIKE ? OR t.purpose LIKE ? OR t.note LIKE ?)")
        else:
            where.append("(t.counterparty LIKE ? OR t.purpose LIKE ? OR t.note LIKE ? OR ABS(t.amount_cents) BETWEEN ? AND ?)")
            params += list(amount)
    if account:
        where.append("t.account_id = ?")
        params.append(account)
    if category:
        where.append("(t.category_id = ? OR c.parent_id = ? OR t.id IN (SELECT tx_id FROM splits WHERE category_id = ?))")
        params += [category, category, category]
    if month:
        where.append("substr(t.booking_date, 1, 7) = ?")
        params.append(month)
    if contract:
        where.append("t.contract_key = ?")
        params.append(contract)
    if kind == "in":
        where.append("t.amount_cents > 0 AND t.is_transfer = 0")
    elif kind == "out":
        where.append("t.amount_cents < 0 AND t.is_transfer = 0")
    elif kind == "transfer":
        where.append("t.is_transfer = 1")
    elif kind == "uncat":
        where.append("c.builtin_key IN ('sonstiges', 'sonstige_einnahmen') AND t.category_locked = 0")
    if project:
        where.append("t.id IN (SELECT tx_id FROM project_tx WHERE project_id = ?)")
        params.append(project)
    return " AND ".join(where), params


def _tx_page(db, items: list[dict], total: dict) -> dict:
    if items:
        ids = [i["id"] for i in items]
        splits = db.query(f"SELECT s.*, c.name AS category_name FROM splits s LEFT JOIN categories c ON c.id = s.category_id "
                          f"WHERE s.tx_id IN ({','.join('?' * len(ids))})", tuple(ids))
        by = {}
        for sp in splits:
            by.setdefault(sp["tx_id"], []).append(sp)
        counts = {r["tx_id"]: r["n"] for r in db.query(
            f"SELECT tx_id, COUNT(*) AS n FROM receipts WHERE tx_id IN ({','.join('?' * len(ids))}) GROUP BY tx_id", tuple(ids))}
        charges = charging.for_transactions(db, ids)
        for i in items:
            i["splits"] = by.get(i["id"], [])
            i["receipt_count"] = counts.get(i["id"], 0)
            i["charging"] = charges.get(i["id"])
            i.pop("hash", None)
    return {"items": items, "total": total["n"], "sum_in": total["sin"], "sum_out": total["sout"]}


MAX_BULK_IDS = 200


@router.post("/api/transactions/bulk")
def bulk_update(body: dict = Body(...)):
    """Mehrere Buchungen auf einmal einer Kategorie oder einem Projekt zuordnen, wie in der App.

    Erwartet ``ids`` und genau eines von ``category_id`` oder ``project_id`` (null nimmt aus dem Projekt)."""
    fields = set(body) - {"ids"}
    if fields not in ({"category_id"}, {"project_id"}):
        _err(400, "Erwartet werden ids und genau eines von category_id oder project_id.")
    raw_ids = body.get("ids")
    if (not isinstance(raw_ids, list) or not raw_ids or len(raw_ids) > MAX_BULK_IDS
            or any(isinstance(i, bool) or not isinstance(i, int) or i <= 0 for i in raw_ids)):
        _err(400, f"Bitte 1 bis {MAX_BULK_IDS} Buchungen auswählen.")
    ids = list(dict.fromkeys(raw_ids))
    db = get_db()
    rows = {r["id"]: r for r in db.query(
        f"SELECT id, category_id, rule_ref FROM transactions WHERE id IN ({','.join('?' * len(ids))})", tuple(ids))}
    if len(rows) != len(ids):
        _err(404, "Buchung nicht gefunden.")
    changed = 0
    if "category_id" in body:
        cat = db.one("SELECT * FROM categories WHERE id = ?", (body["category_id"],)) if (
            isinstance(body["category_id"], int) and not isinstance(body["category_id"], bool)) else None
        if not cat:
            _err(400, "Bitte eine Kategorie wählen.")
        data = {"category_id": cat["id"], "category_locked": 1, "is_transfer": 1 if cat["kind"] == "transfer" else 0,
                "rule_ref": "manual"}
        with db.tx():
            for tx_id in ids:
                if rows[tx_id]["category_id"] == cat["id"] and rows[tx_id]["rule_ref"] == "manual":
                    continue
                db.update("transactions", "id", tx_id, data)
                changed += 1
        what = f"Kategorie „{cat['name']}“"
    else:
        project_id = body["project_id"]
        try:
            if project_id is None:
                projects.unassign(db, ids)
            else:
                projects.assign(db, project_id, ids)
        except projects.ProjectError as error:
            _err(error.status, error.message)
        changed = len(ids)
        name = db.scalar("SELECT name FROM projects WHERE id = ?", (project_id,)) if project_id else None
        what = f"Projekt „{name}“" if name else "aus dem Projekt genommen"
    if changed:
        audit.note(f"{changed} Buchungen auf einmal: {what}")
        _changed()
    else:
        audit.skip()
    return {"changed": changed}


@router.patch("/api/transactions/{tx_id}")
def update_transaction(tx_id: int, body: dict = Body(...)):
    db = get_db()
    tx = db.one("SELECT * FROM transactions WHERE id = ?", (tx_id,))
    if not tx:
        _err(404, "Buchung nicht gefunden.")
    data = {}
    if "note" in body:
        data["note"] = (body.get("note") or "").strip() or None
    if "tax_kind" in body:
        try:
            data["tax_kind"] = papers.clean_tax_kind(body.get("tax_kind"))
        except papers.PaperError as exc:
            _err(400, str(exc))
    if "warranty_until" in body:
        try:
            data["warranty_until"] = papers.clean_warranty(body.get("warranty_until"))
        except papers.PaperError as exc:
            _err(400, str(exc))
    changed = 0
    if body.get("category_id"):
        cat = db.one("SELECT * FROM categories WHERE id = ?", (body["category_id"],))
        if not cat:
            _err(400, "Kategorie unbekannt.")
        data.update({"category_id": cat["id"], "category_locked": 1, "is_transfer": 1 if cat["kind"] == "transfer" else 0,
                     "rule_ref": "manual"})
        rule = body.get("rule")
        if rule and (rule.get("pattern") or "").strip():
            db.insert("rules", {"pattern": rule["pattern"].strip(), "field": rule.get("field") or "any", "sign": rule.get("sign") or "any",
                                "category_id": cat["id"], "mark_transfer": 1 if cat["kind"] == "transfer" else 0, "priority": 100,
                                "enabled": 1, "created": now_iso()})
    learned = None
    if "category_id" in data and not body.get("rule") and body.get("learn", True):
        learned = categorize.learn(db, tx, data["category_id"])
    project_before = db.scalar("SELECT project_id FROM project_tx WHERE tx_id = ?", (tx_id,))
    if "project_id" in body:
        try:
            projects.set_for(db, tx_id, body.get("project_id"))
        except projects.ProjectError as error:
            _err(error.status, error.message)
    db.update("transactions", "id", tx_id, data)
    _note_tx_change(db, tx, data, project_before, body)
    if body.get("rule") or learned:
        changed = categorize.recategorize(db)
    _changed()
    return {"ok": True, "recategorized": changed, "learned": bool(learned)}


@router.put("/api/transactions/{tx_id}/payee-category")
def set_payee_category(tx_id: int, body: dict = Body(...)):
    """Eine Kategorie für alle Buchungen dieser Gegenstelle setzen, auch künftige."""
    db = get_db()
    try:
        result = mobile_write.assign_payee(db, db, tx_id, body)
    except mobile_write.MobileWriteError as error:
        _err(error.status, error.message)
    _note_tx(db, tx_id, mobile_write.payee_note(result))
    _changed()
    return result


@router.get("/api/transactions/{tx_id}/receipts")
def receipts(tx_id: int):
    return {"items": papers.list_receipts(get_db(), tx_id), "max": papers.MAX_RECEIPTS_PER_TX}


@router.post("/api/transactions/{tx_id}/receipts")
async def add_receipt(tx_id: int, file: UploadFile = File(...)):
    # Nicht erst die ganze fremde Datei in den Speicher lesen und dann ablehnen.
    data = await file.read(papers.MAX_RECEIPT_BYTES + 1)
    try:
        return papers.add_receipt(get_db(), tx_id, file.filename, data)
    except papers.PaperError as exc:
        _err(404 if "nicht gefunden" in str(exc) else 400, str(exc))


# Konten, auf die man eine Barzahlung von Hand buchen kann: ohne Bankabruf und keine Wertkonten.
_NO_RECEIPT_KINDS = ("depot", "festgeld", "vl", "immobilie", "fahrzeug", "kredit")


def _manual_accounts(db) -> list[dict]:
    rows = db.query("SELECT id, name, kind, connection_id, eb_session_id, archived FROM accounts WHERE archived = 0 "
                    f"AND kind NOT IN ({','.join('?' * len(_NO_RECEIPT_KINDS))}) ORDER BY kind = 'bargeld' DESC, name",
                    _NO_RECEIPT_KINDS)
    return [{"id": r["id"], "name": r["name"], "kind": r["kind"]} for r in rows
            if mobile_write.account_accepts_manual_entries(r)]


@router.post("/api/receipts/scan")
async def scan_receipt(file: UploadFile = File(...)):
    """Einen Kassenbon lesen wie in der App: Betrag, Datum, Geschäft und passende Buchungen. Gespeichert wird nichts."""
    data = await file.read(papers.MAX_RECEIPT_BYTES + 1)
    try:
        # Die Texterkennung dauert ein paar Sekunden; sie läuft neben der Ereignisschleife.
        text = await run_in_threadpool(receipt_scan.read_text, data)
    except receipt_scan.ScanError as exc:
        _err(exc.status, exc.message)
    db = get_db()
    found = receipt_scan.result(db, text)
    ids = found.pop("match_ids")
    rows = {r["id"]: r for r in db.query(
        "SELECT t.id, t.booking_date, t.amount_cents, t.counterparty, t.purpose, a.name AS account_name "
        f"FROM transactions t JOIN accounts a ON a.id = t.account_id WHERE t.id IN ({','.join('?' * len(ids))})",
        tuple(ids))} if ids else {}
    found["matches"] = [rows[i] for i in ids if i in rows]
    found["accounts"] = _manual_accounts(db)
    return found


@router.post("/api/transactions")
def create_transaction(body: dict = Body(...)):
    """Eine Buchung von Hand anlegen, etwa eine Barzahlung zu einem Kassenbon. Nur auf Konten ohne Bankabruf."""
    payload = {k: body.get(k) for k in ("account_id", "booking_date", "amount_cents", "counterparty", "purpose",
                                        "category_id") if body.get(k) is not None}
    payload["client_request_id"] = "web-" + uuid.uuid4().hex
    try:
        tx, _created = mobile_write.create_transaction(get_db(), payload)
    except mobile_write.MobileWriteError as exc:
        _err(exc.status, exc.message)
    row = get_db().one("SELECT * FROM transactions WHERE id = ?", (tx["id"],))
    audit.note(f"Buchung angelegt: {audit.tx_label(row)}", row["account_id"])
    _changed()
    return {"id": tx["id"]}


@router.get("/api/receipts/{receipt_id}")
def receipt(receipt_id: int):
    found = papers.receipt_file(get_db(), receipt_id)
    if not found:
        _err(404, "Beleg nicht gefunden.")
    row, path = found
    # Der Typ stammt aus dem Inhalt; der Browser soll ihn nicht selbst raten.
    return FileResponse(path, media_type=row["mime"], filename=row["filename"], content_disposition_type="inline",
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.delete("/api/receipts/{receipt_id}")
def delete_receipt(receipt_id: int):
    if not papers.delete_receipt(get_db(), receipt_id):
        _err(404, "Beleg nicht gefunden.")
    return {"ok": True}


@router.get("/api/warranties")
def warranties():
    return papers.warranties(get_db())


@router.get("/api/tax")
def tax(year: int | None = None):
    db = get_db()
    out = papers.tax_year(db, year if year and 1990 <= year <= 2200 else papers.default_year(db))
    out["kinds"] = [{"key": k, "label": v} for k, v in papers.TAX_KINDS.items()]
    return out


@router.get("/api/tax.csv")
def tax_csv(year: int):
    if not 1990 <= year <= 2200:
        _err(400, "Jahr ungültig.")
    return Response(papers.tax_csv(get_db(), year), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="kassensturz-steuer-{year}.csv"', "Cache-Control": "no-store"})


@router.post("/api/transactions/{tx_id}/reset")
def reset_transaction(tx_id: int):
    db = get_db()
    db.update("transactions", "id", tx_id, {"category_locked": 0})
    categorize.recategorize(db, [tx_id])
    _note_tx(db, tx_id, "wieder automatisch zugeordnet")
    _changed()
    return {"ok": True}


@router.put("/api/transactions/{tx_id}/splits")
def set_splits(tx_id: int, body: dict = Body(...)):
    db = get_db()
    tx = db.one("SELECT * FROM transactions WHERE id = ?", (tx_id,))
    if not tx:
        _err(404, "Buchung nicht gefunden.")
    parts = body.get("splits") or []
    total = sum(int(p.get("amount_cents") or 0) for p in parts)
    if parts and (abs(total) > abs(tx["amount_cents"]) or any((int(p.get("amount_cents") or 0) * tx["amount_cents"]) <= 0 for p in parts)):
        _err(400, "Die Teilbeträge müssen das gleiche Vorzeichen haben und dürfen zusammen nicht größer als die Buchung sein.")
    with db.tx():
        db.execute("DELETE FROM splits WHERE tx_id = ?", (tx_id,))
        for p in parts:
            db.insert("splits", {"tx_id": tx_id, "amount_cents": int(p["amount_cents"]), "category_id": p.get("category_id"),
                                 "note": (p.get("note") or "").strip() or None})
    audit.note(f"{audit.tx_label(tx)}: " + (f"aufgeteilt in {len(parts)} Teile" if parts else "Aufteilung entfernt"),
               tx["account_id"])
    _changed()
    return {"ok": True}


@router.get("/api/transactions/{tx_id}/contract")
def transaction_contract(tx_id: int):
    """Der Vertrag einer Buchung und die Verträge, denen sie zugeordnet werden kann."""
    try:
        return contract_links.info(get_db(), tx_id)
    except contract_links.LinkError as error:
        _err(error.status, error.message)


@router.put("/api/transactions/{tx_id}/contract")
def set_transaction_contract(tx_id: int, body: dict = Body(...)):
    """Eine Buchung oder ihre ganze Reihe (``series``) einem Vertrag zuordnen; null überlässt sie der Erkennung."""
    key, series = body.get("contract_key"), body.get("series", False)
    if "contract_key" not in body or not isinstance(key, (str, type(None))) or not isinstance(series, bool):
        _err(400, "Erwartet werden contract_key und series.")
    db = get_db()
    try:
        result = contract_links.assign(db, tx_id, key or None, series)
    except contract_links.LinkError as error:
        _err(error.status, error.message)
    _note_tx(db, tx_id, contract_links.describe(db, result, key or None))
    _changed()
    return result


@router.get("/api/transactions/{tx_id}/suggest-rule")
def suggest_rule(tx_id: int):
    db = get_db()
    tx = db.one("SELECT * FROM transactions WHERE id = ?", (tx_id,))
    if not tx:
        _err(404, "Buchung nicht gefunden.")
    pattern = categorize.suggest_pattern(tx)
    count = 0
    if pattern:
        rx = categorize._compile(pattern)
        from .util import norm
        for r in db.query("SELECT counterparty, purpose FROM transactions"):
            if rx.search(norm(r["counterparty"])) or rx.search(norm(r["purpose"])):
                count += 1
    return {"pattern": pattern, "matches": count, "sign": "in" if tx["amount_cents"] > 0 else "out"}


def _note_tx_change(db, tx: dict, data: dict, project_before, body: dict) -> None:
    """Was sich an einer Buchung geändert hat, als ein Satz fürs Protokoll."""
    parts = []
    if "category_id" in data:
        name = db.scalar("SELECT name FROM categories WHERE id = ?", (data["category_id"],))
        rule = (body.get("rule") or {}).get("pattern") if isinstance(body.get("rule"), dict) else None
        parts.append(f"Kategorie „{name}“" + (f", auch künftig bei „{rule.strip()[:40]}“" if rule and rule.strip() else ""))
    if "note" in data and data["note"] != tx["note"]:
        parts.append("Notiz geändert" if data["note"] else "Notiz gelöscht")
    if "tax_kind" in data and data["tax_kind"] != tx["tax_kind"]:
        parts.append("für die Steuer markiert" if data["tax_kind"] else "Steuer-Markierung entfernt")
    if "warranty_until" in data and data["warranty_until"] != tx["warranty_until"]:
        parts.append(f"Garantie bis {date.fromisoformat(data['warranty_until']).strftime('%d.%m.%Y')}"
                     if data["warranty_until"] else "Garantie entfernt")
    if "project_id" in body and body.get("project_id") != project_before:
        name = db.scalar("SELECT name FROM projects WHERE id = ?", (body.get("project_id"),)) if body.get("project_id") else None
        parts.append(f"Projekt „{name}“" if name else "aus dem Projekt genommen")
    if parts:
        audit.note(f"{audit.tx_label(tx)}: {', '.join(parts)}", tx["account_id"])
    else:
        audit.skip()


def _note_tx(db, tx_id: int, what: str) -> None:
    tx = db.one("SELECT * FROM transactions WHERE id = ?", (tx_id,))
    if tx:
        audit.note(f"{audit.tx_label(tx)}: {what}", tx["account_id"])


@router.get("/api/transactions/{tx_id}/contract/draft")
def transaction_contract_draft(tx_id: int, tx_ids: str = ""):
    """Vorschlag für einen neuen Vertrag aus dieser Buchung, auf Wunsch nur aus den angehakten Buchungen."""
    try:
        return contract_links.draft(get_db(), tx_id, tx_ids=contract_links.parse_ids(tx_ids))
    except contract_links.LinkError as error:
        _err(error.status, error.message)


@router.post("/api/transactions/{tx_id}/contract")
def create_transaction_contract(tx_id: int, body: dict = Body(...)):
    """Aus einer Buchung einen Vertrag anlegen, samt den angehakten und künftigen Buchungen."""
    db = get_db()
    try:
        result = contract_links.create(db, tx_id, body)
    except contract_links.LinkError as error:
        _err(error.status, error.message)
    _note_tx(db, tx_id, contract_links.created_note(result))
    _changed()
    return result
