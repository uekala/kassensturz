"""PayPal „Später bezahlen“: Käufe auf Kredit, ihre Raten und was noch offen ist.

Den Kauf nennt nur der Aktivitätsbericht von PayPal (CSV): Dort steht zu ihm eine Zeile „Zahlung per
PayPal-Käuferkredit“, bei einer Rückgabe „Allgemeine Zahlung per Käuferkredit“. Beide merkt sich der Import
(``record``), auch wenn sie als Buchung nicht zählen. Die Zahlungen an PayPal kommen mit jedem Abruf, sagen
aber nicht, zu welchem Kauf sie gehören. Kassensturz ordnet sie deshalb nach Betrag und Tag zu:

- eine einzelne Zahlung über den ganzen Betrag („Bezahlung nach 30 Tagen“, auch mit kleiner Gebühr),
- Monatsraten: 3, 6, 12 oder 24 gleiche Zahlungen, immer um den Tag des Kaufs.

Was nicht eindeutig passt, bleibt „unklar“ und zählt nicht in der Prognose. Den Plan kann der Mensch eintragen
oder den Kauf als erledigt abhaken.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import date, timedelta

from .categorize import PAYPAL_CREDIT_PAYEE, is_paypal_credit
from .db import Database, now_iso
from .util import add_months, month_end, norm

PLAN_MONTHS = (3, 6, 12, 24)
MAX_MONTHS = 60
MAX_CENTS = 10_000_000
MAX_NAME = 80
# So viele Tage vor oder nach dem Termin gilt eine Zahlung noch als diese Rate.
EARLY_DAYS, LATE_DAYS = 4, 10
SINGLE_DUE_DAYS, SINGLE_MAX_DAYS = 30, 75
# Gebühr oder Zinsen, um die eine einzelne Zahlung höher sein darf; Mahngebühr bei einer Rate.
SINGLE_FEE, LATE_FEE = 0.0215, 0.06
# Ein Kauf auf Raten kostet mit Zinsen je Monat Laufzeit höchstens so viel mehr.
INTEREST_PER_MONTH = 0.006
RETURNED_DAYS = 14
LOOSE_MIN = 3
# Diese Angaben kommen bei einem Kauf aus dem Bericht von PayPal und sind nur ohne Bericht änderbar.
BY_HAND = frozenset({"payee", "bought_on", "amount_cents"})


class CreditError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message, self.status = message, status


# --- Aus dem Bericht merken --------------------------------------------------------------

def record(db: Database, account_id: int, found: dict | None) -> int:
    """Merkt sich Käufe und Rückgaben aus einem Bericht (importers.paypal_credits). Derselbe Bericht noch einmal
    ändert nichts. Gibt die Zahl der neuen Käufe zurück."""
    if not found:
        return 0
    new = 0
    with db.tx():
        for item in found["purchases"]:
            if db.one("SELECT id FROM paypal_credits WHERE account_id = ? AND code = ?", (account_id, item["code"])):
                continue
            # Von Hand schon eingetragen: gleicher Betrag, höchstens zwei Tage daneben. Der Eintrag behält seinen Plan.
            day = date.fromisoformat(item["bought_on"])
            by_hand = db.one("SELECT id FROM paypal_credits WHERE account_id = ? AND code IS NULL AND amount_cents = ? "
                             "AND bought_on BETWEEN ? AND ? ORDER BY bought_on LIMIT 1",
                             (account_id, item["amount_cents"], (day - timedelta(days=2)).isoformat(),
                              (day + timedelta(days=2)).isoformat()))
            if by_hand:
                db.update("paypal_credits", "id", by_hand["id"], item)
            else:
                db.insert("paypal_credits", {**item, "account_id": account_id, "created": now_iso()})
                new += 1
        for item in found["refunds"]:
            row = db.one("SELECT id, refunds FROM paypal_credits WHERE account_id = ? AND code = ?",
                         (account_id, item["purchase"]))
            if row:
                refunds = {**json.loads(row["refunds"] or "{}"), item["code"]: item["cents"]}
                db.update("paypal_credits", "id", row["id"], {"refunds": json.dumps(refunds)})
    return new


# --- Zuordnen ------------------------------------------------------------------------------

def _payments(db: Database, account_id: int) -> tuple[list[dict], date | None, date | None]:
    """Zahlungen an PayPal ohne zurückgebuchte, dazu der erste und letzte Buchungstag des Kontos."""
    out: list[dict] = []
    first = last = None
    for r in db.query("SELECT id, booking_date, amount_cents, counterparty, purpose, booking_text FROM transactions "
                      "WHERE account_id = ? ORDER BY booking_date, id", (account_id,)):
        day = date.fromisoformat(r["booking_date"])
        first, last = first or day, day
        if r["amount_cents"] < 0 and is_paypal_credit(r):
            out.append({"id": r["id"], "date": day, "cents": -r["amount_cents"]})
        elif r["amount_cents"] > 0 and PAYPAL_CREDIT_PAYEE.search(norm(r["counterparty"])):
            back = next((p for p in reversed(out) if p["cents"] == r["amount_cents"]
                         and 0 <= (day - p["date"]).days <= RETURNED_DAYS), None)
            if back:
                out.remove(back)
    return out, first, last


class _Matcher:
    def __init__(self, payments: list[dict], first: date | None, last: date | None):
        self.free = list(payments)
        self.first, self.last = first, last

    def find(self, low: int, high: int, start: date, end: date, target: date) -> dict | None:
        fits = [p for p in self.free if low <= p["cents"] <= high and start <= p["date"] <= end]
        return min(fits, key=lambda p: (abs((p["date"] - target).days), p["date"]), default=None)

    def known(self, due: date) -> bool:
        """Liegt der Termin in der Zeit, aus der es Buchungen gibt? Davor und danach fehlt eine Rate nicht."""
        return bool(self.first and self.last and self.first <= due and due + timedelta(days=LATE_DAYS) < self.last)

    def series(self, bought: date, rate: int, months: int) -> list[dict | None]:
        """Die Zahlung zu jeder Rate, None wo keine gefunden ist."""
        taken: list[dict | None] = []
        for k in range(1, months + 1):
            due = add_months(bought, k)
            fits = [p for p in self.free if p not in taken and rate <= p["cents"] <= rate * (1 + LATE_FEE)
                    and -EARLY_DAYS <= (p["date"] - due).days <= LATE_DAYS]
            taken.append(min(fits, key=lambda p: (p["cents"] != rate, abs((p["date"] - due).days)), default=None))
        return taken

    def take(self, payments) -> None:
        ids = {p["id"] for p in payments if p}
        self.free = [p for p in self.free if p["id"] not in ids]


def _single(m: _Matcher, credit: dict, fee: float) -> dict | None:
    bought = credit["bought"]
    for cents in dict.fromkeys((credit["net"], credit["amount_cents"])):
        if cents > 0:
            # Die Gebühr rechnet PayPal auf den ursprünglichen Betrag, auch nach einer Teilrückgabe.
            hit = m.find(cents, int(cents + credit["amount_cents"] * fee), bought, bought + timedelta(days=SINGLE_MAX_DAYS),
                         bought + timedelta(days=SINGLE_DUE_DAYS))
            if hit:
                return hit
    return None


def _plan(m: _Matcher, credit: dict) -> tuple[int, int, list] | None:
    """Rate und Laufzeit aus der ersten Zahlung nach einem Monat. Jede fällige Rate muss da sein."""
    due = add_months(credit["bought"], 1)
    for first in sorted((p for p in m.free if -EARLY_DAYS <= (p["date"] - due).days <= LATE_DAYS), key=lambda p: p["date"]):
        for months in PLAN_MONTHS:
            ratio = months * first["cents"] / credit["amount_cents"]
            if not 0.995 <= ratio <= 1 + INTEREST_PER_MONTH * months:
                continue
            found = m.series(credit["bought"], first["cents"], months)
            gap = next((k for k, p in enumerate(found, 1) if p is None and m.known(add_months(credit["bought"], k))), None)
            if gap is None or credit["net"] <= 0:
                return first["cents"], months, found
            payoff = _payoff(m, credit, first["cents"], months, found, gap)
            if payoff:
                return first["cents"], months, [*found[:gap - 1], payoff]
    return None


def _payoff(m: _Matcher, credit: dict, rate: int, months: int, found: list, gap: int) -> dict | None:
    """Der Rest in einer Summe: Ab Rate ``gap`` kam nichts mehr, stattdessen eine Zahlung über alles, was offen war."""
    last = found[gap - 2]
    if gap < 2 or last is None:
        return None
    left = months - gap + 1
    principal = credit["net"] - rate * (gap - 1)
    end = add_months(credit["bought"], gap) + timedelta(days=LATE_DAYS)
    hit = m.find(max(1, min(principal, rate * left)), max(principal, rate * left), last["date"], end, end)
    return hit if hit and hit not in found[:gap - 1] else None


def _extra(credit: dict) -> int:
    """Zinsen und Gebühren im ganzen Ratenplan. 0 ohne Plan, bei voller Rückgabe und wenn vor der letzten Rate Schluss war."""
    months, hits = credit.get("plan_months"), credit["hits"]
    if not months or credit["net"] <= 0 or len(hits) < months or (credit["closed_on"] and None in hits):
        return 0
    return max(0, credit["plan_rate"] * months - credit["amount_cents"])


def _state(credit: dict, today: date) -> dict:
    """Was zu einem Kauf bezahlt, offen und als Nächstes fällig ist."""
    base = {"id": credit["id"], "account_id": credit["account_id"], "payee": credit["payee"], "bought_on": credit["bought_on"],
            "amount_cents": credit["amount_cents"], "refunded_cents": credit["refunded"], "manual": not credit["code"],
            "editable": not credit["code"], "extra_cents": _extra(credit),
            "months": credit.get("plan_months"), "rate_cents": credit.get("plan_rate"), "planned": bool(credit["months"]),
            "paid_cents": sum(p["cents"] for p in credit["hits"] if p), "paid_count": sum(1 for p in credit["hits"] if p),
            "closed": bool(credit["closed_on"]),
            "open_cents": 0, "open_count": 0, "due": [], "status": "done"}
    if credit["closed_on"] or credit["net"] <= 0:
        return base
    if credit.get("plan_months"):
        rate, bought = credit["plan_rate"], credit["bought"]
        if len(credit["hits"]) < credit["plan_months"]:
            return base  # vorzeitig abgelöst
        left = rate * credit["plan_months"] - credit["refunded"]
        dues = []
        for k, hit in enumerate(credit["hits"], 1):
            due = add_months(bought, k)
            # Ohne Buchungen aus dieser Zeit gilt eine alte Rate als bezahlt.
            missed = hit is None and credit["known"](due)
            if hit or (due < today - timedelta(days=LATE_DAYS) and not missed):
                left -= rate
            else:
                dues.append(due)
        for due in dues:
            cents = min(rate, left)
            if cents <= 0:
                break
            base["due"].append({"date": due.isoformat(), "cents": cents})
            left -= cents
    elif not credit["hits"]:
        due = credit["bought"] + timedelta(days=SINGLE_DUE_DAYS)
        base["due"] = [{"date": due.isoformat(), "cents": credit["net"]}]
        if due < today - timedelta(days=LATE_DAYS):
            base["status"] = "unclear"
    if credit["refunded"] and not base["due"]:
        base["extra_cents"] = 0  # Die Rückgabe hat die letzten Raten aufgezehrt.
    base["open_cents"] = sum(d["cents"] for d in base["due"])
    base["open_count"] = len(base["due"])
    if base["due"] and base["status"] != "unclear":
        base["status"] = "open"
    return base


def _next_on(after: date, day: int) -> date:
    """Derselbe Tag im Folgemonat, höchstens der Monatsletzte."""
    first = add_months(after.replace(day=1), 1)
    return first.replace(day=min(day, month_end(first).day))


def _loose(m: _Matcher, today: date) -> list[dict]:
    """Gleiche Monatszahlungen, zu denen kein Kauf bekannt ist, etwa aus der Zeit vor dem ersten Bericht."""
    groups: dict[int, list[dict]] = defaultdict(list)
    for p in m.free:
        groups[p["cents"]].append(p)
    out = []
    for cents, items in groups.items():
        run = [items[-1]]
        for p in reversed(items[:-1]):
            if not 24 <= (run[-1]["date"] - p["date"]).days <= 38:
                break
            run.append(p)
        if len(run) < LOOSE_MIN:
            continue
        day = Counter(p["date"].day for p in run).most_common(1)[0][0]
        due, ended = _next_on(run[0]["date"], day), False
        while due < today - timedelta(days=LATE_DAYS) and not ended:
            ended = m.known(due)  # Die Rate blieb aus: abbezahlt. Ohne Buchungen aus der Zeit läuft sie weiter.
            due = _next_on(due, day)
        if ended or m.known(due):
            continue
        out.append({"rate_cents": cents, "count": len(run), "since": run[-1]["date"].isoformat(),
                    "last_on": run[0]["date"].isoformat(), "next_on": due.isoformat(), "day": day})
    return sorted(out, key=lambda x: x["next_on"])


def _account_state(db: Database, account: dict, today: date) -> tuple[list[dict], list[dict], list[dict]]:
    credits = db.query("SELECT * FROM paypal_credits WHERE account_id = ? ORDER BY bought_on, id", (account["id"],))
    payments, first, last = _payments(db, account["id"])
    m = _Matcher(payments, first, last)
    for c in credits:
        refunds = json.loads(c["refunds"] or "{}")
        c.update(bought=date.fromisoformat(c["bought_on"]), refunded=sum(refunds.values()), hits=[], known=m.known)
        c["net"] = c["amount_cents"] - c["refunded"]
    for c in (c for c in credits if c["months"]):
        c.update(plan_months=c["months"], plan_rate=c["rate_cents"], hits=m.series(c["bought"], c["rate_cents"], c["months"]))
        m.take(c["hits"])
    rest = [c for c in credits if not c["months"]]
    for fee in (0, None, SINGLE_FEE):
        # Vollständig Zurückgegebenes zuletzt: Bei zwei gleichen Käufen gehört die Rate zu dem, der blieb.
        for c in sorted((c for c in rest if not c["hits"]), key=lambda c: c["net"] <= 0):
            if fee is None:
                plan = _plan(m, c)
                if plan:
                    c["plan_rate"], c["plan_months"], c["hits"] = plan
            else:
                hit = _single(m, c, fee)
                c["hits"] = [hit] if hit else []
            m.take(c["hits"])
    return [_state(c, today) for c in credits], _loose(m, today), payments


def _payer(db: Database, account_id: int, payments: list[dict]) -> int | None:
    """Das Bankkonto, von dem PayPal die letzten Raten eingezogen hat."""
    votes: Counter = Counter()
    for p in payments[-12:]:
        for r in db.query("SELECT account_id FROM transactions WHERE account_id != ? AND amount_cents = ? AND rule_ref = ? "
                          "AND booking_date BETWEEN ? AND ?",
                          (account_id, -p["cents"], f"settlement:{account_id}", (p["date"] - timedelta(days=2)).isoformat(),
                           (p["date"] + timedelta(days=6)).isoformat())):
            votes[r["account_id"]] += 1
    return votes.most_common(1)[0][0] if votes else None


def _accounts(db: Database) -> list[dict]:
    return db.query("SELECT id, name FROM accounts WHERE kind = 'paypal' AND archived = 0 ORDER BY sort, id")


def overview(db: Database, today: date | None = None) -> dict:
    today = today or date.today()
    items: list[dict] = []
    loose: list[dict] = []
    accounts = _accounts(db)
    for acc in accounts:
        found, series, _ = _account_state(db, acc, today)
        items += found
        loose += [{**s, "account_id": acc["id"]} for s in series]
    active = sorted((i for i in items if i["status"] == "open"), key=lambda i: (i["due"][0]["date"], i["id"]))
    unclear = sorted((i for i in items if i["status"] == "unclear"), key=lambda i: i["bought_on"], reverse=True)
    done = sorted((i for i in items if i["status"] == "done"), key=lambda i: i["bought_on"], reverse=True)
    dates = [i["due"][0] for i in active] + [{"date": s["next_on"], "cents": s["rate_cents"]} for s in loose]
    next_day = min((d["date"] for d in dates if d["date"] >= today.isoformat()), default=None)
    return {
        "accounts": [{"id": a["id"], "name": a["name"]} for a in accounts],
        "open_cents": sum(i["open_cents"] for i in active), "open_count": len(active),
        "monthly_cents": sum(i["rate_cents"] for i in active if i["rate_cents"]) + sum(s["rate_cents"] for s in loose),
        "next": {"date": next_day, "cents": sum(d["cents"] for d in dates if d["date"] == next_day)} if next_day else None,
        "last_report": db.scalar("SELECT MAX(bought_on) FROM paypal_credits WHERE code IS NOT NULL"),
        "open": active, "loose": loose, "unclear": unclear, "done": done,
    }


def upcoming(db: Database, account_ids: list[int], start: date, end: date, today: date | None = None,
             transfers: list[dict] | None = None) -> list[dict]:
    """Kommende Abbuchungen für die Prognose. ``transfers``: schon erkannte Überträge, die nicht doppelt zählen dürfen."""
    today = today or date.today()
    out = []
    counted = [(t["date"][:7], -t["amount_cents"]) for t in transfers or [] if t["amount_cents"] < 0]
    for acc in _accounts(db):
        items, loose, payments = _account_state(db, acc, today)
        payer = _payer(db, acc["id"], payments)
        if payer is None and acc["id"] in account_ids:
            payer = acc["id"]
        if payer not in account_ids:
            continue
        due = [(f"PayPal-Rate {i['payee']}" if i["rate_cents"] else f"PayPal später bezahlen: {i['payee']}", d["date"], d["cents"],
                f"paypal-credit:{i['id']}") for i in items if i["status"] == "open" for d in i["due"]]
        for s in loose:
            day = date.fromisoformat(s["next_on"])
            while day <= end:
                due.append(("PayPal-Rate", day.isoformat(), s["rate_cents"], f"paypal-credit:{acc['id']}:{s['rate_cents']}"))
                day = add_months(day, 1)
        for name, iso, cents, key in due:
            late = date.fromisoformat(iso) < start
            if date.fromisoformat(iso) > end or (iso[:7], cents) in counted:
                continue
            if date.fromisoformat(iso) < start - timedelta(days=LATE_DAYS + 1):
                continue
            out.append({"key": key, "name": name, "amount_cents": -cents, "kind": "transfer", "account_id": payer,
                        "target_id": acc["id"], "interval": "monatlich", "date": start.isoformat() if late else iso,
                        "overdue": late})
    return sorted(out, key=lambda x: (x["date"], x["amount_cents"]))


# --- Von Hand ------------------------------------------------------------------------------

def _clean(payload, fields: set[str], today: date) -> dict:
    if not isinstance(payload, dict) or not payload or set(payload) - fields:
        raise CreditError("Ungültige Anfrage.")
    out: dict = {}
    if "payee" in payload:
        out["payee"] = " ".join(payload["payee"].split()) if isinstance(payload["payee"], str) else ""
        if not 0 < len(out["payee"]) <= MAX_NAME:
            raise CreditError("Bitte gib an, wo du gekauft hast.")
    if "bought_on" in payload:
        try:
            day = date.fromisoformat(payload["bought_on"])
        except (TypeError, ValueError):
            day = None
        if day is None or not add_months(today, -MAX_MONTHS) <= day <= today:
            raise CreditError("Das Kaufdatum passt nicht.")
        out["bought_on"] = day.isoformat()
    if "amount_cents" in payload:
        if type(payload["amount_cents"]) is not int or not 0 < payload["amount_cents"] <= MAX_CENTS:
            raise CreditError("Der Betrag passt nicht.")
        out["amount_cents"] = payload["amount_cents"]
    if ("months" in payload) != ("rate_cents" in payload):
        raise CreditError("Rate und Anzahl gehören zusammen.")
    if "months" in payload:
        months, rate = payload["months"], payload["rate_cents"]
        if (months, rate) != (None, None) and (type(months) is not int or type(rate) is not int
                                               or not 1 <= months <= MAX_MONTHS or not 0 < rate <= MAX_CENTS):
            raise CreditError("Rate oder Anzahl passt nicht.")
        out.update(months=months, rate_cents=rate)
    if "closed" in payload:
        if not isinstance(payload["closed"], bool):
            raise CreditError("Ungültige Anfrage.")
        out["closed_on"] = today.isoformat() if payload["closed"] else None
    return out


def create(db: Database, view, payload, today: date | None = None) -> int:
    """Einen Kauf von Hand eintragen, den noch kein Bericht kennt."""
    fields = {"account_id", "payee", "bought_on", "amount_cents", "months", "rate_cents"}
    if not isinstance(payload, dict) or not {"account_id", "payee", "bought_on", "amount_cents"} <= set(payload):
        raise CreditError("Ungültige Anfrage.")
    data = _clean({k: v for k, v in payload.items() if k != "account_id"}, fields, today or date.today())
    if type(payload["account_id"]) is not int or payload["account_id"] not in {a["id"] for a in _accounts(view)}:
        raise CreditError("Konto nicht gefunden.", 404)
    return db.insert("paypal_credits", {**data, "account_id": payload["account_id"], "created": now_iso()})


def _visible(view, credit_id: int) -> dict:
    row = view.one("SELECT * FROM paypal_credits WHERE id = ?", (credit_id,))
    if not row:
        raise CreditError("Kauf nicht gefunden.", 404)
    return row


def update(db: Database, view, credit_id: int, payload, today: date | None = None) -> dict:
    """Ratenplan eintragen oder entfernen, als erledigt abhaken oder wieder öffnen. Händler, Kaufdatum und Betrag
    nur bei von Hand Eingetragenem; sonst nennt sie der Bericht."""
    row = _visible(view, credit_id)
    if row["code"] and isinstance(payload, dict) and BY_HAND & set(payload):
        raise CreditError("Bei Käufen aus dem PayPal-Bericht lässt sich nur der Ratenplan ändern.", 409)
    db.update("paypal_credits", "id", credit_id,
              _clean(payload, {"months", "rate_cents", "closed"} | BY_HAND, today or date.today()))
    return row


def delete(db: Database, view, credit_id: int) -> dict:
    """Nur von Hand Eingetragenes; ein Kauf aus dem Bericht käme mit dem nächsten Import wieder."""
    row = _visible(view, credit_id)
    if row["code"]:
        raise CreditError("Käufe aus dem PayPal-Bericht lassen sich nur abhaken.", 409)
    db.execute("DELETE FROM paypal_credits WHERE id = ?", (credit_id,))
    return row
