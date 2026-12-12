"""Umstieg von Finanzguru in der App: Export lesen, Konten und Kategorien zuordnen, abgleichen, übernehmen.

Wie in der Weboberfläche. Der Export enthält alle Konten; deshalb nur für ein Handy, das alle Konten sieht und
kein Kinderhandy ist.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from . import finanzguru, household, ledger, routes_import
from .db import get_db
from .mobile_api import _error, _json_object
from .mobile_settings import _adult, _from_http
from .web import _imports

router = APIRouter()

GONE = "Die Datei ist nicht mehr im Zwischenspeicher. Bitte erneut wählen."
HIDDEN = ("Der Export aus Finanzguru enthält alle Konten. Übernehmen kann ihn nur ein Handy, das alle Konten sieht, "
          "oder die Weboberfläche.")


def sees_everything(db, person_id: int | None) -> bool:
    total = db.scalar("SELECT COUNT(*) FROM accounts WHERE archived = 0")
    return household.view(db, person_id).scalar("SELECT COUNT(*) FROM accounts WHERE archived = 0") == total


def _device(request: Request):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    if not sees_everything(get_db(), device.person_id):
        return _error(403, "not_possible", HIDDEN)
    return device


def choices_for_app(db) -> dict:
    """Was die App zur Auswahl anbietet: Konten und Kategorien."""
    hidden = ("taschengeld", *ledger.VALUE_KINDS)
    accounts = db.query(f"SELECT id, name, kind FROM accounts WHERE archived = 0 AND kind NOT IN "
                        f"({','.join('?' * len(hidden))}) ORDER BY sort, id", hidden)
    categories = db.query("SELECT id, name, parent_id FROM categories ORDER BY sort, id")
    tops = [c for c in categories if not c["parent_id"]]
    ordered = []
    for top in tops:
        ordered.append({"id": top["id"], "name": top["name"], "child": False})
        ordered += [{"id": c["id"], "name": c["name"], "child": True} for c in categories if c["parent_id"] == top["id"]]
    return {"targets": accounts, "category_options": ordered}


def start(db, device, token: str, res: dict) -> dict:
    """Aus ``/api/v1/import/analyze``: Die Datei ist ein Finanzguru-Export."""
    _imports[token]["parsed"] = res["finanzguru"]
    return {"kind": "finanzguru", "token": token, **finanzguru.preview(db, res["finanzguru"]), **choices_for_app(db)}


async def _body(request: Request, device):
    payload = await _json_object(request) or {}
    item = _imports.get(payload.get("token")) if isinstance(payload.get("token"), str) else None
    if not item or item.get("device") != device.id or "parsed" not in item:
        return None
    return payload


@router.post("/api/v1/import/finanzguru/preview")
async def preview(request: Request):
    device = _device(request)
    if isinstance(device, Response):
        return device
    payload = await _body(request, device)
    if payload is None:
        return _error(400, "invalid_request", GONE)
    try:
        out = routes_import.finanzguru_preview(payload)
    except HTTPException as error:
        return _from_http(error)
    return {**out, **choices_for_app(get_db())}


@router.post("/api/v1/import/finanzguru/compare")
async def compare(request: Request):
    """Abgleich vor dem Kündigen; ändert nichts."""
    device = _device(request)
    if isinstance(device, Response):
        return device
    payload = await _body(request, device)
    if payload is None:
        return _error(400, "invalid_request", GONE)
    try:
        return routes_import.finanzguru_compare(payload)
    except HTTPException as error:
        return _from_http(error)


@router.post("/api/v1/import/finanzguru/missing")
async def missing(request: Request):
    """Nur die im Abgleich fehlenden Buchungen übernehmen."""
    device = _device(request)
    if isinstance(device, Response):
        return device
    payload = await _body(request, device)
    if payload is None:
        return _error(400, "invalid_request", GONE)
    try:
        return routes_import.finanzguru_missing(payload)
    except HTTPException as error:
        return _from_http(error)


@router.post("/api/v1/import/finanzguru/commit")
async def commit(request: Request):
    device = _device(request)
    if isinstance(device, Response):
        return device
    payload = await _body(request, device)
    if payload is None:
        return _error(400, "invalid_request", GONE)
    try:
        return routes_import.finanzguru_commit(payload)
    except HTTPException as error:
        return _from_http(error)
