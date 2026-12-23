"""Dieselbe Funktion für Weboberfläche und App: Zugang prüfen, Fehler übersetzen.

Eine Funktion bekommt ``(db, view, …)``: ``db`` zum Schreiben, ``view`` mit dem, was die Person sieht. In der
Weboberfläche ist beides dasselbe. Ihre Fehlerklasse trägt ``message`` und ``status``.
"""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import Response

from .db import get_db
from .mobile_api import _error, _json_object, _view
from .mobile_settings import _adult
from .web import _err

_CODES = {404: "not_found", 409: "not_possible"}


def web_call(errors: type[Exception], run, *args):
    db = get_db()
    try:
        return run(db, db, *args)
    except errors as error:
        _err(error.status, error.message)


def app_call(request: Request, errors: type[Exception], run, *args):
    """Nur für Erwachsene mit gekoppeltem Handy."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    try:
        return run(get_db(), _view(device), *args)
    except errors as error:
        return _error(error.status, _CODES.get(error.status, "invalid_request"), error.message)


async def app_write(request: Request, errors: type[Exception], run, *args):
    """Wie ``app_call``, mit dem JSON-Objekt der Anfrage als drittem Argument."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    return app_call(request, errors, run, payload, *args)
