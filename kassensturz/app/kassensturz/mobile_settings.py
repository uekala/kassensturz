"""Einstellungen und Verwaltung für die App: was bisher nur in der Weboberfläche ging.

Angaben für Kündigungen, Sicherheitspuffer, Monatsart und Ähnlichkeit der Empfänger, Personen des
Haushalts mit ihren Budgets, Zahlungskalender, gekoppelte Geräte, Export als CSV und die Prüfung der
Sicherungen. Ein Kinderhandy liest nur; alles, was schreibt, sperrt schon die Prüfung in ``mobile_api``.

Bewusst nicht hier: Bank-PIN und Bankzugänge, die PIN-Sperre der Weboberfläche, neues Gerät koppeln und
das Herunterladen der ganzen Datenbank. Das bleibt in der Weboberfläche.
"""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, Response

from . import audit, calendar_feed, health, household, routes_settings, services, sharing
from .db import get_db
from .mobile_api import _auth_service, _authenticated_device, _error, _json_object, _view

router = APIRouter()

SETTING_KEYS = ("profile", "buffer_cents", "deduct_reserve", "month_basis", "payee_similarity",
                "budget_income_mode")
PROFILE_KEYS = ("name", "street", "city", "email")
MAX_TEXT = 200
MAX_BUFFER_CENTS = 100_000_000


def _adult(request: Request):
    """Ein angemeldetes Gerät, das kein Kinderhandy ist."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    if household.is_child(get_db(), device.person_id):
        return _error(403, "read_only", "Mit diesem Handy lässt sich nichts ändern.")
    return device


def _from_http(error: HTTPException) -> JSONResponse:
    code = {400: "invalid_request", 404: "not_found"}.get(error.status_code, "not_possible")
    return _error(error.status_code, code, str(error.detail))


def _household_error(error: household.HouseholdError) -> JSONResponse:
    code = {400: "invalid_request", 404: "not_found"}.get(error.status, "not_possible")
    return _error(error.status, code, error.message)


def _settings() -> dict:
    full = routes_settings.get_settings()
    return {key: full[key] for key in (*SETTING_KEYS, "month_basis_choice")}


# --- Einstellungen ------------------------------------------------------------

@router.get("/api/v1/settings")
def settings(request: Request):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    return _settings()


@router.put("/api/v1/settings")
async def update_settings(request: Request):
    """Nur die Felder, die auch die Weboberfläche unter „Du & Haushalt“ ändert."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if not payload or set(payload) - set(SETTING_KEYS):
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    if "profile" in payload:
        profile = payload["profile"]
        if not isinstance(profile, dict) or set(profile) - set(PROFILE_KEYS) or any(
                not isinstance(v, (str, type(None))) or len(v or "") > MAX_TEXT for v in profile.values()):
            return _error(400, "invalid_request", "Ungültige Angaben.")
    if "buffer_cents" in payload:
        value = payload["buffer_cents"]
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_BUFFER_CENTS:
            return _error(400, "invalid_request", "Der Puffer muss zwischen 0 € und 1.000.000 € liegen.")
    if "deduct_reserve" in payload and not isinstance(payload["deduct_reserve"], bool):
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    if "payee_similarity" in payload and (
            isinstance(payload["payee_similarity"], bool) or not isinstance(payload["payee_similarity"], int)):
        return _error(400, "invalid_request", "Ungültige Ähnlichkeit.")
    try:
        routes_settings.put_settings(payload)
    except HTTPException as error:
        return _from_http(error)
    audit.subject(", ".join({"profile": "Angaben", "buffer_cents": "Puffer", "deduct_reserve": "Rücklage",
                             "month_basis": "Monat", "payee_similarity": "Ähnliche Empfänger",
                             "budget_income_mode": "Einkommensgrundlage"}[k] for k in payload))
    return _settings()


# --- Personen des Haushalts ---------------------------------------------------

@router.get("/api/v1/persons")
def persons(request: Request):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    return {"items": household.list_persons(get_db()), "me": device.person_id}


def _person_payload(payload: dict | None, *, create: bool) -> dict | None:
    allowed = {"name", "color", "is_child", "share_weight", "notify_service"}
    if payload is None or not payload or set(payload) - allowed or (create and "name" not in payload):
        return None
    return payload


@router.post("/api/v1/persons")
async def create_person(request: Request):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = _person_payload(await _json_object(request), create=True)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    try:
        person = household.create_person(get_db(), payload)
    except household.HouseholdError as error:
        return _household_error(error)
    audit.subject(person.get("name"))
    return JSONResponse({"person": person}, status_code=201)


@router.patch("/api/v1/persons/{person_id}")
async def update_person(person_id: int, request: Request):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = _person_payload(await _json_object(request), create=False)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    if device.person_id == person_id and payload.get("is_child"):
        return _error(409, "not_possible", "Das eigene Handy lässt sich nicht zum Kinderhandy machen.")
    db = get_db()
    before = db.scalar("SELECT name FROM persons WHERE id = ?", (person_id,))
    try:
        person = household.update_person(db, person_id, payload)
    except household.HouseholdError as error:
        return _household_error(error)
    after = person.get("name")
    audit.subject(f"{before} heißt jetzt {after}" if before and after and before != after else before)
    services.schedule_refresh()
    return {"person": person}


@router.delete("/api/v1/persons/{person_id}")
def delete_person(person_id: int, request: Request):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    db = get_db()
    name = db.scalar("SELECT name FROM persons WHERE id = ?", (person_id,))
    try:
        household.delete_person(db, person_id)
    except household.HouseholdError as error:
        return _household_error(error)
    audit.subject(name)
    services.schedule_refresh()
    return {"ok": True}


@router.get("/api/v1/persons/{person_id}/budgets")
def person_budgets(person_id: int, request: Request):
    """Eigene Budgets einer Person mit dem, was in diesem Monat schon ausgegeben ist."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    db = get_db()
    if not household.person_exists(db, person_id):
        return _error(404, "not_found", "Diese Person gibt es nicht.")
    return {"items": household.own_budgets(db, person_id),
            "limits": [{"category_id": k, "cents": v} for k, v in household.own_budget_limits(db, person_id).items()]}


@router.put("/api/v1/persons/{person_id}/budgets/{category_id}")
async def set_person_budget(person_id: int, category_id: int, request: Request):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None or set(payload) != {"budget_cents"}:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    db = get_db()
    try:
        result = household.set_own_budget(db, person_id, category_id, payload["budget_cents"])
    except household.HouseholdError as error:
        return _household_error(error)
    name = db.scalar("SELECT name FROM persons WHERE id = ?", (person_id,)) or "?"
    audit.subject(f"{name}: {result['name']}")
    services.schedule_refresh()
    return result


@router.delete("/api/v1/household/settlements/{settlement_id}")
def delete_settlement(settlement_id: int, request: Request):
    """Eine von Hand eingetragene Zahlung entfernen; ein Handy einer Person nur, wenn sie daran beteiligt ist."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    db = get_db()
    row = db.one("SELECT from_person_id, to_person_id FROM settlements WHERE id = ?", (settlement_id,))
    if row is None or (device.person_id is not None
                       and device.person_id not in (row["from_person_id"], row["to_person_id"])):
        return _error(404, "not_found", "Ausgleich nicht gefunden.")
    try:
        sharing.delete_settlement(db, settlement_id)
    except sharing.SharingError as error:
        return _error(error.status, "not_found", error.message)
    audit.note("Ausgleichszahlung entfernt")
    return {"ok": True}


# --- Ähnliche Empfänger -------------------------------------------------------

@router.get("/api/v1/payees/groups")
def payee_groups(request: Request):
    """Welche Empfänger als derselbe gelten, mit Schreibweisen, und welche getrennt sind; aus der Sicht des Geräts."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    from . import payees
    return payees.overview(_view(device))


# --- Zahlungskalender ---------------------------------------------------------

def _calendar_state() -> dict:
    db = get_db()
    value = calendar_feed.token(db)
    upcoming = calendar_feed.events(db)
    return {"enabled": bool(value), "url": calendar_feed.address(value), "count": len(upcoming),
            "next": [{"date": e["date"].isoformat(), "summary": e["summary"]} for e in upcoming[:6]]}


@router.get("/api/v1/calendar")
def calendar_state(request: Request):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    return _calendar_state()


@router.post("/api/v1/calendar")
async def calendar_switch(request: Request):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None or set(payload) != {"action"} or payload["action"] not in ("on", "renew", "off"):
        return _error(400, "invalid_request", "Unbekannte Aktion.")
    calendar_feed.switch(get_db(), payload["action"])
    audit.subject({"on": "eingeschaltet", "renew": "neue Adresse, die alte gilt nicht mehr",
                   "off": "ausgeschaltet"}[payload["action"]])
    return _calendar_state()


# --- Gekoppelte Geräte --------------------------------------------------------

@router.get("/api/v1/devices")
def devices(request: Request):
    """Nur Name, Zeiten und Person der Geräte, nie Zugangsdaten. Ein neues Gerät koppelt man im Web."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    items = [{**item, "this_device": item["id"] == device.id} for item in _auth_service().list_devices()]
    return {"items": items}


@router.delete("/api/v1/devices/{device_id}")
def revoke_device(device_id: str, request: Request):
    """Ein anderes Gerät abmelden. Das eigene trennt man in der App; die Person ordnet man im Web zu."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    if not device_id or len(device_id) > 128:
        return _error(404, "not_found", "Gerät nicht gefunden.")
    if device_id == device.id:
        return _error(409, "not_possible", "Dieses Handy trennst du unter „Verbindung trennen“.")
    name = get_db().scalar("SELECT name FROM mobile_devices WHERE id = ?", (device_id,))
    if not _auth_service().revoke_device(device_id):
        return _error(404, "not_found", "Gerät nicht gefunden.")
    audit.subject(name)
    return {"ok": True}


# --- Daten --------------------------------------------------------------------

@router.get("/api/v1/export.csv")
def export_csv(request: Request):
    """Alle Buchungen, die dieses Handy sieht, als CSV wie in der Weboberfläche."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    response = routes_settings.export_csv_response(_view(device))
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Disposition"] = f'attachment; filename="kassensturz-{date.today()}.csv"'
    return response


@router.get("/api/v1/health/details")
def health_details(request: Request):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    return health.status(get_db())


@router.post("/api/v1/health/backup-check")
def backup_check(request: Request):
    """Liest die jüngste Sicherung probehalber; ändert nichts am Bestand."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    return health.check_newest_backup(get_db())


@router.post("/api/v1/health/external-backup")
def external_backup(request: Request):
    """Schreibt die verschlüsselte Sicherung an den zweiten Ort sofort."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    return health.back_up_now(get_db())


@router.post("/api/v1/health/restore-rehearsal")
def restore_rehearsal(request: Request):
    """Probt die Wiederherstellung in einem getrennten Ordner; der Bestand bleibt unberührt."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    return health.rehearse_restore(get_db())
