"""HTTP-Routen: Steuer-Vorschläge und Freistellungsaufträge, für die Weboberfläche und die App.

Beide Seiten rufen dieselben Funktionen in ``steuer``. Die App liest und schreibt nur, was die Person des
Geräts sieht; ein Kinderhandy bekommt nichts davon.
"""
from __future__ import annotations

from fastapi import APIRouter, Body, Request

from . import audit, papers, steuer
from .routes_common import app_call, app_write, web_call
from .steuer import TaxError
from .util import euro
from .web import _changed

router = APIRouter()


def _year(value: str | None) -> int | None:
    """Vierstelliges Jahr oder None."""
    if value in (None, ""):
        return None
    if not (value.isascii() and value.isdigit() and 1990 <= int(value) <= 2200):
        raise TaxError("Jahr ungültig.")
    return int(value)


def _suggestions(db, view, year: str | None) -> dict:
    return {**steuer.suggestions(view, _year(year) or papers.default_year(view)), "years": steuer.years(view)}


def _exemption(db, view, year: str | None) -> dict:
    return steuer.exemption(db, view, _year(year))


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

@router.get("/api/tax/suggestions")
def web_suggestions(year: str | None = None):
    return web_call(TaxError, _suggestions, year)


@router.post("/api/tax/suggestions/accept")
def web_accept(body: dict = Body(...)):
    return web_call(TaxError, _accept, body)


@router.post("/api/tax/suggestions/dismiss")
def web_dismiss(body: dict = Body(...)):
    return web_call(TaxError, _dismiss, body)


@router.get("/api/exemption")
def web_exemption(year: str | None = None):
    return web_call(TaxError, _exemption, year)


@router.put("/api/exemption/joint")
def web_joint(body: dict = Body(...)):
    return web_call(TaxError, _joint, body)


@router.post("/api/exemption/orders")
def web_order_new(body: dict = Body(...)):
    return web_call(TaxError, _save, body)


@router.put("/api/exemption/orders/{order_id}")
def web_order_edit(order_id: str, body: dict = Body(...)):
    return web_call(TaxError, _save, body, order_id)


@router.delete("/api/exemption/orders/{order_id}")
def web_order_delete(order_id: str):
    return web_call(TaxError, _delete, order_id)


# --- App --------------------------------------------------------------------------------

@router.get("/api/v1/tax/suggestions")
def app_suggestions(request: Request, year: str | None = None):
    return app_call(request, TaxError, _suggestions, year)


@router.post("/api/v1/tax/suggestions/accept")
async def app_accept(request: Request):
    return await app_write(request, TaxError, _accept)


@router.post("/api/v1/tax/suggestions/dismiss")
async def app_dismiss(request: Request):
    return await app_write(request, TaxError, _dismiss)


@router.get("/api/v1/exemption")
def app_exemption(request: Request, year: str | None = None):
    return app_call(request, TaxError, _exemption, year)


@router.put("/api/v1/exemption/joint")
async def app_joint(request: Request):
    return await app_write(request, TaxError, _joint)


@router.post("/api/v1/exemption/orders")
async def app_order_new(request: Request):
    return await app_write(request, TaxError, _save)


@router.put("/api/v1/exemption/orders/{order_id}")
async def app_order_edit(request: Request, order_id: str):
    return await app_write(request, TaxError, _save, order_id)


@router.delete("/api/v1/exemption/orders/{order_id}")
def app_order_delete(request: Request, order_id: str):
    return app_call(request, TaxError, _delete, order_id)
