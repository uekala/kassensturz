"""Übersicht, Umsätze und Projekte in der App wie im Web (Schritt 2 der Angleichung).

Alltagsausgaben aufschlüsseln und Empfänger herausnehmen, den Hinweis zu einer Kreditkarte in Raten erledigen,
geplante Ausgaben ändern, Buchungen wieder automatisch zuordnen, eine Regel aus einer Buchung vorschlagen,
Projekte löschen und alle Treffer einer Suche einem Projekt zuordnen, Ladevorgänge einer Buchung zuordnen.

Alles liest und schreibt nur, was die Person des Geräts sieht; ein Kinderhandy ändert nichts.
"""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import Response

from . import (
    analytics,
    audit,
    categorize,
    charging,
    household,
    mobile_read,
    mobile_write,
    planned,
    projects,
    services,
)
from .db import get_db
from .mobile_api import (
    _error,
    _json_object,
    _not_found,
    _plan_error,
    _transaction_id,
    _view,
    _visible_open,
)
from .mobile_settings import _adult

router = APIRouter()

MAX_NAME = 200


# --- Alltagsausgaben -----------------------------------------------------------

@router.get("/api/v1/forecast/everyday")
def everyday(request: Request):
    """Woraus sich die Alltagsrate der Prognose zusammensetzt, mit Empfängern und Herausgenommenen."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    return analytics.everyday_breakdown(_view(device))


@router.post("/api/v1/forecast/everyday/payee")
async def everyday_payee(request: Request):
    """Einen Empfänger aus dem Alltag nehmen ({"name", "excluded": true}) oder wieder mitzählen."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if (payload is None or set(payload) != {"name", "excluded"} or not isinstance(payload["excluded"], bool)
            or not isinstance(payload["name"], str) or not payload["name"].strip() or len(payload["name"]) > MAX_NAME):
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    name = " ".join(payload["name"].split())
    view = _view(device)
    # Nur Empfänger, die das Handy sieht, oder solche, die schon herausgenommen sind.
    known = view.scalar("SELECT 1 FROM transactions WHERE counterparty = ? LIMIT 1", (name,)) or any(
        i.get("name") == name for i in analytics.excluded_payees(get_db()))
    if not known or not analytics.set_payee_excluded(get_db(), name, payload["excluded"]):
        return _not_found("Empfänger")
    audit.subject(name[:60])
    services.schedule_refresh()
    return analytics.everyday_breakdown(view)


@router.post("/api/v1/forecast/everyday/fixed")
async def everyday_fixed(request: Request):
    """Alltag im Monat selbst festlegen ({"cents": 100000}) oder mit {"cents": null} zurück zur Automatik."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None or set(payload) != {"cents"} or not analytics.set_everyday_fixed(get_db(), payload["cents"]):
        return _error(400, "invalid_request", "Ungültiger Betrag.")
    services.schedule_refresh()
    return analytics.everyday_breakdown(_view(device))


# --- Hinweise ------------------------------------------------------------------

@router.post("/api/v1/hints/dismiss")
async def dismiss_hint(request: Request):
    """„So lassen“ beim Hinweis zu einer Kreditkarte, die in Raten abbezahlt wird."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    key = payload.get("key") if payload else None
    if not isinstance(key, str) or not key.startswith("card-debt:") or not key[10:].isdigit():
        return _error(400, "invalid_request", "Diesen Hinweis gibt es nicht.")
    if not household.sees_account(get_db(), device.person_id, int(key[10:])):
        return _not_found("Hinweis")
    services.dismiss_hint(get_db(), key)
    services.schedule_refresh()
    return {"ok": True}


# --- Geplante Ausgaben ändern --------------------------------------------------

@router.patch("/api/v1/planned/{item_id}")
async def change_planned(item_id: str, request: Request):
    """Betrag, Tag, Konto, Bezeichnung oder Notiz einer offenen geplanten Ausgabe ändern."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if not payload or set(payload) - {"label", "cents", "due_date", "account_id", "note"}:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    item = _visible_open(device, "planned", item_id)
    if item is None:
        return _not_found("Geplante Ausgabe")
    if "account_id" in payload and not (isinstance(payload["account_id"], int)
                                        and household.sees_account(get_db(), device.person_id, payload["account_id"])):
        return _not_found("Konto")
    try:
        changed = planned.change(get_db(), item["id"], payload)
    except planned.PlannedError as error:
        return _plan_error(error)
    audit.subject(changed.get("label"), changed.get("account_id"))
    services.schedule_refresh()
    return {"planned": mobile_read.plans(_view(device))["planned"]}


# --- Buchungen -----------------------------------------------------------------

def _visible_tx(device, tx_id: str) -> int | None:
    parsed = _transaction_id(tx_id)
    if parsed is None or not household.sees_transaction(get_db(), device.person_id, parsed):
        return None
    return parsed


@router.post("/api/v1/transactions/{tx_id}/reset")
def reset_category(tx_id: str, request: Request):
    """Die von Hand gewählte Kategorie lösen: Kassensturz ordnet die Buchung wieder selbst zu."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    parsed = _visible_tx(device, tx_id)
    if parsed is None:
        return _not_found("Buchung")
    db = get_db()
    db.update("transactions", "id", parsed, {"category_locked": 0})
    categorize.recategorize(db, [parsed])
    tx = db.one("SELECT * FROM transactions WHERE id = ?", (parsed,))
    audit.note(f"{audit.tx_label(tx)}: wieder automatisch zugeordnet", tx["account_id"])
    services.schedule_refresh()
    row = db.one("SELECT t.category_id, c.name FROM transactions t LEFT JOIN categories c ON c.id = t.category_id "
                 "WHERE t.id = ?", (parsed,))
    return {"ok": True, "category_id": row["category_id"], "category": row["name"]}


@router.put("/api/v1/transactions/{tx_id}/payee-category")
async def set_payee_category(tx_id: str, request: Request):
    """Eine Kategorie für alle sichtbaren Buchungen dieser Gegenstelle setzen, auch künftige."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    parsed = _visible_tx(device, tx_id)
    if parsed is None:
        return _not_found("Buchung")
    db = get_db()
    try:
        result = mobile_write.assign_payee(db, _view(device), parsed, payload)
    except mobile_write.MobileWriteError as error:
        return _error(error.status, error.code, error.message)
    tx = db.one("SELECT * FROM transactions WHERE id = ?", (parsed,))
    audit.note(f"{audit.tx_label(tx)}: {mobile_write.payee_note(result)}", tx["account_id"])
    services.schedule_refresh()
    return result


@router.get("/api/v1/transactions/{tx_id}/suggest-rule")
def suggest_rule(tx_id: str, request: Request):
    """Ein Suchbegriff für eine Regel aus dieser Buchung und wie viele sichtbare Buchungen er träfe."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    parsed = _visible_tx(device, tx_id)
    if parsed is None:
        return _not_found("Buchung")
    view = _view(device)
    tx = view.one("SELECT * FROM transactions WHERE id = ?", (parsed,))
    pattern = categorize.suggest_pattern(tx)
    count = 0
    if pattern:
        from .util import norm

        rx = categorize._compile(pattern)
        count = sum(1 for r in view.query("SELECT counterparty, purpose FROM transactions")
                    if rx.search(norm(r["counterparty"])) or rx.search(norm(r["purpose"])))
    return {"pattern": pattern, "matches": count, "sign": "in" if tx["amount_cents"] > 0 else "out"}


# --- Projekte ------------------------------------------------------------------

def _project(project_id: str) -> int | None:
    parsed = _transaction_id(project_id)
    if parsed is None or not get_db().scalar("SELECT 1 FROM projects WHERE id = ?", (parsed,)):
        return None
    return parsed


@router.delete("/api/v1/projects/{project_id}")
def delete_project(project_id: str, request: Request):
    """Ein Projekt löschen; seine Buchungen bleiben, nur ohne Projekt."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    parsed = _project(project_id)
    if parsed is None:
        return _not_found("Projekt")
    db = get_db()
    audit.subject(db.scalar("SELECT name FROM projects WHERE id = ?", (parsed,)))
    try:
        projects.delete(db, parsed)
    except projects.ProjectError as error:
        return _plan_error(error)
    services.schedule_refresh()
    return {"ok": True}


@router.post("/api/v1/projects/{project_id}/assign")
async def assign_matches(project_id: str, request: Request):
    """Alle Buchungen, die eine Suche der Umsatzliste trifft, einem Projekt zuordnen; ohne Umbuchungen.

    Erwartet dieselben Filter wie GET /api/v1/transactions (``q``, ``month``, ``account_id``, ``category_id``,
    ``kind``); mindestens einer muss gesetzt sein."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    parsed = _project(project_id)
    if parsed is None:
        return _not_found("Projekt")
    payload = await _json_object(request)
    keys = {"q", "month", "account_id", "category_id", "kind"}
    if payload is None or set(payload) - keys:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    filters = {k: (str(v) if v is not None else None) for k, v in payload.items() if v not in (None, "")}
    if not filters:
        return _error(400, "invalid_request", "Ohne Suche oder Filter wären das alle Buchungen. Bitte erst eingrenzen.")
    view = _view(device)
    ids: list[int] = []
    offset = 0
    try:
        while len(ids) <= projects.MAX_ASSIGN:
            page = mobile_read.list_transactions(view, limit=mobile_read.MAX_PAGE_SIZE, offset=offset, **filters)
            items = page.get("items") or []
            ids += [int(t["id"]) for t in items]
            offset += len(items)
            if len(items) < mobile_read.MAX_PAGE_SIZE:
                break
    except mobile_read.MobileQueryError:
        return _error(400, "invalid_query", "Ungültige Filter.")
    if ids:
        marks = ",".join("?" * len(ids)) if len(ids) <= 900 else None
        if marks:
            ids = [r["id"] for r in view.query(
                f"SELECT id FROM transactions WHERE id IN ({marks}) AND is_transfer = 0", tuple(ids))]
        else:
            transfers = {r["id"] for r in view.query("SELECT id FROM transactions WHERE is_transfer = 1")}
            ids = [i for i in ids if i not in transfers]
    if not ids:
        return _not_found("Buchungen zu diesem Filter")
    if len(ids) > projects.MAX_ASSIGN:
        return _error(400, "invalid_request", f"Das sind mehr als {projects.MAX_ASSIGN} Buchungen. Bitte enger eingrenzen.")
    try:
        result = projects.assign(get_db(), parsed, ids)
    except projects.ProjectError as error:
        return _plan_error(error)
    name = get_db().scalar("SELECT name FROM projects WHERE id = ?", (parsed,))
    audit.subject(f"{name}, {len(ids)} Buchungen")
    services.schedule_refresh()
    return {"assigned": result.get("assigned", len(ids)), "project_id": parsed}


# --- Ladevorgänge ----------------------------------------------------------------

def _session(session_id: str) -> int | None:
    parsed = _transaction_id(session_id)
    if parsed is None or not get_db().scalar("SELECT 1 FROM charging_sessions WHERE id = ?", (parsed,)):
        return None
    return parsed


@router.get("/api/v1/charging/unlinked")
def charging_unlinked(request: Request):
    """Ladevorgänge, die noch keiner Abbuchung zugeordnet sind (höchstens 20, die jüngsten zuerst)."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    data = charging.summary(get_db())
    return {"items": data["unlinked"], "count": data["unlinked_count"]}


@router.get("/api/v1/charging/{session_id}/suggestions")
def charging_suggestions(session_id: str, request: Request):
    """Sichtbare Buchungen, zu denen ein Ladevorgang passen könnte."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    parsed = _session(session_id)
    if parsed is None:
        return _not_found("Ladevorgang")
    db = get_db()
    items = [{k: r[k] for k in ("id", "booking_date", "amount_cents", "counterparty", "account_name")}
             for r in charging.suggestions(db, parsed) if household.sees_transaction(db, device.person_id, r["id"])]
    return {"items": items}


@router.post("/api/v1/charging/{session_id}/link")
async def charging_link(session_id: str, request: Request):
    """Einen Ladevorgang einer Abbuchung zuordnen ({"tx_id": n}) oder die Zuordnung lösen ({"tx_id": null})."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    parsed = _session(session_id)
    if parsed is None:
        return _not_found("Ladevorgang")
    payload = await _json_object(request)
    if payload is None or set(payload) != {"tx_id"}:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    tx = payload["tx_id"]
    if tx is not None and (isinstance(tx, bool) or not isinstance(tx, int)
                           or not household.sees_transaction(get_db(), device.person_id, tx)):
        return _not_found("Buchung")
    try:
        charging.link(get_db(), parsed, tx)
    except ValueError as error:
        return _error(404, "not_found", str(error))
    audit.note("Ladevorgang einer Buchung zugeordnet" if tx else "Zuordnung eines Ladevorgangs gelöst")
    services.schedule_refresh()
    return {"ok": True}
