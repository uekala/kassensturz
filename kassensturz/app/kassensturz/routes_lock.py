"""Routen der PIN-Sperre der Weboberfläche (siehe web_lock)."""
from __future__ import annotations

from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse

from . import audit, options, web_lock
from .db import get_db

router = APIRouter()
_NO_STORE = {"Cache-Control": "no-store"}


def _token(request: Request) -> str | None:
    return request.headers.get("x-kassensturz-unlock") or request.cookies.get(web_lock.COOKIE)


def _reset_active() -> bool:
    return bool(options.load().get("web_pin_reset"))


def _state(request: Request, token: str | None = None) -> dict:
    db = get_db()
    enabled = web_lock.enabled(db)
    current = token or _token(request)
    return {"enabled": enabled,
            "unlocked": (not enabled) or web_lock.session_valid(db, current, touch=False),
            "idle_minutes": web_lock.idle_minutes(db), "idle_choices": list(web_lock.IDLE_CHOICES),
            "reset_active": _reset_active()}


def _cookie_path(request: Request) -> str:
    # Hinter dem Home-Assistant-Ingress gilt das Cookie nur für den Pfad dieser App.
    prefix = (request.headers.get("x-ingress-path") or "").rstrip("/")
    return (prefix if prefix.startswith("/") else "") + "/"


def _with_session(request: Request, body: dict, token: str | None) -> JSONResponse:
    response = JSONResponse(body, headers=_NO_STORE)
    if token:
        response.set_cookie(web_lock.COOKIE, token, httponly=True, samesite="strict", path=_cookie_path(request),
                            secure=request.url.scheme == "https"
                            or request.headers.get("x-forwarded-proto", "").lower() == "https")
    else:
        response.delete_cookie(web_lock.COOKIE, path=_cookie_path(request))
    return response


def _refusal(err: web_lock.LockError) -> JSONResponse:
    headers = dict(_NO_STORE)
    if err.retry_after:
        headers["Retry-After"] = str(err.retry_after)
    return JSONResponse({"detail": str(err)}, status_code=err.status, headers=headers)


@router.get("/api/lock")
def lock_state(request: Request):
    return JSONResponse(_state(request), headers=_NO_STORE)


@router.post("/api/lock/unlock")
def lock_unlock(request: Request, body: dict = Body(...)):
    try:
        token = web_lock.unlock(get_db(), str(body.get("pin") or ""))
    except web_lock.LockError as err:
        return _refusal(err)
    return _with_session(request, {**_state(request, token), "token": token}, token)


@router.post("/api/lock/lock")
def lock_now(request: Request):
    web_lock.lock(_token(request))
    return _with_session(request, {**_state(request), "unlocked": not web_lock.enabled(get_db())}, None)


@router.put("/api/lock")
def lock_change(request: Request, body: dict = Body(...)):
    """PIN setzen, ändern oder entfernen (``pin: null``) und die Zeit bis zur Auto-Sperre wählen."""
    db = get_db()
    token = _token(request)
    if web_lock.enabled(db) and not web_lock.session_valid(db, token):
        return JSONResponse({"detail": "Kassensturz ist gesperrt.", "locked": True}, status_code=423,
                            headers=_NO_STORE)
    try:
        if "idle_minutes" in body:
            web_lock.set_idle_minutes(db, body["idle_minutes"])
        if "pin" in body:
            new = body["pin"]
            token = web_lock.change(db, current=body.get("current_pin"), new=None if new is None else str(new),
                                    reset_active=_reset_active())
            audit.subject("PIN eingerichtet oder geändert" if token else "PIN entfernt")
            return _with_session(request, {**_state(request, token), "token": token}, token)
    except web_lock.LockError as err:
        return _refusal(err)
    return JSONResponse(_state(request), headers=_NO_STORE)
