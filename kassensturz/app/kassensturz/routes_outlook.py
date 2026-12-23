"""HTTP-Routen: Jahresvorschau mit „Was wäre, wenn“, für die Weboberfläche und die App (siehe ``outlook``)."""
from __future__ import annotations

from fastapi import APIRouter, Body, Request

from . import outlook
from .outlook import OutlookError
from .routes_common import app_call, app_write, web_call

router = APIRouter()


def _overview(db, view) -> dict:
    return outlook.overview(db, view)


def _save(db, view, payload) -> dict:
    outlook.save(db, view, payload)
    return outlook.overview(db, view)


@router.get("/api/outlook")
def web_overview():
    return web_call(OutlookError, _overview)


@router.put("/api/outlook/changes")
def web_save(body: dict = Body(...)):
    return web_call(OutlookError, _save, body)


@router.get("/api/v1/outlook")
def app_overview(request: Request):
    return app_call(request, OutlookError, _overview)


@router.put("/api/v1/outlook/changes")
async def app_save(request: Request):
    return await app_write(request, OutlookError, _save)
