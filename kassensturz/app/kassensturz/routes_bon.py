"""HTTP-Routen: Kassenbon nach Artikeln aufteilen, für die Weboberfläche und die App (siehe ``bon_artikel``)."""
from __future__ import annotations

from fastapi import APIRouter, Body, Request

from . import audit, bon_artikel, services
from .bon_artikel import BonError
from .routes_common import app_call, app_write, web_call

router = APIRouter()


def _read(db, view, tx_id) -> dict:
    return bon_artikel.read(db, view, tx_id)


def _apply(db, view, payload, tx_id) -> dict:
    result = bon_artikel.apply(db, view, tx_id, payload)
    tx = db.one("SELECT * FROM transactions WHERE id = ?", (tx_id,))
    count = len(result["splits"])
    audit.note(f"{audit.tx_label(tx)}: " + (f"nach Artikeln aufgeteilt in {count} {'Teil' if count == 1 else 'Teile'}"
                                            if count else "Aufteilung entfernt"), tx["account_id"])
    services.schedule_refresh()
    return result


@router.get("/api/transactions/{tx_id}/receipt-items")
def web_read(tx_id: int):
    return web_call(BonError, _read, tx_id)


@router.put("/api/transactions/{tx_id}/receipt-items")
def web_apply(tx_id: int, body: dict = Body(...)):
    return web_call(BonError, _apply, body, tx_id)


@router.get("/api/v1/transactions/{tx_id}/receipt-items")
def app_read(tx_id: int, request: Request):
    return app_call(request, BonError, _read, tx_id)


@router.put("/api/v1/transactions/{tx_id}/receipt-items")
async def app_apply(tx_id: int, request: Request):
    return await app_write(request, BonError, _apply, tx_id)
