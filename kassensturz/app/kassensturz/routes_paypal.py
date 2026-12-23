"""HTTP-Routen: PayPal „Später bezahlen“, für die Weboberfläche und die App (siehe ``paypal_credit``)."""
from __future__ import annotations

from fastapi import APIRouter, Body, Request

from . import audit, paypal_credit
from .paypal_credit import CreditError
from .routes_common import app_call, app_write, web_call
from .web import _changed

router = APIRouter()


def _overview(db, view) -> dict:
    return paypal_credit.overview(view)


def _create(db, view, payload) -> dict:
    paypal_credit.create(db, view, payload)
    audit.subject(payload["payee"], payload["account_id"])
    _changed()
    return paypal_credit.overview(view)


def _update(db, view, payload, credit_id: int) -> dict:
    row = paypal_credit.update(db, view, credit_id, payload)
    audit.subject(row["payee"], row["account_id"])
    _changed()
    return paypal_credit.overview(view)


def _delete(db, view, credit_id: int) -> dict:
    row = paypal_credit.delete(db, view, credit_id)
    audit.subject(row["payee"], row["account_id"])
    _changed()
    return paypal_credit.overview(view)


@router.get("/api/paypal-credit")
def web_overview():
    return web_call(CreditError, _overview)


@router.post("/api/paypal-credit")
def web_create(body: dict = Body(...)):
    return web_call(CreditError, _create, body)


@router.patch("/api/paypal-credit/{credit_id}")
def web_update(credit_id: int, body: dict = Body(...)):
    return web_call(CreditError, _update, body, credit_id)


@router.delete("/api/paypal-credit/{credit_id}")
def web_delete(credit_id: int):
    return web_call(CreditError, _delete, credit_id)


@router.get("/api/v1/paypal-credit")
def app_overview(request: Request):
    return app_call(request, CreditError, _overview)


@router.post("/api/v1/paypal-credit")
async def app_create(request: Request):
    return await app_write(request, CreditError, _create)


@router.patch("/api/v1/paypal-credit/{credit_id}")
async def app_update(request: Request, credit_id: int):
    return await app_write(request, CreditError, _update, credit_id)


@router.delete("/api/v1/paypal-credit/{credit_id}")
def app_delete(request: Request, credit_id: int):
    return app_call(request, CreditError, _delete, credit_id)
