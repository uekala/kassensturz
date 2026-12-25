"""Wunschliste mit Bedenkzeit: erst aufschreiben, ein paar Tage warten, dann entscheiden.

Ein Wunsch hat Namen, Preis und einen Tag, an dem Kassensturz nachfragt. Danach heißt es: gekauft, doch nicht oder
noch warten. Was am Ende nicht gekauft wurde, zählt als „nicht ausgegeben“. Auf Prognose, Budgets und Kontostände hat
die Liste keinen Einfluss.

Ein Wunsch gehört der Person, deren Handy ihn angelegt hat; andere im Haushalt sehen ihn dort nicht. Ohne Person
gehört er allen Erwachsenen. Die Weboberfläche zeigt alle, wie bei den Konten.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from . import analytics, household
from .db import Database, now_iso
from .util import euro

MAX_CENTS = 100_000_000
MAX_NAME = 80
WAIT_DAYS = 7
MAX_WAIT_DAYS = 90
CLOSED_SHOWN = 10
# Ab dieser Stunde fragt Kassensturz nach, nicht schon um Mitternacht.
ASK_HOUR = 9
# Alle Wünsche des Haushalts, für die Weboberfläche und die Hinweise über Home Assistant
EVERYONE = object()
ACTIONS = {"bought": "bought", "drop": "dropped"}


class WishError(ValueError):
    """Die Angaben passen nicht; ``status`` ist der HTTP-Status dazu."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def _whole(value, lowest: int, highest: int, message: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not lowest <= value <= highest:
        raise WishError(400, message)
    return value


def _days(value) -> int:
    return _whole(value, 1, MAX_WAIT_DAYS, f"Die Bedenkzeit muss zwischen 1 und {MAX_WAIT_DAYS} Tagen liegen.")


def _mine(person) -> tuple[str, tuple]:
    if person is EVERYONE:
        return "1 = 1", ()
    if person is None:
        return "owner_person_id IS NULL", ()
    return "(owner_person_id IS NULL OR owner_person_id = ?)", (person,)


def _one(db: Database, wish_id, person) -> dict:
    where, params = _mine(person)
    row = db.one(f"SELECT * FROM wishes WHERE id = ? AND {where}", (wish_id, *params))
    if row is None:
        raise WishError(404, "Diesen Wunsch gibt es nicht.")
    return row


def create(db: Database, payload: dict, person, today: date | None = None) -> None:
    """Legt einen Wunsch an. In der Weboberfläche darf ``owner_person_id`` sagen, wem er gehört."""
    today = today or date.today()
    allowed = {"name", "cents", "category_id", "days"} | ({"owner_person_id"} if person is EVERYONE else set())
    if set(payload) - allowed:
        raise WishError(400, "Ungültige Anfrage.")
    name = payload.get("name")
    name = " ".join(name.split())[:MAX_NAME] if isinstance(name, str) else ""
    if not name:
        raise WishError(400, "Was möchtest du kaufen? Bitte eintragen.")
    cents = _whole(payload.get("cents"), 1, MAX_CENTS, "Bitte einen Betrag größer als 0 eintragen.")
    days = _days(payload.get("days", WAIT_DAYS))
    category = payload.get("category_id")
    if category is not None:
        _whole(category, 1, 2**53, "Diese Kategorie gibt es nicht.")
        if not db.one("SELECT 1 FROM categories WHERE id = ? AND kind = 'expense'", (category,)):
            raise WishError(400, "Diese Kategorie gibt es nicht.")
    owner = payload.get("owner_person_id") if person is EVERYONE else person
    if owner is not None and (type(owner) is not int or not household.person_exists(db, owner)):
        raise WishError(400, "Diese Person gibt es nicht.")
    db.insert("wishes", {"name": name, "cents": cents, "category_id": category, "owner_person_id": owner,
                         "status": "open", "remind_on": (today + timedelta(days=days)).isoformat(), "created": now_iso()})


def act(db: Database, wish_id: int, action: str, payload: dict, person, today: date | None = None) -> None:
    """gekauft (``bought``), doch nicht (``drop``), noch warten (``wait`` mit ``days``) oder zurückholen (``reopen``)."""
    today = today or date.today()
    if set(payload) - ({"days"} if action in ("wait", "reopen") else set()):
        raise WishError(400, "Ungültige Anfrage.")
    with db.tx(immediate=True):
        wish = _one(db, wish_id, person)
        if (wish["status"] == "open") != (action != "reopen"):
            raise WishError(409, "Über diesen Wunsch ist schon entschieden." if action != "reopen" else "Dieser Wunsch ist noch offen.")
        if action in ACTIONS:
            data = {"status": ACTIONS[action], "decided_on": today.isoformat()}
        elif action in ("wait", "reopen"):
            data = {"status": "open", "decided_on": None,
                    "remind_on": (today + timedelta(days=_days(payload.get("days", WAIT_DAYS)))).isoformat()}
        else:
            raise WishError(404, "Diese Aktion gibt es nicht.")
        db.update("wishes", "id", wish_id, data)


def delete(db: Database, wish_id: int, person) -> None:
    _one(db, wish_id, person)
    db.execute("DELETE FROM wishes WHERE id = ?", (wish_id,))


def _budget_of(db: Database, today: date):
    """Zu einer Kategorie das Haushaltsbudget, das ein Kauf träfe; ohne Kategorie das für Shopping."""
    cats, top = analytics.category_tree(db)
    rows = {b["category_id"]: b for b in analytics.budgets(db.part("shared"), today)}
    shopping = next((cid for cid, c in cats.items() if c["builtin_key"] == "shopping"), None)

    def find(category_id: int | None) -> dict | None:
        cid = category_id or shopping
        row = rows.get(cid) or rows.get(top.get(cid))
        return {"name": row["name"], "left_cents": row["left_cents"]} if row else None

    return find


def _rows(db: Database, person, status: str, order: str, limit: int = -1) -> list[dict]:
    where, params = _mine(person)
    return db.query(f"SELECT * FROM wishes WHERE status {status} AND {where} ORDER BY {order} LIMIT ?", (*params, limit))


def overview(db: Database, person, today: date | None = None) -> dict:
    """Offene Wünsche nach dem Tag der Nachfrage, die letzten Entscheidungen und was nicht ausgegeben wurde."""
    today = today or date.today()
    names = {c["id"]: c["name"] for c in db.query("SELECT id, name FROM categories")}

    def shape(row: dict) -> dict:
        return {"id": row["id"], "name": row["name"], "cents": row["cents"], "category_id": row["category_id"],
                "category": names.get(row["category_id"]), "owner_person_id": row["owner_person_id"],
                "status": row["status"], "remind_on": row["remind_on"], "decided_on": row["decided_on"]}

    waiting = _rows(db, person, "= 'open'", "remind_on, id")
    budget = _budget_of(db, today) if waiting else None
    where, params = _mine(person)
    saved = db.one(f"SELECT COUNT(*) AS n, COALESCE(SUM(cents), 0) AS cents FROM wishes WHERE status = 'dropped' AND {where}", params)
    return {
        "open": [{**shape(r), "days_left": max(0, (date.fromisoformat(r["remind_on"]) - today).days),
                  "due": r["remind_on"] <= today.isoformat(), "budget": budget(r["category_id"])} for r in waiting],
        "closed": [shape(r) for r in _rows(db, person, "!= 'open'", "decided_on DESC, id DESC", CLOSED_SHOWN)],
        "saved_cents": saved["cents"], "saved_count": saved["n"], "wait_days": WAIT_DAYS,
    }


def alerts(db: Database, person, now: datetime | None = None) -> list[dict]:
    """Die Bedenkzeit ist um: einmal nachfragen. Nach „noch warten“ gilt ein neuer Tag und damit ein neuer Schlüssel."""
    now = now or datetime.now()
    last = now.date() if now.hour >= ASK_HOUR else now.date() - timedelta(days=1)
    due = [r for r in _rows(db, person, "= 'open'", "remind_on, id") if r["remind_on"] <= last.isoformat()]
    if not due:
        return []
    budget = _budget_of(db, now.date())
    out = []
    for wish in due:
        text = f"{euro(wish['cents'])}, die Bedenkzeit ist um."
        if row := budget(wish["category_id"]):
            left = row["left_cents"]
            text += f" Im Budget {row['name']} sind noch {euro(left)} übrig." if left > 0 else f" Das Budget {row['name']} ist aufgebraucht."
        out.append({"key": f"wish-due:{wish['id']}:{wish['remind_on']}", "level": "warning", "wish": wish["id"],
                    "owner_person_id": wish["owner_person_id"], "title": f"Willst du „{wish['name']}“ noch?", "text": text})
    return out
