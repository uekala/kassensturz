"""Jahresvorschau: der Kontostand der nächsten zwölf Monate, dazu „Was wäre, wenn“.

Die Grundlage ist dieselbe wie bei der Prognose in der Übersicht: Verträge, Einkommen, Überträge, Raten, Geplantes und
die übliche Alltagsrate. Über ein Jahr kommt dazu, was in 45 Tagen selten eine Rolle spielt: Ein verknüpfter Kredit
endet mit seiner letzten Rate, und Jahresbeiträge, die noch kein Vertrag sind, stehen an ihrem Tag.

Änderungen („Was wäre, wenn“) sind nur ein Gedankenspiel. Sie werden je Person gemerkt und verändern weder die
Prognose noch Verträge.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from . import analytics, loans
from . import contracts as contracts_mod
from .db import Database
from .util import add_months, month_end

MONTHS = 12
MAX_CHANGES = 20
MAX_LABEL = 60
MAX_CENTS = 100_000_000  # 1 Mio. €
# Einzelne größere Posten, die unter dem Monat stehen.
EVENT_MIN_CENTS = 10_000
EVENTS_PER_MONTH = 6
REGULAR = ("wöchentlich", "14-täglich", "monatlich")
_FIELDS = {
    "once": {"label", "date", "cents"},
    "monthly": {"label", "date", "until", "cents"},
    "contract": {"key", "date", "cents"},
    "everyday": {"date", "cents"},
}


class OutlookError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status
        self.message = message


def _key(view) -> str:
    return f"outlook_changes:{getattr(view, 'person_id', None) or 0}"


def changes(db: Database, view) -> list[dict]:
    raw = db.get_setting(_key(view), [])
    return [c for c in raw if isinstance(c, dict) and c.get("type") in _FIELDS] if isinstance(raw, list) else []


def _day(value, today: date) -> str:
    try:
        day = date.fromisoformat(value) if isinstance(value, str) and len(value) == 10 else None
    except ValueError:
        day = None
    if day is None or not add_months(today, -1) <= day <= add_months(today, 60):
        raise OutlookError("Das Datum passt nicht.")
    return day.isoformat()


def save(db: Database, view, payload, today: date | None = None) -> None:
    """Ersetzt alle Änderungen dieser Person."""
    today = today or date.today()
    items = payload.get("changes") if isinstance(payload, dict) and set(payload) == {"changes"} else None
    if not isinstance(items, list) or len(items) > MAX_CHANGES:
        raise OutlookError(f"Höchstens {MAX_CHANGES} Änderungen gehen." if isinstance(items, list) else "Ungültige Anfrage.")
    known = {c["key"] for c in contracts_mod.list_contracts(view)}
    kept = {c["key"] for c in changes(db, view) if c["type"] == "contract"}
    out = []
    for item in items:
        fields = _FIELDS.get(item.get("type")) if isinstance(item, dict) and isinstance(item.get("type"), str) else None
        if fields is None or set(item) != fields | {"type", "on"} or not isinstance(item["on"], bool):
            raise OutlookError("Ungültige Anfrage.")
        clean = {"type": item["type"], "on": item["on"], "date": _day(item["date"], today)}
        cents = item["cents"]
        if type(cents) is not int or abs(cents) > MAX_CENTS or (item["type"] in ("once", "monthly") and not cents) \
                or (item["type"] == "everyday" and cents < 0):
            raise OutlookError("Der Betrag passt nicht.")
        clean["cents"] = cents
        if "label" in fields:
            clean["label"] = " ".join(item["label"].split()) if isinstance(item["label"], str) else ""
            if not 0 < len(clean["label"]) <= MAX_LABEL:
                raise OutlookError("Bitte gib eine Bezeichnung ein.")
        if "until" in fields:
            clean["until"] = None if item["until"] is None else _day(item["until"], today)
            if clean["until"] and clean["until"] < clean["date"]:
                raise OutlookError("Das Ende liegt vor dem Beginn.")
        if "key" in fields:
            if not isinstance(item["key"], str) or item["key"] not in known | kept:
                raise OutlookError("Vertrag nicht gefunden.", 404)
            clean["key"] = item["key"]
        out.append(clean)
    db.set_setting(_key(view), out)


# --- Grundlage ---------------------------------------------------------------------------

# So viele Tage nach dem Tag der Schlussrate darf die letzte Rate noch abgehen (Wochenende, Feiertag).
BALLOON_SLACK_DAYS = 5


def _loan_rates(db: Database, view, contracts: list[dict], upcoming: list[dict], today: date) -> tuple[list[dict], list[dict]]:
    """Die kommenden Zahlungen ohne die Raten, die nach dem Ende eines Kredits kämen, und die Kredite, die enden.

    Der Tilgungsplan rechnet ab dem Tag der eingetragenen Restschuld, die Rate geht oft an einem anderen Tag im Monat ab.
    Darum zählen hier die offenen Raten und nicht ihr Datum. Beim Ballonkredit laufen die Raten bis zur Schlussrate."""
    allowed: dict[str, set[str]] = {}
    done = []
    for loan in loans.summary(db, view, today)["items"]:
        if not loan["end_date"] or not loan["payee"] or not loan["payment_cents"]:
            continue
        payee = loans._payee_key(loan["payee"])
        for c in contracts:
            cents = -(c["amount_cents"] or 0)
            if loans._payee_key(c["counterparty"]) != payee or abs(cents - loan["payment_cents"]) > loan["payment_cents"] // 10:
                continue
            dates = sorted(u["date"] for u in upcoming if u["key"] == c["key"])
            if loan["balloon"]:
                end = loan["balloon_on"] or loan["end_date"]
                until = (date.fromisoformat(end) + timedelta(days=BALLOON_SLACK_DAYS)).isoformat()
                dates = [d for d in dates if d <= until]
            else:
                dates = dates[:loan["months"]]
                # Liegt die letzte Rate im Zeitraum, ist ihr Tag das Ende, sonst der des Tilgungsplans.
                end = dates[-1] if dates and len(dates) == loan["months"] else loan["end_date"]
            allowed.setdefault(c["key"], set()).update(dates)
            done.append({"date": end, "name": loan["name"], "cents": cents, "account_id": c["account_id"],
                         "balloon_cents": (loan["balloon_cents"] or 0) if loan["balloon"] else 0})
    return [u for u in upcoming if u["key"] not in allowed or u["date"] in allowed[u["key"]]], done


def _base(db: Database, view, today: date) -> dict:
    last = month_end(add_months(today, MONTHS))
    fc = analytics.forecast(view, (last - today).days)
    contracts = contracts_mod.list_contracts(view)
    rates, ending = _loan_rates(db, view, contracts, fc["upcoming"], today)
    items = [u for u in rates if u["date"] <= last.isoformat()]
    ids = [a["id"] for a in fc["accounts"]]
    for loan in ending:
        if loan["balloon_cents"] and today.isoformat() < loan["date"] <= last.isoformat():
            items.append({"key": "", "name": f"Schlussrate {loan['name']}", "amount_cents": -loan["balloon_cents"],
                          "date": loan["date"], "interval": None})
    if ids:
        for r in analytics.everyday_breakdown(view, ids, today, payees=False)["rare"]:
            if today.isoformat() < r["next_due"] <= last.isoformat():
                items.append({"key": "", "name": f"{r['name']} (wie im Vorjahr)", "amount_cents": -r["cents"], "date": r["next_due"],
                              "interval": "jährlich"})
    saving = fc["saving_daily_cents"]
    return {"start_cents": fc["balance_now"], "last": last, "items": sorted(items, key=lambda i: (i["date"], i["amount_cents"])),
            "saving": saving, "everyday": fc["variable_daily_cents"] - saving, "contracts": contracts,
            "loans": [e for e in ending if e["date"] <= last.isoformat()]}


# --- Rechnen -----------------------------------------------------------------------------

def _apply(base: dict, active: list[dict], today: date) -> tuple[list[dict], list[tuple[str, int]]]:
    """Posten und Alltagsraten (ab Tag, Cent am Tag) mit den eingeschalteten Änderungen."""
    items, rates = list(base["items"]), [("", base["everyday"])]
    first, last = (today + timedelta(days=1)).isoformat(), base["last"].isoformat()
    for change in active:
        start = change["date"]
        if change["type"] == "everyday":
            rates.append((start, analytics._to_daily(change["cents"])))
        elif change["type"] == "contract":
            changed = [i if i["key"] != change["key"] or i["date"] < start else {**i, "amount_cents": change["cents"]} for i in items]
            items = [i for i in changed if i["amount_cents"]]
        elif change["type"] == "once":
            if start <= last:
                items.append({"key": "", "name": change["label"], "amount_cents": change["cents"], "date": max(start, first),
                              "interval": None})
        else:
            step = 0
            while (day := add_months(date.fromisoformat(start), step).isoformat()) <= min(last, change["until"] or last):
                if day >= first:
                    items.append({"key": "", "name": change["label"], "amount_cents": change["cents"], "date": day, "interval": "monatlich"})
                step += 1
    rates.sort(key=lambda r: r[0])
    return items, rates


def _run(base: dict, items: list[dict], rates: list[tuple[str, int]], today: date) -> dict:
    """Tagesverlauf und Monate."""
    by_day: dict[str, list[dict]] = defaultdict(list)
    for i in items:
        by_day[i["date"]].append(i)
    balance, day = base["start_cents"], today
    curve, months = [balance], []
    low = {"date": today.isoformat(), "cents": balance}
    month: dict = {}
    while day < base["last"]:
        day += timedelta(days=1)
        iso = day.isoformat()
        if not month or month["month"] != iso[:7]:
            month = {"month": iso[:7], "in_cents": 0, "fixed_cents": 0, "everyday_cents": 0, "low_cents": None, "low_on": iso, "events": []}
            months.append(month)
        everyday = base["saving"] + [cents for start, cents in rates if start <= iso][-1]
        month["everyday_cents"] += everyday
        balance -= everyday
        for i in by_day.get(iso, ()):
            cents = i["amount_cents"]
            balance += cents
            month["in_cents" if cents > 0 else "fixed_cents"] += abs(cents)
            if abs(cents) >= EVENT_MIN_CENTS and i.get("interval") not in REGULAR:
                month["events"].append({"date": iso, "name": i["name"], "cents": cents})
        curve.append(balance)
        month["end_cents"] = balance
        if month["low_cents"] is None or balance < month["low_cents"]:
            month.update(low_cents=balance, low_on=iso)
        if balance < low["cents"]:
            low = {"date": iso, "cents": balance}
    for m in months:
        m["events"] = sorted(sorted(m["events"], key=lambda e: -abs(e["cents"]))[:EVENTS_PER_MONTH], key=lambda e: e["date"])
    return {"curve": curve, "months": months, "low": low, "end_cents": balance}


def overview(db: Database, view, today: date | None = None) -> dict:
    today = today or date.today()
    base = _base(db, view, today)
    saved = changes(db, view)
    names = {c["key"]: c for c in base["contracts"]}
    active = [c for c in saved if c["on"]]
    plain = _run(base, *_apply(base, [], today), today)
    changed = _run(base, *_apply(base, active, today), today) if active else None
    return {
        "today": today.isoformat(), "until": base["last"].isoformat(), "start_cents": base["start_cents"],
        "base": plain, "changed": changed, "loans": base["loans"],
        "everyday_month_cents": round(base["everyday"] * 365 / 12),
        "changes": [{**c, "name": names[c["key"]]["name"] if c["key"] in names else "Beendeter Vertrag"} if c["type"] == "contract" else c
                    for c in saved],
        "contracts": sorted(({"key": c["key"], "name": c["name"], "amount_cents": c["amount_cents"], "interval": c["interval"],
                              "income": c["kind"] == "income"} for c in base["contracts"]
                             if c.get("next_due") and contracts_mod.is_running(c, today)),
                            key=lambda c: (not c["income"], c["name"].casefold())),
    }
