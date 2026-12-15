"""HTTP-Routen: Positionen eines Depots (Wertpapiere, ETFs, Krypto) und Kurse aus dem Netz."""
from __future__ import annotations

from fastapi import APIRouter, Body

from . import audit, holdings
from .db import get_db
from .web import _changed, _err

router = APIRouter()


def _call(fn, *args):
    try:
        return fn(get_db(), *args)
    except holdings.HoldingError as error:
        _err(error.status, error.message)


@router.get("/api/accounts/{aid}/holdings")
def account_holdings(aid: int):
    if not get_db().one("SELECT 1 FROM accounts WHERE id = ?", (aid,)):
        _err(404, "Konto nicht gefunden.")
    return holdings.for_account(get_db(), aid)


@router.get("/api/holdings/search")
def search(q: str = "", kind: str = "wertpapier"):
    try:
        return {"items": holdings.search(q, kind)}
    except holdings.HoldingError as error:
        _err(error.status, error.message)
    except holdings.PriceError as error:
        _err(502, str(error))


@router.post("/api/accounts/{aid}/holdings")
def add_holding(aid: int, body: dict = Body(...)):
    item = _call(holdings.add, aid, dict(body))
    audit.note(f"Position „{item['name']}“ angelegt", aid)
    _changed()
    return item


@router.patch("/api/holdings/{hid}")
def update_holding(hid: int, body: dict = Body(...)):
    item = _call(holdings.update, hid, dict(body))
    audit.note(f"Position „{item['name']}“ geändert", item["account_id"])
    _changed()
    return item


@router.delete("/api/holdings/{hid}")
def delete_holding(hid: int):
    name = get_db().scalar("SELECT name FROM holdings WHERE id = ?", (hid,))
    aid = _call(holdings.delete, hid)
    audit.note(f"Position „{name}“ gelöscht", aid)
    _changed()
    return {"ok": True}


@router.get("/api/holdings/prices")
def price_state():
    return holdings.price_state(get_db())


@router.post("/api/holdings/prices")
def refresh_prices():
    result = holdings.update_prices(get_db())
    _changed()
    return result
