"""Mitteilungen, die die Handy-App selbst abholt und anzeigt, ohne Home Assistant und ohne fremden Dienst.

Jedes Handy mit eingeschaltetem Schalter hat einen eigenen Schlüssel. Er darf nur diese Mitteilungen lesen und eine
Frage nach der Kategorie mit einer der angebotenen Kategorien beantworten, sonst nichts.
Die Anmeldung der App bleibt davon getrennt: Ihr Refresh-Token wechselt bei jedem Erneuern, und der Abruf im
Hintergrund käme ihr sonst in die Quere.

Was gemeldet wird, rechnet Kassensturz je Person aus deren Sicht: Hinweise zu fremden eigenen Konten kommen
nicht an. ``person_id`` 0 steht für ein Handy ohne Person.
"""
from __future__ import annotations

import json
import logging
import secrets
from datetime import UTC, datetime, timedelta

from . import bremse, categorize, household, options, wuensche
from .db import Database
from .mobile_auth import REFRESH_TTL, _typed_hash

log = logging.getLogger("kassensturz.mitteilungen")
# Ältere Mitteilungen zeigt ein Handy nicht mehr, das lange aus war.
SHOW_DAYS = 3
# Danach bleibt nur der Schlüssel, damit derselbe Hinweis nicht noch einmal kommt.
TEXT_DAYS = 14
BATCH = 20
# Buchungen ohne richtige Kategorie: so viele fragt ein Abruf einzeln, mit so vielen Kategorien (Android zeigt drei).
ASK_MAX = 3
ASK_CHOICES = 3
ASK_HISTORY_DAYS = 180
# Arten, die sich in der App einzeln ausschalten lassen; das Handy wählt selbst aus, was es zeigt.
BOOKINGS, HINTS, REVIEWS = "bookings", "hints", "reviews"
# Seite, die ein Tippen öffnet. Die Übersicht zeigt jeden Hinweis mit seinen Knöpfen, deshalb ist sie die Regel.
_PAGES = {"budget": "planning", "own-budget": "planning", "budget-plan": "planning", "warranty": "papers",
          "wish-due": "wishes"}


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
        "SELECT t.device_id, t.token_hash, d.name, d.person_id FROM phone_notice_tokens AS t "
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
        "SELECT id, title, message, kind, target, tx_id, choices FROM phone_notices WHERE person_id = ? AND id > ? AND created >= ? AND title != '' "
        "ORDER BY id LIMIT ?", (_who(person_id), after, _stamp(_now(now) - timedelta(days=SHOW_DAYS)), BATCH))
    for row in rows:
        tx_id, ids = row.pop("tx_id"), row.pop("choices")
        row["choices"] = _choices(household.view(db, person_id or None), tx_id, json.loads(ids)) if tx_id and ids else []
    return {"items": rows, "after": rows[-1]["id"] if rows else after}


# --- Kategorie in der Mitteilung wählen ---------------------------------------------

class NoticeError(ValueError):
    def __init__(self, message: str, status: int):
        super().__init__(message)
        self.status = status
        self.message = message


def _open_bookings(view, ids: list[int]) -> list[dict]:
    """Welche dieser Buchungen die Person sieht und noch keine richtige Kategorie haben, die größte zuerst."""
    from . import mobile_read

    return mobile_read.list_transactions(view, ids=ids, limit=len(ids), triage=True)["items"] if ids else []


def _choices(view, tx_id: int, ids: list[int]) -> list[dict]:
    if not _open_bookings(view, [tx_id]):
        return []
    names = {r["id"]: r["name"] for r in view.query("SELECT id, name FROM categories")}
    return [{"id": i, "name": names[i]} for i in ids if i in names]


def _offers(db: Database, view, items: list[dict]) -> dict[int, list[int]]:
    """Je Buchung bis zu drei Kategorien: zuerst der Hinweis aus dem eigenen Bestand, dann die zuletzt häufigsten."""
    hints = categorize.suggestions(db, items)
    since = (_now() - timedelta(days=ASK_HISTORY_DAYS)).date().isoformat()
    often = {kind: [r["category_id"] for r in view.query(
        "SELECT t.category_id, COUNT(*) AS n FROM transactions t JOIN categories c ON c.id = t.category_id "
        "WHERE t.is_transfer = 0 AND c.kind = ? AND COALESCE(c.builtin_key, '') NOT IN ('sonstiges', 'sonstige_einnahmen') "
        "AND t.booking_date >= ? GROUP BY t.category_id ORDER BY n DESC, t.category_id LIMIT ?", (kind, since, ASK_CHOICES + 1))]
        for kind in ("expense", "income")}
    out = {}
    for item in items:
        usual = often["income" if item["amount_cents"] > 0 else "expense"]
        wanted = [hints[item["id"]], *usual] if item["id"] in hints else usual
        out[item["id"]] = list(dict.fromkeys(wanted))[:ASK_CHOICES]
    return out


def _ask(db: Database, view, person_id: int | None, rows: list[dict]) -> set[int]:
    """Fragt bei neuen Buchungen ohne richtige Kategorie nach. Gibt zurück, welche damit schon gemeldet sind."""
    from . import services

    by_id = {r["id"]: r for r in rows}
    items = _open_bookings(view, list(by_id))[:ASK_MAX]
    asked = set()
    for tx_id, ids in _offers(db, view, items).items():
        if not ids:
            continue
        notice = services.transactions_notice([by_id[tx_id]])
        _add(db, person_id, f"category:{tx_id}", "Welche Kategorie passt?", notice["message"], BOOKINGS, "triage",
             tx_id=tx_id, choices=json.dumps(ids))
        asked.add(tx_id)
    return asked


def choose(db: Database, person_id: int | None, notice_id, category_id, now: datetime | None = None) -> dict:
    """Beantwortet eine Frage nach der Kategorie. Es gilt nur eine angebotene Kategorie, und nur für diese Buchung."""
    from . import mobile_write

    if type(notice_id) is not int or type(category_id) is not int:
        raise NoticeError("Ungültige Anfrage.", 400)
    row = db.one("SELECT tx_id, choices FROM phone_notices WHERE id = ? AND person_id = ? AND created >= ? AND tx_id IS NOT NULL",
                 (notice_id, _who(person_id), _stamp(_now(now) - timedelta(days=SHOW_DAYS))))
    if row is None or category_id not in json.loads(row["choices"] or "[]"):
        raise NoticeError("Diese Auswahl gibt es nicht mehr.", 404)
    view = household.view(db, person_id)
    tx = view.one("SELECT * FROM transactions WHERE id = ?", (row["tx_id"],))
    name = db.scalar("SELECT name FROM categories WHERE id = ?", (category_id,))
    if tx is None or name is None:
        raise NoticeError("Diese Auswahl gibt es nicht mehr.", 404)
    if tx["category_id"] == category_id and tx["category_locked"]:
        return {"category": name, "also_changed": 0, "tx": tx, "changed": False}  # noch einmal geschickt
    if not _open_bookings(view, [tx["id"]]):
        raise NoticeError("Die Buchung ist schon zugeordnet.", 409)
    result = mobile_write.update_transaction(db, tx["id"], {"category_id": category_id})
    _brake(db, [tx["id"]])  # erst jetzt steht fest, in welches Budget der Kauf fällt
    return {"category": name, "also_changed": result["also_changed"], "tx": tx, "changed": True}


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
         target: str = "overview", *, tx_id: int | None = None, choices: str | None = None) -> None:
    # Der Name der App steht schon über jeder Mitteilung.
    title = title.removeprefix("Kassensturz: ")
    title = title[:1].upper() + title[1:]
    if db.one("SELECT 1 FROM phone_notices WHERE person_id = ? AND key = ?", (_who(person_id), key)):
        return
    db.execute("INSERT OR IGNORE INTO phone_notices(person_id, key, title, message, kind, target, created, tx_id, choices) "
               "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
               (_who(person_id), key, title, message, kind, target, _stamp(_now()), tx_id, choices))


def _brake_for(db: Database, person_id: int | None, ids: list[int]) -> None:
    for notice in bremse.notices(db, person_id, ids):
        _add(db, person_id, notice["key"], notice["title"], notice["message"], HINTS, "planning")
        if notice["covers"]:
            _add(db, person_id, notice["covers"], "", "")  # ohne Text: gilt als gemeldet, erscheint aber nicht


def _brake(db: Database, ids: list[int]) -> None:
    """Restbudget nach einem Kauf, für alle Personen, deren Handy Mitteilungen selbst zeigt."""
    for who in {d["person_id"] for d in _active(db)}:
        try:
            _brake_for(db, who, ids)
        except Exception:
            log.exception("Restbudget nach dem Kauf nicht gemeldet")


def _collect_for(db: Database, person_id: int | None, rows: list[dict], summary: dict | None = None) -> None:
    from . import expected, services

    opts = options.load()
    view = household.view(db, person_id)
    if summary is None or view is not db:
        summary = services.build_summary(view)
    # Vor den Hinweisen: Meldet die Bremse schon, dass das Budget überschritten ist, kommt das nicht noch einmal.
    _brake_for(db, person_id, [r["id"] for r in rows])
    for alert in [*services.alerts(view, summary), *wuensche.alerts(db, person_id)]:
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
        rows = [r for r in rows if r["id"] in seen]
        asked = _ask(db, view, person_id, rows)
        notice = services.transactions_notice([r for r in rows if r["id"] not in asked])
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
