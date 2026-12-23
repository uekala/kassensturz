"""HTTP-Routen: Vorabpauschale, für die Weboberfläche und die App (siehe ``vorab``)."""
from __future__ import annotations

from fastapi import APIRouter, Body, Request

from . import audit, vorab
from .routes_common import app_call, app_write, web_call
from .vorab import VorabError
from .web import _changed

router = APIRouter()


def _overview(db, view) -> dict:
    return vorab.overview(db, view)


def _position(db, view, payload) -> dict:
    vorab.set_position(db, view, payload)
    audit.subject("Teilfreistellung oder Stückzahl", int(payload["key"].split(":")[0]))
    _changed()
    return vorab.overview(db, view)


def _church(db, view, payload) -> dict:
    vorab.set_church(db, payload.get("church"))
    _changed()
    return vorab.overview(db, view)


def _refresh(db, view) -> dict:
    vorab.refresh(db, force=True)
    _changed()
    return vorab.overview(db, view)


@router.get("/api/vorabpauschale")
def web_overview():
    return web_call(VorabError, _overview)


@router.put("/api/vorabpauschale/position")
def web_position(body: dict = Body(...)):
    return web_call(VorabError, _position, body)


@router.put("/api/vorabpauschale/church")
def web_church(body: dict = Body(...)):
    return web_call(VorabError, _church, body)


@router.post("/api/vorabpauschale/refresh")
def web_refresh():
    return web_call(VorabError, _refresh)


@router.get("/api/v1/vorabpauschale")
def app_overview(request: Request):
    return app_call(request, VorabError, _overview)


@router.put("/api/v1/vorabpauschale/position")
async def app_position(request: Request):
    return await app_write(request, VorabError, _position)


@router.put("/api/v1/vorabpauschale/church")
async def app_church(request: Request):
    return await app_write(request, VorabError, _church)


@router.post("/api/v1/vorabpauschale/refresh")
def app_refresh(request: Request):
    return app_call(request, VorabError, _refresh)
