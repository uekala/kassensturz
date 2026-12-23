"""Schulden gemeinsam planen: Kredite, Dispo, Kreditkarten und PayPal-Raten in einem Tilgungsplan.

Jeden Monat gehen zuerst die festen Raten ab. Was darüber hinaus da ist (ein Zusatzbetrag und die Raten schon
abbezahlter Schulden), fließt in eine Schuld nach der anderen: entweder die mit dem höchsten Zins zuerst (spart am
meisten) oder die kleinste zuerst (die erste ist schneller weg). Verglichen wird mit „so weiter wie bisher“, also nur
den festen Raten.

Gerechnet wird monatlich wie beim Tilgungsplan eines Kredits (``loans``). Zinsen von PayPal-Raten stecken schon in den
Raten; sie laufen deshalb fest mit und werden nicht vorgezogen. Eine Kreditkarte ohne Zinssatz gilt als jeden Monat ganz
bezahlt und zählt nicht zu den Schulden. Der Plan ist ein Gedankenspiel: Er bezahlt nichts und ändert keine Konten.
"""
from __future__ import annotations

from datetime import date

from . import ledger, loans, paypal_credit
from .db import Database
from .util import add_months

STRATEGIES = ("rate", "small")
MAX_CENTS = 100_000_000  # 1 Mio. €
MAX_RATE_MILLI = 30_000
SAVINGS = ("tagesgeld", "sparkonto")


class DebtPlanError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status
        self.message = message


def _key(view) -> str:
    return f"debt_plan:{getattr(view, 'person_id', None) or 0}"


def settings(db: Database, view) -> dict:
    raw = db.get_setting(_key(view), {})
    raw = raw if isinstance(raw, dict) else {}
    return {"extra_cents": raw.get("extra_cents", 0), "once_cents": raw.get("once_cents", 0),
            "strategy": raw.get("strategy", "rate"), "items": raw.get("items", {})}


# --- Schulden sammeln --------------------------------------------------------------------

def _debt(kind: str, account: dict, rest: int, **extra) -> dict:
    return {"id": f"{kind}:{account['id']}", "kind": kind, "account_id": account["id"], "name": account["name"], "rest_cents": rest,
            "rate_milli": None, "payment_cents": None, "extra": False, "missing": [], **extra}


def debts(db: Database, view, today: date) -> list[dict]:
    own = settings(db, view)["items"]
    out = []
    summary = loans.summary(db, view, today)
    for loan in summary["items"]:
        if loan["rest_cents"] == 0 and loan["ready"]:
            continue
        out.append(_debt("loan", loan, loan["rest_cents"] or 0, rate_milli=loan["rate_milli"], payment_cents=loan["payment_cents"],
                         extra=own.get(f"loan:{loan['id']}", {}).get("extra", True), missing=loan["missing"],
                         months=loan["months"], end_date=loan["end_date"], balloon=loan["balloon"]))
    for acc in summary["overdrafts"]["items"]:
        if acc["used_cents"]:
            mine = own.get(f"overdraft:{acc['id']}", {})
            out.append(_debt("overdraft", acc, acc["used_cents"], rate_milli=acc["rate_milli"], extra=mine.get("extra", True),
                             payment_cents=mine.get("payment_cents", 0), missing=["rate"] if acc["rate_milli"] is None else []))
    for acc in ledger.accounts_with_balance(view):
        if acc["kind"] == "kreditkarte" and acc["balance_known"] and acc["balance_now"] < 0:
            mine = own.get(f"card:{acc['id']}", {})
            rate = mine.get("rate_milli")
            out.append(_debt("card", acc, -acc["balance_now"], rate_milli=rate, extra=mine.get("extra", True),
                             payment_cents=mine.get("payment_cents", 0), paid_in_full=rate is None))
    paypal = paypal_credit.overview(view, today)
    names = {a["id"]: a["name"] for a in paypal["accounts"]}
    for account_id, name in names.items():
        due = [d for i in paypal["open"] if i["account_id"] == account_id for d in i["due"]]
        if due:
            out.append(_debt("paypal", {"id": account_id, "name": f"{name}, später bezahlen"}, sum(d["cents"] for d in due),
                             due=sorted(due, key=lambda d: d["date"])))
    return out


def _planned(items: list[dict]) -> list[dict]:
    return [d for d in items if not d["missing"] and not d.get("paid_in_full") and d["rest_cents"] > 0]


# --- Rechnen -----------------------------------------------------------------------------

def _month_of(day: str, today: date) -> int:
    """Der wievielte Planmonat ein Fälligkeitstag ist; Überfälliges gehört in den ersten."""
    n = 1
    while add_months(today, n).isoformat() < day:
        n += 1
    return n


def _end(debt: dict, month: int, today: date) -> str:
    # Der Tilgungsplan eines Kredits zählt ab dem Tag seiner Rate; damit beide dasselbe Datum nennen, ebenso.
    if debt.get("end_date") and debt.get("months"):
        return add_months(date.fromisoformat(debt["end_date"]), month - debt["months"]).isoformat()
    return add_months(today, month).isoformat()


def run(items: list[dict], today: date, *, extra: int = 0, once: int = 0, strategy: str = "rate", roll: bool = True) -> dict:
    """Spielt den Plan Monat für Monat durch. Ohne ``roll`` bleiben frei gewordene Raten liegen."""
    rest = {d["id"]: d["rest_cents"] for d in items}
    dues: dict[str, dict[int, int]] = {}
    for d in items:
        if d["kind"] == "paypal":
            plan = dues[d["id"]] = {}
            for due in d["due"]:
                month = _month_of(due["date"], today)
                plan[month] = plan.get(month, 0) + due["cents"]
    order = sorted((d for d in items if d["extra"] and d["kind"] != "paypal"),
                   key=(lambda d: (-d["rate_milli"], d["rest_cents"])) if strategy == "rate" else (lambda d: (d["rest_cents"], -d["rate_milli"])))
    ends: dict[str, int] = {}
    interest_sum = 0

    def attack(money: int, month: int) -> None:
        for d in order:
            paid = min(money, rest[d["id"]])
            if paid:
                rest[d["id"]] -= paid
                money -= paid
                if not rest[d["id"]]:
                    ends[d["id"]] = month

    attack(once, 0)
    month = 0
    while any(rest.values()) and month < loans.MAX_MONTHS:
        month += 1
        money = extra
        for d in items:
            key, payment = d["id"], d["payment_cents"] or 0
            if key in dues:
                if not rest[key]:
                    continue
                rest[key] -= min(rest[key], dues[key].get(month, 0))
            else:
                if not rest[key]:
                    money += payment if roll else 0
                    continue
                interest, paid, rest[key] = loans._step(rest[key], d["rate_milli"], payment)
                interest_sum += interest
                if d.get("balloon") and month == d.get("months"):
                    rest[key] = 0  # Schlussrate laut Vertrag
                elif roll:
                    money += payment - paid
            if not rest[key]:
                ends[key] = month
        attack(money, month)
    done = not any(rest.values())
    by_id = {d["id"]: d for d in items}
    steps = [{"id": key, "name": by_id[key]["name"], "months": n, "end_date": _end(by_id[key], n, today) if n else today.isoformat()}
             for key, n in sorted(ends.items(), key=lambda e: e[1])]
    return {"done": done, "months": max(ends.values(), default=0) if done else None,
            "end_date": max((s["end_date"] for s in steps), default=None) if done else None,
            "interest_cents": interest_sum if done else None, "order": [d["id"] for d in order], "steps": steps,
            "open": [by_id[key]["name"] for key, value in rest.items() if value]}


def _compare(plan: dict, base: dict) -> dict:
    both = plan["done"] and base["done"]
    return {**plan, "interest_saved_cents": base["interest_cents"] - plan["interest_cents"] if both else None,
            "months_saved": base["months"] - plan["months"] if both else None}


def overview(db: Database, view, today: date | None = None) -> dict:
    today = today or date.today()
    chosen = settings(db, view)
    items = debts(db, view, today)
    planned = _planned(items)
    base = run(planned, today, roll=False)
    plans = {s: _compare(run(planned, today, extra=chosen["extra_cents"], once=chosen["once_cents"], strategy=s), base)
             for s in STRATEGIES}
    costly = max((d["rate_milli"] for d in planned if d["extra"] and d["rate_milli"]), default=0)
    savings = sum(a["balance_now"] for a in ledger.accounts_with_balance(view)
                  if a["kind"] in SAVINGS and a["balance_known"] and a["balance_now"] > 0) if costly else 0
    for d in items:
        d["planned"] = d in planned
        d.pop("due", None)
        d["interest_month_cents"] = loans._interest(d["rest_cents"], d["rate_milli"]) if d["rate_milli"] else 0
    return {"today": today.isoformat(), "items": items,
            "rest_cents": sum(d["rest_cents"] for d in items if not d.get("paid_in_full")),
            "payment_cents": sum(d["payment_cents"] or 0 for d in items if d["planned"]),
            "interest_month_cents": sum(d["interest_month_cents"] for d in items),
            "extra_cents": chosen["extra_cents"], "once_cents": chosen["once_cents"], "strategy": chosen["strategy"],
            "base": base, "plans": plans, "savings_cents": savings, "highest_rate_milli": costly}


# --- Speichern ---------------------------------------------------------------------------

def _amount(value, word: str) -> int:
    if type(value) is not int or not 0 <= value <= MAX_CENTS:
        raise DebtPlanError(f"{word} passt nicht.")
    return value


def save(db: Database, view, payload, today: date | None = None) -> None:
    """Ersetzt Zusatzbetrag, Reihenfolge und die Angaben je Schuld dieser Person."""
    if not isinstance(payload, dict) or set(payload) != {"extra_cents", "once_cents", "strategy", "items"} \
            or payload["strategy"] not in STRATEGIES or not isinstance(payload["items"], dict):
        raise DebtPlanError("Ungültige Anfrage.")
    known = {d["id"]: d["kind"] for d in debts(db, view, today or date.today())}
    items = {}
    for key, raw in payload["items"].items():
        kind = known.get(key)
        if kind is None or kind == "paypal":
            raise DebtPlanError("Schuld nicht gefunden.", 404)
        allowed = {"loan": {"extra"}, "overdraft": {"extra", "payment_cents"}, "card": {"extra", "payment_cents", "rate_milli"}}[kind]
        if not isinstance(raw, dict) or not set(raw) <= allowed or not isinstance(raw.get("extra", True), bool):
            raise DebtPlanError("Ungültige Anfrage.")
        clean = {"extra": raw.get("extra", True)}
        if "payment_cents" in raw:
            clean["payment_cents"] = _amount(raw["payment_cents"], "Die Rate")
        rate = raw.get("rate_milli")
        if rate is not None:
            if type(rate) is not int or not 0 <= rate <= MAX_RATE_MILLI:
                raise DebtPlanError("Der Zinssatz ist ungültig. Erlaubt sind 0 bis 30 Prozent.")
            clean["rate_milli"] = rate
        items[key] = clean
    # Eine gerade ausgeglichene Karte taucht nicht auf; ihre Angaben bleiben für das nächste Mal.
    kept = {k: v for k, v in settings(db, view)["items"].items() if k not in known}
    db.set_setting(_key(view), {"extra_cents": _amount(payload["extra_cents"], "Der Zusatzbetrag"),
                                "once_cents": _amount(payload["once_cents"], "Der einmalige Betrag"),
                                "strategy": payload["strategy"], "items": {**kept, **items}})
