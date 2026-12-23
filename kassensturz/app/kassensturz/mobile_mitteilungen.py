"""Mitteilungen für die Handy-App (siehe ``mitteilungen``). Nicht für Kinderhandys."""
from __future__ import annotations

from fastapi import APIRouter, Query, Request
from fastapi.responses import Response

from . import audit, mitteilungen, services
from .db import get_db
from .mobile_api import MAX_TOKEN_LENGTH, _error, _json_object
from .mobile_auth import MobileDevice
from .mobile_settings import _adult

router = APIRouter()


@router.put("/api/v1/notices")
async def switch_notices(request: Request):
    """Ein- oder ausschalten. Beim Einschalten kommt der Schlüssel für den Abruf im Hintergrund zurück."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None or set(payload) != {"enabled"} or not isinstance(payload["enabled"], bool):
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    audit.subject("eingeschaltet" if payload["enabled"] else "ausgeschaltet")
    if payload["enabled"]:
        return {"enabled": True, **mitteilungen.turn_on(get_db(), device.id, device.person_id)}
    mitteilungen.turn_off(get_db(), device.id)
    return {"enabled": False}


def _notice_device(request: Request):
    """Das Handy zum Schlüssel aus ``PUT /api/v1/notices``. Die Anmeldung der App gilt hier nicht."""
    kind, _, token = request.headers.get("authorization", "").partition(" ")
    token = token.strip()
    db = get_db()
    device = mitteilungen.device_for(db, token) if kind.lower() == "bearer" and token and len(token) <= MAX_TOKEN_LENGTH else None
    if device is None:
        return _error(401, "unauthorized", "Anmeldung erforderlich.", headers={"WWW-Authenticate": "Bearer"})
    device = MobileDevice(id=device["device_id"], name=device["name"], person_id=device["person_id"])
    audit.set_device(db, device)
    return device


@router.get("/api/v1/notices/new")
def new_notices(request: Request, after: int = Query(0, ge=0, le=2**53)):
    """Was neu ist. Meldet sich mit dem Schlüssel aus ``PUT /api/v1/notices`` an, nicht mit dem der App."""
    device = _notice_device(request)
    if isinstance(device, Response):
        return device
    return mitteilungen.pull(get_db(), device.person_id, after)


@router.post("/api/v1/notices/category")
async def choose_category(request: Request):
    """Antwort auf „Welche Kategorie passt?“ aus der Mitteilung, mit demselben Schlüssel wie der Abruf."""
    device = _notice_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None or set(payload) != {"notice", "category"}:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    try:
        result = mitteilungen.choose(get_db(), device.person_id, payload["notice"], payload["category"])
    except mitteilungen.NoticeError as error:
        return _error(error.status, "invalid_request" if error.status == 400 else "not_possible", error.message)
    if result["changed"]:
        audit.note(f"{audit.tx_label(result['tx'])}: Kategorie „{result['category']}“ in der Mitteilung gewählt",
                   result["tx"]["account_id"])
        services.schedule_refresh()
    else:
        audit.skip()
    return {"category": result["category"], "also_changed": result["also_changed"]}
