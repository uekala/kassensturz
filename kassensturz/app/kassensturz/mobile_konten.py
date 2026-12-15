"""Konten, Eingangsordner, Import mit Spaltenzuordnung und Open Banking in der App, wie in der Weboberfläche.

Bewusst nicht hier: der Schlüssel für Enable Banking (Open-Banking-Zugang einrichten) und FinTS-Zugänge mit
Bank-PIN. Das bleibt in der Weboberfläche. Der Umstieg von Finanzguru steht in ``mobile_finanzguru``.
"""
from __future__ import annotations

import time
import uuid

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from . import (
    audit,
    categorize,
    dispo,
    dispo_zins,
    household,
    importers,
    inbox,
    ledger,
    mobile_finanzguru,
    mobile_import,
    openbanking,
    routes_import,
    services,
)
from .db import get_db
from .mobile_api import _error, _json_object, _not_found, _psu, _transaction_id, _view
from .mobile_settings import _adult, _from_http
from .web import _imports

router = APIRouter()

MAPPABLE = ("date", "value_date", "amount", "debit", "credit", "counterparty", "purpose", "iban", "booking_text",
            "balance", "status")


# --- Konten löschen und wieder einblenden ---------------------------------------------------

def _own_account(request: Request, account_id: str):
    """Ein Erwachsenenhandy und ein Konto, das es sieht und das keiner anderen Person gehört."""
    device = _adult(request)
    if isinstance(device, Response):
        return device, None
    parsed = _transaction_id(account_id)
    db = get_db()
    row = db.one("SELECT * FROM accounts WHERE id = ?", (parsed,)) if parsed is not None else None
    if row is None or not household.sees_account(db, device.person_id, parsed):
        return _not_found("Konto"), None
    owner = row.get("owner_person_id")
    if owner is not None and device.person_id is not None and owner != device.person_id:
        return _error(403, "not_allowed", "Dieses Konto gehört einer anderen Person."), None
    return device, row


@router.get("/api/v1/accounts/hidden")
def hidden_accounts(request: Request):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    rows = _view(device).query("SELECT id, name, kind, balance_cents FROM accounts WHERE archived = 1 ORDER BY name")
    return {"items": rows}


@router.post("/api/v1/accounts/{account_id}/show")
def show_account(account_id: str, request: Request):
    device, row = _own_account(request, account_id)
    if row is None:
        return device
    get_db().update("accounts", "id", row["id"], {"archived": 0})
    services.schedule_refresh()
    return {"ok": True}


@router.delete("/api/v1/accounts/{account_id}")
def delete_account(account_id: str, request: Request):
    """Ein Konto mit allen seinen Buchungen löschen, wie „Konto löschen“ im Web."""
    device, row = _own_account(request, account_id)
    if row is None:
        return device
    db = get_db()
    count = db.scalar("SELECT COUNT(*) FROM transactions WHERE account_id = ?", (row["id"],))
    audit.note(f"Konto „{row['name']}“ gelöscht, mit {count} Buchungen", row["id"])
    ledger.delete_account(db, row["id"])
    categorize.recategorize(db)
    services.schedule_refresh()
    return {"ok": True, "deleted_transactions": count}


@router.get("/api/v1/accounts/{account_id}/overdraft-rate")
def overdraft_rate(account_id: str, request: Request, bank: str = ""):
    """Vorschläge für den Dispozins wie im Web. Gesucht wird nur nach dem Banknamen, gespeichert wird nichts."""
    device, row = _own_account(request, account_id)
    if row is None:
        return device
    if row["kind"] not in dispo.KINDS:
        return _not_found("Konto")
    try:
        return dispo_zins.for_account(row, bank)
    except ValueError as error:
        return _error(400, "invalid_request", str(error))


# --- Import mit Spaltenzuordnung ------------------------------------------------------------

def _public(device, res: dict, token: str) -> dict:
    """Die Analyse für das Handy: ohne Kontonummer eines Kontos, das es nicht sieht."""
    out = routes_import._analysis_public(res)
    out["token"] = token
    account_id = res.get("account_id")
    if account_id is not None and not household.sees_account(get_db(), device.person_id, account_id):
        account_id = None
    out["account_id"] = account_id
    out["fields"] = list(MAPPABLE)
    return out


def _item(device, token) -> dict | None:
    item = _imports.get(token) if isinstance(token, str) else None
    return item if item and item.get("device") == device.id else None


def _mapping(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    out: dict = {}
    for key, value in raw.items():
        if key == "invert" or key == "fee_subtract":
            if not isinstance(value, bool):
                return None
            out[key] = value
        elif key == "purpose":
            if not isinstance(value, list) or len(value) > 5 or any(
                    isinstance(v, bool) or not isinstance(v, int) or not 0 <= v < 200 for v in value):
                return None
            out[key] = value
        elif key in importers.FIELDS:
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < 200):
                return None
            out[key] = value
        else:
            return None
    return out


@router.post("/api/v1/import/analyze")
async def import_analyze(request: Request, filename: str = Query(default="", max_length=200)):
    """Eine Datei lesen und die Spaltenzuordnung zeigen. Der Inhalt der Anfrage ist die rohe Datei."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    limit = importers.MAX_IMPORT_BYTES
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > limit:
            return _error(413, "too_large", "Die Datei ist größer als 25 MB.")
    if not data:
        return _error(400, "invalid_request", "Die Datei ist leer.")
    db = get_db()
    try:
        res, _profile = mobile_import._analyze(db, bytes(data), filename)
    except mobile_import.MobileImportError as error:
        return _error(error.status, "invalid_request", error.message)
    if res.get("kind") == "finanzguru" and not mobile_finanzguru.sees_everything(db, device.person_id):
        return _error(403, "not_possible", mobile_finanzguru.HIDDEN)
    token = uuid.uuid4().hex
    _imports[token] = {"data": bytes(data), "filename": filename, "created": time.time(), "device": device.id}
    if res.get("kind") == "finanzguru":
        return mobile_finanzguru.start(db, device, token, res)
    res["account_id"] = routes_import._match_account(db, res, res.get("signature"))
    return _public(device, res, token)


@router.post("/api/v1/import/remap")
async def import_remap(request: Request):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request) or {}
    item = _item(device, payload.get("token"))
    mapping = _mapping(payload.get("mapping"))
    if item is None:
        return _error(400, "invalid_request", "Die Datei ist nicht mehr im Zwischenspeicher. Bitte erneut wählen.")
    if mapping is None:
        return _error(400, "invalid_request", "Ungültige Zuordnung.")
    res = importers.analyze(item["data"], item["filename"] or "", mapping)
    res["account_id"] = None
    return _public(device, res, payload["token"])


@router.post("/api/v1/import/commit")
async def import_commit(request: Request):
    """Mit der gewählten Zuordnung in ein vorhandenes Konto importieren, das dieses Handy sieht."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request) or {}
    item = _item(device, payload.get("token"))
    if item is None:
        return _error(400, "invalid_request", "Die Datei ist nicht mehr im Zwischenspeicher. Bitte erneut wählen.")
    mapping = _mapping(payload.get("mapping")) if payload.get("mapping") is not None else None
    if payload.get("mapping") is not None and mapping is None:
        return _error(400, "invalid_request", "Ungültige Zuordnung.")
    account_id = payload.get("account_id")
    if (isinstance(account_id, bool) or not isinstance(account_id, int)
            or mobile_import._account(get_db(), device.person_id, account_id) is None):
        return _not_found("Konto")
    try:
        return routes_import.import_commit({"token": payload["token"], "mapping": mapping, "account_id": account_id})
    except HTTPException as error:
        return _from_http(error)


# --- Eingangsordner -------------------------------------------------------------------------

@router.get("/api/v1/inbox")
def inbox_status(request: Request):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    db = get_db()
    state = inbox.status(db)
    visible = {r["name"] for r in household.view(db, device.person_id).query("SELECT name FROM accounts")}
    state["recent"] = [r for r in state["recent"] if r.get("account") in visible]
    state.pop("path", None)  # der Pfad auf dem Server geht das Handy nichts an
    return state


@router.post("/api/v1/inbox/scan")
def inbox_scan(request: Request):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    return routes_import.inbox_scan()


@router.post("/api/v1/inbox/analyze")
async def inbox_analyze(request: Request):
    """Eine Datei aus dem Eingangsordner lesen; importiert wird wie oben mit ``/api/v1/import/commit``."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request) or {}
    name = payload.get("filename")
    if not isinstance(name, str) or not name or len(name) > 255:
        return _error(400, "invalid_request", "Ungültiger Dateiname.")
    try:
        out = routes_import.inbox_analyze({"filename": name})
    except HTTPException as error:
        return _from_http(error)
    except Exception:
        return _error(400, "invalid_request", "Die Datei ließ sich nicht lesen.")
    token = out.get("token")
    if out.get("kind") == "finanzguru" and not mobile_finanzguru.sees_everything(get_db(), device.person_id):
        _imports.pop(token, None)
        return _error(403, "not_possible", mobile_finanzguru.HIDDEN)
    _imports[token]["device"] = device.id
    if out.get("kind") == "finanzguru":
        return {**out, **mobile_finanzguru.choices_for_app(get_db())}
    if out.get("account_id") is not None and not household.sees_account(get_db(), device.person_id, out["account_id"]):
        out["account_id"] = None
    out["fields"] = list(MAPPABLE)
    return out


@router.delete("/api/v1/inbox/{filename}")
def inbox_delete(filename: str, request: Request):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    try:
        return routes_import.inbox_delete(filename)
    except HTTPException as error:
        return _from_http(error)


# --- Open Banking: Bank verbinden und trennen -----------------------------------------------

def _session_visible(db, device, session: dict) -> bool:
    return all(household.sees_account(db, device.person_id, a["id"]) for a in session["accounts"])


@router.get("/api/v1/banks")
def banks(request: Request):
    """Verbundene Banken über Open Banking. Ohne eingerichteten Zugang (nur im Web) gibt es nichts zu verbinden."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    db = get_db()
    sessions = [
        {"id": s["id"], "name": s["aspsp_name"], "status": s["status"], "days_left": s["days_left"],
         "valid_until": s["valid_until"], "accounts": s["accounts"]}
        for s in openbanking.list_sessions(db) if _session_visible(db, device, s)
    ]
    return {"configured": openbanking.is_configured(db), "sessions": sessions}


@router.get("/api/v1/banks/aspsps")
def bank_list(request: Request, country: str = Query(default="DE", min_length=2, max_length=2)):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    try:
        items = openbanking.aspsps(get_db(), country)
    except openbanking.EBError as error:
        return _error(409, "bank_refused", str(error))
    return {"items": [{"name": a["name"], "country": a["country"], "beta": a["beta"]} for a in items]}


@router.post("/api/v1/banks/connect")
async def bank_connect(request: Request):
    """Eine neue Bank verbinden: gibt die Freigabeseite der Bank zurück. Noch ändert sich nichts."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request) or {}
    name, country = payload.get("aspsp"), payload.get("country", "DE")
    if not isinstance(name, str) or not name.strip() or len(name) > 200 or not isinstance(country, str) or len(country) != 2:
        return _error(400, "invalid_request", "Bitte eine Bank auswählen.")
    try:
        started = openbanking.start_auth(get_db(), name.strip(), country, None, _psu(request))
    except openbanking.EBError as error:
        return _error(409, "bank_refused", str(error))
    return {"name": name.strip(), "url": started["url"], "days": started["days"]}


@router.post("/api/v1/banks/connect/complete")
async def bank_connect_complete(request: Request):
    """Mit der Rückgabe-Adresse abschließen. Abgerufen wird erst beim nächsten Abruf."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request) or {}
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 4000:
        return _error(400, "invalid_request", "Bitte die vollständige Adresse einfügen.")
    db = get_db()
    try:
        if openbanking.pending_renewal(text) is not None:
            return _error(409, "bank_refused", "Das ist eine Verlängerung; schließe sie unter „Freigabe erneuern“ ab.")
        done = openbanking.complete_auth(db, text, _psu(request))
    except openbanking.EBError as error:
        return _error(409, "bank_refused", str(error))
    audit.subject(done["aspsp"])
    services.schedule_refresh()
    return {"id": done["id"], "name": done["aspsp"], "valid_until": done["valid_until"],
            "accounts": [{"id": a.get("id"), "name": a.get("name")} for a in done["accounts"]]}


@router.delete("/api/v1/banks/{eb_id}")
def bank_disconnect(eb_id: int, request: Request):
    """Die Freigabe bei der Bank beenden. Konten und Buchungen bleiben; sie werden nur nicht mehr abgerufen."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    db = get_db()
    session = next((s for s in openbanking.list_sessions(db) if s["id"] == eb_id), None)
    if session is None or not _session_visible(db, device, session):
        return _not_found("Bankverbindung")
    openbanking.delete_session(db, eb_id)
    audit.subject(session["aspsp_name"])
    services.schedule_refresh()
    return {"ok": True}
