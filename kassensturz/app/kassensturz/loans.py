"""Kredite mit Tilgungsplan: Restschuld heute, Enddatum, Zinsen und was eine Sondertilgung bringt.

Ein Kredit ist ein Konto der Art „Kredit“ mit einer von Hand eingetragenen Restschuld. Kommen
Sollzins und Monatsrate dazu, rechnet Kassensturz von der letzten eingetragenen Restschuld aus
weiter: jeden Monat Zinsen auf den Rest, die Rate tilgt, was übrig bleibt (Annuitätendarlehen
mit monatlicher Verrechnung, wie bei Raten- und Baukrediten üblich).

Das ist eine Schätzung. Die Bank rechnet taggenau, rundet anders und kennt Sondertilgungen,
Zinsbindungen und Gebühren, die hier nicht vorkommen. Verbindlich ist ihr Kontoauszug; die
geschätzte Restschuld ersetzt den eingetragenen Wert nur, wenn du sie übernimmst.
"""
from __future__ import annotations

from datetime import date

from . import marktwert
from .db import Database
from .util import add_months

# Sollzins in Tausendstel Prozent pro Jahr: 3,49 % sind 3490.
MAX_RATE_MILLI = 30_000
MAX_CENTS = 1_000_000_000
# Länger rechnet der Plan nicht; wer dann noch nicht fertig ist, tilgt zu wenig.
MAX_MONTHS = 720
# So viele Punkte des Tilgungsverlaufs gehen an die App.
HISTORY_POINTS = 60


class LoanError(ValueError):
    """Die Angaben passen nicht; ``status`` ist der HTTP-Status dazu."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def clean_terms(data: dict) -> dict:
    """Prüft Sollzins und Monatsrate eines Kontos; leer heißt „nicht angegeben“."""
    out = {}
    if "loan_rate_milli" in data:
        value = data["loan_rate_milli"]
        if value in (None, ""):
            out["loan_rate_milli"] = None
        elif isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_RATE_MILLI:
            raise LoanError(400, "Der Sollzins ist ungültig. Erlaubt sind 0 bis 30 Prozent.")
        else:
            out["loan_rate_milli"] = value
    if "loan_payment_cents" in data:
        value = data["loan_payment_cents"]
        if value in (None, "", 0):
            out["loan_payment_cents"] = None
        elif isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= MAX_CENTS:
            raise LoanError(400, "Die Monatsrate ist ungültig.")
        else:
            out["loan_payment_cents"] = value
    for key, word in (("loan_amount_cents", "Der Kreditbetrag"), ("loan_down_cents", "Die Anzahlung")):
        if key in data:
            value = data[key]
            if value in (None, "", 0):
                out[key] = None
            elif isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= MAX_CENTS:
                raise LoanError(400, f"{word} ist ungültig.")
            else:
                out[key] = value
    if "loan_start" in data:
        value = data["loan_start"]
        if value in (None, ""):
            out["loan_start"] = None
        else:
            try:
                out["loan_start"] = date.fromisoformat(value).isoformat() if isinstance(value, str) else None
            except ValueError:
                out["loan_start"] = None
            if out["loan_start"] is None:
                raise LoanError(400, "Der Kreditbeginn ist ungültig.")
    if "loan_balloon_cents" in data:
        value = data["loan_balloon_cents"]
        if value in (None, "", 0):
            out["loan_balloon_cents"] = None
        elif isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= MAX_CENTS:
            raise LoanError(400, "Die Schlussrate ist ungültig.")
        else:
            out["loan_balloon_cents"] = value
    return out


def _interest(rest: int, rate_milli: int) -> int:
    """Zinsen eines Monats auf die Restschuld, kaufmännisch gerundet."""
    return (rest * rate_milli + 600_000) // 1_200_000


def _step(rest: int, rate_milli: int, payment: int) -> tuple[int, int, int]:
    """Ein Monat: (Zinsen, gezahlt, neuer Rest). Die letzte Rate ist nur so hoch wie nötig."""
    interest = _interest(rest, rate_milli)
    paid = min(payment, rest + interest)
    return interest, paid, rest + interest - paid


def schedule(rest: int, start: date, rate_milli: int, payment: int, balloon_on: date | None = None) -> dict:
    """Tilgt ``rest`` ab dem Monat nach ``start`` mit ``payment`` je Monat.

    Gibt Monate, Enddatum, Summe der Zinsen und die Zeilen je Monat zurück. ``done`` ist falsch,
    wenn der Kredit nach MAX_MONTHS nicht getilgt ist. Mit ``balloon_on`` (Ballonkredit) laufen die Raten
    bis zu diesem Tag; was dann noch offen ist, ist die Schlussrate (``balloon_cents``)."""
    rows, interest_sum, paid_sum, month = [], 0, 0, 0
    while rest > 0 and month < MAX_MONTHS:
        if balloon_on and add_months(start, month + 1) > balloon_on:
            break
        month += 1
        interest, paid, rest = _step(rest, rate_milli, payment)
        interest_sum += interest
        paid_sum += paid
        rows.append({"date": add_months(start, month).isoformat(), "interest_cents": interest,
                     "principal_cents": paid - interest, "paid_cents": paid, "rest_cents": rest})
    balloon = 0
    if balloon_on and rest > 0:
        balloon, rest = rest, 0
        paid_sum += balloon
        if rows:
            last = rows[-1]
            last.update({"paid_cents": last["paid_cents"] + balloon, "principal_cents": last["principal_cents"] + balloon,
                         "rest_cents": 0, "balloon_cents": balloon})
        else:
            rows.append({"date": balloon_on.isoformat(), "interest_cents": 0, "principal_cents": balloon,
                         "paid_cents": balloon, "rest_cents": 0, "balloon_cents": balloon})
    return {"months": month, "end_date": rows[-1]["date"] if rows else start.isoformat(), "interest_cents": interest_sum,
            "paid_cents": paid_sum, "done": rest == 0, "rows": rows, "balloon_cents": balloon}


def _years(rows: list[dict]) -> list[dict]:
    """Der Plan je Kalenderjahr: gezahlt, davon Zinsen, Restschuld am Jahresende."""
    out: dict[str, dict] = {}
    for r in rows:
        y = out.setdefault(r["date"][:4], {"year": int(r["date"][:4]), "paid_cents": 0, "interest_cents": 0, "rest_cents": 0})
        y["paid_cents"] += r["paid_cents"]
        y["interest_cents"] += r["interest_cents"]
        y["rest_cents"] = r["rest_cents"]
    return list(out.values())


# Liegt die erste Rate so wenige Tage nach der ersten Buchung ihres Kontos, läuft der Kredit wohl schon länger.
START_HINT_SLACK_DAYS = 35


def _months_between(first: str | None, last: str | None) -> int | None:
    """Volle Monate von ``first`` bis ``last`` (beides ISO-Daten); None, wenn eins fehlt oder ``last`` davor liegt."""
    if not first or not last or last < first:
        return None
    a, b = date.fromisoformat(first), date.fromisoformat(last)
    months = (b.year - a.year) * 12 + b.month - a.month
    return months - 1 if b.day < a.day else months


def _payee_key(name: str | None) -> str:
    return " ".join((name or "").split()).lower()


def payee_payments(payments_db: Database, payee: str, after: str, until: str) -> list[dict]:
    """Abbuchungen an den verknüpften Empfänger eines Kredits, älteste zuerst."""
    key = _payee_key(payee)
    rows = payments_db.query(
        "SELECT t.booking_date, t.amount_cents, t.counterparty FROM transactions t JOIN accounts a ON a.id = t.account_id "
        "WHERE a.archived = 0 AND a.kind != 'kredit' AND t.amount_cents < 0 AND t.booking_date > ? AND t.booking_date <= ? "
        "ORDER BY t.booking_date, t.id", (after, until))
    return [r for r in rows if _payee_key(r["counterparty"]) == key]


def linked(payments_db: Database, payee: str, start: date, elapsed: int, rest: int, rate: int, today: date) -> dict:
    """Gebuchte Raten an den verknüpften Empfänger seit der eingetragenen Restschuld.

    Jede Abbuchung an ihn zählt, auch wenn der Betrag schwankt. Daraus ergibt sich die Restschuld: je Monat Zinsen auf
    den Rest, abzüglich dessen, was in diesem Monat abging; Abbuchungen im laufenden Monat mindern sie sofort."""
    items = payee_payments(payments_db, payee, start.isoformat(), today.isoformat())
    missing, series, booked_rest = [], [], rest
    for i in range(1, elapsed + 1):
        lo, hi = add_months(start, i - 1).isoformat(), add_months(start, i).isoformat()
        paid = sum(-r["amount_cents"] for r in items if lo < r["booking_date"] <= hi)
        if not paid:
            missing.append(hi[:7])
        booked_rest = max(0, booked_rest + _interest(booked_rest, rate) - paid)
        series.append({"date": hi, "rest_cents": booked_rest})
    since = add_months(start, elapsed).isoformat()
    booked_rest = max(0, booked_rest - sum(-r["amount_cents"] for r in items if r["booking_date"] > since))
    return {"linked": True, "count": len(items), "expected": elapsed, "counterparty": payee,
            "items": [{"date": r["booking_date"], "cents": -r["amount_cents"]} for r in items][-24:],
            "missing": missing, "rest_cents": booked_rest, "series": series, "other": []}


def start_hint(payments_db: Database, payee: str, today: date) -> dict | None:
    """Vorschlag für den Kreditbeginn: die erste Abbuchung an den verknüpften Empfänger.

    Liegt sie nah am Anfang der Buchungen ihres Kontos, reichen die Daten wohl nicht bis zum echten Beginn zurück
    (``older``)."""
    key = _payee_key(payee)
    rows = payments_db.query(
        "SELECT t.booking_date, t.counterparty, t.account_id FROM transactions t JOIN accounts a ON a.id = t.account_id "
        "WHERE a.archived = 0 AND a.kind != 'kredit' AND t.amount_cents < 0 AND t.booking_date <= ? "
        "ORDER BY t.booking_date, t.id", (today.isoformat(),))
    first = next((r for r in rows if _payee_key(r["counterparty"]) == key), None)
    if not first:
        return None
    oldest = payments_db.one("SELECT MIN(booking_date) AS d FROM transactions WHERE account_id = ?", (first["account_id"],))
    older = bool(oldest and oldest["d"] and
                 (date.fromisoformat(first["booking_date"]) - date.fromisoformat(oldest["d"])).days <= START_HINT_SLACK_DAYS)
    return {"date": first["booking_date"], "older": older}


def booked(payments_db: Database, start: date, elapsed: int, rest: int, rate: int, payment: int, today: date) -> dict:
    """Abgleich mit den gebuchten Raten seit der eingetragenen Restschuld.

    Als Rate zählt eine Abbuchung über genau die Monatsrate auf einem eigenen Konto. Gibt es solche
    Abbuchungen an mehrere Empfänger, zählt nur der häufigste – gleiche Beträge an andere sind Zufall.
    Gerechnet wird je Monat ab dem Tag der eingetragenen Restschuld: Zinsen auf den Rest, abzüglich
    dessen, was in diesem Monat wirklich abging. Andere Zahlungen an denselben Empfänger (etwa eine
    Sondertilgung) werden nur genannt, nicht verrechnet."""
    rows = payments_db.query(
        "SELECT t.booking_date, t.amount_cents, t.counterparty FROM transactions t JOIN accounts a ON a.id = t.account_id "
        "WHERE a.archived = 0 AND t.amount_cents = ? AND t.booking_date > ? AND t.booking_date <= ? ORDER BY t.booking_date",
        (-payment, start.isoformat(), today.isoformat()))
    counts: dict[str, int] = {}
    for r in rows:
        key = (r["counterparty"] or "").strip().lower()
        counts[key] = counts.get(key, 0) + 1
    if not counts:
        return {"count": 0, "expected": elapsed, "counterparty": None, "items": [], "missing": [
            add_months(start, i).isoformat()[:7] for i in range(1, elapsed + 1)], "rest_cents": None, "other": []}
    key = max(counts, key=lambda k: (counts[k], k))
    items = [r for r in rows if (r["counterparty"] or "").strip().lower() == key]
    name = (items[0]["counterparty"] or "").strip() or None
    missing, booked_rest = [], rest
    for i in range(1, elapsed + 1):
        lo, hi = add_months(start, i - 1).isoformat(), add_months(start, i).isoformat()
        paid = sum(-r["amount_cents"] for r in items if lo < r["booking_date"] <= hi)
        if not paid:
            missing.append(hi[:7])
        booked_rest = max(0, booked_rest + _interest(booked_rest, rate) - paid)
    other = []
    if name:
        other = [{"date": r["booking_date"], "cents": -r["amount_cents"]} for r in payments_db.query(
            "SELECT t.booking_date, t.amount_cents FROM transactions t JOIN accounts a ON a.id = t.account_id "
            "WHERE a.archived = 0 AND t.amount_cents < 0 AND t.amount_cents != ? AND t.booking_date > ? "
            "AND t.booking_date <= ? AND t.counterparty = ? ORDER BY t.booking_date DESC LIMIT 5",
            (-payment, start.isoformat(), today.isoformat(), items[0]["counterparty"]))]
    return {"count": len(items), "expected": elapsed, "counterparty": name,
            "items": [{"date": r["booking_date"], "cents": -r["amount_cents"]} for r in items][-24:],
            "missing": missing, "rest_cents": booked_rest, "other": other}


def overview(db: Database, account_id: int, extra_cents: int = 0, today: date | None = None,
             payments_db: Database | None = None) -> dict:
    """Der Tilgungsplan eines Kredits ab heute, auf Wunsch mit einer Sondertilgung heute.

    ``payments_db`` ist die Sicht, in der nach gebuchten Raten gesucht wird (am Handy die der Person)."""
    today = today or date.today()
    acc = db.one("SELECT id, name, kind, matures_on, loan_rate_milli, loan_payment_cents, loan_payee, loan_balloon_cents, "
                 "loan_amount_cents, loan_start, loan_down_cents, loan_asset_id FROM accounts WHERE id = ?", (account_id,))
    if not acc:
        raise LoanError(404, "Konto nicht gefunden.")
    if acc["kind"] != "kredit":
        raise LoanError(409, "Einen Tilgungsplan gibt es nur für Kredite.")
    if isinstance(extra_cents, bool) or not isinstance(extra_cents, int) or not 0 <= extra_cents <= MAX_CENTS:
        raise LoanError(400, "Die Sondertilgung ist ungültig.")
    entries = db.query("SELECT value_cents, on_date FROM valuations WHERE account_id = ? AND on_date <= ? ORDER BY on_date",
                       (account_id, today.isoformat()))
    # Kreditbetrag und Beginn laut Vertrag zählen wie eine eingetragene Restschuld am ersten Tag. Ohne eigenen Eintrag
    # rechnet Kassensturz von dort bis heute weiter; ein späterer Eintrag gilt, weil er genauer ist.
    contract = bool(acc["loan_amount_cents"] and acc["loan_start"] and acc["loan_start"] <= today.isoformat())
    if contract and (not entries or entries[0]["on_date"] > acc["loan_start"]):
        entries = [{"value_cents": -acc["loan_amount_cents"], "on_date": acc["loan_start"]}, *entries]
    last = entries[-1] if entries else None
    out = {"account_id": acc["id"], "name": acc["name"], "matures_on": acc["matures_on"], "rate_milli": acc["loan_rate_milli"],
           "payment_cents": acc["loan_payment_cents"], "entered_cents": abs(last["value_cents"]) if last else None,
           "entered_on": last["on_date"] if last else None,
           # Die erste eingetragene Restschuld: Daran misst die App, wie viel schon getilgt ist.
           "start_cents": abs(entries[0]["value_cents"]) if entries else None,
           "start_on": entries[0]["on_date"] if entries else None,
           # Tilgungsverlauf: jede eingetragene Restschuld (die letzten 60).
           "history": [{"date": e["on_date"], "rest_cents": abs(e["value_cents"])} for e in entries[-HISTORY_POINTS:]],
           "payee": acc["loan_payee"], "payment_from_bookings": False,
           # Ballonkredit: Schlussrate laut Vertrag (balloon_contract_cents), fällig am Laufzeitende.
           "balloon": bool(acc["loan_balloon_cents"]), "balloon_contract_cents": acc["loan_balloon_cents"],
           "loan_amount_cents": acc["loan_amount_cents"], "loan_start": acc["loan_start"],
           "loan_down_cents": acc["loan_down_cents"],
           # Laufzeit laut Vertrag in Monaten (Beginn bis Laufzeitende) und wie viele davon um sind.
           "term_months": _months_between(acc["loan_start"], acc["matures_on"]),
           "elapsed_months": _months_between(acc["loan_start"], today.isoformat()),
           # Sachwert hinter dem Kredit (Fahrzeug, Immobilie) mit Wert heute und am Kreditende
           "asset": marktwert.for_loan(db, acc),
           "ready": False, "missing": []}
    payment = acc["loan_payment_cents"]
    if not payment and acc["loan_payee"]:
        # Ohne eingetragene Rate gilt die letzte Abbuchung an den verknüpften Empfänger.
        recent = payee_payments(payments_db or db, acc["loan_payee"], "0000", today.isoformat())
        if recent:
            payment = -recent[-1]["amount_cents"]
            out.update({"payment_cents": payment, "payment_from_bookings": True})
    if acc["loan_payee"] and not acc["loan_start"]:
        # Ohne Beginn laut Vertrag: die erste gefundene Rate als Vorschlag.
        out["start_hint"] = start_hint(payments_db or db, acc["loan_payee"], today)
    if acc["loan_rate_milli"] is None:
        out["missing"].append("rate")
    if not payment:
        out["missing"].append("payment")
    if not last:
        out["missing"].append("balance")
    if acc["loan_balloon_cents"] and not acc["matures_on"]:
        out["missing"].append("end")
    if out["missing"]:
        return out
    rate = acc["loan_rate_milli"]
    # Von der eingetragenen Restschuld in vollen Monaten bis heute weiterrechnen.
    start, rest = date.fromisoformat(last["on_date"]), abs(last["value_cents"])
    elapsed, since = 0, []
    while rest > 0 and add_months(start, elapsed + 1) <= today:
        elapsed += 1
        rest = _step(rest, rate, payment)[2]
        since.append({"date": add_months(start, elapsed).isoformat(), "rest_cents": rest})
    base = add_months(start, elapsed)
    if acc["loan_payee"]:
        # Verknüpft: Die Restschuld folgt den wirklich gebuchten Raten statt der Schätzung.
        found = linked(payments_db or db, acc["loan_payee"], start, elapsed, abs(last["value_cents"]), rate, today)
        rest, since = found["rest_cents"], found.pop("series")
    else:
        found = booked(payments_db or db, start, elapsed, abs(last["value_cents"]), rate, payment, today)
    out.update({"ready": True, "today_cents": rest, "months_since_entry": elapsed,
                # Restschuld nach jeder Rate seit dem letzten Eintrag (höchstens 60 Monate).
                "since_entry": since[-HISTORY_POINTS:],
                "first_interest_cents": _interest(rest, rate),
                "booked": found})
    balloon_on = date.fromisoformat(acc["matures_on"]) if acc["loan_balloon_cents"] else None
    if rest and payment <= _interest(rest, rate) and not balloon_on:
        # Die Rate deckt nicht einmal die Zinsen: Die Schuld wächst, es gibt kein Ende.
        out.update({"covers_interest": False, "months": None, "end_date": None, "interest_cents": None, "years": []})
        return out
    plan = schedule(rest, base, rate, payment, balloon_on)
    out.update({"covers_interest": payment > _interest(rest, rate) if rest else True,
                "months": plan["months"], "end_date": plan["end_date"] if plan["done"] else None,
                "interest_cents": plan["interest_cents"], "total_cents": plan["paid_cents"], "done": plan["done"],
                "years": _years(plan["rows"]),
                "end_differs": bool(not balloon_on and plan["done"] and acc["matures_on"]
                                    and plan["end_date"][:7] != acc["matures_on"][:7])})
    if balloon_on:
        out.update({"covers_interest": True, "balloon_cents": plan["balloon_cents"], "balloon_on": balloon_on.isoformat()})
    if extra_cents:
        if extra_cents > rest:
            raise LoanError(400, "Die Sondertilgung ist höher als die Restschuld.")
        faster = schedule(rest - extra_cents, base, rate, payment, balloon_on)
        out["extra"] = {"cents": extra_cents, "months": faster["months"], "end_date": faster["end_date"],
                        "interest_cents": faster["interest_cents"], "months_saved": plan["months"] - faster["months"],
                        "interest_saved_cents": plan["interest_cents"] - faster["interest_cents"]}
        if balloon_on:
            out["extra"]["balloon_cents"] = faster["balloon_cents"]
    return out


def summary(db: Database, payments_db: Database, today: date | None = None) -> dict:
    """Alle Kredite, die ``payments_db`` sieht, auf einen Blick: Restschuld heute, Rate, Ende, Fortschritt.

    ``payments_db`` ist die Sicht der Person; ``db`` die ganze Datenbank für die Angaben am Konto."""
    today = today or date.today()
    ids = [r["id"] for r in payments_db.query(
        "SELECT id FROM accounts WHERE kind = 'kredit' AND archived = 0 ORDER BY sort, id")]
    items = []
    for account_id in ids:
        plan = overview(db, account_id, today=today, payments_db=payments_db)
        booked_info = plan.get("booked") or {}
        rest = plan["today_cents"] if plan["ready"] else plan["entered_cents"]
        start = plan["loan_amount_cents"] or plan["start_cents"]
        items.append({
            "id": plan["account_id"], "name": plan["name"], "ready": plan["ready"], "missing": plan["missing"],
            "rest_cents": rest, "estimated": bool(plan.get("months_since_entry")),
            "entered_cents": plan["entered_cents"], "entered_on": plan["entered_on"],
            "start_cents": start, "start_on": plan["loan_start"] if plan["loan_amount_cents"] else plan["start_on"],
            "loan_amount_cents": plan["loan_amount_cents"], "loan_start": plan["loan_start"],
            "loan_down_cents": plan["loan_down_cents"], "term_months": plan["term_months"],
            "elapsed_months": plan["elapsed_months"], "asset": plan["asset"],
            "paid_off_cents": max(0, start - rest) if start is not None and rest is not None else None,
            "rate_milli": plan["rate_milli"], "payment_cents": plan["payment_cents"],
            "covers_interest": plan.get("covers_interest"), "months": plan.get("months"),
            "end_date": plan.get("end_date"), "interest_cents": plan.get("interest_cents"),
            "first_interest_cents": plan.get("first_interest_cents"),
            "missing_rates": len(booked_info.get("missing") or []) if booked_info.get("count") else 0,
            "payee": plan["payee"],
            "balloon": plan["balloon"], "balloon_cents": plan.get("balloon_cents"),
            "balloon_contract_cents": plan["balloon_contract_cents"], "balloon_on": plan.get("balloon_on"),
        })
    open_items = [i for i in items if i["rest_cents"]]
    from . import dispo, ledger

    overdrafts = dispo.overview(ledger.accounts_with_balance(payments_db))
    ends = [i["end_date"] for i in open_items if i["end_date"]]
    return {"items": items,
            "rest_cents": sum(i["rest_cents"] or 0 for i in items),
            "payment_cents": sum(i["payment_cents"] or 0 for i in open_items),
            "interest_cents": sum(i["interest_cents"] or 0 for i in items),
            # Girokonten mit Dispo: genutzt zählt nicht in rest_cents, es ist kein Kredit mit Laufzeit.
            "overdrafts": overdrafts,
            # Schuldenfrei erst, wenn jeder Kredit ein Ende hat.
            "debt_free_on": max(ends) if ends and len(ends) == len(open_items) else None}


def link_payee(db: Database, account_id: int, payee: str | None) -> tuple[str, str]:
    """Verknüpft einen Kredit mit dem Empfänger seiner Rate (None löst die Verknüpfung).

    Gibt Kontoname und den Satz fürs Änderungsprotokoll zurück."""
    acc = db.one("SELECT id, name, kind FROM accounts WHERE id = ? AND archived = 0", (account_id,))
    if not acc:
        raise LoanError(404, "Konto nicht gefunden.")
    if acc["kind"] != "kredit":
        raise LoanError(409, "Verknüpfen lässt sich nur ein Kredit.")
    name = " ".join((payee or "").split())[:120] or None
    db.update("accounts", "id", account_id, {"loan_payee": name})
    if name:
        return acc["name"], f"Raten an „{name}“ zählen für „{acc['name']}“"
    return acc["name"], f"Verknüpfung der Rate von „{acc['name']}“ gelöst"
