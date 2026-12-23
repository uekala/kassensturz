"""HTTP-Routen: Schulden gemeinsam planen, für die Weboberfläche und die App (siehe ``schuldenplan``)."""
from __future__ import annotations

from fastapi import APIRouter, Body, Request

from . import schuldenplan
from .routes_common import app_call, app_write, web_call
from .schuldenplan import DebtPlanError

router = APIRouter()


def _overview(db, view) -> dict:
    return schuldenplan.overview(db, view)


def _save(db, view, payload) -> dict:
    schuldenplan.save(db, view, payload)
    return schuldenplan.overview(db, view)


@router.get("/api/debt-plan")
def web_overview():
    return web_call(DebtPlanError, _overview)


@router.put("/api/debt-plan")
def web_save(body: dict = Body(...)):
    return web_call(DebtPlanError, _save, body)


@router.get("/api/v1/debt-plan")
def app_overview(request: Request):
    return app_call(request, DebtPlanError, _overview)


@router.put("/api/v1/debt-plan")
async def app_save(request: Request):
    return await app_write(request, DebtPlanError, _save)
