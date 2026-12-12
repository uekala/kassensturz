"""Verträge in der App wie in der Weboberfläche: Vertragsdaten, Kündigungsvorgänge und Anbieterrecherche.

Die allgemeine Vertragsliste (``/api/v1/contracts``) zeigt bewusst keine Kundennummer und keine
Anbieteranschrift. Ein Erwachsenenhandy darf sie hier ansehen und ändern, so wie es die Weboberfläche
erlaubt. Jeder Schritt eines Kündigungsvorgangs braucht wie im Web eine ausdrückliche Bestätigung;
gesendet wird nichts vom Server, die App übergibt die E-Mail an die Mail-App des Handys.
"""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from . import contracts, household, routes_contracts, services
from .db import get_db, now_iso
from .mobile_api import _error, _json_object, _not_found, _view
from .mobile_settings import _adult, _from_http

router = APIRouter()

MAX_TEXT = 1000
EVENT_STATUS_PENDING = ("prepared", "handed_off", "sent")
DETAIL_FIELDS = ("name", "customer_no", "notice_months", "contract_end", "provider_email", "provider_address",
                 "notes", "cancel_effective")


def _visible(request: Request, key: str):
    """Ein Erwachsenenhandy, das diesen Vertrag sieht; sonst die passende Fehlerantwort."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    if not key or len(key) > 200 or not household.sees_contract(get_db(), device.person_id, key):
        return _not_found("Vertrag")
    return device


def _events(key: str) -> list[dict]:
    return get_db().query(
        "SELECT id, mode, status, prepared_at, handed_off_at, user_confirmed_sent_at, provider_confirmed_at, "
        "aborted_at, notes FROM cancellation_events WHERE contract_key = ? ORDER BY prepared_at DESC, id DESC",
        (key,),
    )


def _details(key: str) -> dict:
    db = get_db()
    row = db.one("SELECT * FROM contracts WHERE key = ?", (key,))
    contact = routes_contracts.cancellation_contact_get(key)
    return {
        "key": key,
        "name": row.get("name"),
        "kind": row.get("kind"),
        "status": row.get("status"),
        "manual": bool(row.get("manual")),
        "customer_no": row.get("customer_no"),
        "notice_months": row.get("notice_months"),
        "contract_end": row.get("contract_end"),
        "provider_email": row.get("provider_email"),
        "provider_address": row.get("provider_address"),
        "notes": row.get("notes"),
        "cancel_effective": row.get("cancel_effective"),
        "cancelled_on": row.get("cancelled_on"),
        "events": _events(key),
        "contact": contact["contact"],
        "sources": contact["sources"],
    }


def _text(value, limit: int) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError
    return value.strip()[:limit] or None


def _iso_date(value) -> str | None:
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise ValueError
    return date.fromisoformat(value).isoformat()


# --- Vertragsdaten ------------------------------------------------------------

@router.get("/api/v1/contracts/hidden")
def hidden_contracts(request: Request):
    """Ausgeblendete Zahlungen, damit man sie wieder einblenden kann (wie „ausgeblendete Zahlungen“ im Web)."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    rows = contracts.list_contracts(_view(device))
    return {"items": [{"key": c["key"], "name": c.get("name"), "kind": c.get("kind"),
                       "amount_cents": int(c.get("amount_cents") or 0), "interval": c.get("interval")}
                      for c in rows if c.get("status") == "ignored"]}


@router.get("/api/v1/cancellations/pending")
def pending_cancellations(request: Request):
    """Offene Kündigungsvorgänge: vorbereitet, an die Mail-App übergeben oder verschickt ohne Bestätigung."""
    device = _adult(request)
    if isinstance(device, Response):
        return device
    db = get_db()
    rows = db.query(
        "SELECT e.id, e.contract_key, e.mode, e.status, e.prepared_at, e.handed_off_at, e.user_confirmed_sent_at, "
        "c.name AS contract_name FROM cancellation_events e JOIN contracts c ON c.key = e.contract_key "
        "WHERE e.status IN ('prepared', 'handed_off', 'sent') AND c.status NOT IN ('cancelled', 'ignored') "
        "ORDER BY e.prepared_at ASC, e.id ASC"
    )
    return {"items": [r for r in rows if household.sees_contract(db, device.person_id, r["contract_key"])]}


@router.get("/api/v1/contracts/{key:path}/details")
def contract_details(key: str, request: Request):
    device = _visible(request, key)
    if isinstance(device, Response):
        return device
    return _details(key)


@router.put("/api/v1/contracts/{key:path}/details")
async def update_contract_details(key: str, request: Request):
    """Kundennummer, Frist, Vertragsende, Anbieterkontakt, Notizen und „gekündigt zum“ wie im Web ändern."""
    device = _visible(request, key)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if not payload or set(payload) - set(DETAIL_FIELDS):
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    data: dict = {}
    try:
        for field in ("customer_no", "notes", "provider_address", "provider_email"):
            if field in payload:
                data[field] = _text(payload[field], MAX_TEXT if field != "customer_no" else 100)
        if "name" in payload:
            name = _text(payload["name"], 60)
            if not name:
                return _error(400, "invalid_request", "Der Name fehlt.")
            data["name"] = name
        for field in ("contract_end", "cancel_effective"):
            if field in payload:
                data[field] = _iso_date(payload[field])
        if "notice_months" in payload:
            months = payload["notice_months"]
            if months is not None and (isinstance(months, bool) or not isinstance(months, int) or not 0 <= months <= 60):
                raise ValueError
            data["notice_months"] = months
    except ValueError:
        return _error(400, "invalid_request", "Eine Angabe ist ungültig.")
    email = data.get("provider_email")
    if email and ("@" not in email or any(ch.isspace() for ch in email)):
        return _error(400, "invalid_request", "Die E-Mail-Adresse ist ungültig.")
    data["updated"] = now_iso()
    get_db().update("contracts", "key", key, data)
    services.schedule_refresh()
    return _details(key)


# --- Kündigungsvorgänge -------------------------------------------------------

def _event_call(key: str, call):
    try:
        return {"event": call(), "details": _details(key)}
    except HTTPException as error:
        return _from_http(error)


@router.post("/api/v1/contracts/{key:path}/cancellations")
async def start_cancellation(key: str, request: Request):
    """Einen Kündigungsvorgang anlegen und gleich als „an die Mail-App übergeben“ vermerken.

    Die App öffnet danach die Mail-App; verschickt ist die Kündigung erst, wenn der Nutzer das bestätigt."""
    device = _visible(request, key)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None or set(payload) - {"mode", "notes"}:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    if payload.get("mode", "ordinary") not in ("ordinary", "extraordinary", "withdrawal"):
        return _error(400, "invalid_request", "Unbekannte Kündigungsart.")
    if payload.get("notes") is not None and not isinstance(payload["notes"], str):
        return _error(400, "invalid_request", "Ungültige Notiz.")

    def run():
        event = routes_contracts.cancellation_event_create(key, payload)
        return routes_contracts.cancellation_event_handoff(key, event["id"])

    return _event_call(key, run)


def _confirmed(payload: dict | None, flag: str) -> bool:
    return isinstance(payload, dict) and set(payload) == {flag} and payload[flag] is True


@router.post("/api/v1/contracts/{key:path}/cancellations/{event_id}/sent")
async def cancellation_sent(key: str, event_id: int, request: Request):
    device = _visible(request, key)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if not _confirmed(payload, "user_confirmed_sent"):
        return _error(400, "invalid_request", "Bitte bestätige ausdrücklich, dass du die Kündigung versendet hast.")
    return _event_call(key, lambda: routes_contracts.cancellation_event_confirm_sent(key, event_id, payload))


@router.post("/api/v1/contracts/{key:path}/cancellations/{event_id}/abort")
async def cancellation_abort(key: str, event_id: int, request: Request):
    device = _visible(request, key)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if not _confirmed(payload, "user_confirmed_aborted"):
        return _error(400, "invalid_request", "Bitte bestätige ausdrücklich, dass du den Vorgang abbrechen möchtest.")
    return _event_call(key, lambda: routes_contracts.cancellation_event_abort(key, event_id, payload))


@router.post("/api/v1/contracts/{key:path}/cancellations/{event_id}/received")
async def cancellation_received(key: str, event_id: int, request: Request):
    device = _visible(request, key)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if not _confirmed(payload, "user_confirmed_received"):
        return _error(400, "invalid_request", "Bitte bestätige ausdrücklich den Erhalt der Anbieterbestätigung.")
    return _event_call(key, lambda: routes_contracts.cancellation_event_confirm_received(key, event_id, payload))


# --- Anbieter recherchieren ---------------------------------------------------

def _url_payload(payload) -> str | None:
    if not isinstance(payload, dict) or set(payload) != {"url"} or not isinstance(payload["url"], str):
        return None
    url = payload["url"].strip()
    return url if 0 < len(url) <= 2048 else None


@router.post("/api/v1/contracts/{key:path}/research")
def research(key: str, request: Request):
    """Suchtreffer für offizielle Kontakt- und Kündigungsseiten; nichts davon gilt als geprüft."""
    device = _visible(request, key)
    if isinstance(device, Response):
        return device
    try:
        return routes_contracts.cancellation_research(key)
    except HTTPException as error:
        return _from_http(error)


@router.post("/api/v1/contracts/{key:path}/source-check")
async def source_check(key: str, request: Request):
    device = _visible(request, key)
    if isinstance(device, Response):
        return device
    url = _url_payload(await _json_object(request))
    if url is None:
        return _error(400, "invalid_request", "Ungültige Adresse.")
    try:
        return routes_contracts.cancellation_source_check(key, {"url": url})
    except HTTPException as error:
        return _from_http(error)


@router.post("/api/v1/contracts/{key:path}/page-evidence")
async def page_evidence(key: str, request: Request):
    device = _visible(request, key)
    if isinstance(device, Response):
        return device
    url = _url_payload(await _json_object(request))
    if url is None:
        return _error(400, "invalid_request", "Ungültige Adresse.")
    try:
        return routes_contracts.cancellation_page_evidence(key, {"url": url})
    except HTTPException as error:
        return _from_http(error)


def _sources(raw) -> list[dict] | None:
    if not isinstance(raw, list) or len(raw) > 20:
        return None
    result = []
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get("url"), str) or not isinstance(item.get("title"), str):
            return None
        excerpt = item.get("snippet")
        result.append({"title": item["title"], "url": item["url"], "source_type": "search_candidate",
                       "excerpt": excerpt if isinstance(excerpt, str) else None})
    return result


def _store_sources(key: str, sources: list[dict]) -> None:
    """Wie „Quellen als ungeprüft speichern“ im Web; der Kontakt im Vertrag bleibt, wie er ist."""
    contract = get_db().one("SELECT provider_email, provider_address FROM contracts WHERE key = ?", (key,))
    routes_contracts.cancellation_contact_put(key, {
        "email": contract.get("provider_email") or "", "postal_address": contract.get("provider_address") or "",
        "status": "unverified", "sources": sources,
    })


@router.put("/api/v1/contracts/{key:path}/contact")
async def save_sources(key: str, request: Request):
    device = _visible(request, key)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    sources = _sources(payload.get("sources")) if isinstance(payload, dict) and set(payload) == {"sources"} else None
    if not sources:
        return _error(400, "invalid_request", "Ungültige Quellen.")
    try:
        _store_sources(key, sources)
    except HTTPException as error:
        return _from_http(error)
    return _details(key)


@router.post("/api/v1/contracts/{key:path}/contact/confirm")
async def confirm_contact(key: str, request: Request):
    """Vom Nutzer auf der Anbieterseite selbst geprüfte Kontaktangaben übernehmen, wie im Web.

    Ein im Vertrag schon eingetragener, anderer Kontakt wird nie überschrieben (409)."""
    device = _visible(request, key)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    allowed = {"sources", "source_url", "email", "postal_address", "cancellation_url", "user_confirmed"}
    if not isinstance(payload, dict) or set(payload) - allowed:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    if payload.get("user_confirmed") is not True:
        return _error(400, "invalid_request",
                      "Bitte bestätige ausdrücklich, dass du die Angaben auf der Anbieterquelle selbst geprüft hast.")
    texts = {k: payload.get(k) for k in ("source_url", "email", "postal_address", "cancellation_url")}
    if any(v is not None and not isinstance(v, str) for v in texts.values()):
        return _error(400, "invalid_request", "Ungültige Angaben.")
    if not any((texts.get(k) or "").strip() for k in ("email", "postal_address", "cancellation_url")):
        return _error(400, "invalid_request", "Bitte mindestens eine Kontaktangabe eintragen.")
    sources = _sources(payload.get("sources") or [])
    if sources is None:
        return _error(400, "invalid_request", "Ungültige Quellen.")
    try:
        if sources:
            _store_sources(key, sources)
        result = routes_contracts.cancellation_contact_confirm(key, {**texts, "user_confirmed": True})
    except HTTPException as error:
        return _from_http(error)
    services.schedule_refresh()
    return {"contract_fields_updated": result["contract_fields_updated"], "details": _details(key)}
