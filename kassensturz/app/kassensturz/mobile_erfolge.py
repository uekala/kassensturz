"""Erfolge in der App: Medaillen, Abzeichen, Wochen-Challenge (siehe ``erfolge``). Nicht für Kinderhandys."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import Response

from . import audit, erfolge
from .db import get_db
from .mobile_api import _error, _json_object
from .mobile_settings import _adult

router = APIRouter()
MAX_KEYS = 100


async def _payload(request: Request, fields: set[str]):
    device = _adult(request)
    if isinstance(device, Response):
        return device, None
    payload = await _json_object(request)
    if payload is None or set(payload) != fields:
        return _error(400, "invalid_request", "Ungültige Anfrage."), None
    return device, payload


@router.get("/api/v1/rewards")
def rewards(request: Request):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    return erfolge.overview(get_db(), device.person_id)


@router.put("/api/v1/rewards")
async def switch_rewards(request: Request):
    """Erfolge für diese Person ein- oder ausschalten; Verdientes bleibt gespeichert."""
    device, payload = await _payload(request, {"enabled"})
    if isinstance(device, Response):
        return device
    if not isinstance(payload["enabled"], bool):
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    erfolge.set_enabled(get_db(), device.person_id, payload["enabled"])
    audit.subject("eingeschaltet" if payload["enabled"] else "ausgeschaltet")
    return {"enabled": payload["enabled"]}


@router.post("/api/v1/rewards/seen")
async def rewards_seen(request: Request):
    device, payload = await _payload(request, {"keys"})
    if isinstance(device, Response):
        return device
    keys = payload["keys"]
    if not isinstance(keys, list) or len(keys) > MAX_KEYS or not all(isinstance(k, str) for k in keys):
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    erfolge.mark_seen(get_db(), device.person_id, keys)
    return {"ok": True}


@router.post("/api/v1/rewards/challenge")
async def start_challenge(request: Request):
    device, payload = await _payload(request, {"category_id", "limit_cents"})
    if isinstance(device, Response):
        return device
    try:
        row = erfolge.start_challenge(get_db(), device.person_id, payload["category_id"], payload["limit_cents"])
    except erfolge.ErfolgError as error:
        return _error(400, "invalid_request", str(error))
    audit.subject(get_db().scalar("SELECT name FROM categories WHERE id = ?", (row["category_id"],)))
    return {"ok": True}


@router.delete("/api/v1/rewards/challenge")
def stop_challenge(request: Request):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    if not erfolge.stop_challenge(get_db(), device.person_id):
        return _error(404, "not_found", "Gerade läuft keine Challenge.")
    return {"ok": True}
