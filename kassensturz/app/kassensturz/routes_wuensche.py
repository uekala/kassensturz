"""HTTP-Routen: Wunschliste mit Bedenkzeit, für die Weboberfläche und die App (siehe ``wuensche``)."""
from __future__ import annotations

from fastapi import APIRouter, Body, Request
from fastapi.responses import Response

from . import services, wuensche
from .db import get_db
from .mobile_api import _error, _json_object
from .mobile_settings import _adult
from .web import _err

router = APIRouter()


def _run(person, change=None, *args) -> dict:
    db = get_db()
    if change is not None:
        change(db, *args, person)
        services.schedule_refresh()
    return wuensche.overview(db, person)


def _web(change=None, *args) -> dict:
    try:
        return _run(wuensche.EVERYONE, change, *args)
    except wuensche.WishError as error:
        _err(error.status, error.message)


async def _app(request: Request, change=None, *args, body: bool = False):
    """Nur für Erwachsene; jede Person sieht und ändert nur ihre Wünsche und die ohne Besitzer."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    if body:
        payload = await _json_object(request)
        if payload is None:
            return _error(400, "invalid_request", "Ungültige Anfrage.")
        args = (*args, payload)
    try:
        return _run(device.person_id, change, *args)
    except wuensche.WishError as error:
        code = {404: "not_found", 409: "not_possible"}.get(error.status, "invalid_request")
        return _error(error.status, code, error.message)


@router.get("/api/wishes")
def web_list():
    return _web()


@router.post("/api/wishes")
def web_create(body: dict = Body(...)):
    return _web(wuensche.create, body)


@router.post("/api/wishes/{wish_id}/{action}")
def web_act(wish_id: int, action: str, body: dict = Body(default={})):
    return _web(wuensche.act, wish_id, action, body)


@router.delete("/api/wishes/{wish_id}")
def web_delete(wish_id: int):
    return _web(wuensche.delete, wish_id)


@router.get("/api/v1/wishes")
async def app_list(request: Request):
    return await _app(request)


@router.post("/api/v1/wishes")
async def app_create(request: Request):
    return await _app(request, wuensche.create, body=True)


@router.post("/api/v1/wishes/{wish_id}/{action}")
async def app_act(wish_id: int, action: str, request: Request):
    return await _app(request, wuensche.act, wish_id, action, body=True)


@router.delete("/api/v1/wishes/{wish_id}")
async def app_delete(wish_id: int, request: Request):
    return await _app(request, wuensche.delete, wish_id)
