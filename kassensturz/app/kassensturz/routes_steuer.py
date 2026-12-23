"""HTTP-Routen: Steuer-Vorschläge und Freistellungsaufträge, für die Weboberfläche und die App.

Beide Seiten rufen dieselben Funktionen in ``steuer``. Die App liest und schreibt nur, was die Person des
Geräts sieht; ein Kinderhandy bekommt nichts davon.
"""
from __future__ import annotations

from fastapi import APIRouter, Body, Request
from fastapi.responses import Response

from . import audit, papers, steuer
from .db import get_db
from .mobile_api import _error, _json_object, _view
from .mobile_settings import _adult
from .util import euro
from .web import _changed, _err

router = APIRouter()
_CODES = {404: "not_found", 409: "not_possible"}


def _year(value: str | None) -> int | None:
    """Vierstelliges Jahr oder None; ``ValueError`` bei Unsinn."""
    if value in (None, ""):
        return None
    if not (value.isascii() and value.isdigit() and 1990 <= int(value) <= 2200):
        raise ValueError
    return int(value)


def _suggestions(view, year: int | None) -> dict:
    return {**steuer.suggestions(view, year or papers.default_year(view)), "years": steuer.years(view)}


def _accept(db, view, payload: dict) -> dict:
    kind = payload.get("kind")
    done = steuer.accept(db, view, payload.get("ids"), kind)
    if done:
        audit.subject(f"{done} {'Buchung' if done == 1 else 'Buchungen'} als „{papers.TAX_KINDS[kind]}“")
    _changed()
    return {"updated": done}


def _dismiss(db, view, payload: dict) -> dict:
    steuer.dismiss(db, view, payload.get("payee"), payload.get("dismissed"))
    return {"ok": True}


def _account(order: dict) -> int | None:
    """Ein Konto des Auftrags, damit das Protokoll ihn nur zeigt, wer das Konto sieht."""
    return next(iter(order["account_ids"]), None)


def _save(db, view, payload, order_id: str | None = None) -> dict:
    order = steuer.save_order(db, view, payload, order_id)
    audit.subject(f"{order['bank']}, {euro(order['cents'])}", _account(order))
    return steuer.exemption(db, view)


def _delete(db, view, order_id: str) -> dict:
    order = steuer.delete_order(db, view, order_id)
    audit.subject(order["bank"], _account(order))
    return steuer.exemption(db, view)


def _joint(db, view, payload: dict) -> dict:
    steuer.set_joint(db, payload.get("joint"))
    return steuer.exemption(db, view)


# --- Weboberfläche ----------------------------------------------------------------------

def _web(run, *args):
    db = get_db()
    try:
        return run(db, db, *args)
    except steuer.TaxError as error:
        _err(error.status, error.message)


@router.get("/api/tax/suggestions")
def web_suggestions(year: str | None = None):
    try:
        return _suggestions(get_db(), _year(year))
    except ValueError:
        _err(400, "Jahr ungültig.")


@router.post("/api/tax/suggestions/accept")
def web_accept(body: dict = Body(...)):
    return _web(_accept, body)


@router.post("/api/tax/suggestions/dismiss")
def web_dismiss(body: dict = Body(...)):
    return _web(_dismiss, body)


@router.get("/api/exemption")
def web_exemption(year: str | None = None):
    db = get_db()
    try:
        return steuer.exemption(db, db, _year(year))
    except ValueError:
        _err(400, "Jahr ungültig.")


@router.put("/api/exemption/joint")
def web_joint(body: dict = Body(...)):
    return _web(_joint, body)


@router.post("/api/exemption/orders")
def web_order_new(body: dict = Body(...)):
    return _web(_save, body)


@router.put("/api/exemption/orders/{order_id}")
def web_order_edit(order_id: str, body: dict = Body(...)):
    return _web(_save, body, order_id)


@router.delete("/api/exemption/orders/{order_id}")
def web_order_delete(order_id: str):
    return _web(_delete, order_id)


# --- App --------------------------------------------------------------------------------

def _app(request: Request, run, *args):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    try:
        return run(get_db(), _view(device), *args)
    except steuer.TaxError as error:
        return _error(error.status, _CODES.get(error.status, "invalid_request"), error.message)
    except ValueError:
        return _error(400, "invalid_request", "Ungültige Anfrage.")


async def _app_write(request: Request, run, *args):
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    return _app(request, run, payload, *args)


@router.get("/api/v1/tax/suggestions")
def app_suggestions(request: Request, year: str | None = None):
    return _app(request, lambda db, view: _suggestions(view, _year(year)))


@router.post("/api/v1/tax/suggestions/accept")
async def app_accept(request: Request):
    return await _app_write(request, _accept)


@router.post("/api/v1/tax/suggestions/dismiss")
async def app_dismiss(request: Request):
    return await _app_write(request, _dismiss)


@router.get("/api/v1/exemption")
def app_exemption(request: Request, year: str | None = None):
    return _app(request, lambda db, view: steuer.exemption(db, view, _year(year)))


@router.put("/api/v1/exemption/joint")
async def app_joint(request: Request):
    return await _app_write(request, _joint)


@router.post("/api/v1/exemption/orders")
async def app_order_new(request: Request):
    return await _app_write(request, _save)


@router.put("/api/v1/exemption/orders/{order_id}")
async def app_order_edit(request: Request, order_id: str):
    return await _app_write(request, _save, order_id)


@router.delete("/api/v1/exemption/orders/{order_id}")
def app_order_delete(request: Request, order_id: str):
    return _app(request, _delete, order_id)
