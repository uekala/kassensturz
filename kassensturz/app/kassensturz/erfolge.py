"""Erfolge: Monatsmedaille, Abzeichen, Glückwunsch zum Sparziel und eine freiwillige Wochen-Challenge.

Alles gilt je Person und rechnet nur mit dem, was sie sieht; ``person_id`` 0 steht für ein Gerät ohne Person.
Verdientes wird einmal festgeschrieben und bleibt: Ein später geändertes Budget nimmt keine Medaille weg.
Verpasstes wird nie gemeldet. Texte nennen keine Beträge, damit sie auch bei verborgenen Beträgen gezeigt werden dürfen.
"""
from __future__ import annotations

from datetime import date, timedelta

from . import analytics, budget_strategy, household, ledger, mobile_read, periods, savings, sharing
from .db import Database, now_iso

OFF_KEY = "erfolge_aus"
STARTED_KEY = "erfolge_gestartet"
# Banken buchen nach: So viele Tage nach dem Ende wird erst abgerechnet.
GRACE_DAYS = 3
GOLD, SILVER, BRONZE = 1.0, 0.75, 0.5
SORTED_MIN = 50
CHALLENGE_DAYS = 7
MAX_LIMIT_CENTS = 1_000_000
LOOKBACK_WEEKS = 8
# Laufende Kosten taugen nicht für eine Woche Zurückhaltung.
NO_CHALLENGE = {"abos", "spenden", "sonstiges", "bargeld"}

BADGES = (
    ("goal_1", "Erstes Sparziel", "Erreiche ein Sparziel."),
    ("goal_3", "Sparprofi", "Erreiche drei Sparziele."),
    ("medal_1", "Auf dem Treppchen", "Hol dir deine erste Monatsmedaille."),
    ("medal_gold", "Goldener Monat", "Bleib einen Monat lang in allen Budgets."),
    ("medal_row", "Dreimal in Folge", "Hol dir in drei Monaten nacheinander eine Medaille."),
    ("no_dispo", "Ohne Dispo", "Kein Girokonto rutscht einen Monat lang ins Minus."),
    ("surplus", "Mehr rein als raus", "Gib in einem Monat weniger aus, als reinkommt."),
    ("saver", "Sparfuchs", "Behalte in einem Monat ein Fünftel deiner Einnahmen übrig."),
    ("sorted", "Alles zugeordnet", "Keine Buchung wartet mehr auf eine Kategorie."),
    ("cancelled", "Abo gekündigt", "Kündige einen Vertrag und trag es ein."),
    ("challenge_1", "Herausgefordert", "Schaffe eine Wochen-Challenge."),
    ("challenge_5", "Nicht zu stoppen", "Schaffe fünf Wochen-Challenges."),
)


class ErfolgError(ValueError):
    """Der Satz dazu ist für die Oberfläche gedacht."""


def _who(person_id: int | None) -> int:
    return int(person_id or 0)


def enabled(db: Database, person_id: int | None) -> bool:
    return _who(person_id) not in (db.get_setting(OFF_KEY) or [])


def set_enabled(db: Database, person_id: int | None, value: bool) -> None:
    off = {int(p) for p in db.get_setting(OFF_KEY) or []}
    off = off - {_who(person_id)} if value else off | {_who(person_id)}
    db.set_setting(OFF_KEY, sorted(off))


def _earn(db: Database, who: int, key: str, kind: str, title: str, detail: str, level: str | None = None,
          seen: bool = False, on: date | None = None) -> None:
    db.execute("INSERT OR IGNORE INTO achievements(person_id, key, kind, title, detail, level, earned_on, seen, created) "
               "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
               (who, key, kind, title, detail, level, (on or date.today()).isoformat(), int(seen), now_iso()))


def _last_month(db, today: date) -> tuple[str, date, date] | None:
    """Der letzte abgeschlossene Auswertungsmonat, sobald die Nachzügler gebucht sind."""
    start, _end = periods.bounds(db, periods.month_of(db, today))
    if (today - start).days < GRACE_DAYS:
        return None
    label = periods.month_of(db, start - timedelta(days=1))
    lo, hi = periods.bounds(db, label)
    first = db.scalar("SELECT MIN(booking_date) FROM transactions")
    # Nur Monate, die ganz in den Daten liegen
    if not first or date.fromisoformat(first[:10]) > lo + timedelta(days=5):
        return None
    return label, lo, hi


def _medals(db: Database, who: int, month: tuple[str, date, date]) -> None:
    label, _lo, hi = month
    if db.one("SELECT 1 FROM achievements WHERE person_id = ? AND key = ?", (who, f"month:{label}")):
        return
    rows = [b for b in analytics.budgets(db.part("shared"), hi) if b["budget_cents"] > 0]
    if not rows:
        return
    kept = sum(1 for b in rows if b["spent_cents"] <= b["budget_cents"])
    share = kept / len(rows)
    level = "gold" if share >= GOLD else "silver" if share >= SILVER else "bronze" if share >= BRONZE else None
    title = f"{analytics.MONTH_NAMES[int(label[5:]) - 1]} {label[:4]}"
    detail = "Dein Budget gehalten" if kept == len(rows) == 1 else f"{kept} von {len(rows)} Budgets gehalten"
    # Ohne Medaille steht der Monat nur still in der Liste.
    _earn(db, who, f"month:{label}", "month", title, detail, level, seen=level is None, on=hi)


def _medal_row(db: Database, who: int) -> bool:
    """Drei Medaillen in aufeinanderfolgenden Monaten."""
    months = sorted(int(r["key"][6:10]) * 12 + int(r["key"][11:13]) for r in db.query(
        "SELECT key FROM achievements WHERE person_id = ? AND kind = 'month' AND level IS NOT NULL", (who,)))
    have = set(months)
    return any(m + 1 in have and m + 2 in have for m in months)


def _without_dispo(view, lo: date, hi: date) -> bool:
    accounts = [a for a in view.query("SELECT * FROM accounts WHERE kind = 'giro' AND archived = 0")
                if a["balance_date"] is not None]
    if not accounts:
        return False
    for account in accounts:
        first = view.scalar("SELECT MIN(booking_date) FROM transactions WHERE account_id = ?", (account["id"],))
        if not first or date.fromisoformat(first[:10]) > hi:
            return False
        if min(cents for _day, cents in ledger.balance_series(view, [account["id"]], lo, hi)) < 0:
            return False
    return True


def _badges(db: Database, view, who: int, month: tuple[str, date, date] | None) -> None:
    have = {r["key"] for r in db.query("SELECT key FROM achievements WHERE person_id = ?", (who,))}

    def count(where: str) -> int:
        return int(db.scalar(f"SELECT COUNT(*) FROM achievements WHERE person_id = ? AND {where}", (who,)) or 0)

    stats: dict = {}

    def last() -> dict:
        if not stats:
            stats.update(analytics.month_stats(view, month[0]))
        return stats

    checks = {
        "goal_1": lambda: count("kind = 'goal'") >= 1,
        "goal_3": lambda: count("kind = 'goal'") >= 3,
        "medal_1": lambda: count("kind = 'month' AND level IS NOT NULL") >= 1,
        "medal_gold": lambda: count("kind = 'month' AND level = 'gold'") >= 1,
        "medal_row": lambda: _medal_row(db, who),
        "no_dispo": lambda: month is not None and _without_dispo(view, month[1], month[2]),
        "surplus": lambda: month is not None and last()["income_cents"] > last()["expense_cents"] > 0,
        "saver": lambda: month is not None and last()["expense_cents"] > 0
        and last()["saldo_cents"] * 5 >= last()["income_cents"] > 0,
        "sorted": lambda: int(view.scalar("SELECT COUNT(*) FROM transactions") or 0) >= SORTED_MIN
        and mobile_read.triage(view, limit=1)["total"] == 0,
        "cancelled": lambda: bool(view.scalar("SELECT 1 FROM contracts WHERE status = 'cancelled' LIMIT 1")),
        "challenge_1": lambda: count("kind = 'challenge'") >= 1,
        "challenge_5": lambda: count("kind = 'challenge'") >= 5,
    }
    for key, title, hint in BADGES:
        if f"badge:{key}" not in have and checks[key]():
            _earn(db, who, f"badge:{key}", "badge", title, hint)


# --- Wochen-Challenge -----------------------------------------------------------------------

def _spent(view, category_id: int, start: str, end: str) -> int:
    """Ausgaben in einer Kategorie samt Unterkategorien, Erstattungen abgezogen."""
    ids = {category_id} | {r["id"] for r in view.query("SELECT id FROM categories WHERE parent_id = ?", (category_id,))}
    _income, by_cat = analytics.flows(sharing.spending(view, start, end))
    return sum(cents for cid, cents in by_cat.items() if cid in ids)


def _settle(db: Database, view, who: int, today: date) -> None:
    for row in db.query("SELECT * FROM challenges WHERE person_id = ? AND status = 'running'", (who,)):
        if today <= date.fromisoformat(row["end"]) + timedelta(days=GRACE_DAYS - 1):
            continue
        spent = _spent(view, row["category_id"], row["start"], row["end"])
        won = spent <= row["limit_cents"]
        db.update("challenges", "id", row["id"], {"status": "won" if won else "lost", "spent_cents": spent})
        if won:
            _earn(db, who, f"challenge:{row['id']}", "challenge", "Challenge geschafft",
                  f"Eine Woche im Limit bei {_category(db, row['category_id'])}")


def _category(db, category_id: int) -> str:
    return db.scalar("SELECT name FROM categories WHERE id = ?", (category_id,)) or "Ohne Kategorie"


def start_challenge(db: Database, person_id: int | None, category_id, limit_cents, today: date | None = None) -> dict:
    today = today or date.today()
    for value in (category_id, limit_cents):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ErfolgError("Wähle eine Kategorie und ein Limit.")
    if not 100 <= limit_cents <= MAX_LIMIT_CENTS:
        raise ErfolgError("Das Limit muss zwischen 1 € und 10.000 € liegen.")
    category = db.one("SELECT id, kind FROM categories WHERE id = ?", (category_id,))
    if category is None or category["kind"] != "expense":
        raise ErfolgError("Diese Kategorie passt nicht.")
    who = _who(person_id)
    with db.tx(immediate=True):
        if db.one("SELECT 1 FROM challenges WHERE person_id = ? AND status = 'running'", (who,)):
            raise ErfolgError("Es läuft schon eine Challenge.")
        new = db.insert("challenges", {
            "person_id": who, "category_id": category_id, "limit_cents": limit_cents, "start": today.isoformat(),
            "end": (today + timedelta(days=CHALLENGE_DAYS - 1)).isoformat(), "status": "running", "created": now_iso()})
    return db.one("SELECT * FROM challenges WHERE id = ?", (new,))


def stop_challenge(db: Database, person_id: int | None) -> bool:
    return db.execute_count("UPDATE challenges SET status = 'stopped' WHERE person_id = ? AND status = 'running'",
                            (_who(person_id),)) > 0


def _running(db: Database, view, who: int, today: date) -> dict | None:
    row = db.one("SELECT * FROM challenges WHERE person_id = ? AND status = 'running'", (who,))
    if row is None:
        return None
    end = date.fromisoformat(row["end"])
    return {"category_id": row["category_id"], "category": _category(db, row["category_id"]),
            "limit_cents": row["limit_cents"], "spent_cents": _spent(view, row["category_id"], row["start"], row["end"]),
            "start": row["start"], "end": row["end"], "days_left": max(0, (end - today).days + 1),
            "result_on": (end + timedelta(days=GRACE_DAYS)).isoformat()}


def suggestions(db: Database, view, today: date) -> list[dict]:
    """Bis zu vier Kategorien aus „Wünsche“ mit einem Limit von drei Vierteln der üblichen Woche."""
    start = today - timedelta(weeks=LOOKBACK_WEEKS)
    entries = [e for e in sharing.spending(view, start.isoformat(), (today - timedelta(days=1)).isoformat())
               if not e.get("contract_key")]
    _income, by_cat = analytics.flows(entries)
    cats, top = analytics.category_tree(db)
    out = []
    for cid, cents in sorted(by_cat.items(), key=lambda x: -x[1]):
        cat = cats.get(cid)
        if cat is None or cat["kind"] != "expense" or budget_strategy.group_of(cats, cid) != "wuensche":
            continue
        if {cat["builtin_key"], cats[top[cid]]["builtin_key"]} & NO_CHALLENGE:
            continue
        week = cents // LOOKBACK_WEEKS
        limit = week * 3 // 4 // 500 * 500
        if limit >= 500:
            out.append({"category_id": cid, "category": cat["name"], "usual_cents": week, "limit_cents": limit})
    return out[:4]


# --- Zusammen -------------------------------------------------------------------------------

def evaluate(db: Database, person_id: int | None, today: date | None = None) -> None:
    """Schreibt fest, was seit dem letzten Mal dazugekommen ist."""
    today = today or date.today()
    who = _who(person_id)
    view = household.view(db, person_id)
    started = db.get_setting(STARTED_KEY) or []
    first = who not in started
    for goal in savings.list_goals(view, today):
        if goal["status"] == "done":
            # Längst erreichte Ziele zählen für die Abzeichen, werden beim ersten Mal aber nicht einzeln gefeiert.
            _earn(db, who, f"goal:{goal['id']}:{goal['target_cents']}", "goal", goal["name"], "Sparziel erreicht",
                  seen=first, on=today)
    month = _last_month(view, today)
    if month is not None:
        _medals(db, who, month)
    _settle(db, view, who, today)
    _badges(db, view, who, month)
    if first:
        db.set_setting(STARTED_KEY, sorted({*started, who}))


def overview(db: Database, person_id: int | None, today: date | None = None) -> dict:
    today = today or date.today()
    who = _who(person_id)
    if not enabled(db, person_id):
        return {"enabled": False, "new": [], "months": [], "badges": [], "challenge": None, "suggestions": [], "won": 0}
    evaluate(db, person_id, today)
    view = household.view(db, person_id)
    rows = db.query("SELECT * FROM achievements WHERE person_id = ? ORDER BY id", (who,))
    earned = {r["key"]: r["earned_on"] for r in rows}
    challenge = _running(db, view, who, today)

    def item(r: dict) -> dict:
        return {"key": r["key"], "kind": r["kind"], "title": r["title"], "detail": r["detail"], "level": r["level"]}

    months = sorted((r for r in rows if r["kind"] == "month"), key=lambda r: r["key"], reverse=True)
    return {
        "enabled": True,
        "new": [item(r) for r in rows if not r["seen"]],
        "months": [item(r) for r in months[:12]],
        "badges": [{"key": key, "title": title, "hint": hint, "earned_on": earned.get(f"badge:{key}")}
                   for key, title, hint in BADGES],
        "challenge": challenge,
        "suggestions": [] if challenge else suggestions(db, view, today),
        "won": sum(1 for r in rows if r["kind"] == "challenge"),
    }


def mark_seen(db: Database, person_id: int | None, keys: list[str]) -> None:
    for key in keys:
        db.execute("UPDATE achievements SET seen = 1 WHERE person_id = ? AND key = ?", (_who(person_id), key))
