"""Dispokredit eines Girokontos: Rahmen, Zinssatz, was davon genutzt ist und wann ein Konto ins Minus rutscht.

Rahmen und Zinssatz trägst du von Hand ein. Liefert die Bank einen Rahmen, übernimmt Kassensturz ihn;
ein von Hand gesetzter Wert bleibt. Die Dispozinsen sind eine Schätzung: Die Bank rechnet taggenau auf
den jeweiligen Sollsaldo und belastet sie meist zum Quartalsende. Hier steht, was der heutige Stand in
einem Monat ungefähr kostet.

Die Warnung je Konto rechnet wie die große Prognose, nur für ein Konto: heutiger Stand, feste Zahlungen
dieses Kontos (Verträge, geplante Ausgaben, regelmäßige Überträge, auch zwischen eigenen Konten) und die
üblichen Alltagsausgaben, die über dieses Konto laufen. Verträge ohne Konto zählen hier nicht.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from .db import Database
from .util import add_months, euro, month_start

KINDS = ("giro",)
# Sollzins in Tausendstel Prozent pro Jahr, wie beim Kredit: 11,9 % sind 11900.
MAX_RATE_MILLI = 30_000
MAX_LIMIT_CENTS = 10_000_000  # 100.000 €
FIELDS = ("overdraft_cents", "overdraft_rate_milli", "forecast_warn", "everyday_override_cents")


class DispoError(ValueError):
    pass


def clean(kind: str | None, data: dict) -> dict:
    """Prüft Rahmen und Zinssatz; leer oder 0 beim Rahmen heißt „kein Dispo eingetragen“."""
    out = {}
    if not set(FIELDS) & set(data):
        return out
    if kind not in KINDS:
        raise DispoError("Einen Dispo gibt es nur bei einem Girokonto.")
    if "overdraft_cents" in data:
        value = data["overdraft_cents"]
        if value in (None, "", 0):
            out["overdraft_cents"] = None
        elif isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= MAX_LIMIT_CENTS:
            raise DispoError("Der Dispo-Rahmen ist ungültig. Erlaubt sind bis zu 100.000 €.")
        else:
            out["overdraft_cents"] = value
    if "everyday_override_cents" in data:
        value = data["everyday_override_cents"]
        if value in (None, ""):
            out["everyday_override_cents"] = None
        elif isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_LIMIT_CENTS:
            raise DispoError("Die Ausgaben im Monat sind ungültig.")
        else:
            out["everyday_override_cents"] = value
    if "forecast_warn" in data:
        value = data["forecast_warn"]
        if value not in (True, False, 0, 1):
            raise DispoError("Die Einstellung zur Warnung ist ungültig.")
        out["forecast_warn"] = int(bool(value))
    if "overdraft_rate_milli" in data:
        value = data["overdraft_rate_milli"]
        if value in (None, ""):
            out["overdraft_rate_milli"] = None
        elif isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_RATE_MILLI:
            raise DispoError("Der Dispozins ist ungültig. Erlaubt sind 0 bis 30 Prozent.")
        else:
            out["overdraft_rate_milli"] = value
    return out


def source(account: dict | None) -> str | None:
    """„bank“, „hand“ oder None. Ein gesetzter Rahmen ohne Quelle ist Altbestand und gilt als von Hand."""
    account = account or {}
    value = account.get("overdraft_source")
    if value in ("bank", "hand"):
        return value
    if account.get("overdraft_cents"):
        return "hand"
    return None


def _limit(value):
    """Leer oder 0 heißt: kein Rahmen."""
    return None if value in (None, "", 0) else value


def with_source(existing: dict | None, data: dict) -> dict:
    """Quelle setzen, wenn der Rahmen sich ändert. Der gleiche Wert ändert sie nicht: das Formular
    schickt den Rahmen bei jedem Speichern mit. Leeren setzt die Quelle auf NULL, dann darf der
    nächste Abruf wieder füllen. Aus einem Girokonto wird eine andere Art: Quelle und Prüfdatum weg."""
    existing = existing or {}
    if existing.get("kind") in KINDS and "kind" in data and data.get("kind") not in KINDS:
        data["overdraft_source"] = None
        data["overdraft_checked"] = None
    if "overdraft_cents" not in data:
        return data
    if _limit(existing.get("overdraft_cents")) == _limit(data.get("overdraft_cents")):
        return data
    if _limit(data.get("overdraft_cents")) is not None:
        data["overdraft_source"] = "hand"
    else:
        data["overdraft_source"] = None
        data["overdraft_checked"] = None
    return data


def from_bank(db: Database, account_id: int, cents: int | None) -> bool:
    """Rahmen von der Bank. Nur ein Girokonto, und nie über einen Wert von Hand.
    None und Ungültiges tun nichts. 0 löscht nur einen Wert mit Quelle bank. True bei Änderung."""
    if cents is None or isinstance(cents, bool) or not isinstance(cents, int):
        return False
    if cents != 0 and not 1 <= cents <= MAX_LIMIT_CENTS:
        return False
    row = db.one("SELECT kind, overdraft_cents, overdraft_source FROM accounts WHERE id = ?", (account_id,))
    if not row or row.get("kind") not in KINDS or source(row) == "hand":
        return False
    if cents == 0:
        if row.get("overdraft_source") == "bank" and row.get("overdraft_cents"):
            db.update("accounts", "id", account_id, {"overdraft_cents": None, "overdraft_source": None})
            return True
        return False
    if row.get("overdraft_cents") == cents and row.get("overdraft_source") == "bank":
        return False
    db.update("accounts", "id", account_id, {"overdraft_cents": cents, "overdraft_source": "bank"})
    return True


def monthly_interest(used_cents: int, rate_milli: int | None) -> int | None:
    """Ungefähre Dispozinsen für einen Monat auf ``used_cents`` (positiv)."""
    if rate_milli is None or used_cents <= 0:
        return None if rate_milli is None else 0
    return round(used_cents * rate_milli / 100_000 / 12)


def status(account: dict) -> dict | None:
    """Dispo eines Kontos mit bekanntem Stand; None, wenn es kein Girokonto ist."""
    if account.get("kind") not in KINDS:
        return None
    limit = account.get("overdraft_cents") or None
    rate = account.get("overdraft_rate_milli")
    balance = int(account.get("balance_now") or 0) if account.get("balance_known") else None
    used = max(0, -balance) if balance is not None else 0
    return {
        "limit_cents": limit,
        "limit_source": source(account),
        "rate_milli": rate,
        "used_cents": used,
        # Was bis zum Ende des Rahmens noch geht; ohne Rahmen nicht bekannt.
        "available_cents": balance + limit if limit and balance is not None else None,
        "over_cents": max(0, used - limit) if limit else 0,
        "interest_month_cents": monthly_interest(used, rate),
        # Warnungen nach der Prognose an (Standard) oder für dieses Konto abgeschaltet
        "warn": account.get("forecast_warn") is None or bool(account.get("forecast_warn")),
        # Ausgaben je Monat von Hand statt aus den Buchungen; None heißt automatisch
        "everyday_override_cents": account.get("everyday_override_cents"),
    }


def _week(today: date) -> str:
    y, w, _ = today.isocalendar()
    return f"{y}-{w}"


def projections(db: Database, accounts: list[dict], forecast: dict, today: date | None = None) -> dict[int, dict]:
    """Prognose je Girokonto in der Prognose, für die Tage der großen Prognose.

    Je Konto: ``rate`` (Alltagsausgaben pro Tag), ``items`` (feste Zahlungen und Überträge mit Datum),
    ``series`` (Tagesend-Stände mit Alltagsausgaben) und ``fixed_series`` (nur mit den festen Zahlungen)."""
    from . import analytics

    today = today or date.today()
    in_fc = [a for a in accounts if a.get("in_forecast") and a.get("balance_known")]
    giros = [a for a in in_fc if a.get("kind") in KINDS]
    if not giros or not forecast.get("future"):
        return {}
    ids = {a["id"] for a in in_fc}
    names = {a["id"]: a.get("name") for a in accounts}
    items: dict[int, list[dict]] = {a["id"]: [] for a in giros}
    # Verträge, geplante Ausgaben und Überträge auf Konten außerhalb der Prognose: stehen schon in der großen.
    for u in forecast.get("upcoming") or []:
        if u.get("account_id") in items:
            items[u["account_id"]].append({"date": u["date"], "name": u.get("name"), "kind": u.get("kind"),
                                           "amount_cents": int(u["amount_cents"])})
    # PayPal-Raten stehen schon oben; die Erkennung der Überträge sieht dieselbe Abbuchung noch einmal.
    rates = {(u.get("target_id"), u["date"][:7], int(u["amount_cents"])) for u in forecast.get("upcoming") or []
             if str(u.get("key") or "").startswith("paypal-credit:")}
    # Überträge zwischen Konten der Prognose: In der Summe heben sie sich auf, je Konto nicht.
    end = date.fromisoformat(forecast["future"][-1][0])
    for source in ids:
        for t in analytics.standing_transfers(db, [source], today + timedelta(days=1), end, today):
            target = t.get("target_id")
            if target not in ids or (target, t["date"][:7], int(t["amount_cents"])) in rates:
                continue
            if source in items:
                items[source].append({"date": t["date"], "name": t.get("name"), "kind": "transfer",
                                      "amount_cents": int(t["amount_cents"])})
            if target in items:
                items[target].append({"date": t["date"], "name": f"Übertrag von {names.get(source) or 'eigenem Konto'}",
                                      "kind": "transfer", "amount_cents": -int(t["amount_cents"])})
    out = {}
    for a in giros:
        parts = analytics.daily_parts(db, [a["id"]], today)
        rate = parts["total"]
        # Ein Konto, das nur ab und zu von Hand aufgefüllt wird, hat keine Alltagsrate, die zu seinen Eingängen
        # passt: Auf den Tag verteilt liefe es immer ins Minus. Gerechnet werden dann nur die festen Zahlungen;
        # ein eigener Betrag beim Konto geht vor.
        topup = parts["override_cents"] is None and bool(rate) and topped_up_by_hand(db, a["id"], items[a["id"]], today)
        if topup:
            rate = 0
        per_day: dict[str, int] = defaultdict(int)
        for i in items[a["id"]]:
            per_day[i["date"]] += i["amount_cents"]
        bal = fixed = int(a["balance_now"])
        series, fixed_series = [], []
        for day, _ in forecast["future"]:
            bal += per_day.get(day, 0) - rate
            fixed += per_day.get(day, 0)
            series.append((day, bal))
            fixed_series.append((day, fixed))
        out[a["id"]] = {"rate": rate, "parts": parts, "topup": topup, "items": sorted(items[a["id"]], key=lambda i: (i["date"], i["amount_cents"])),
                        "series": series, "fixed_series": fixed_series}
    return out


TOPUP_LOOKBACK_MONTHS = 6


def topped_up_by_hand(db: Database, account_id: int, items: list[dict], today: date) -> bool:
    """Ob ein Konto sein Geld nur aus einzelnen Überträgen von eigenen Konten bekommt.

    Ja, wenn im letzten halben Jahr Geld hereinkam, fast alles davon Überträge waren (mindestens 80 %), kein
    Einkommen auf dieses Konto erkannt ist und kein regelmäßiger Übertrag hereinkommt. Dann füllst du es
    nach Bedarf auf, und eine Alltagsrate pro Tag sagt über das Konto nichts."""
    if any(i.get("kind") == "transfer" and i["amount_cents"] > 0 for i in items):
        return False
    if any(i.get("kind") != "transfer" and i["amount_cents"] > 0 for i in items):
        return False
    if db.scalar("SELECT 1 FROM contracts WHERE account_id = ? AND kind = 'income' AND active = 1 "
                 "AND COALESCE(status, '') != 'ignored'", (account_id,)):
        return False
    start = month_start(add_months(today, -TOPUP_LOOKBACK_MONTHS)).isoformat()
    row = db.one("SELECT COALESCE(SUM(t.amount_cents), 0) AS total, "
                 "COALESCE(SUM(CASE WHEN t.is_transfer = 1 OR c.kind = 'transfer' THEN t.amount_cents ELSE 0 END), 0) AS moved "
                 "FROM transactions t LEFT JOIN categories c ON c.id = t.category_id "
                 "WHERE t.account_id = ? AND t.amount_cents > 0 AND t.booking_date >= ?", (account_id, start))
    total, moved = int(row["total"] or 0), int(row["moved"] or 0)
    return total > 0 and moved * 5 >= total * 4


def alerts(db: Database, summary: dict, today: date | None = None) -> list[dict]:
    """Hinweise je Girokonto: jetzt im Minus, bald im Minus, über den Dispo hinaus.

    Nach der Prognose gibt es zwei Stufen. „Überziehung droht“ (Warnung): Ein Dispo-Rahmen ist eingetragen, oder
    schon die festen Zahlungen allein ziehen das Konto ins Minus. „Rechnerisch knapp“ (nur Hinweis): Erst die
    üblichen Alltagsausgaben des Kontos ziehen es ins Minus. Das passiert auch bei einem Konto, das du ab und zu
    von Hand auffüllst, denn die Prognose kennt nur regelmäßige Eingänge. Je Konto lässt sich das abschalten
    (``forecast_warn = 0``); dass ein Konto heute im Minus ist, meldet Kassensturz trotzdem."""
    today = today or date.today()
    accounts = [a for a in summary.get("accounts") or [] if a.get("kind") in KINDS and not a.get("archived")]
    if not accounts:
        return []
    fc = summary.get("forecast") or {}
    try:
        plans = projections(db, accounts, fc, today)
    except Exception:
        plans = {}
    # Nur bis zum nächsten Gehalt, mindestens eine Woche: Danach kommt Geld, das die Prognose je Konto oft
    # nicht zuordnen kann.
    until = max(fc.get("period_end") or today.isoformat(), (today + timedelta(days=7)).isoformat())
    week = _week(today)
    out = []
    for a in accounts:
        st = status(a)
        if not st or not a.get("balance_known"):
            continue
        limit, now = st["limit_cents"], int(a["balance_now"])
        plan = plans.get(a["id"]) or {}
        future = [(d, v) for d, v in plan.get("series") or [] if d <= until]
        fixed = [(d, v) for d, v in plan.get("fixed_series") or [] if d <= until]
        warn = a.get("forecast_warn") is None or bool(a.get("forecast_warn"))
        low = min(future, key=lambda x: x[1]) if future else None
        beyond = next((d for d, v in future if v < -limit), None) if limit and warn else None
        cost = ""
        if st["interest_month_cents"]:
            cost = f" Bei {_pct(st['rate_milli'])} Dispozins kostet das etwa {euro(st['interest_month_cents'])} im Monat."
        elif st["rate_milli"] is None:
            cost = (" Trag beim Konto den Dispozins ein, dann rechnet Kassensturz aus, was das kostet." if limit else
                    " Trag beim Konto Dispo-Rahmen und Dispozins ein, dann rechnet Kassensturz aus, was das kostet.")
        base = {"dispo": a["id"]}
        if now < 0:
            if limit and now < -limit:
                out.append({**base, "key": f"dispo-over:{a['id']}:{week}", "level": "critical",
                            "title": f"{a['name']} ist über den Dispo hinaus",
                            "text": f"Kontostand {euro(now)}, der Rahmen ist {euro(limit)}. Die Bank kann Lastschriften "
                                    f"zurückgeben und verlangt oft höhere Zinsen.{cost}"})
                continue
            text = f"Kontostand {euro(now)}" + (f", noch {euro(st['available_cents'])} bis zum Ende des Rahmens." if limit else ".")
            level = "warning"
            if beyond:
                level = "critical"
                text += f" Nach der Prognose reicht der Dispo am {_day(beyond)} nicht mehr."
            out.append({**base, "key": f"dispo-now:{a['id']}:{week}", "level": level,
                        "title": f"{a['name']} ist im {'Dispo' if limit else 'Minus'}", "text": text + cost})
            continue
        if not warn:
            continue
        dip = next(((d, v) for d, v in future if v < 0), None)
        if not dip:
            continue
        when = f"Laut Prognose ab {_day(dip[0])}, am tiefsten am {_day(low[0])} mit {euro(low[1])}."
        if beyond:
            out.append({**base, "key": f"dispo-soon-over:{a['id']}:{week}", "level": "critical",
                        "title": f"{a['name']} rutscht über den Dispo hinaus",
                        "text": f"Laut Prognose ab {_day(beyond)}, am tiefsten am {_day(low[0])} mit {euro(low[1])}. "
                                f"Der Rahmen ist {euro(limit)}. Rechtzeitig Geld umbuchen."})
            continue
        fixed_dip = next(((d, v) for d, v in fixed if v < 0), None)
        if limit or fixed_dip:
            rate_hint = ""
            if st["rate_milli"]:
                rate_hint = (f" Bei {_pct(st['rate_milli'])} Dispozins kostet der tiefste Stand etwa "
                             f"{euro(monthly_interest(-low[1], st['rate_milli']))} im Monat.")
            why = (f" Schon die festen Zahlungen ziehen es am {_day(fixed_dip[0])} ins Minus." if fixed_dip else "")
            if plan.get("topup"):
                why += " Du füllst das Konto von Hand auf; gerechnet sind nur die festen Zahlungen."
            out.append({**base, "key": f"dispo-soon:{a['id']}:{week}", "level": "warning",
                        "title": f"{a['name']}: Überziehung droht",
                        "text": when + why + rate_hint + " Eine Umbuchung vorher verhindert das Minus."})
            continue
        out.append({**base, "key": f"dispo-calc:{a['id']}:{week}", "level": "info",
                    "title": f"{a['name']} ist rechnerisch knapp",
                    "text": f"Mit den üblichen Alltagsausgaben dieses Kontos ({euro(plan.get('rate') or 0)} am Tag) "
                            f"wäre es ab {_day(dip[0])} im Minus. Die festen Zahlungen allein reichen. Füllst du das "
                            "Konto von Hand auf, kannst du diesen Hinweis beim Konto abschalten."})
    return out


def _day(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d.%m.")


def _pct(milli: int) -> str:
    text = f"{milli / 1000:.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ",") + " %"


def overview(accounts: list[dict]) -> dict:
    """Für die Kredite-Übersicht: Girokonten mit Dispo-Rahmen oder im Minus."""
    items = []
    for a in accounts:
        if a.get("archived"):
            continue
        st = status(a)
        if not st or not (st["limit_cents"] or st["used_cents"]):
            continue
        items.append({"id": int(a["id"]), "name": a.get("name"), **st})
    return {"items": items,
            "used_cents": sum(i["used_cents"] for i in items),
            "limit_cents": sum(i["limit_cents"] or 0 for i in items),
            "interest_month_cents": sum(i["interest_month_cents"] or 0 for i in items)}


def breakdown(db: Database, account_id: int, today: date | None = None) -> dict | None:
    """Woraus sich die Prognose eines Girokontos zusammensetzt, zum Nachrechnen und für die API.

    None, wenn das Konto nicht sichtbar, kein Girokonto oder nicht in der Prognose ist."""
    from . import analytics, ledger

    today = today or date.today()
    accounts = ledger.accounts_with_balance(db)
    account = next((a for a in accounts if a["id"] == account_id), None)
    if account is None or account.get("kind") not in KINDS:
        return None
    st = status(account)
    base = {"account": {"id": account["id"], "name": account.get("name"), "balance_cents": int(account["balance_now"]),
                        "balance_known": bool(account.get("balance_known")), "in_forecast": bool(account.get("in_forecast")),
                        "overdraft": st}}
    if not account.get("in_forecast") or not account.get("balance_known"):
        return {**base, "ready": False,
                "reason": "Das Konto zählt nicht zur Prognose." if account.get("balance_known") else "Der Kontostand fehlt."}
    fc = analytics.forecast(db)
    plan = projections(db, accounts, fc, today).get(account_id) or {}
    until = max(fc.get("period_end") or today.isoformat(), (today + timedelta(days=7)).isoformat())
    items = plan.get("items") or []
    rate = int(plan.get("rate") or 0)
    in_period = [i for i in items if i["date"] <= until]

    def total(pred):
        return sum(i["amount_cents"] for i in in_period if pred(i))

    fixed = dict(plan.get("fixed_series") or [])
    days = [{"date": d, "balance_cents": v, "fixed_only_cents": fixed.get(d),
             "payments": [i for i in items if i["date"] == d]} for d, v in plan.get("series") or []]
    shown = [x for x in days if x["date"] <= until]
    low = min(shown, key=lambda x: x["balance_cents"]) if shown else None
    every = analytics.everyday_breakdown(db, [account_id], today, payees=True)
    return {
        **base,
        "ready": True,
        "until": until,
        "period_label": fc.get("period_label"),
        "income_cents": total(lambda i: i["amount_cents"] > 0 and i["kind"] != "transfer"),
        "fixed_out_cents": total(lambda i: i["amount_cents"] < 0 and i["kind"] != "transfer"),
        "transfers_in_cents": total(lambda i: i["amount_cents"] > 0 and i["kind"] == "transfer"),
        "transfers_out_cents": total(lambda i: i["amount_cents"] < 0 and i["kind"] == "transfer"),
        "daily_rate_cents": rate,
        # Davon Alltag und „Sparen und Raten“ (Sparen, Investieren, Kreditraten ohne Vertrag) pro Tag
        "daily_everyday_cents": int((plan.get("parts") or {}).get("everyday") or 0),
        "daily_saving_cents": int((plan.get("parts") or {}).get("saving") or 0),
        # Von Hand festgelegte Ausgaben je Monat statt der Automatik; None: aus den Buchungen
        "override_cents": account.get("everyday_override_cents"),
        # Wird von Hand aufgefüllt: ohne Alltagsrate gerechnet (daily_rate_cents ist dann 0)
        "topup": bool(plan.get("topup")),
        "everyday_cents": -rate * len(shown),
        "everyday": {"month_cents": every["month_cents"], "daily_cents": every.get("daily_cents"), "basis": every["basis"],
                     "months": every["months"], "categories": every["categories"], "payees": every.get("payees", []),
                     "explain": every.get("explain"), "rare": every.get("rare", [])},
        "end_cents": shown[-1]["balance_cents"] if shown else int(account["balance_now"]),
        "low": {"date": low["date"], "cents": low["balance_cents"]} if low else None,
        "first_minus": next((x["date"] for x in shown if x["balance_cents"] < 0), None),
        "items": in_period,
        "days": days,
        "warn": st["warn"],
        "note": ("Gerechnet werden der heutige Stand, Verträge und geplante Ausgaben dieses Kontos, regelmäßige "
                 "Überträge (auch zwischen eigenen Konten) und die üblichen Alltagsausgaben, die über dieses Konto "
                 "laufen. Einzahlungen von Hand und Verträge ohne Konto kennt diese Rechnung nicht."),
    }
