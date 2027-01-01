"""HTTP-Routen der versionierten, per Gerät angemeldeten API für die Handy-App.

Verwaltungsrouten für Kopplung und Geräte sind auf die Ingress-Gegenstelle von
Home Assistant oder Loopback beschränkt. Routen der Handy-App verlangen gültige
Gerätezugangsdaten. Transport und Netzzulassung setzt die Middleware in main durch.
"""
from __future__ import annotations

import base64
import json
import re
from datetime import date
from typing import Any
from urllib.parse import urlsplit

import qrcode
from fastapi import APIRouter, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response
from qrcode.image.svg import SvgPathImage

from . import (
    account_details,
    analytics,
    anomalies,
    audit,
    banksync,
    budget_strategy,
    categorize,
    charging,
    contract_links,
    expected,
    holdings,
    household,
    importers,
    kategorien,
    landeswaehrung,
    ledger,
    loans,
    mobile_import,
    mobile_read,
    mobile_write,
    openbanking,
    options,
    papers,
    payees,
    planned,
    projects,
    receipt_scan,
    report,
    savings,
    services,
    sharing,
    wuensche,
)
from .db import get_db, now_iso
from .mobile_auth import (
    InvalidCredential,
    MobileAuthService,
    PairingLimitReached,
    PairingRejected,
)
from .mobile_security import address_in_networks, parse_trusted_proxy_networks, socket_peer
from .util import euro

router = APIRouter()
CAPABILITIES = (
    "overview",
    "transactions",
    "accounts",
    "accounts.presentation",
    "categories",
    "contracts",
    "transactions.write",
    "transactions.search",
    "stats",
    "budgets.write",
    "contracts.write",
    "categories.learn",
    "afford",
    "review",
    "goals",
    "tax",
    "receipts",
    "warranty",
    "accounts.write",
    "sync",
    "triage",
    "budgets.suggest",
    "news",
    "papers",
    "networth",
    "household",
    "household.sharing",
    "budgets.own",
    # Hinweise erledigen, geplante Ausgaben und erwartete Eingänge anlegen und abhaken
    "plans",
    # Projekte ansehen und Buchungen zuordnen; Tilgungsplan der Kredite
    "projects",
    "loans",
    # Alle Kredite auf einen Blick mit Tilgungsverlauf (GET /api/v1/loans)
    "loans.list",
    # Kredit mit dem Empfänger seiner Rate verknüpfen (PUT /api/v1/accounts/{id}/loan/payee)
    "loans.link",
    # Dispo-Rahmen und -Zins eines Girokontos (PATCH /api/v1/accounts/{id}, Feld overdraft in der Kontenliste)
    "accounts.overdraft",
    # Dispozins der Bank im Netz suchen (GET /api/v1/accounts/{id}/overdraft-rate)
    "accounts.overdraft.search",
    # Immobilie zusätzlich in Landeswährung (PATCH /api/v1/accounts/{id}, Feld local_value in der Kontenliste)
    "accounts.local_currency",
    # Prognose je Girokonto mit Bestandteilen (GET /api/v1/accounts/{id}/forecast)
    "accounts.forecast",
    # Regelmäßige Umbuchungen anlegen, bestätigen, ausschließen (GET/POST /api/v1/transfers)
    "transfers",
    # Änderungsprotokoll lesen
    "changes",
    # Umsätze und Auswertung nach „Ich“ und „Gemeinsam“ trennen
    "parts",
    # Eine ablaufende Bankfreigabe (Enable Banking) erneuern
    "banks.renew",
    # Wert eines Depots oder Restschuld eines Kredits eintragen
    "accounts.value",
    # Rückfragen der Bank beim Abruf (TAN, Freigabe, Verfahren) am Handy beantworten
    "sync.tan",
    # Ladevorgänge aus Ladecockpit an Buchungen und in der Auswertung
    "charging",
    # Jahresrückblick mit Vergleich zum Vorjahr
    "year",
    # Monatsbericht und Jahresrückblick als PDF
    "report",
    # Kontoauszug-Datei vom Handy importieren
    "import",
    # Konten jeder Art anlegen, umbenennen, ausblenden; Zins und Rate eines Kredits
    "accounts.manage",
    # Projekte, Sparziele und Kategorien anlegen und ändern; Gelerntes ansehen und vergessen
    "manage",
    # Alle Buchungen bei einem Empfänger mit Summen im Monat und im Jahr
    "payee",
    # Kassenbon lesen: Betrag, Datum, Geschäft und passende Buchungen
    "receipts.scan",
    # Mehrere Buchungen auf einmal einer Kategorie oder einem Projekt zuordnen
    "transactions.bulk",
    # Alle Vorschläge in „Zuordnen“ auf einmal übernehmen
    "triage.accept",
    # Eigene Regeln ansehen, anlegen, an- und ausschalten und löschen
    "rules",
    # Eine Buchung auf mehrere Kategorien aufteilen
    "transactions.split",
    # Eine geprüfte Abweichung des Kontostands zurücksetzen
    "accounts.drift",
    # Positionen eines Depots (Wertpapiere, ETFs, Krypto) ansehen und von Hand pflegen, Kurse holen
    "holdings",
    # Einkommen ansehen, von Hand anlegen, ändern, löschen und das Hauptgehalt wählen
    "incomes",
    # Einkommen der letzten zwölf Monate (GET /api/v1/incomes/history)
    "incomes.history",
    # Verträge und Budgets der letzten zwölf Monate (GET /api/v1/contracts/history, GET /api/v1/budgets/history)
    "planning.history",
    # Ähnliche Empfänger zusammengefasst; Schreibweisen ansehen, trennen und wieder zusammenfassen
    "payee.group",
    # Alltagsrate aufschlüsseln, Empfänger herausnehmen (/api/v1/forecast/everyday)
    "everyday",
    # Hinweis zu einer Kreditkarte in Raten: aus der Prognose nehmen oder so lassen (/api/v1/hints/dismiss)
    "hints",
    # Geplante Ausgaben ändern (PATCH /api/v1/planned/{id}); Geplantes und Erwartetes mit einer Buchung abhaken
    "plans.edit",
    # Kategorie wieder automatisch (POST /api/v1/transactions/{id}/reset), Regel vorschlagen (GET …/suggest-rule)
    "transactions.reset",
    # Projekt löschen und alle Treffer einer Suche zuordnen (DELETE /api/v1/projects/{id}, POST …/assign)
    "projects.manage",
    # Offene Ladevorgänge einer Abbuchung zuordnen (/api/v1/charging/unlinked, …/suggestions, …/link)
    "charging.link",
    # Einstellungen wie im Web: Angaben für Kündigungen, Puffer, Monatsart, Ähnlichkeit (GET/PUT /api/v1/settings)
    "settings",
    # Personen des Haushalts anlegen, ändern, entfernen und ihre Budgets (/api/v1/persons)
    "persons",
    # Zahlungskalender ein- und ausschalten, Adresse erneuern (/api/v1/calendar)
    "calendar",
    # Gekoppelte Geräte ansehen und andere abmelden (/api/v1/devices)
    "devices",
    # Alle sichtbaren Buchungen als CSV (/api/v1/export.csv)
    "export",
    # Sicherung prüfen und Wiederherstellung proben (/api/v1/health/...)
    "health.check",
    # Vertragsdaten, Kündigungsvorgänge und Anbieterrecherche wie im Web (/api/v1/contracts/{key}/details, …)
    "contracts.manage",
    # Konto löschen und ausgeblendete wieder einblenden (DELETE /api/v1/accounts/{id}, …/hidden, …/show)
    "accounts.delete",
    # Eingangsordner ansehen, prüfen, Dateien importieren oder löschen (/api/v1/inbox)
    "inbox",
    # Datei mit Spaltenzuordnung importieren (/api/v1/import/analyze, …/remap, …/commit)
    "import.mapping",
    # Umstieg von Finanzguru: Export zuordnen, abgleichen, übernehmen (/api/v1/import/finanzguru/...)
    "import.finanzguru",
    # Neue Bank über Open Banking verbinden und Verbindungen trennen (/api/v1/banks, …/connect)
    "banks.connect",
    # Budgets nach Strategie wie 50/30/20 aufteilen, Plan und Ist (GET/POST /api/v1/budget-strategy)
    "budgets.strategy",
    # Buchung oder ganze Reihe einem Vertrag zuordnen (GET/PUT /api/v1/transactions/{id}/contract)
    "contracts.assign",
    # Aus einer Buchung einen Vertrag anlegen (GET …/contract/draft, POST /api/v1/transactions/{id}/contract)
    "contracts.from_transaction",
    # Eigene Kategorien verschieben und löschen (PATCH mit parent_id, DELETE /api/v1/categories/{id})
    "categories.manage",
    # Monatsmedaille, Abzeichen und Wochen-Challenge (/api/v1/rewards, …/seen, …/challenge)
    "rewards",
    # Mitteilungen selbst abholen statt über Home Assistant (PUT /api/v1/notices, GET …/new)
    "notices",
    # Kategorie für alle Buchungen einer Gegenstelle setzen (PUT /api/v1/transactions/{id}/payee-category)
    "payee.category",
    # Buchungen für die Steuererklärung vorschlagen und gesammelt übernehmen (/api/v1/tax/suggestions)
    "tax.suggestions",
    # Freistellungsaufträge je Bank und was davon verbraucht ist (/api/v1/exemption)
    "exemption",
    # Vorabpauschale: Steuer auf Fonds, die die Bank im Januar einzieht (/api/v1/vorabpauschale)
    "vorabpauschale",
    # Jahresvorschau mit „Was wäre, wenn“ (/api/v1/outlook)
    "outlook",
    # Kredite, Dispo, Kreditkarten und PayPal-Raten in einem Tilgungsplan (/api/v1/debt-plan)
    "debt.plan",
    # Kassenbon nach Artikeln aufteilen (/api/v1/transactions/{id}/receipt-items)
    "receipts.items",
    # Käufe mit PayPal „Später bezahlen“, ihre Raten und was offen ist (/api/v1/paypal-credit)
    "paypal.credit",
    # Wunschliste mit Bedenkzeit (/api/v1/wishes)
    "wishes",
    # Nach einem Kauf den Rest des Budgets melden (PUT /api/v1/budgets/{id}/brake)
    "budgets.brake",
    # Eine geplante Zahlung ändern, ausfallen lassen oder anders zuordnen (POST /api/v1/upcoming/change)
    "upcoming.edit",
)
# Was das Handy eines Kindes bekommt: sein eigenes Konto lesen, nichts, was schreibt.
CHILD_CAPABILITIES = ("overview", "transactions", "accounts", "categories", "transactions.search", "stats", "goals",
                      "news", "networth", "household", "payee")
INGRESS_IP = "172.30.32.2"
# Was auch das Handy eines Kindes darf, obwohl es sonst nur liest
READ_ONLY_ALLOWED = ("/api/v1/auth/logout", "/api/v1/news/seen")
MAX_PAIRING_SECRET_LENGTH = 128
MAX_TOKEN_LENGTH = 128
TRUSTED_PROXY_NETWORKS = parse_trusted_proxy_networks(
    options.network_security_settings()["trusted_proxies"]
)


def _error(
    status: int,
    code: str,
    message: str,
    *,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message}},
        status_code=status,
        headers=headers,
    )


def _auth_service() -> MobileAuthService:
    return MobileAuthService(get_db())


def _configured_mobile_server_url(key: str = "mobile_server_url") -> str | None:
    """Return a strict HTTPS origin configured for mobile pairing QR codes.

    With ``key="mobile_server_url_intern"`` the optional address on the home network.
    """
    value = options.load().get(key, "") or ""
    if not isinstance(value, str):
        raise ValueError("Mobile server URL must be a string.")
    value = value.strip()
    if not value:
        return None

    try:
        parsed = urlsplit(value)
        _ = parsed.port
    except ValueError as exc:
        raise ValueError("Mobile server URL is invalid.") from exc

    if (
        parsed.scheme.lower() != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or (parsed.path not in ("", "/"))
    ):
        raise ValueError("Mobile server URL must be an HTTPS origin without path.")
    return f"https://{parsed.netloc}".rstrip("/")


def _pairing_qr_svg_base64(payload: str) -> str:
    """Ein eigenständiges SVG-QR-Bild ohne fremden Dienst erzeugen."""
    code = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=6,
        border=4,
    )
    code.add_data(payload)
    code.make(fit=True)
    image = code.make_image(image_factory=SvgPathImage)
    svg = image.to_string(encoding="unicode")
    return base64.b64encode(svg.encode("utf-8")).decode("ascii")


async def _json_object(request: Request) -> dict[str, Any] | None:
    try:
        payload = await request.json()
    except Exception:
        return None
    return payload if isinstance(payload, dict) else None


def _local_admin_allowed(request: Request) -> bool:
    """Eine identifizierte, nur für Admins geltende HA-Ingress-Sitzung oder lokalen Zugriff verlangen."""
    # Eigenständiger Betrieb: Die Middleware hat Benutzername und Passwort schon geprüft und
    # merkt das an der Anfrage selbst vor; von außen lässt sich dieser Zustand nicht setzen.
    if getattr(request.state, "web_login_user", None):
        return True
    peer = socket_peer(request)
    # Ein vertrauenswürdiger Reverse-Proxy kann sich selbst über Loopback verbinden. Eine über das
    # Tailnet weitergeleitete Anfrage nicht für eine lokale Admin-Sitzung von HA halten.
    if address_in_networks(peer, TRUSTED_PROXY_NETWORKS):
        return False
    if peer is None:
        return False
    if peer.compressed == INGRESS_IP:
        # Der Supervisor entfernt nicht vertrauenswürdige Kopien dieser Header und setzt
        # X-Remote-User-Id für die angemeldete Ingress-Sitzung. Das Add-on deklariert
        # außerdem panel_admin: true, sodass nur Admins von HA eine bekommen.
        user_id = request.headers.get("x-remote-user-id", "").strip()
        return bool(user_id)
    return peer.is_loopback


# Was die App an einer Buchung ändern kann, in Worten fürs Änderungsprotokoll.
_TX_FIELDS = {"category_id": "Kategorie", "note": "Notiz", "amount_cents": "Betrag", "booking_date": "Datum",
              "counterparty": "Empfänger", "purpose": "Zweck", "account_id": "Konto"}


def _note_tx_change(before: dict | None, payload: dict) -> None:
    if not before:
        return
    after = get_db().one("SELECT * FROM transactions WHERE id = ?", (before["id"],)) or before
    parts = []
    for field, word in _TX_FIELDS.items():
        if field not in payload or after.get(field) == before.get(field):
            continue
        if field == "category_id":
            parts.append(f"Kategorie „{get_db().scalar('SELECT name FROM categories WHERE id = ?', (after['category_id'],))}“")
        elif field == "note":
            parts.append("Notiz geändert" if after.get("note") else "Notiz gelöscht")
        else:
            parts.append(f"{word} geändert")
    if parts:
        audit.note(f"{audit.tx_label(before)}: {', '.join(parts)}", before["account_id"])
    else:
        audit.skip()


def _note_tx(tx_id: int, what: str) -> None:
    row = get_db().one("SELECT * FROM transactions WHERE id = ?", (tx_id,))
    if row:
        audit.note(f"{audit.tx_label(row)}: {what}", row["account_id"])


def _view(device):
    """Was dieses Gerät lesen darf: die Konten seiner Person und die gemeinsamen."""
    return household.view(get_db(), device.person_id)


PARTS = {"own", "shared"}


def _part_view(device, part: str | None):
    """Die Sicht des Geräts, auf Wunsch nur die eigenen ("own") oder nur die gemeinsamen Konten ("shared").

    Ein Kind sieht ohnehin nur das Eigene; für Kinderhandys und Geräte ohne Person gibt es keine Teile.
    ``None`` zurück heißt: ungültiger Wunsch."""
    if not part or part == "all":
        return _view(device)
    db = get_db()
    if part not in PARTS or device.person_id is None or household.profile(db, device.person_id)["read_only"]:
        return None
    return db.part(part, device.person_id) if part == "own" else db.part("shared")


def _not_found(what: str) -> JSONResponse:
    # Dieselbe Antwort wie für etwas, das es nicht gibt: Fremde Konten verraten sich nicht.
    return _error(404, "not_found", f"{what} nicht gefunden.")


def _authenticated_device(request: Request):
    header = request.headers.get("authorization", "")
    parts = header.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return _error(
            401,
            "unauthorized",
            "Anmeldung erforderlich.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = parts[1]
    if not token or len(token) > MAX_TOKEN_LENGTH:
        return _error(
            401,
            "unauthorized",
            "Anmeldung erforderlich.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        device = _auth_service().authenticate_access_token(token)
    except InvalidCredential:
        return _error(
            401,
            "unauthorized",
            "Anmeldung erforderlich.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    # Das Handy eines Kindes liest nur. Abmelden und Neuigkeiten als gesehen markieren bleiben möglich.
    if (request.method.upper() != "GET" and request.url.path not in READ_ONLY_ALLOWED
            and household.is_child(get_db(), device.person_id)):
        return _error(403, "read_only", "Mit diesem Handy lässt sich nichts ändern.")
    audit.set_device(get_db(), device)
    return device


@router.post("/api/mobile/pairings")
async def create_pairing(request: Request):
    """Ein einmaliges Kopplungsgeheimnis aus der vertrauenswürdigen lokalen Verwaltung erzeugen."""
    if not _local_admin_allowed(request):
        return _error(403, "forbidden", "Nur lokal über die Administration erlaubt.")

    try:
        server_url = _configured_mobile_server_url()
    except ValueError:
        return _error(
            503,
            "mobile_server_url_invalid",
            "Die Mobile-Serveradresse ist nicht als HTTPS-Adresse konfiguriert.",
        )

    payload = await _json_object(request) or {}
    try:
        person_id = household.parse_person_id(get_db(), payload.get("person_id"))
    except household.HouseholdError as error:
        return _error(error.status, "invalid_request", error.message)

    try:
        pairing = _auth_service().create_pairing(person_id)
    except PairingLimitReached:
        return _error(
            429,
            "rate_limited",
            "Zu viele aktive Kopplungsanfragen.",
            headers={"Retry-After": "300"},
        )

    # Eine ungültige interne Adresse verhindert das Koppeln nicht; sie fehlt dann im Code.
    try:
        internal_url = _configured_mobile_server_url("mobile_server_url_intern")
    except ValueError:
        internal_url = None
    if internal_url == server_url:
        internal_url = None

    response = {**pairing, "server_url": server_url, "person_id": person_id}
    if server_url is not None:
        qr_content = {
            "type": "kassensturz-pairing",
            "version": 1,
            "server_url": server_url,
            "pairing_secret": pairing["pairing_secret"],
        }
        if internal_url is not None:
            qr_content["server_url_intern"] = internal_url
            response["server_url_intern"] = internal_url
        qr_payload = json.dumps(
            qr_content,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        response["qr_svg_base64"] = _pairing_qr_svg_base64(qr_payload)

    # Das ist die einzige Antwort, die das rohe Kopplungsgeheimnis enthält.
    return JSONResponse(
        response,
        status_code=201,
        headers={"Cache-Control": "no-store"},
    )


@router.get("/api/mobile/devices")
def list_devices(request: Request):
    """Nur Metadaten der Geräte auflisten; nie Token-Hashes oder Zugangsdaten preisgeben."""
    if not _local_admin_allowed(request):
        return _error(403, "forbidden", "Nur lokal über die Administration erlaubt.")
    return {"items": _auth_service().list_devices()}


@router.delete("/api/mobile/devices/{device_id}")
def revoke_device(device_id: str, request: Request):
    """Ein Gerät aus der vertrauenswürdigen lokalen Verwaltung widerrufen."""
    if not _local_admin_allowed(request):
        return _error(403, "forbidden", "Nur lokal über die Administration erlaubt.")
    if not device_id or len(device_id) > 128:
        return _error(404, "not_found", "Gerät nicht gefunden.")
    revoked = _auth_service().revoke_device(device_id)
    if not revoked:
        return _error(404, "not_found", "Gerät nicht gefunden.")
    return {"ok": True}


@router.patch("/api/mobile/devices/{device_id}")
async def assign_device(device_id: str, request: Request):
    """Ein gekoppeltes Gerät einer Person des Haushalts zuordnen oder niemandem."""
    if not _local_admin_allowed(request):
        return _error(403, "forbidden", "Nur lokal über die Administration erlaubt.")
    payload = await _json_object(request)
    if payload is None or set(payload) != {"person_id"} or not device_id or len(device_id) > 128:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    db = get_db()
    try:
        person_id = household.parse_person_id(db, payload["person_id"])
    except household.HouseholdError as error:
        return _error(error.status, "invalid_request", error.message)
    if not household.set_device_person(db, device_id, person_id):
        return _error(404, "not_found", "Gerät nicht gefunden.")
    return {"ok": True}


@router.get("/api/v1/health")
def mobile_health():
    """Return non-sensitive API health data for pre-pairing connection checks."""
    return {
        "status": "ok",
        "api_version": 1,
        "server": {"name": "Kassensturz", "version": options.VERSION},
    }


@router.post("/api/v1/pair")
async def redeem_pairing(request: Request):
    """Ein einmaliges Kopplungsgeheimnis einlösen und Gerätezugangsdaten ausgeben."""
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")

    pairing_secret = payload.get("pairing_secret")
    device_name = payload.get("device_name")
    if (
        not isinstance(pairing_secret, str)
        or not 43 <= len(pairing_secret) <= MAX_PAIRING_SECRET_LENGTH
        or not isinstance(device_name, str)
        or not 1 <= len(device_name.strip()) <= 64
    ):
        return _error(400, "invalid_request", "Ungültige Anfrage.")

    try:
        credentials = _auth_service().redeem_pairing(pairing_secret, device_name)
    except PairingRejected:
        return _error(409, "pairing_rejected", "Kopplung konnte nicht abgeschlossen werden.")

    return JSONResponse(credentials, status_code=201, headers={"Cache-Control": "no-store"})


@router.post("/api/v1/auth/refresh")
async def refresh_session(request: Request):
    """Das Refresh-Token rotieren und ein neues Paar aus Access- und Refresh-Token ausgeben."""
    payload = await _json_object(request)
    refresh_token = payload.get("refresh_token") if payload is not None else None
    if not isinstance(refresh_token, str) or not 43 <= len(refresh_token) <= MAX_TOKEN_LENGTH:
        return _error(400, "invalid_request", "Ungültige Anfrage.")

    try:
        credentials = _auth_service().rotate_refresh_token(refresh_token)
    except InvalidCredential:
        return _error(
            401,
            "unauthorized",
            "Anmeldung erforderlich.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return JSONResponse(credentials, headers={"Cache-Control": "no-store"})


@router.post("/api/v1/auth/logout")
def logout(request: Request):
    """Alle Zugangsdaten des angemeldeten Geräts widerrufen."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    _auth_service().revoke_device(device.id)
    return {"ok": True}


@router.get("/api/v1/me")
def me(request: Request):
    """Das angemeldete Gerät und unbedenkliche Fähigkeiten des Servers zurückgeben."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    profile = household.profile(get_db(), device.person_id)
    return {
        "device": {"id": device.id, "name": device.name},
        "server": {"name": "Kassensturz", "version": options.VERSION, "storage": "local"},
        "capabilities": list(CHILD_CAPABILITIES if profile["read_only"] else CAPABILITIES),
        "household": profile,
    }


@router.get("/api/v1/overview")
def overview(request: Request):
    """Die Finanzübersicht mit erlaubten Feldern für das angemeldete Gerät zurückgeben."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    profile = household.profile(get_db(), device.person_id)
    wishes = [] if profile["read_only"] else wuensche.alerts(get_db(), device.person_id)
    # Ein Kind sieht nur sein eigenes Geld: Budgets und Einkommen des Haushalts bleiben bei den Erwachsenen.
    result = mobile_read.get_overview(get_db(), view=_view(device), extra_alerts=wishes,
                                      household_budgets=not profile["read_only"])
    result["household"] = profile
    result["household"]["balances"] = sharing.for_person(get_db(), device.person_id)
    # Budgets, die nur die eigenen Konten dieser Person zählen; "budgets" sind die des Haushalts.
    result["own_budgets"] = mobile_read.budget_items(household.own_budgets(get_db(), device.person_id))
    return result


@router.get("/api/v1/transactions")
def transactions(
    request: Request,
    limit: str | None = Query(default=None),
    offset: str | None = Query(default=None),
    month: str | None = Query(default=None),
    account_id: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    q: str | None = Query(default=None),
    kind: str | None = Query(default=None),
    part: str | None = Query(default=None),
):
    """Return a paginated and allowlisted transaction list."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    view = _part_view(device, part)
    if view is None:
        return _error(400, "invalid_query", "Ungültige Filter- oder Seitenparameter.")
    try:
        return mobile_read.list_transactions(
            view,
            limit=limit,
            offset=offset,
            month=month,
            account_id=account_id,
            category_id=category_id,
            q=q,
            kind=kind,
        )
    except mobile_read.MobileQueryError:
        return _error(400, "invalid_query", "Ungültige Filter- oder Seitenparameter.")


def _write_error(error: mobile_write.MobileWriteError) -> JSONResponse:
    return _error(error.status, error.code, error.message)


def _transaction_id(value: str) -> int | None:
    if not value.isascii() or not value.isdigit() or len(value) > 18:
        return None
    return int(value)


@router.get("/api/v1/stats")
def stats(request: Request, month: str | None = Query(default=None), part: str | None = Query(default=None)):
    """Ausgaben nach Kategorie, Monatssummen und Saldoverlauf zurückgeben."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    view = _part_view(device, part)
    if view is None:
        return _error(400, "invalid_query", "Ungültiger Monat oder Teil.")
    try:
        return mobile_read.get_stats(view, month=month)
    except mobile_read.MobileQueryError:
        return _error(400, "invalid_query", "Ungültiger Monat.")


@router.get("/api/v1/year")
def year_review(request: Request, year: str | None = Query(default=None), part: str | None = Query(default=None)):
    """Den Jahresrückblick zurückgeben, verglichen mit dem Vorjahr."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    view = _part_view(device, part)
    if view is None:
        return _error(400, "invalid_query", "Ungültiges Jahr oder ungültiger Teil.")
    try:
        return mobile_read.get_year(view, year)
    except mobile_read.MobileQueryError:
        return _error(400, "invalid_query", "Für dieses Jahr gibt es keinen Rückblick.")


@router.get("/api/v1/payee")
def payee(request: Request, name: str | None = Query(default=None, max_length=200),
          part: str | None = Query(default=None)):
    """Alles bei einem Empfänger: Summen, zwölf Monate und die letzten Buchungen."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    view = _part_view(device, part)
    if view is None:
        return _error(400, "invalid_query", "Ungültiger Empfänger oder Teil.")
    try:
        return mobile_read.get_payee(view, name)
    except mobile_read.MobileQueryError:
        return _error(400, "invalid_query", "Ungültiger Empfänger.")


@router.post("/api/v1/payee/separate")
async def payee_separate(request: Request):
    """Einen Empfänger aus seiner Gruppe ähnlicher Namen lösen ({"name", "separate": true}) oder wieder
    zusammenfassen lassen ("separate": false)."""
    device = _rules_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None or set(payload) != {"name", "separate"} or not isinstance(payload["separate"], bool):
        return _error(400, "invalid_request", "Erwartet werden die Felder name und separate.")
    name = payload["name"]
    if not isinstance(name, str) or not name.strip() or len(name) > mobile_read.MAX_COUNTERPARTY_LENGTH:
        return _error(400, "invalid_request", "Ungültiger Empfänger.")
    db = get_db()
    if payees.set_separate(db, name, payload["separate"]) is None:
        return _error(400, "invalid_request", "Ungültiger Empfänger.")
    audit.subject(" ".join(name.split())[:60])
    services.schedule_refresh()
    return {"name": " ".join(name.split()), "separated": payload["separate"]}


@router.get("/api/v1/report/{kind}")
def report_pdf(request: Request, kind: str, period: str | None = Query(default=None),
               part: str | None = Query(default=None)):
    """Monatsbericht (period=JJJJ-MM) oder Jahresrückblick (period=JJJJ) als PDF, aus der Sicht des Geräts."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    if kind not in ("month", "year") or household.profile(get_db(), device.person_id)["read_only"]:
        return _error(404, "not_found", "Diesen Bericht gibt es nicht.")
    view = _part_view(device, part)
    if view is None:
        return _error(400, "invalid_query", "Ungültiger Teil.")
    today = date.today()
    try:
        if kind == "month":
            month = period or today.strftime("%Y-%m")
            if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
                raise ValueError("month")
            data = report.month_pdf(view, month)
            name = f"kassensturz-{month}.pdf"
        else:
            year = period or str(today.year)
            if not re.fullmatch(r"\d{4}", year):
                raise ValueError("year")
            data = report.year_pdf(view, int(year))
            name = f"kassensturz-{year}.pdf"
    except ValueError:
        return _error(400, "invalid_query", "Für diesen Zeitraum gibt es keinen Bericht.")
    return Response(data, media_type="application/pdf", headers={
        "Content-Disposition": f'inline; filename="{name}"', "Cache-Control": "no-store"})


@router.get("/api/v1/afford")
def afford(request: Request, amount_cents: int = Query(default=0)):
    """Sagen, was ein Kauf in dieser Höhe bis zum nächsten Gehalt bedeuten würde."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    try:
        return mobile_read.get_afford(_view(device), amount_cents)
    except mobile_read.MobileQueryError:
        return _error(400, "invalid_query", "Ungültiger Betrag.")


@router.get("/api/v1/accounts")
def accounts(request: Request):
    """Aktive Konten mit Salden zurückgeben und ob manuelle Einträge erlaubt sind."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    return mobile_write.list_accounts(_view(device))


@router.get("/api/v1/account-categories")
def account_categories(request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    if household.is_child(get_db(), device.person_id):
        return _error(403, "read_only", "Mit diesem Handy lassen sich keine Kontokategorien verwalten.")
    return {"items": account_details.categories(get_db())}


@router.post("/api/v1/account-categories")
async def create_account_category(request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    try:
        item = account_details.create_category(get_db(), (payload or {}).get("name"))
    except account_details.AccountDetailsError as error:
        return _error(error.status, "duplicate" if error.status == 409 else "invalid_request", str(error))
    return JSONResponse(item, status_code=201)


@router.get("/api/v1/accounts/{account_id}/image")
def account_image(account_id: str, request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(account_id)
    image = account_details.image(_view(device), parsed) if parsed is not None else None
    if image is None:
        return _not_found("Kontobild")
    return Response(image["data"], media_type=image["content_type"], headers={"X-Content-Type-Options": "nosniff"})


def _sync_for(device, state: dict) -> dict:
    """Der Abrufzustand für dieses Handy. Das Handy eines Kindes bekommt weder Verlängerungen noch die Rückfragen der Bank."""
    adult = not household.is_child(get_db(), device.person_id)
    out = _sync_public(state, renew=adult)
    out["question"] = banksync.question() if adult else None
    # Positionen mit Kursen aus dem Netz: Die App bietet „Kurse abrufen“ gleich neben dem Bankabruf an.
    out["prices"] = holdings.price_state(_view(device)) if adult else None
    return out


def _sync_public(state: dict, renew: bool = False) -> dict:
    """Nur Banknamen und Zeiten. ``renew`` ist die lokale Nummer einer Einwilligung, die von
    diesem Handy aus verlängert werden darf; nie die Sitzung bei der Bank."""
    return {
        "sources": [
            {"name": s["name"], "label": s.get("label") or s["name"], "last_sync": s["last_sync"], "state": s["state"], "days_left": s["days_left"],
             "accounts": s["accounts"], "renew": s.get("renew") if renew else None,
             "stale_days": s.get("stale_days")}
            for s in state["sources"]
        ],
        "last_sync": state["last_sync"],
        "newest_sync": state["newest_sync"],
        "next_sync": state["next_sync"],
        "run": state["run"],
        "can_start": state["can_start"],
        "wait_minutes": state["wait_minutes"],
    }


@router.get("/api/v1/sync")
def sync_status(request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    return _sync_for(device, banksync.status(_view(device)))


@router.post("/api/v1/sync/answer")
async def sync_answer(request: Request):
    """Die Rückfrage der Bank bei einem laufenden Abruf beantworten: eine TAN, eine Auswahl oder „in der Banking-App freigegeben“.

    ``qid`` nennt die genaue Rückfrage; eine Antwort auf eine, die nicht mehr offen ist, wird abgelehnt."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None or set(payload) - {"qid", "value", "cancel"}:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    qid = payload.get("qid")
    if not isinstance(qid, str) or not qid or len(qid) > 32:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    try:
        if payload.get("cancel") is True:
            banksync.cancel(qid)
        else:
            banksync.answer(qid, payload.get("value"))
    except banksync.AnswerRefused as refused:
        return _error(409, "bank_refused", str(refused))
    return _sync_for(device, banksync.status(_view(device)))


def _psu(request: Request) -> dict:
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    return {"ip": forwarded or (request.client.host if request.client else ""),
            "ua": request.headers.get("user-agent") or ""}


@router.post("/api/v1/banks/renew")
async def bank_renew_start(request: Request):
    """Das Verlängern einer ablaufenden Einwilligung beginnen. Gibt die zu öffnende Seite der Bank zurück; noch ändert sich nichts."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    eb_id = (payload or {}).get("id")
    if not isinstance(eb_id, int) or isinstance(eb_id, bool):
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    db = get_db()
    session = openbanking.renewable(db, eb_id)
    if session is None:
        return _error(409, "bank_refused", "Diese Freigabe muss gerade nicht erneuert werden.")
    try:
        started = openbanking.start_auth(db, session["aspsp_name"], session["aspsp_country"] or "DE", eb_id, _psu(request))
    except openbanking.EBError as error:
        return _error(409, "bank_refused", str(error))
    return {"name": session["aspsp_name"], "url": started["url"], "days": started["days"]}


@router.post("/api/v1/banks/renew/complete")
async def bank_renew_complete(request: Request):
    """Eine Verlängerung mit der Adresse abschließen, an die die Bank den Browser zurückgeschickt hat.

    Nur eine oben begonnene Verlängerung wird angenommen, nie eine neue Bank. Hier beginnt
    kein Abruf: Der nächste reguläre nutzt die neue Einwilligung."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    text = (payload or {}).get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 4000:
        return _error(400, "invalid_request", "Bitte die vollständige Adresse einfügen.")
    db = get_db()
    try:
        if openbanking.pending_renewal(text) is None:
            return _error(409, "bank_refused", "Diese Freigabe gehört zu keinem offenen Vorgang. Starte das Erneuern bitte noch einmal.")
        done = openbanking.complete_auth(db, text, _psu(request))
    except openbanking.EBError as error:
        return _error(409, "bank_refused", str(error))
    audit.subject(done["aspsp"])
    services.schedule_refresh()
    return {"name": done["aspsp"], "valid_until": done["valid_until"], "accounts": len(done["accounts"])}


@router.post("/api/v1/sync")
async def sync_start(request: Request):
    """Neue Umsätze von allen Banken abrufen, die ohne weitere Eingabe funktionieren.

    Mit ``{"interactive": true}`` darf eine Bank zurückfragen (TAN und Ähnliches); die App antwortet oben."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    interactive = isinstance(payload, dict) and payload.get("interactive") is True
    try:
        state = banksync.start(_view(device), psu=_psu(request), on_done=services.schedule_refresh,
                               interactive=interactive)
    except banksync.SyncRefused as refused:
        return _error(409, refused.code, refused.message)
    return JSONResponse(_sync_for(device, state), status_code=202)


@router.post("/api/v1/accounts")
async def create_account(request: Request):
    """Ein Konto ohne Bankanbindung anlegen; ohne ``kind`` ein Bargeld-Konto."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    try:
        account = mobile_write.create_account(get_db(), payload, owner_person_id=device.person_id)
    except mobile_write.MobileWriteError as error:
        return _write_error(error)
    services.schedule_refresh()
    return JSONResponse({"account": account}, status_code=201)


@router.patch("/api/v1/accounts/{account_id}")
async def update_account(account_id: str, request: Request):
    """Ein Konto umbenennen, ausblenden oder Zins und Rate eines Kredits setzen."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(account_id)
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    db = get_db()
    if parsed is None or not household.sees_account(db, device.person_id, parsed):
        return _not_found("Konto")
    try:
        _account, sentence = mobile_write.update_account(db, parsed, payload)
    except mobile_write.MobileWriteError as error:
        return _write_error(error)
    audit.note(sentence, parsed)
    # Im Thread, damit ein langsamer Kursdienst nichts anderes aufhält.
    await run_in_threadpool(landeswaehrung.ensure, db, payload.get("local_currency"))
    services.schedule_refresh()
    account = next((a for a in mobile_write.list_accounts(_view(device))["items"] if a["id"] == parsed), None)
    return {"account": account}


@router.put("/api/v1/accounts/{account_id}/value")
async def set_account_value(account_id: str, request: Request):
    """Den heutigen Wert einer Geldanlage oder die Restschuld eines Kredits eintragen, den die Person sieht."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(account_id)
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    db = get_db()
    if parsed is None or not household.sees_account(db, device.person_id, parsed):
        return _not_found("Konto")
    try:
        _account, sentence = mobile_write.set_account_value(db, parsed, payload)
    except mobile_write.MobileWriteError as error:
        return _write_error(error)
    audit.note(sentence, parsed)
    services.schedule_refresh()
    account = next((a for a in mobile_write.list_accounts(_view(device))["items"] if a["id"] == parsed), None)
    return {"account": account}


@router.post("/api/v1/accounts/{account_id}/balance-check/reset")
def reset_balance_check(account_id: str, request: Request):
    """Eine geprüfte Abweichung des Kontostands verwerfen; der nächste Abruf ist der neue Ausgangspunkt."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(account_id)
    db = get_db()
    if parsed is None or not household.sees_account(db, device.person_id, parsed):
        return _not_found("Konto")
    ledger.reset_balance_checks(db, parsed)
    services.schedule_refresh()
    return {"ok": True}


@router.get("/api/v1/categories")
def categories(request: Request):
    """Den Kategoriebaum für Auswahllisten und Filter zurückgeben."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    result = mobile_write.list_categories(_view(device))
    if household.is_child(get_db(), device.person_id):
        # Namen sind nötig, um die eigenen Umsätze des Kindes zu beschriften; die Grenzen des Haushalts nicht.
        for item in result["items"]:
            item["budget_cents"] = None
    return result


@router.get("/api/v1/contracts")
def contracts_list(request: Request):
    """Return allowlisted contract data without provider contact details."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    return mobile_write.list_contracts(get_db(), view=_view(device))


@router.get("/api/v1/incomes/history")
def income_history(request: Request):
    """Einkommen der letzten zwölf Monate, je Monat eine Summe."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    if household.is_child(get_db(), device.person_id):
        return _error(403, "read_only", "Das Einkommen ist auf diesem Handy nicht sichtbar.")
    return mobile_read.get_income_history(_view(device))


@router.get("/api/v1/contracts/history")
def contract_history(request: Request):
    """Abgebuchte Vertragskosten der letzten zwölf Monate, je Monat eine Summe."""
    return _planning_history(request, mobile_read.get_contract_history)


@router.get("/api/v1/budgets/history")
def budget_history(request: Request):
    """Ausgaben in den Kategorien mit Budget, je Monat eine Summe, dazu die Summe der heutigen Budgets."""
    return _planning_history(request, mobile_read.get_budget_history)


def _planning_history(request: Request, read):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    if household.is_child(get_db(), device.person_id):
        return _error(403, "read_only", "Der Verlauf ist auf diesem Handy nicht sichtbar.")
    return read(_view(device))


@router.post("/api/v1/transactions")
async def create_transaction(request: Request):
    """Einen manuellen Umsatz anlegen; eine wiederholte Anfrage-ID wird nicht doppelt gebucht."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    account_id = payload.get("account_id")
    if (isinstance(account_id, int) and not isinstance(account_id, bool)
            and not household.sees_account(get_db(), device.person_id, account_id)):
        return _write_error(mobile_write.unknown_account())
    try:
        transaction, created = mobile_write.create_transaction(get_db(), payload)
    except mobile_write.MobileWriteError as error:
        return _write_error(error)
    if created:
        row = get_db().one("SELECT * FROM transactions WHERE id = ?", (transaction["id"],))
        if row:
            audit.note(f"Buchung angelegt: {audit.tx_label(row)}", row["account_id"])
        services.schedule_refresh()
    else:
        audit.skip()  # dieselbe Anfrage noch einmal: nichts Neues
    return JSONResponse(
        {"transaction": transaction, "created": created},
        status_code=201 if created else 200,
    )


@router.patch("/api/v1/transactions/{tx_id}")
async def update_transaction(tx_id: str, request: Request):
    """Kategorie/Notiz eines beliebigen Umsatzes oder alle Felder eines manuellen ändern."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed_id = _transaction_id(tx_id)
    if parsed_id is None:
        return _error(404, "not_found", "Buchung nicht gefunden.")
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    if not household.sees_transaction(get_db(), device.person_id, parsed_id):
        return _not_found("Buchung")
    before = get_db().one("SELECT * FROM transactions WHERE id = ?", (parsed_id,))
    try:
        transaction = mobile_write.update_transaction(get_db(), parsed_id, payload)
    except mobile_write.MobileWriteError as error:
        return _write_error(error)
    _note_tx_change(before, payload)
    services.schedule_refresh()
    return {
        "learned": transaction.pop("learned", False),
        "also_changed": transaction.pop("also_changed", 0),
        "transaction": transaction,
    }


MAX_BULK_IDS = 200


@router.post("/api/v1/transactions/bulk")
async def bulk_update_transactions(request: Request):
    """Mehrere Buchungen, die die Person sieht, auf einmal einer Kategorie oder einem Projekt zuordnen.

    Erwartet ids und genau eines der Felder category_id oder project_id (null nimmt aus dem Projekt).
    """
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    fields = set(payload or {}) - {"ids"}
    if payload is None or fields not in ({"category_id"}, {"project_id"}):
        return _error(400, "invalid_request", "Erwartet werden ids und genau eines von category_id oder project_id.")
    raw_ids = payload.get("ids")
    if (not isinstance(raw_ids, list) or not raw_ids or len(raw_ids) > MAX_BULK_IDS
            or any(isinstance(i, bool) or not isinstance(i, int) or i <= 0 for i in raw_ids)):
        return _error(400, "invalid_request", f"ids muss eine Liste von 1 bis {MAX_BULK_IDS} Buchungen sein.")
    ids = list(dict.fromkeys(raw_ids))
    db = get_db()
    if not all(household.sees_transaction(db, device.person_id, i) for i in ids):
        return _not_found("Buchung")
    rows = {r["id"]: r for r in db.query(
        f"SELECT * FROM transactions WHERE id IN ({','.join('?' * len(ids))})", tuple(ids))}
    if len(rows) != len(ids):
        return _not_found("Buchung")
    changed = 0
    if "category_id" in payload:
        if payload["category_id"] is None:
            return _error(400, "invalid_request", "Bitte eine Kategorie wählen.")
        try:
            category = mobile_write._category(db, payload["category_id"])
        except mobile_write.MobileWriteError as error:
            return _write_error(error)
        for tx_id in ids:
            if rows[tx_id].get("category_id") == category["id"] and rows[tx_id].get("rule_ref") == "manual":
                continue
            try:
                mobile_write.update_transaction(db, tx_id, {"category_id": category["id"]})
            except mobile_write.MobileWriteError as error:
                return _write_error(error)
            changed += 1
        what = f"Kategorie „{db.scalar('SELECT name FROM categories WHERE id = ?', (category['id'],))}“"
    else:
        project_id = payload["project_id"]
        try:
            if project_id is None:
                projects.unassign(db, ids)
            else:
                projects.assign(db, project_id, ids)
        except projects.ProjectError as error:
            return _plan_error(error)
        changed = len(ids)
        name = db.scalar("SELECT name FROM projects WHERE id = ?", (project_id,)) if project_id else None
        what = f"Projekt „{name}“" if name else "aus dem Projekt genommen"
    if changed:
        audit.note(f"{changed} Buchungen auf einmal: {what}")
        services.schedule_refresh()
    else:
        audit.skip()
    return {"changed": changed}


@router.delete("/api/v1/transactions/{tx_id}")
def delete_transaction(tx_id: str, request: Request):
    """Einen von Hand angelegten Umsatz löschen. Bankumsätze werden abgelehnt."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed_id = _transaction_id(tx_id)
    if parsed_id is None:
        return _error(404, "not_found", "Buchung nicht gefunden.")
    if not household.sees_transaction(get_db(), device.person_id, parsed_id):
        return _not_found("Buchung")
    before = get_db().one("SELECT * FROM transactions WHERE id = ?", (parsed_id,))
    try:
        mobile_write.delete_transaction(get_db(), parsed_id)
    except mobile_write.MobileWriteError as error:
        return _write_error(error)
    if before:
        audit.note(f"Buchung gelöscht: {audit.tx_label(before)}", before["account_id"])
    services.schedule_refresh()
    return {"ok": True}


@router.post("/api/v1/import")
async def import_statement(request: Request, filename: str = Query(default="", max_length=200),
                           account_id: str | None = Query(default=None, max_length=18)):
    """Einen Kontoauszug importieren. Der Inhalt der Anfrage ist die rohe Datei.

    Ohne ``account_id`` sucht Kassensturz das Konto selbst; findet es keines, kommt
    ``status: choose_account`` zurück und die App schickt die Datei mit Konto noch einmal.
    """
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed_account = None
    if account_id is not None:
        parsed_account = _transaction_id(account_id)
        if parsed_account is None:
            return _not_found("Konto")
    limit = importers.MAX_IMPORT_BYTES
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        return _error(413, "too_large", "Die Datei ist größer als 25 MB.")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > limit:
            return _error(413, "too_large", "Die Datei ist größer als 25 MB.")
    db = get_db()
    if parsed_account is not None and mobile_import._account(db, device.person_id, parsed_account) is None:
        return _not_found("Konto")
    try:
        result = mobile_import.import_file(db, device.person_id, bytes(data), filename, parsed_account)
    except mobile_import.MobileImportError as error:
        return _error(error.status, "invalid_request", error.message)
    if result["status"] == "choose_account":
        audit.skip()
        return result
    if result["status"] == "imported":
        audit.note(f"Datei „{(filename or 'ohne Namen')[:60]}“ vom Handy importiert: {result['added']} neue Buchungen "
                   f"auf „{result['account']['name']}“", result["account"]["id"])
    else:
        audit.subject(f"{result['added']} neu")
    services.schedule_refresh()
    return result


@router.get("/api/v1/transactions/{tx_id}/receipts")
def list_receipts(tx_id: str, request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed_id = _transaction_id(tx_id)
    if parsed_id is None:
        return _error(404, "not_found", "Buchung nicht gefunden.")
    if not household.sees_transaction(get_db(), device.person_id, parsed_id):
        return _not_found("Buchung")
    try:
        return mobile_write.list_receipts(get_db(), parsed_id)
    except mobile_write.MobileWriteError as error:
        return _write_error(error)


@router.post("/api/v1/transactions/{tx_id}/receipts")
async def add_receipt(tx_id: str, request: Request, filename: str = Query(default="", max_length=200)):
    """Ein Foto oder PDF anhängen. Der Inhalt der Anfrage ist die rohe Datei."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed_id = _transaction_id(tx_id)
    if parsed_id is None:
        return _error(404, "not_found", "Buchung nicht gefunden.")
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > papers.MAX_RECEIPT_BYTES:
        return _error(413, "too_large", "Die Datei ist größer als 10 MB.")
    # Mit dem Lesen aufhören, sobald die Grenze überschritten ist, statt einen beliebig großen Inhalt zu puffern.
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > papers.MAX_RECEIPT_BYTES:
            return _error(413, "too_large", "Die Datei ist größer als 10 MB.")
    if not household.sees_transaction(get_db(), device.person_id, parsed_id):
        return _not_found("Buchung")
    try:
        receipt = mobile_write.add_receipt(get_db(), parsed_id, filename, bytes(data))
    except mobile_write.MobileWriteError as error:
        return _write_error(error)
    return JSONResponse({"receipt": receipt}, status_code=201)


@router.post("/api/v1/receipts/scan")
async def scan_receipt(request: Request):
    """Einen Kassenbon lesen: Betrag, Datum, Geschäft und passende Buchungen. Gespeichert wird nichts."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > papers.MAX_RECEIPT_BYTES:
        return _error(413, "too_large", "Die Datei ist größer als 10 MB.")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > papers.MAX_RECEIPT_BYTES:
            return _error(413, "too_large", "Die Datei ist größer als 10 MB.")
    try:
        # Die Texterkennung dauert ein paar Sekunden; sie läuft neben der Ereignisschleife.
        text = await run_in_threadpool(receipt_scan.read_text, bytes(data))
    except receipt_scan.ScanError as error:
        return _error(error.status, "scan_failed", error.message)
    view = _view(device)
    found = receipt_scan.result(view, text)
    ids = found.pop("match_ids")
    items = mobile_read.list_transactions(view, limit=mobile_read.MAX_PAGE_SIZE, ids=ids)["items"] if ids else []
    order = {i: n for n, i in enumerate(ids)}
    found["matches"] = sorted(items, key=lambda t: order.get(t["id"], 0))
    return found


@router.get("/api/v1/receipts/{receipt_id}")
def receipt_file(receipt_id: str, request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed_id = _transaction_id(receipt_id)
    if parsed_id is None:
        return _error(404, "not_found", "Beleg nicht gefunden.")
    if not household.sees_receipt(get_db(), device.person_id, parsed_id):
        return _not_found("Beleg")
    try:
        row, path = mobile_write.receipt_file(get_db(), parsed_id)
    except mobile_write.MobileWriteError as error:
        return _write_error(error)
    return FileResponse(path, media_type=row["mime"], filename=row["filename"], content_disposition_type="inline",
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.delete("/api/v1/receipts/{receipt_id}")
def delete_receipt(receipt_id: str, request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed_id = _transaction_id(receipt_id)
    if parsed_id is None:
        return _error(404, "not_found", "Beleg nicht gefunden.")
    if not household.sees_receipt(get_db(), device.person_id, parsed_id):
        return _not_found("Beleg")
    try:
        mobile_write.delete_receipt(get_db(), parsed_id)
    except mobile_write.MobileWriteError as error:
        return _write_error(error)
    return {"ok": True}


def _sharing_error(error: sharing.SharingError) -> JSONResponse:
    code = {400: "invalid_request", 404: "not_found"}.get(error.status, "not_possible")
    return _error(error.status, code, error.message)


def _own_payment(device, tx_id: int) -> bool:
    """Nur die Person, deren Konto bezahlt hat, darf einen Umsatz teilen oder das zurücknehmen."""
    db = get_db()
    if device.person_id is None or not household.sees_transaction(db, device.person_id, tx_id):
        return False
    owner = db.scalar("SELECT a.owner_person_id FROM transactions AS t JOIN accounts AS a ON a.id = t.account_id "
                      "WHERE t.id = ?", (tx_id,))
    return owner is None or owner == device.person_id


@router.get("/api/v1/household/sharing")
def household_sharing(request: Request):
    """Geteilte Ausgaben, an denen diese Person beteiligt ist, was offen ist, und Ausgleiche."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    if device.person_id is None:
        return {"balances": [], "items": [], "settlements": [], "open": [], "persons": []}
    db = get_db()
    return {
        **sharing.overview(db, device.person_id),
        "open": sharing.for_person(db, device.person_id),
        # Nur Namen, um auszuwählen, an wen ein Ausgleich ging.
        "persons": [{"id": p["id"], "name": p["name"]} for p in household.list_persons(db)],
    }


@router.get("/api/v1/transactions/{tx_id}/share")
def transaction_share(tx_id: str, request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed_id = _transaction_id(tx_id)
    if parsed_id is None or not household.sees_transaction(get_db(), device.person_id, parsed_id):
        return _not_found("Buchung")
    try:
        return sharing.get_share(get_db(), parsed_id)
    except sharing.SharingError as error:
        return _sharing_error(error)


@router.put("/api/v1/transactions/{tx_id}/share")
async def share_transaction(tx_id: str, request: Request):
    """Eine vom eigenen Konto der Person bezahlte Ausgabe mit dem Haushalt teilen."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed_id = _transaction_id(tx_id)
    if parsed_id is None or not _own_payment(device, parsed_id):
        return _not_found("Buchung")
    payload = await _json_object(request)
    if payload is None or set(payload) - {"parts"}:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    try:
        result = sharing.set_share(get_db(), parsed_id, payload.get("parts"))
    except sharing.SharingError as error:
        return _sharing_error(error)
    _note_tx(parsed_id, "mit dem Haushalt geteilt")
    return result


@router.delete("/api/v1/transactions/{tx_id}/share")
def unshare_transaction(tx_id: str, request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed_id = _transaction_id(tx_id)
    if parsed_id is None or not _own_payment(device, parsed_id):
        return _not_found("Buchung")
    try:
        result = sharing.clear_share(get_db(), parsed_id)
    except sharing.SharingError as error:
        return _sharing_error(error)
    _note_tx(parsed_id, "Teilen aufgehoben")
    return result


@router.get("/api/v1/transactions/{tx_id}/splits")
def transaction_splits(tx_id: str, request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed_id = _transaction_id(tx_id)
    if parsed_id is None or not household.sees_transaction(get_db(), device.person_id, parsed_id):
        return _not_found("Buchung")
    try:
        return mobile_write.get_splits(get_db(), parsed_id)
    except mobile_write.MobileWriteError as error:
        return _write_error(error)


@router.put("/api/v1/transactions/{tx_id}/splits")
async def split_transaction(tx_id: str, request: Request):
    """Eine Buchung auf mehrere Kategorien verteilen, etwa einen Einkauf auf Lebensmittel und Drogerie."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed_id = _transaction_id(tx_id)
    if parsed_id is None or not household.sees_transaction(get_db(), device.person_id, parsed_id):
        return _not_found("Buchung")
    payload = await _json_object(request)
    if payload is None or set(payload) != {"splits"}:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    try:
        result = mobile_write.set_splits(get_db(), parsed_id, payload["splits"])
    except mobile_write.MobileWriteError as error:
        return _write_error(error)
    count = len(result["splits"])
    _note_tx(parsed_id, f"aufgeteilt in {count} Teile" if count else "Aufteilung entfernt")
    services.schedule_refresh()
    return result

@router.post("/api/v1/household/settlements")
async def add_settlement(request: Request):
    """Festhalten, dass diese Person einer anderen etwas zurückgezahlt hat."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None or set(payload) - {"to_person_id", "cents", "note"} or device.person_id is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    try:
        settlement = sharing.add_settlement(get_db(), {**payload, "from_person_id": device.person_id})
    except sharing.SharingError as error:
        return _sharing_error(error)
    audit.note(f"Ausgleichszahlung: {settlement.get('from')} an {settlement.get('to')}, {euro(settlement.get('cents'))}")
    return JSONResponse({"settlement": settlement}, status_code=201)


@router.get("/api/v1/networth")
def net_worth_history(request: Request):
    """Vermögen am Ende der letzten Monate und heute."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    return {"history": ledger.net_worth_history(_view(device))}


@router.get("/api/v1/news")
def news(request: Request):
    """Neue Umsätze, seit dieses Gerät sie zuletzt als gelesen markiert hat."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    return mobile_read.news(_view(device), device.id)


@router.post("/api/v1/news/seen")
def news_seen(request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    db = get_db()
    known = {row["id"] for row in db.query("SELECT id FROM mobile_devices WHERE revoked_at IS NULL")}
    mobile_read.mark_news_seen(_view(device), device.id, known)
    return {"ok": True}


@router.get("/api/v1/papers")
def papers_overview(request: Request, year: str | None = Query(default=None)):
    """Steuerübersicht eines Jahres und laufende Garantien."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    if year not in (None, "") and not (year.isdigit() and len(year) == 4):
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    return mobile_read.papers_overview(_view(device), int(year) if year else None)


@router.get("/api/v1/triage")
def triage(request: Request, limit: str | None = Query(default=None)):
    """Umsätze, die noch niemand in eine echte Kategorie gelegt hat, die größten zuerst."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    try:
        return mobile_read.triage(_view(device), limit=int(limit) if limit not in (None, "") else None)
    except (ValueError, mobile_read.MobileQueryError):
        return _error(400, "invalid_request", "Ungültige Anfrage.")


@router.post("/api/v1/triage/accept")
async def triage_accept(request: Request):
    """Die Vorschläge in „Zuordnen“ für die genannten Buchungen auf einmal übernehmen und merken."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Erwartet wird ids.")
    db = get_db()
    try:
        result = mobile_write.accept_suggestions(db, _view(device), payload.get("ids"))
    except mobile_write.MobileWriteError as error:
        return _write_error(error)
    if result["changed"]:
        audit.note(f"{result['changed']} Vorschläge in „Zuordnen“ übernommen")
        services.schedule_refresh()
    return result


@router.get("/api/v1/budgets/suggestions")
def budget_suggestions(request: Request):
    """Aus den Ausgaben der letzten vollen Monate abgeleitete Budgets."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    return analytics.budget_suggestions(_view(device))


@router.get("/api/v1/budget-strategy")
def get_budget_strategy(request: Request):
    """Vorlagen, gewählte Strategie, Plan gegen Ist und Sparplan der laufenden Periode."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    return budget_strategy.overview(get_db())


@router.post("/api/v1/budget-strategy")
async def post_budget_strategy(request: Request):
    """Vorschlag zu einer Vorlage oder eigenen Anteilen; mit apply=true werden die Budgets gesetzt."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None or not set(payload) <= {"template", "shares", "apply", "keep_fixed"}:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    template = payload.get("template")
    shares = budget_strategy.TEMPLATES[template]["shares"] if template in budget_strategy.TEMPLATES \
        else payload.get("shares")
    keep = payload.get("keep_fixed", True) is not False
    try:
        if payload.get("apply") is True:
            result = budget_strategy.apply(get_db(), shares, template, keep_fixed=keep)
            audit.note(f"Budget-Strategie {'/'.join(str(v // 100) for v in result['shares'].values())} angewandt")
            services.schedule_refresh()
            return result
        audit.skip()
        return budget_strategy.plan(get_db(), shares, keep_fixed=keep)
    except budget_strategy.StrategyError as error:
        return _error(400, "invalid_request", str(error))


# --- Hinweise, geplante Ausgaben, erwartete Eingänge -----------------------------------------
# Abhaken geht nur für, was die Person sieht: Die Kennung muss in ihrer eigenen Übersicht stehen.

def _visible_open(device, kind: str, item_id: str):
    parsed = _transaction_id(item_id)
    if parsed is None:
        return None
    view = _view(device)
    items = planned.overview(view)["open"] if kind == "planned" else expected.overview(view)["open"]
    return next((i for i in items if i["id"] == parsed), None)


def _plan_error(error) -> JSONResponse:
    code = {400: "invalid_request", 404: "not_found", 409: "not_possible"}.get(error.status, "not_possible")
    return _error(error.status, code, error.message)


@router.post("/api/v1/alerts/ack")
async def acknowledge_alert(request: Request):
    """Eine Auffälligkeit, die die Person sehen kann, als geprüft markieren; sie erscheint nicht mehr."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None or set(payload) != {"key"} or not isinstance(payload["key"], str):
        return _error(400, "invalid_request", "Erwartet wird genau das Feld key.")
    seen = {a["key"]: a for a in anomalies.alerts(_view(device))}
    if payload["key"] not in seen:
        return _not_found("Hinweis")
    anomalies.acknowledge(get_db(), payload["key"])
    audit.subject(seen[payload["key"]]["title"])
    services.schedule_refresh()
    return {"ok": True}


@router.post("/api/v1/planned")
async def create_planned(request: Request):
    """Eine einmalige Ausgabe auf einem Konto planen, das die Person sieht."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None or set(payload) - {"label", "cents", "due_date", "account_id", "note"}:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    account_id = payload.get("account_id")
    if (not isinstance(account_id, int) or isinstance(account_id, bool)
            or not household.sees_account(get_db(), device.person_id, account_id)):
        return _not_found("Konto")
    try:
        item = planned.create(get_db(), payload)
    except planned.PlannedError as error:
        return _plan_error(error)
    audit.subject(item["label"], item["account_id"])
    services.schedule_refresh()
    return JSONResponse({"planned": mobile_read.plans(_view(device))["planned"]}, status_code=201)


@router.post("/api/v1/planned/{item_id}/{action}")
async def settle_planned(item_id: str, action: str, request: Request):
    """Eine geplante Ausgabe als bezahlt abhaken oder streichen."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    if action not in ("paid", "drop"):
        return _not_found("Aktion")
    item = _visible_open(device, "planned", item_id)
    if item is None:
        return _not_found("Geplante Ausgabe")
    try:
        # Abhaken mit der Buchung, die es war ({"tx_id": n}, eine der angebotenen), oder ohne.
        body = await _json_object(request) if action == "paid" else None
        tx_id = (body or {}).get("tx_id")
        if tx_id is not None and (isinstance(tx_id, bool) or not isinstance(tx_id, int)
                                  or tx_id not in {c["tx_id"] for c in item.get("candidates") or []}):
            return _error(400, "invalid_request", "Diese Buchung passt nicht dazu.")
        if action == "paid":
            planned.close(get_db(), item["id"], {"tx_id": tx_id} if tx_id is not None else None)
        else:
            planned.drop(get_db(), item["id"])
    except planned.PlannedError as error:
        return _plan_error(error)
    audit.note(f"Geplante Ausgabe {'abgehakt' if action == 'paid' else 'gestrichen'}: {item['label']}", item["account_id"])
    services.schedule_refresh()
    return {"ok": True}


@router.post("/api/v1/expected")
async def create_expected(request: Request):
    """Festhalten, dass für eine Ausgabe, die die Person sieht, Geld zurückkommt."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None or set(payload) - {"tx_id", "cents", "due_date", "note"}:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    tx_id = payload.get("tx_id")
    if (not isinstance(tx_id, int) or isinstance(tx_id, bool)
            or not household.sees_transaction(get_db(), device.person_id, tx_id)):
        return _not_found("Buchung")
    try:
        item = expected.create(get_db(), payload)
    except expected.ExpectedError as error:
        return _plan_error(error)
    audit.subject(item["label"], item["account_id"])
    services.schedule_refresh()
    return JSONResponse({"expected": mobile_read.plans(_view(device))["expected"]}, status_code=201)


@router.post("/api/v1/expected/{item_id}/{action}")
async def settle_expected(item_id: str, action: str, request: Request):
    """Eine erwartete Einnahme als erhalten abhaken oder streichen."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    if action not in ("received", "drop"):
        return _not_found("Aktion")
    item = _visible_open(device, "expected", item_id)
    if item is None:
        return _not_found("Erwarteter Eingang")
    try:
        # Abhaken mit der Buchung, die es war ({"tx_id": n}, eine der angebotenen), oder ohne.
        body = await _json_object(request) if action == "received" else None
        tx_id = (body or {}).get("tx_id")
        if tx_id is not None and (isinstance(tx_id, bool) or not isinstance(tx_id, int)
                                  or tx_id not in {c["tx_id"] for c in item.get("candidates") or []}):
            return _error(400, "invalid_request", "Diese Buchung passt nicht dazu.")
        if action == "received":
            expected.close(get_db(), item["id"], {"tx_id": tx_id} if tx_id is not None else None)
        else:
            expected.drop(get_db(), item["id"])
    except expected.ExpectedError as error:
        return _plan_error(error)
    audit.note(f"Erwarteten Eingang {'abgehakt' if action == 'received' else 'abgelegt'}: {item['label']}", item["account_id"])
    services.schedule_refresh()
    return {"ok": True}


# --- Projekte und Kredite ---------------------------------------------------------------------
# Projektnamen sieht der ganze Haushalt; Buchungen und Summen nur aus den Konten, die die Person sieht.

def _project_item(p: dict) -> dict:
    return {"id": int(p["id"]), "name": p["name"], "note": p.get("note"), "budget_cents": p.get("budget_cents"),
            "left_cents": p.get("left_cents"), "archived": bool(p.get("archived")), "cost_cents": int(p["cost_cents"]),
            "spent_cents": int(p["spent_cents"]), "back_cents": int(p["back_cents"]), "count": int(p["count"]),
            "first": p.get("first"), "last": p.get("last")}


# --- Pflege aus der App: Projekte, Sparziele, Kategorien, Gelerntes ---------------------------------

async def _adult_payload(request: Request):
    """Gerät und JSON-Inhalt einer schreibenden Pflege-Anfrage; eine Antwort, wenn etwas nicht passt."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device, None
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage."), None
    return device, payload


@router.post("/api/v1/projects")
async def create_project(request: Request):
    device, payload = await _adult_payload(request)
    if isinstance(device, Response):
        return device
    if set(payload) - {"name", "note", "budget_cents"}:
        return _error(400, "invalid_request", "Die Anfrage enthält unbekannte Felder.")
    try:
        project = projects.create(get_db(), payload)
    except projects.ProjectError as error:
        return _error(error.status, "invalid_request", error.message)
    audit.subject(project["name"])
    return JSONResponse({"project": _project_item(project)}, status_code=201)


@router.patch("/api/v1/projects/{project_id}")
async def change_project(project_id: str, request: Request):
    device, payload = await _adult_payload(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(project_id)
    if parsed is None:
        return _not_found("Projekt")
    if not payload or set(payload) - {"name", "note", "budget_cents", "archived"}:
        return _error(400, "invalid_request", "Die Anfrage enthält unbekannte Felder.")
    try:
        projects.change(get_db(), parsed, payload)
        project = projects.detail(_view(device), parsed)
    except projects.ProjectError as error:
        return _error(error.status, "not_found" if error.status == 404 else "invalid_request", error.message)
    audit.subject(project["name"])
    return {"project": _project_item(project)}


def _visible_goal(device, goal_id: int | None) -> bool:
    return goal_id is not None and any(int(g["id"]) == goal_id for g in savings.list_goals(_view(device)))


GOAL_FIELDS = {"name", "target_cents", "saved_cents", "due_date"}


@router.post("/api/v1/goals")
async def create_goal(request: Request):
    """Ein Sparziel anlegen. Es gehört der Person des Geräts; ohne Person ist es gemeinsam."""
    device, payload = await _adult_payload(request)
    if isinstance(device, Response):
        return device
    if set(payload) - GOAL_FIELDS:
        return _error(400, "invalid_request", "Die Anfrage enthält unbekannte Felder.")
    try:
        goal_id = savings.create_goal(get_db(), {**payload, "owner_person_id": device.person_id})
    except savings.GoalError as error:
        return _error(400, "invalid_request", str(error))
    audit.subject(get_db().scalar("SELECT name FROM goals WHERE id = ?", (goal_id,)))
    services.schedule_refresh()
    return JSONResponse({"id": goal_id}, status_code=201)


@router.patch("/api/v1/goals/{goal_id}")
async def change_goal(goal_id: str, request: Request):
    device, payload = await _adult_payload(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(goal_id)
    if not _visible_goal(device, parsed):
        return _not_found("Sparziel")
    if not payload or set(payload) - GOAL_FIELDS:
        return _error(400, "invalid_request", "Die Anfrage enthält unbekannte Felder.")
    try:
        savings.update_goal(get_db(), parsed, payload)
    except savings.GoalError as error:
        return _error(400, "invalid_request", str(error))
    audit.subject(get_db().scalar("SELECT name FROM goals WHERE id = ?", (parsed,)))
    services.schedule_refresh()
    return {"ok": True}


@router.delete("/api/v1/goals/{goal_id}")
def delete_goal(goal_id: str, request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(goal_id)
    if not _visible_goal(device, parsed):
        return _not_found("Sparziel")
    audit.subject(get_db().scalar("SELECT name FROM goals WHERE id = ?", (parsed,)))
    get_db().execute("DELETE FROM goals WHERE id = ?", (parsed,))
    services.schedule_refresh()
    return {"ok": True}


@router.post("/api/v1/categories")
async def create_category(request: Request):
    """Eine eigene Kategorie anlegen, auf Wunsch unter einer vorhandenen."""
    device, payload = await _adult_payload(request)
    if isinstance(device, Response):
        return device
    if set(payload) - {"name", "parent_id"}:
        return _error(400, "invalid_request", "Die Anfrage enthält unbekannte Felder.")
    name = payload.get("name")
    if not isinstance(name, str) or not " ".join(name.split()):
        return _error(400, "invalid_request", "Bitte gib der Kategorie einen Namen.")
    name = " ".join(name.split())[:60]
    db = get_db()
    parent_id = payload.get("parent_id")
    kind = "expense"
    if parent_id is not None:
        parent = db.one("SELECT id, kind, parent_id FROM categories WHERE id = ?", (parent_id,)) if (
            isinstance(parent_id, int) and not isinstance(parent_id, bool)) else None
        if parent is None or parent["parent_id"] is not None or parent["kind"] == "transfer":
            return _error(400, "invalid_request", "Die übergeordnete Kategorie passt nicht.")
        kind = parent["kind"]
    if db.one("SELECT id FROM categories WHERE lower(name) = lower(?)", (name,)):
        return _error(409, "duplicate", "Eine Kategorie mit diesem Namen gibt es schon.")
    sort = int(db.scalar("SELECT MAX(sort) FROM categories") or 0) + 10
    category_id = db.insert("categories", {"name": name, "parent_id": parent_id, "kind": kind, "sort": sort})
    audit.subject(name)
    return JSONResponse({"id": category_id, "name": name}, status_code=201)


@router.patch("/api/v1/categories/{category_id}")
async def change_category(category_id: str, request: Request):
    """Eine Kategorie umbenennen; eine eigene auch unter eine andere Oberkategorie verschieben."""
    device, payload = await _adult_payload(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(category_id)
    db = get_db()
    before = db.one("SELECT id, name, parent_id FROM categories WHERE id = ?", (parsed,)) if parsed is not None else None
    if before is None:
        return _not_found("Kategorie")
    if not payload or set(payload) - {"name", "parent_id"}:
        return _error(400, "invalid_request", "Die Anfrage enthält unbekannte Felder.")
    data, notes = {}, []
    if "name" in payload:
        name = payload["name"]
        if not isinstance(name, str) or not " ".join(name.split()):
            return _error(400, "invalid_request", "Bitte gib der Kategorie einen Namen.")
        data["name"] = " ".join(name.split())[:60]
        if db.one("SELECT id FROM categories WHERE lower(name) = lower(?) AND id != ?", (data["name"], parsed)):
            return _error(409, "duplicate", "Eine Kategorie mit diesem Namen gibt es schon.")
        if data["name"] != before["name"]:
            notes.append(f"Kategorie „{before['name']}“ heißt jetzt „{data['name']}“")
    name = data.get("name", before["name"])
    if "parent_id" in payload:
        try:
            data["parent_id"] = kategorien.check_parent(db, parsed, payload["parent_id"])
        except kategorien.CategoryError as error:
            return _error(400, "invalid_request", str(error))
        if data["parent_id"] != before["parent_id"]:
            notes.append(kategorien.moved_text(db, name, data["parent_id"]))
    db.update("categories", "id", parsed, data)
    for text in notes:
        audit.note(text)
    if not notes:
        audit.skip()
    services.schedule_refresh()
    return {"id": parsed, "name": name}


@router.delete("/api/v1/categories/{category_id}")
def delete_category(category_id: str, request: Request):
    """Eine eigene Kategorie löschen; ihre Buchungen gehen an die Oberkategorie oder „Sonstiges“."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    db = get_db()
    if household.is_child(db, device.person_id):
        return _error(403, "read_only", "Mit diesem Handy lässt sich nichts ändern.")
    parsed = _transaction_id(category_id)
    if parsed is None or not db.one("SELECT id FROM categories WHERE id = ?", (parsed,)):
        return _not_found("Kategorie")
    try:
        audit.subject(kategorien.delete(db, parsed)["name"])
    except kategorien.CategoryError as error:
        return _error(400, "invalid_request", str(error))
    services.schedule_refresh()
    return {"ok": True}


@router.get("/api/v1/learned")
def list_learned(request: Request):
    """Was Kassensturz aus Korrekturen gelernt hat: Name und Kategorie, sonst nichts."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    if household.is_child(get_db(), device.person_id):
        return _error(403, "read_only", "Mit diesem Handy lässt sich nichts ändern.")
    rows = get_db().query(
        "SELECT l.id, l.label, l.sign, c.name AS category_name FROM learned_categories l "
        "LEFT JOIN categories c ON c.id = l.category_id WHERE l.parent_id IS NULL ORDER BY l.label COLLATE NOCASE")
    visible = _visible_learned(device)
    return {"items": [{"id": int(r["id"]), "label": r["label"], "sign": r["sign"], "category": r["category_name"]}
                      for r in rows if visible(r["label"])][:500]}


def _visible_learned(device):
    """Gelerntes steht unter dem Namen der Gegenstelle. Gibt es eigene Konten, sieht eine Person nur Namen aus
    Buchungen, die sie selbst sieht; sonst stünden hier Empfänger aus den privaten Konten der anderen."""
    view = _view(device)
    if view is get_db():
        return lambda _label: True
    names = {" ".join((r["counterparty"] or "").split())[:60]
             for r in view.query("SELECT DISTINCT counterparty FROM transactions WHERE counterparty IS NOT NULL")}

    def visible(label: str | None) -> bool:
        label = label or ""
        return label in names or label.split(": ", 1)[0] in names
    return visible


@router.delete("/api/v1/learned/{learned_id}")
def forget_learned(learned_id: str, request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(learned_id)
    db = get_db()
    row = db.one("SELECT label FROM learned_categories WHERE id = ? AND parent_id IS NULL", (parsed,)) if parsed else None
    if row is None or not _visible_learned(device)(row["label"]):
        return _not_found("Eintrag")
    categorize.forget(db, parsed)
    changed = categorize.recategorize(db)
    audit.subject(row["label"])
    services.schedule_refresh()
    return {"ok": True, "recategorized": changed}


RULE_FIELDS = ("any", "counterparty", "purpose")
RULE_SIGNS = ("any", "out", "in")
MAX_RULE_PATTERN = 80


def _rule_item(row: dict) -> dict:
    transfer = bool(row["mark_transfer"])
    return {"id": int(row["id"]), "pattern": row["pattern"], "field": row["field"], "sign": row["sign"],
            "enabled": bool(row["enabled"]), "transfer": transfer,
            "category": None if row["category_id"] is None else {"id": int(row["category_id"]),
                                                                 "name": row["category_name"]}}


def _rules_device(request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    if household.is_child(get_db(), device.person_id):
        return _error(403, "read_only", "Mit diesem Handy lässt sich nichts ändern.")
    return device


def _rule_row(db, rule_id: int) -> dict | None:
    return db.one("SELECT r.*, c.name AS category_name FROM rules r LEFT JOIN categories c ON c.id = r.category_id "
                  "WHERE r.id = ?", (rule_id,))


@router.get("/api/v1/rules")
def list_rules(request: Request):
    """Die eigenen Regeln, wie unter Einstellungen in der Weboberfläche: die zuerst geprüften oben."""
    device = _rules_device(request)
    if isinstance(device, Response):
        return device
    rows = get_db().query("SELECT r.*, c.name AS category_name FROM rules r LEFT JOIN categories c "
                          "ON c.id = r.category_id ORDER BY r.priority, r.id LIMIT 500")
    return {"items": [_rule_item(r) for r in rows]}


@router.post("/api/v1/rules")
async def create_rule(request: Request):
    """Eine Regel anlegen: Suchbegriff, Kategorie, wo gesucht wird und für welche Richtung."""
    device = _rules_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None or not set(payload) <= {"pattern", "category_id", "field", "sign"}:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    pattern = payload.get("pattern")
    pattern = " ".join(pattern.split()) if isinstance(pattern, str) else ""
    if not pattern or len(pattern) > MAX_RULE_PATTERN:
        return _error(400, "invalid_request", f"Bitte einen Suchbegriff mit 1 bis {MAX_RULE_PATTERN} Zeichen.")
    field = payload.get("field", "any")
    sign = payload.get("sign", "any")
    if field not in RULE_FIELDS or sign not in RULE_SIGNS:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    db = get_db()
    try:
        category = mobile_write._category(db, payload.get("category_id"))
    except mobile_write.MobileWriteError as error:
        return _write_error(error)
    transfer = category["kind"] == "transfer"
    name = db.scalar("SELECT name FROM categories WHERE id = ?", (category["id"],))
    rule_id = db.insert("rules", {"pattern": pattern, "field": field, "sign": sign, "category_id": category["id"],
                                  "mark_transfer": 1 if transfer else 0, "priority": 100, "enabled": 1,
                                  "created": now_iso()})
    changed = categorize.recategorize(db)
    audit.subject(f"„{pattern[:40]}“ → {'Umbuchung' if transfer else name}")
    services.schedule_refresh()
    return JSONResponse({"rule": _rule_item(_rule_row(db, rule_id)), "recategorized": changed}, status_code=201)


@router.patch("/api/v1/rules/{rule_id}")
async def update_rule(rule_id: str, request: Request):
    """Eine Regel an- oder ausschalten."""
    device = _rules_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(rule_id)
    db = get_db()
    row = _rule_row(db, parsed) if parsed else None
    if row is None:
        return _not_found("Regel")
    payload = await _json_object(request)
    if payload is None or set(payload) != {"enabled"} or not isinstance(payload["enabled"], bool):
        return _error(400, "invalid_request", "Erwartet wird genau das Feld enabled.")
    if bool(row["enabled"]) == payload["enabled"]:
        audit.skip()
        return {"rule": _rule_item(row), "recategorized": 0}
    db.update("rules", "id", parsed, {"enabled": 1 if payload["enabled"] else 0})
    changed = categorize.recategorize(db)
    audit.subject(f"„{row['pattern'][:40]}“ " + ("eingeschaltet" if payload["enabled"] else "ausgeschaltet"))
    services.schedule_refresh()
    return {"rule": _rule_item(_rule_row(db, parsed)), "recategorized": changed}


@router.delete("/api/v1/rules/{rule_id}")
def delete_rule(rule_id: str, request: Request):
    device = _rules_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(rule_id)
    db = get_db()
    row = _rule_row(db, parsed) if parsed else None
    if row is None:
        return _not_found("Regel")
    db.execute("DELETE FROM rules WHERE id = ?", (parsed,))
    changed = categorize.recategorize(db)
    audit.subject(f"„{row['pattern'][:40]}“")
    services.schedule_refresh()
    return {"ok": True, "recategorized": changed}


@router.get("/api/v1/projects")
def list_projects(request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    return {"items": [_project_item(p) for p in projects.overview(_view(device))["items"]]}


@router.get("/api/v1/projects/{project_id}")
def project_detail(project_id: str, request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(project_id)
    if parsed is None:
        return _not_found("Projekt")
    try:
        p = projects.detail(_view(device), parsed)
    except projects.ProjectError:
        return _not_found("Projekt")
    return {**_project_item(p),
            "categories": [{"name": c["name"], "cents": int(c["cents"])} for c in p["categories"]],
            "months": [{"month": m["month"], "cents": int(m["cents"])} for m in p["months"]],
            "transactions": [{"id": int(t["id"]), "booking_date": t["booking_date"], "amount_cents": int(t["amount_cents"]),
                              "counterparty": t["counterparty"] or t["purpose"], "category": t["category_name"],
                              "account": t["account_name"], "transfer": bool(t["is_transfer"])}
                             for t in p["transactions"][:100]]}


def _charge_item(c: dict) -> dict:
    return {"started": c["started"], "site": c["site"], "network": c["network"], "kwh": c["kwh"],
            "total_cents": c["total_cents"], "idle_cents": c["idle_cents"],
            "price_per_kwh_cents": c["price_per_kwh_cents"]}


@router.get("/api/v1/charging")
def charging_months(request: Request):
    """Laden je Monat aus Ladecockpit, soweit diese Person die Buchungen sieht."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    data = charging.summary(_view(device))
    return {"months": [{k: m[k] for k in ("month", "sessions", "kwh", "total_cents", "idle_cents", "price_per_kwh_cents")}
                       for m in data["months"]],
            "count": data["count"], "unlinked_count": data["unlinked_count"]}


@router.get("/api/v1/transactions/{tx_id}/charging")
def transaction_charging(tx_id: str, request: Request):
    """Die Ladung, die eine Buchung bezahlt hat, oder null."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(tx_id)
    if parsed is None or not household.sees_transaction(get_db(), device.person_id, parsed):
        return _not_found("Buchung")
    found = charging.for_transactions(get_db(), [parsed]).get(parsed)
    return {"charging": _charge_item(found) if found else None}


@router.get("/api/v1/transactions/{tx_id}/project")
def transaction_project(tx_id: str, request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(tx_id)
    if parsed is None or not household.sees_transaction(get_db(), device.person_id, parsed):
        return _not_found("Buchung")
    current = get_db().scalar("SELECT project_id FROM project_tx WHERE tx_id = ?", (parsed,))
    options_ = [{"id": int(p["id"]), "name": p["name"]} for p in projects.overview(get_db())["items"]
                if not p["archived"] or p["id"] == current]
    return {"project_id": current, "projects": options_}


@router.put("/api/v1/transactions/{tx_id}/project")
async def set_transaction_project(tx_id: str, request: Request):
    """Einen Umsatz, den die Person sieht, einem Projekt zuordnen oder herausnehmen (null)."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(tx_id)
    if parsed is None or not household.sees_transaction(get_db(), device.person_id, parsed):
        return _not_found("Buchung")
    payload = await _json_object(request)
    if payload is None or set(payload) != {"project_id"}:
        return _error(400, "invalid_request", "Erwartet wird genau das Feld project_id.")
    db = get_db()
    before = db.scalar("SELECT project_id FROM project_tx WHERE tx_id = ?", (parsed,))
    try:
        projects.set_for(db, parsed, payload["project_id"])
    except projects.ProjectError as error:
        return _plan_error(error)
    if payload["project_id"] == before:
        audit.skip()
    else:
        row = db.one("SELECT * FROM transactions WHERE id = ?", (parsed,))
        name = db.scalar("SELECT name FROM projects WHERE id = ?", (payload["project_id"],)) if payload["project_id"] else None
        audit.note(f"{audit.tx_label(row)}: " + (f"Projekt „{name}“" if name else "aus dem Projekt genommen"), row["account_id"])
    return {"project_id": payload["project_id"]}


@router.get("/api/v1/transactions/{tx_id}/contract")
def transaction_contract(tx_id: str, request: Request):
    """Der Vertrag eines Umsatzes und die Verträge zur Auswahl, soweit die Person sie sieht."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(tx_id)
    if parsed is None or not household.sees_transaction(get_db(), device.person_id, parsed):
        return _not_found("Buchung")
    try:
        return contract_links.info(get_db(), parsed, _view(device))
    except contract_links.LinkError as error:
        return _plan_error(error)


@router.put("/api/v1/transactions/{tx_id}/contract")
async def set_transaction_contract(tx_id: str, request: Request):
    """Einen Umsatz oder seine ganze Reihe einem Vertrag zuordnen; null überlässt ihn wieder der Erkennung."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    db = get_db()
    parsed = _transaction_id(tx_id)
    if parsed is None or not household.sees_transaction(db, device.person_id, parsed):
        return _not_found("Buchung")
    payload = await _json_object(request)
    if (payload is None or "contract_key" not in payload or set(payload) - {"contract_key", "series"}
            or not isinstance(payload["contract_key"], (str, type(None))) or not isinstance(payload.get("series", False), bool)):
        return _error(400, "invalid_request", "Erwartet werden contract_key und series.")
    key = payload["contract_key"] or None
    if key and not household.sees_contract(db, device.person_id, key):
        return _not_found("Vertrag")
    try:
        result = contract_links.assign(db, parsed, key, payload.get("series", False))
    except contract_links.LinkError as error:
        return _plan_error(error)
    row = db.one("SELECT * FROM transactions WHERE id = ?", (parsed,))
    audit.note(f"{audit.tx_label(row)}: {contract_links.describe(db, result, key)}", row["account_id"])
    services.schedule_refresh()
    return result


@router.get("/api/v1/transactions/{tx_id}/contract/draft")
def transaction_contract_draft(tx_id: str, request: Request, tx_ids: str = ""):
    """Vorschlag für einen neuen Vertrag aus diesem Umsatz, nur mit Buchungen, die die Person sieht."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(tx_id)
    if parsed is None or not household.sees_transaction(get_db(), device.person_id, parsed):
        return _not_found("Buchung")
    try:
        return contract_links.draft(get_db(), parsed, _view(device), contract_links.parse_ids(tx_ids))
    except contract_links.LinkError as error:
        return _plan_error(error)


@router.post("/api/v1/transactions/{tx_id}/contract")
async def create_transaction_contract(tx_id: str, request: Request):
    """Aus einem Umsatz einen Vertrag anlegen, samt den angehakten und künftigen Buchungen."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    db = get_db()
    parsed = _transaction_id(tx_id)
    if parsed is None or not household.sees_transaction(db, device.person_id, parsed):
        return _not_found("Buchung")
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    try:
        result = contract_links.create(db, parsed, payload, _view(device))
    except contract_links.LinkError as error:
        return _plan_error(error)
    row = db.one("SELECT * FROM transactions WHERE id = ?", (parsed,))
    audit.note(f"{audit.tx_label(row)}: {contract_links.created_note(result)}", row["account_id"])
    services.schedule_refresh()
    return result


# Eigene Budgets einer anderen Person stehen nicht im Protokoll am Handy.
_OWN_BUDGET_ROUTES = ("PUT /api/v1/budgets/own/{category_id}", "PUT /api/persons/{pid}/budgets/{cid}")


@router.get("/api/v1/changes")
def list_changes(request: Request, offset: int = Query(default=0, ge=0), limit: int = Query(default=50, ge=1, le=100)):
    """Wer was geändert hat, das Neueste zuerst: nur Einträge zu Konten, die die Person sieht, oder zum ganzen Haushalt."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    view = _view(device)
    where = "WHERE NOT (route IN (?, ?) AND COALESCE(person_id, -1) != ?)"
    params = (*_OWN_BUDGET_ROUTES, device.person_id if device.person_id is not None else -1)
    rows = view.query(f"SELECT at, actor, actor_kind, text FROM audit_log {where} ORDER BY id DESC LIMIT ? OFFSET ?",
                      (*params, limit, offset))
    total = view.scalar(f"SELECT COUNT(*) FROM audit_log {where}", params)
    return {"items": [{"at": r["at"], "actor": r["actor"], "phone": r["actor_kind"] == "phone", "text": r["text"]}
                      for r in rows], "total": int(total or 0)}


@router.get("/api/v1/loans")
def loan_summary(request: Request):
    """Alle Kredite, die die Person sieht: Restschuld, Rate, Ende und was schon getilgt ist."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    return loans.summary(get_db(), _view(device))


@router.get("/api/v1/accounts/{account_id}/forecast")
def account_forecast(account_id: str, request: Request):
    """Prognose eines Girokontos mit allen Bestandteilen: Stand, Einnahmen, feste Zahlungen, Überträge, Alltagsrate."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(account_id)
    if parsed is None or not household.sees_account(get_db(), device.person_id, parsed):
        return _not_found("Konto")
    from . import dispo

    result = dispo.breakdown(_view(device), parsed)
    if result is None:
        return _not_found("Girokonto")
    return result


def _transfer_answer(device, call, *args):
    from . import transfers

    try:
        result = call(get_db(), _view(device), *args)
    except transfers.TransferError as error:
        return _error(error.status, "not_found" if error.status == 404 else "invalid_request", error.message)
    services.schedule_refresh()
    return {"item": result, **transfers.overview(_view(device))}


@router.get("/api/v1/transfers")
def transfer_overview(request: Request):
    """Regelmäßige Umbuchungen zwischen eigenen Konten: von Hand angelegte und erkannte, mit ihrem Stand."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    from . import transfers

    return transfers.overview(_view(device))


@router.post("/api/v1/transfers")
async def create_transfer(request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    from . import transfers

    answer = _transfer_answer(device, transfers.create, payload)
    if isinstance(answer, dict):
        audit.note(transfers.describe(answer["item"]))
    return answer


@router.post("/api/v1/transfers/exclude")
async def exclude_transfer(request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    from . import transfers

    answer = _transfer_answer(device, transfers.exclude, payload)
    if isinstance(answer, dict):
        item = answer["item"]
        audit.note(f"Umbuchung {item['source']} an {item['target']} zählt nicht mehr in der Prognose")
    return answer


@router.patch("/api/v1/transfers/{rule_id}")
async def update_transfer(rule_id: str, request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(rule_id)
    payload = await _json_object(request)
    if parsed is None or payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    from . import transfers

    answer = _transfer_answer(device, transfers.update, parsed, payload)
    if isinstance(answer, dict):
        audit.note(transfers.describe(answer["item"]))
    return answer


@router.delete("/api/v1/transfers/{rule_id}")
def delete_transfer(rule_id: str, request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(rule_id)
    if parsed is None:
        return _not_found("Umbuchung")
    from . import transfers

    return _transfer_answer(device, transfers.delete, parsed)


@router.put("/api/v1/accounts/{account_id}/loan/payee")
async def link_loan_payee(account_id: str, request: Request):
    """Verknüpft einen Kredit mit dem Empfänger einer Buchung: Jede Abbuchung an ihn zählt dann als Rate.

    ``{"transaction_id": 123}`` verknüpft, ``{"transaction_id": null}`` löst die Verknüpfung."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(account_id)
    payload = await _json_object(request)
    if payload is None or set(payload) != {"transaction_id"}:
        return _error(400, "invalid_request", "Erwartet wird genau das Feld transaction_id.")
    db = get_db()
    if parsed is None or not household.sees_account(db, device.person_id, parsed):
        return _not_found("Konto")
    tx_id = payload["transaction_id"]
    payee = None
    if tx_id is not None:
        if isinstance(tx_id, bool) or not isinstance(tx_id, int) or not household.sees_transaction(db, device.person_id, tx_id):
            return _not_found("Buchung")
        row = db.one("SELECT amount_cents, counterparty FROM transactions WHERE id = ?", (tx_id,))
        if row["amount_cents"] >= 0 or not (row["counterparty"] or "").strip():
            return _error(400, "invalid_request", "Verknüpfen lässt sich nur eine Abbuchung mit Empfänger.")
        payee = row["counterparty"]
    try:
        _name, sentence = loans.link_payee(db, parsed, payee)
    except loans.LoanError as error:
        return _plan_error(error)
    audit.note(sentence, parsed)
    services.schedule_refresh()
    plan = loans.overview(db, parsed, payments_db=_view(device))
    plan.pop("account_id", None)
    return plan


@router.get("/api/v1/accounts/{account_id}/loan")
def loan_plan(account_id: str, request: Request, extra_cents: int = Query(default=0)):
    """Tilgungsplan eines Kredits, den die Person sieht; mit extra_cents die Wirkung einer Sondertilgung heute."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(account_id)
    if parsed is None or not household.sees_account(get_db(), device.person_id, parsed):
        return _not_found("Konto")
    try:
        plan = loans.overview(get_db(), parsed, extra_cents, payments_db=_view(device))
    except loans.LoanError as error:
        return _plan_error(error)
    plan.pop("account_id", None)
    return plan


@router.put("/api/v1/budgets/{category_id}")
async def set_budget(category_id: str, request: Request):
    """Das Monatsbudget einer Ausgabenkategorie setzen; null entfernt es."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed_id = _transaction_id(category_id)
    if parsed_id is None:
        return _error(404, "not_found", "Kategorie nicht gefunden.")
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    old = get_db().scalar("SELECT budget_cents FROM categories WHERE id = ?", (parsed_id,))
    try:
        budget = mobile_write.set_budget(get_db(), parsed_id, payload)
    except mobile_write.MobileWriteError as error:
        return _write_error(error)
    new = budget["limit_cents"]
    if "share_bp" in budget:
        share = budget["share_bp"]
        if share is None:
            audit.note(f"Prozent-Budget „{budget['name']}“ entfernt")
        else:
            whole, frac = divmod(int(share), 100)
            audit.note(f"Prozent-Budget „{budget['name']}“: {whole},{frac:02d} %")
    elif new == old:
        audit.skip()
    elif new is None:
        audit.note(f"Budget „{budget['name']}“ entfernt (vorher {euro(old)})")
    else:
        audit.note(f"Budget „{budget['name']}“: {euro(new)}" + (f" statt {euro(old)}" if old else ""))
    services.schedule_refresh()
    return {"budget": budget}


@router.put("/api/v1/budgets/{category_id}/brake")
async def set_budget_brake(category_id: str, request: Request):
    """Ob das Handy nach einem Kauf meldet, was vom Budget dieser Kategorie übrig ist."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed_id = _transaction_id(category_id)
    payload = await _json_object(request)
    if payload is None or set(payload) != {"on"} or not isinstance(payload["on"], bool):
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    name = get_db().scalar("SELECT name FROM categories WHERE id = ? AND kind = 'expense'", (parsed_id,)) if parsed_id else None
    if name is None:
        return _error(404, "not_found", "Kategorie nicht gefunden.")
    get_db().update("categories", "id", parsed_id, {"brake": int(payload["on"])})
    audit.note(f"Rest nach jedem Kauf melden, „{name}“: {'an' if payload['on'] else 'aus'}")
    return {"on": payload["on"]}


@router.put("/api/v1/budgets/own/{category_id}")
async def set_own_budget(category_id: str, request: Request):
    """Ein Budget setzen oder entfernen, das nur die eigenen Konten dieser Person zählt."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed_id = _transaction_id(category_id)
    if parsed_id is None:
        return _not_found("Kategorie")
    payload = await _json_object(request)
    if payload is None or set(payload) != {"limit_cents"}:
        return _error(400, "invalid_request", "Erwartet wird genau das Feld limit_cents.")
    try:
        budget = household.set_own_budget(get_db(), device.person_id, parsed_id, payload["limit_cents"])
    except household.HouseholdError as error:
        code = {400: "invalid_request", 404: "not_found"}.get(error.status, "not_possible")
        return _error(error.status, code, error.message)
    audit.note(f"Eigenes Budget für „{budget['name']}“: " + (euro(budget["limit_cents"]) if budget["limit_cents"] else "entfernt"))
    services.schedule_refresh()
    return {"budget": budget}


@router.patch("/api/v1/contracts/{key:path}")
async def update_contract(key: str, request: Request):
    """Einen Vertrag bestätigen, ignorieren oder kündigen, oder eine Preisänderung zur Kenntnis nehmen."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    if not household.sees_contract(get_db(), device.person_id, key):
        return _not_found("Vertrag")
    try:
        contract = mobile_write.update_contract(get_db(), key, payload)
    except mobile_write.MobileWriteError as error:
        return _write_error(error)
    services.schedule_refresh()
    return {"contract": contract}


@router.post("/api/v1/upcoming/change")
async def change_upcoming(request: Request):
    """Eine erwartete Zahlung eines Vertrags ändern, verschieben, ausfallen lassen oder den Vertrag anders zuordnen."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None or not isinstance(payload.get("key"), str):
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    if not household.sees_contract(get_db(), device.person_id, payload["key"]):
        return _not_found("Vertrag")
    try:
        text = mobile_write.change_upcoming(get_db(), _view(device), payload)
    except mobile_write.MobileWriteError as error:
        return _write_error(error)
    row = get_db().one("SELECT name, account_id FROM contracts WHERE key = ?", (payload["key"],))
    audit.note(f"Geplante Zahlung {row['name']}: {text}", row["account_id"])
    services.schedule_refresh()
    return {"ok": True}


@router.post("/api/v1/contracts")
async def create_contract(request: Request):
    """Einen Eintrag von Hand anlegen, etwa ein Einkommen, das Kassensturz noch nicht erkannt hat."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    try:
        contract = mobile_write.create_contract(get_db(), payload)
    except mobile_write.MobileWriteError as error:
        return _write_error(error)
    services.schedule_refresh()
    return {"contract": contract}


@router.delete("/api/v1/contracts/{key:path}")
def delete_contract(key: str, request: Request):
    """Einen selbst angelegten Eintrag löschen oder einen erkannten ausblenden."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    if not household.sees_contract(get_db(), device.person_id, key):
        return _not_found("Vertrag")
    try:
        mobile_write.delete_contract(get_db(), key)
    except mobile_write.MobileWriteError as error:
        return _write_error(error)
    services.schedule_refresh()
    return {"ok": True}


@router.post("/api/v1/contracts/{key:path}/letter")
async def contract_letter(key: str, request: Request):
    """Das Kündigungsschreiben erstellen; nichts wird gespeichert oder gesendet."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    if not household.sees_contract(get_db(), device.person_id, key):
        return _not_found("Vertrag")
    try:
        return mobile_write.contract_letter(get_db(), key, payload)
    except mobile_write.MobileWriteError as error:
        return _write_error(error)


# --- Depot-Positionen ----------------------------------------------------------------------

def _holding_error(error: holdings.HoldingError) -> JSONResponse:
    code = {404: "not_found", 409: "not_editable", 502: "upstream_unavailable"}.get(error.status, "invalid_request")
    return _error(error.status, code, error.message)


def _visible_holding(db, person_id, holding_id: str) -> int | None:
    parsed = _transaction_id(holding_id)
    if parsed is None:
        return None
    account_id = db.scalar("SELECT account_id FROM holdings WHERE id = ?", (parsed,))
    return parsed if account_id is not None and household.sees_account(db, person_id, account_id) else None


@router.get("/api/v1/accounts/{account_id}/holdings")
def account_holdings(account_id: str, request: Request):
    """Positionen eines Depots, das die Person sieht, mit Summe und Gewinn gegenüber dem Einstand."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(account_id)
    if parsed is None or not household.sees_account(get_db(), device.person_id, parsed):
        return _not_found("Konto")
    return holdings.for_account(_view(device), parsed)


@router.get("/api/v1/holdings/search")
def holdings_search(request: Request, q: str = Query(default=""), kind: str = Query(default="wertpapier")):
    """Wertpapiere (ISIN, WKN, Name) oder Kryptowährungen für eine neue Position suchen."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    try:
        return {"items": holdings.search(q, kind)}
    except holdings.HoldingError as error:
        return _holding_error(error)
    except holdings.PriceError as error:
        return _error(502, "upstream_unavailable", str(error))


@router.post("/api/v1/accounts/{account_id}/holdings")
async def add_holding(account_id: str, request: Request):
    """Eine Position von Hand anlegen: symbol aus der Suche (oder isin), quantity, optional name und cost_cents."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    parsed = _transaction_id(account_id)
    payload = await _json_object(request)
    if payload is None or set(payload) - {"kind", "symbol", "isin", "name", "quantity", "cost_cents"}:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    db = get_db()
    if parsed is None or not household.sees_account(db, device.person_id, parsed):
        return _not_found("Konto")
    try:
        item = holdings.add(db, parsed, dict(payload))
    except holdings.HoldingError as error:
        return _holding_error(error)
    audit.note(f"Position „{item['name']}“ angelegt", parsed)
    services.schedule_refresh()
    return JSONResponse({"holding": item}, status_code=201)


@router.patch("/api/v1/holdings/{holding_id}")
async def update_holding(holding_id: str, request: Request):
    """Stückzahl, Name oder Einstand einer von Hand gepflegten Position ändern."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    payload = await _json_object(request)
    if payload is None or not payload or set(payload) - {"quantity", "name", "cost_cents"}:
        return _error(400, "invalid_request", "Ungültige Anfrage.")
    db = get_db()
    parsed = _visible_holding(db, device.person_id, holding_id)
    if parsed is None:
        return _not_found("Position")
    try:
        item = holdings.update(db, parsed, dict(payload))
    except holdings.HoldingError as error:
        return _holding_error(error)
    audit.note(f"Position „{item['name']}“ geändert", item["account_id"])
    services.schedule_refresh()
    return {"holding": item}


@router.delete("/api/v1/holdings/{holding_id}")
def delete_holding(holding_id: str, request: Request):
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    db = get_db()
    parsed = _visible_holding(db, device.person_id, holding_id)
    if parsed is None:
        return _not_found("Position")
    name = db.scalar("SELECT name FROM holdings WHERE id = ?", (parsed,))
    try:
        account_id = holdings.delete(db, parsed)
    except holdings.HoldingError as error:
        return _holding_error(error)
    audit.note(f"Position „{name}“ gelöscht", account_id)
    services.schedule_refresh()
    return {"ok": True}


@router.post("/api/v1/holdings/prices")
def refresh_holding_prices(request: Request):
    """Kurse aller von Hand gepflegten Positionen jetzt holen."""
    device = _authenticated_device(request)
    if isinstance(device, Response):
        return device
    result = holdings.update_prices(get_db())
    services.schedule_refresh()
    return result
