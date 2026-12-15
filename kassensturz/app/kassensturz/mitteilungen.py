"""Mitteilungen, die die Handy-App selbst abholt und anzeigt, ohne Home Assistant und ohne fremden Dienst.

Jedes Handy mit eingeschaltetem Schalter hat einen eigenen Schlüssel, der nur diese Mitteilungen lesen darf.
Die Anmeldung der App bleibt davon getrennt: Ihr Refresh-Token wechselt bei jedem Erneuern, und der Abruf im
Hintergrund käme ihr sonst in die Quere.

Was gemeldet wird, rechnet Kassensturz je Person aus deren Sicht: Hinweise zu fremden eigenen Konten kommen
nicht an. ``person_id`` 0 steht für ein Handy ohne Person.
"""
from __future__ import annotations

import logging
import secrets
from datetime import UTC, datetime, timedelta

from . import household, options
from .db import Database
from .mobile_auth import REFRESH_TTL, _typed_hash

log = logging.getLogger("kassensturz.mitteilungen")
# Ältere Mitteilungen zeigt ein Handy nicht mehr, das lange aus war.
SHOW_DAYS = 3
# Danach bleibt nur der Schlüssel, damit derselbe Hinweis nicht noch einmal kommt.
TEXT_DAYS = 14
BATCH = 20
# Arten, die sich in der App einzeln ausschalten lassen; das Handy wählt selbst aus, was es zeigt.
BOOKINGS, HINTS, REVIEWS = "bookings", "hints", "reviews"
# Seite, die ein Tippen öffnet. Die Übersicht zeigt jeden Hinweis mit seinen Knöpfen, deshalb ist sie die Regel.
_PAGES = {"budget": "planning", "own-budget": "planning", "budget-plan": "planning", "warranty": "papers"}


def _who(person_id: int | None) -> int:
    return int(person_id or 0)


def _stamp(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="seconds")


def _now(now: datetime | None = None) -> datetime:
    return now or datetime.now(UTC)


# --- Schlüssel der Handys -----------------------------------------------------

def _active(db: Database, now: datetime | None = None) -> list[dict]:
    """Handys, die Mitteilungen selbst abholen. Wie die Anmeldung endet das nach 30 Tagen ohne die App."""
    return db.query(
        "SELECT t.device_id, t.token_hash, d.person_id FROM phone_notice_tokens AS t "
        "JOIN mobile_devices AS d ON d.id = t.device_id "
        "LEFT JOIN persons AS p ON p.id = d.person_id "
        "WHERE d.revoked_at IS NULL AND COALESCE(p.is_child, 0) = 0 "
        "AND COALESCE(d.last_used_at, d.created_at) >= ?", (_stamp(_now(now) - REFRESH_TTL),))


def turn_on(db: Database, device_id: str, person_id: int | None) -> dict:
    """Einschalten: ein neuer Schlüssel; ein früherer dieses Handys gilt nicht mehr."""
    # Was schon offen ist, kennt die Person aus der App. Gemeldet wird erst, was danach dazukommt.
    _collect_for(db, person_id, [])
    token = secrets.token_urlsafe(32)
    with db.tx(immediate=True):
        db.execute("DELETE FROM phone_notice_tokens WHERE device_id = ?", (device_id,))
        db.insert("phone_notice_tokens", {"device_id": device_id, "token_hash": _typed_hash("notice", token),
                                          "created_at": _stamp(_now())})
    return {"token": token, "after": int(db.scalar("SELECT COALESCE(MAX(id), 0) FROM phone_notices") or 0)}


def turn_off(db: Database, device_id: str) -> None:
    db.execute("DELETE FROM phone_notice_tokens WHERE device_id = ?", (device_id,))


def device_for(db: Database, token: str, now: datetime | None = None) -> dict | None:
    if not token:
        return None
    wanted = _typed_hash("notice", token)
    return next((d for d in _active(db, now) if secrets.compare_digest(d["token_hash"], wanted)), None)


def pull(db: Database, person_id: int | None, after: int, now: datetime | None = None) -> dict:
    """Neues seit ``after``, ältestes zuerst; ``after`` in der Antwort ist der nächste Stand."""
    rows = db.query(
        "SELECT id, title, message, kind, target FROM phone_notices WHERE person_id = ? AND id > ? AND created >= ? AND title != '' "
        "ORDER BY id LIMIT ?", (_who(person_id), after, _stamp(_now(now) - timedelta(days=SHOW_DAYS)), BATCH))
    return {"items": rows, "after": rows[-1]["id"] if rows else after}


# --- Home Assistant -------------------------------------------------------------

def replaces(db: Database, service: str | None, default: str | None) -> bool:
    """Ob Handys diese Meldung selbst zeigen, sodass Home Assistant sie nicht auch noch schickt.

    Der eigene Dienst einer Person schweigt, sobald ihr Handy selbst meldet, der allgemeine, sobald
    irgendein Handy das tut."""
    phones = {d["person_id"] for d in _active(db)}
    if not phones:
        return False
    service, default = (service or "").strip(), (default or "").strip()
    if not service or service == default:
        return True
    owners = {p["id"] for p in db.query("SELECT id FROM persons WHERE notify_service = ?", (service,))}
    return bool(owners) and owners <= phones


# --- Was gemeldet wird -------------------------------------------------------------

def _target(alert: dict) -> str:
    if alert.get("contract"):
        return f"contract:{alert['contract']}"
    return _PAGES.get(alert["key"].split(":", 1)[0], "overview")


def _add(db: Database, person_id: int | None, key: str, title: str, message: str, kind: str = HINTS,
         target: str = "overview") -> None:
    # Der Name der App steht schon über jeder Mitteilung.
    title = title.removeprefix("Kassensturz: ")
    title = title[:1].upper() + title[1:]
    if db.one("SELECT 1 FROM phone_notices WHERE person_id = ? AND key = ?", (_who(person_id), key)):
        return
    db.execute("INSERT OR IGNORE INTO phone_notices(person_id, key, title, message, kind, target, created) "
               "VALUES(?, ?, ?, ?, ?, ?, ?)", (_who(person_id), key, title, message, kind, target, _stamp(_now())))


def _collect_for(db: Database, person_id: int | None, rows: list[dict], summary: dict | None = None) -> None:
    from . import expected, services

    opts = options.load()
    view = household.view(db, person_id)
    if summary is None or view is not db:
        summary = services.build_summary(view)
    for alert in services.alerts(view, summary):
        if alert["level"] in ("critical", "warning"):
            _add(db, person_id, alert["key"], alert["title"], alert["text"], HINTS, _target(alert))
    for arrival in expected.arrivals(view):
        _add(db, person_id, arrival["key"], arrival["title"], arrival["text"], BOOKINGS, "transactions")
    review = services.month_review_notice(view) if opts.get("notify_month_review", True) else None
    week = services.week_review_notice(view, summary) if opts.get("notify_week_review", True) else None
    if review:
        _add(db, person_id, review["key"], review["title"], review["message"], REVIEWS,
             f"analysis:{review['key'].removeprefix('review:')}")
    if week:
        _add(db, person_id, week["key"], week["title"], week["message"], REVIEWS, "analysis")
    if rows and opts.get("notify_new_transactions", True):
        seen = {r["id"] for r in view.query("SELECT id FROM transactions WHERE id >= ?", (min(r["id"] for r in rows),))}
        notice = services.transactions_notice([r for r in rows if r["id"] in seen])
        if notice:
            _add(db, person_id, notice["key"], notice["title"], notice["message"], BOOKINGS, "transactions")


def collect(db: Database, rows: list[dict], summary: dict | None = None) -> None:
    """Nach jeder Neuberechnung: Mitteilungen für alle Personen ablegen, deren Handy sie selbst zeigt."""
    for person_id in {d["person_id"] for d in _active(db)}:
        try:
            _collect_for(db, person_id, rows, summary)
        except Exception:
            log.exception("Mitteilungen für die App nicht erstellt")
    db.execute("UPDATE phone_notices SET title = '', message = '' WHERE title != '' AND created < ?",
               (_stamp(_now() - timedelta(days=TEXT_DAYS)),))


def sync_failed(db: Database, connection_id: int, key: str, title: str, message: str) -> None:
    """Ein Abruf braucht jemanden; gemeldet wird das, wer ein Konto dieser Bank sieht.

    Verbindungen über Open Banking tragen eine negative Nummer."""
    table = "connections" if connection_id > 0 else "eb_sessions"
    for person_id in {d["person_id"] for d in _active(db)}:
        if household.view(db, person_id).scalar(f"SELECT 1 FROM {table} WHERE id = ?", (abs(connection_id),)):
            _add(db, person_id, key, title, message)
