"""Dispokredit eines Girokontos: Rahmen, Zinssatz, was davon genutzt ist und wann ein Konto ins Minus rutscht.

Rahmen und Zinssatz trägst du beim Konto von Hand ein; der Bankabruf liefert nur den Kontostand. Die
Dispozinsen sind eine Schätzung: Die Bank rechnet taggenau auf den jeweiligen Sollsaldo und belastet sie
meist zum Quartalsende. Hier steht, was der heutige Stand in einem Monat ungefähr kostet.

Die Warnung je Konto rechnet wie die große Prognose, nur für ein Konto: heutiger Stand, feste Zahlungen
dieses Kontos (Verträge, geplante Ausgaben, regelmäßige Überträge, auch zwischen eigenen Konten) und die
üblichen Alltagsausgaben, die über dieses Konto laufen. Verträge ohne Konto zählen hier nicht.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from .db import Database
from .util import euro

KINDS = ("giro",)
# Sollzins in Tausendstel Prozent pro Jahr, wie beim Kredit: 11,9 % sind 11900.
MAX_RATE_MILLI = 30_000
MAX_LIMIT_CENTS = 10_000_000  # 100.000 €
FIELDS = ("overdraft_cents", "overdraft_rate_milli")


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
    if "overdraft_rate_milli" in data:
        value = data["overdraft_rate_milli"]
        if value in (None, ""):
            out["overdraft_rate_milli"] = None
        elif isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_RATE_MILLI:
            raise DispoError("Der Dispozins ist ungültig. Erlaubt sind 0 bis 30 Prozent.")
        else:
            out["overdraft_rate_milli"] = value
    return out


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
        "rate_milli": rate,
        "used_cents": used,
        # Was bis zum Ende des Rahmens noch geht; ohne Rahmen nicht bekannt.
        "available_cents": balance + limit if limit and balance is not None else None,
        "over_cents": max(0, used - limit) if limit else 0,
        "interest_month_cents": monthly_interest(used, rate),
    }


def _week(today: date) -> str:
    y, w, _ = today.isocalendar()
    return f"{y}-{w}"


def projections(db: Database, accounts: list[dict], forecast: dict, today: date | None = None) -> dict[int, list[tuple[str, int]]]:
    """Tagesend-Stände der Girokonten in der Prognose für die Tage der großen Prognose."""
    from . import analytics

    today = today or date.today()
    in_fc = [a for a in accounts if a.get("in_forecast") and a.get("balance_known")]
    giros = [a for a in in_fc if a.get("kind") in KINDS]
    if not giros or not forecast.get("future"):
        return {}
    ids = {a["id"] for a in in_fc}
    deltas: dict[int, dict[str, int]] = {a["id"]: defaultdict(int) for a in giros}
    # Verträge, geplante Ausgaben und Überträge auf Konten außerhalb der Prognose: stehen schon in der großen.
    for u in forecast.get("upcoming") or []:
        if u.get("account_id") in deltas:
            deltas[u["account_id"]][u["date"]] += int(u["amount_cents"])
    # Überträge zwischen Konten der Prognose: In der Summe heben sie sich auf, je Konto nicht.
    end = date.fromisoformat(forecast["future"][-1][0])
    for source in ids:
        for t in analytics.standing_transfers(db, [source], today + timedelta(days=1), end, today):
            target = t.get("target_id")
            if target not in ids:
                continue
            if source in deltas:
                deltas[source][t["date"]] += int(t["amount_cents"])
            if target in deltas:
                deltas[target][t["date"]] -= int(t["amount_cents"])
    out = {}
    for a in giros:
        rate = analytics.variable_daily_rate(db, [a["id"]])
        bal = int(a["balance_now"])
        series = []
        for day, _ in forecast["future"]:
            bal += deltas[a["id"]].get(day, 0) - rate
            series.append((day, bal))
        out[a["id"]] = series
    return out


def alerts(db: Database, summary: dict, today: date | None = None) -> list[dict]:
    """Hinweise je Girokonto: jetzt im Minus, bald im Minus, über den Dispo hinaus."""
    today = today or date.today()
    accounts = [a for a in summary.get("accounts") or [] if a.get("kind") in KINDS and not a.get("archived")]
    if not accounts:
        return []
    fc = summary.get("forecast") or {}
    try:
        series = projections(db, accounts, fc, today)
    except Exception:
        series = {}
    # Die Prognose je Konto kennt nur regelmäßige Zahlungen. Wer ein Konto ab und zu von Hand auffüllt, sieht
    # sonst jedes Konto langsam ins Minus laufen. Darum zählt sie nur bis zum nächsten Gehalt (mindestens eine
    # Woche) und warnt nur bei Konten, für die ein Dispo-Rahmen eingetragen ist.
    until = max(fc.get("period_end") or today.isoformat(), (today + timedelta(days=7)).isoformat())
    week = _week(today)
    out = []
    for a in accounts:
        st = status(a)
        if not st or not a.get("balance_known"):
            continue
        limit, now = st["limit_cents"], int(a["balance_now"])
        future = [(d, v) for d, v in series.get(a["id"]) or [] if d <= until]
        low = min(future, key=lambda x: x[1]) if future else None
        beyond = next((d for d, v in future if v < -limit), None) if limit else None
        cost = ""
        if st["interest_month_cents"]:
            cost = f" Bei {_pct(st['rate_milli'])} Dispozins kostet das etwa {euro(st['interest_month_cents'])} im Monat."
        elif st["rate_milli"] is None:
            cost = (" Trag beim Konto den Dispozins ein, dann rechnet Kassensturz aus, was das kostet." if limit else
                    " Trag beim Konto Dispo-Rahmen und Dispozins ein, dann rechnet Kassensturz aus, was das kostet.")
        if now < 0:
            if limit and now < -limit:
                out.append({"key": f"dispo-over:{a['id']}:{week}", "level": "critical", "dispo": a["id"],
                            "title": f"{a['name']} ist über den Dispo hinaus",
                            "text": f"Kontostand {euro(now)}, der Rahmen ist {euro(limit)}. Die Bank kann Lastschriften "
                                    f"zurückgeben und verlangt oft höhere Zinsen.{cost}"})
                continue
            text = f"Kontostand {euro(now)}" + (f", noch {euro(st['available_cents'])} bis zum Ende des Rahmens." if limit else ".")
            level = "warning"
            if beyond:
                level = "critical"
                text += f" Nach der Prognose reicht der Dispo am {_day(beyond)} nicht mehr."
            out.append({"key": f"dispo-now:{a['id']}:{week}", "level": level, "dispo": a["id"],
                        "title": f"{a['name']} ist im {'Dispo' if limit else 'Minus'}", "text": text + cost})
            continue
        if not limit:
            continue
        dip = next(((d, v) for d, v in future if v < 0), None)
        if not dip:
            continue
        if beyond:
            out.append({"key": f"dispo-soon-over:{a['id']}:{week}", "level": "critical", "dispo": a["id"],
                        "title": f"{a['name']} rutscht über den Dispo hinaus",
                        "text": f"Laut Prognose ab {_day(beyond)}, am tiefsten am {_day(low[0])} mit {euro(low[1])}. "
                                f"Der Rahmen ist {euro(limit)}. Rechtzeitig Geld umbuchen."})
            continue
        rate_hint = ""
        if st["rate_milli"]:
            rate_hint = (f" Bei {_pct(st['rate_milli'])} Dispozins kostet der tiefste Stand etwa "
                         f"{euro(monthly_interest(-low[1], st['rate_milli']))} im Monat.")
        out.append({"key": f"dispo-soon:{a['id']}:{week}", "level": "warning", "dispo": a["id"],
                    "title": f"{a['name']} rutscht ins Minus",
                    "text": f"Laut Prognose ab {_day(dip[0])}, am tiefsten am {_day(low[0])} mit {euro(low[1])}."
                            + rate_hint + " Eine Umbuchung vorher spart Dispozinsen."})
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
