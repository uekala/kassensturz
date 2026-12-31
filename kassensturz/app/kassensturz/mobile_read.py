"""Ausdrückliche, datensparsame Lese-DTOs für die künftige API der Handy-App.

Hier werden keine HTTP-Routen registriert. Die Funktionen geben Dictionaries mit erlaubten
Feldern zurück und legen nie rohe SQLite-Zeilen oder Felder von Anbietern/Zugangsdaten offen.
"""
from __future__ import annotations

import re
from datetime import UTC, date, datetime
from typing import Any

from . import (
    account_details,
    analytics,
    contracts,
    expected,
    ledger,
    mobile_write,
    options,
    payees,
    periods,
    planned,
    savings,
    services,
    sharing,
)
from .db import Database
from .util import add_months, counterparty_key, search_amount

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 100
MAX_PURPOSE_LENGTH = 140
MAX_COUNTERPARTY_LENGTH = 100
_MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class MobileQueryError(ValueError):
    """Eine Listenabfrage der Handy-App enthält ungültige oder außerhalb des Bereichs liegende Parameter."""


def _text(value: Any, maximum: int) -> str | None:
    if value is None:
        return None
    normalized = " ".join(str(value).split())
    if not normalized:
        return None
    return normalized[:maximum]


def _integer(value: Any, *, default: int, minimum: int, maximum: int, name: str) -> int:
    if value is None:
        return default
    if isinstance(value, bool):
        raise MobileQueryError(f"{name} must be an integer.")
    if isinstance(value, str):
        normalized = value.strip()
        if not re.fullmatch(r"[+-]?\d+", normalized):
            raise MobileQueryError(f"{name} must be an integer.")
        parsed = int(normalized)
    elif isinstance(value, int):
        parsed = value
    else:
        raise MobileQueryError(f"{name} must be an integer.")
    if not minimum <= parsed <= maximum:
        raise MobileQueryError(f"{name} is outside the permitted range.")
    return parsed


def _optional_positive_id(value: Any, name: str) -> int | None:
    if value is None:
        return None
    return _integer(value, default=1, minimum=1, maximum=2**63 - 1, name=name)


def _validate_month(month: str | None) -> str | None:
    if month is None or month == "":
        return None
    if not isinstance(month, str) or not _MONTH_PATTERN.fullmatch(month):
        raise MobileQueryError("month must use YYYY-MM format.")
    try:
        datetime.strptime(month, "%Y-%m")
    except ValueError as exc:
        raise MobileQueryError("month must use YYYY-MM format.") from exc
    return month


MAX_SEARCH_LENGTH = 80
TRANSACTION_KINDS = ("in", "out")


def _validate_search(value: Any) -> str | None:
    """Den bereinigten Suchtext zurückgeben, oder None, wenn nichts gesucht wird."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise MobileQueryError("q must be text.")
    text = value.strip()
    if not text:
        return None
    if len(text) > MAX_SEARCH_LENGTH:
        raise MobileQueryError("q is too long.")
    return text


def _validate_kind(value: Any) -> str | None:
    if value is None or value == "":
        return None
    if value not in TRANSACTION_KINDS:
        raise MobileQueryError("kind must be 'in' or 'out'.")
    return value


def _like_pattern(text: str) -> str:
    """Nach dem Text suchen, wie er eingetippt wurde: % und _ sind normale Zeichen."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _forecast_dto(source: dict) -> dict:
    low = source.get("low_point") or {}
    accounts = {a["id"]: a.get("name") for a in source.get("accounts", [])}
    return {
        "today": source.get("today"),
        "balance_cents": int(source.get("balance_now") or 0),
        "free_cents": int(source.get("free_cents") or 0),
        "free_per_day_cents": int(source.get("free_per_day_cents") or 0),
        "period_end": source.get("period_end"),
        "period_label": _text(source.get("period_label"), 60),
        "forecast_end": source.get("forecast_end") or source.get("period_end"),
        "forecast_basis": "salary" if source.get("forecast_basis") == "hauptgehalt" else "default",
        "budgets_reserved_cents": int(source.get("budgets_reserved_cents") or 0),
        "days_left": int(source.get("days_left") or 0),
        "fixed_out_cents": int(source.get("fixed_out_cents") or 0),
        "fixed_in_cents": int(source.get("fixed_in_cents") or 0),
        "planned_out_cents": int(source.get("planned_out_cents") or 0),
        "variable_daily_cents": int(source.get("variable_daily_cents") or 0),
        "variable_expected_cents": int(source.get("variable_expected_cents") or 0),
        "buffer_cents": int(source.get("buffer_cents") or 0),
        "reserve": {
            "reserved_cents": int(source.get("reserve_cents") or 0),
            "monthly_cents": int(source.get("reserve_monthly_cents") or 0),
            "deducted": bool(source.get("reserve_deducted", False)),
            "items": [
                {
                    "name": _text(item.get("name"), MAX_COUNTERPARTY_LENGTH),
                    "amount_cents": int(item.get("amount_cents") or 0),
                    "next_due": item.get("next_due"),
                    "interval": _text(item.get("interval"), 32),
                    "monthly_cents": int(item.get("monthly_cents") or 0),
                    "reserved_cents": int(item.get("reserved_cents") or 0),
                }
                for item in source.get("reserve_items", [])
            ],
        },
        "month_end_cents": (
            int(source["month_end_cents"])
            if source.get("month_end_cents") is not None
            else None
        ),
        "low_point": {
            "date": low.get("date"),
            "balance_cents": int(low.get("cents") or 0),
        },
        "upcoming": [
            {
                "date": item.get("date"),
                "name": _text(item.get("name"), MAX_COUNTERPARTY_LENGTH),
                "amount_cents": int(item.get("amount_cents") or 0),
                "interval": _text(item.get("interval"), 32),
                "overdue": bool(item.get("overdue", False)),
                # Für die Umsatzliste; Überträge, Raten und Geplantes haben keine Kategorie.
                "account_id": item.get("account_id"),
                "account_name": _text(accounts.get(item.get("account_id")), 80),
                "category": (
                    {"id": int(item["category_id"]), "name": _text(item.get("category_name"), 80)}
                    if item.get("category_id") is not None
                    else None
                ),
                "ref": _upcoming_ref(item),
            }
            for item in source.get("upcoming", [])
        ],
    }


def _upcoming_ref(item: dict) -> dict | None:
    """Woran die App eine geplante Zahlung wiedererkennt, wenn man sie antippt und ändert."""
    key = str(item.get("key") or "")
    kind = item.get("kind")
    if item.get("planned"):
        return {"kind": "planned", "id": int(item["planned"])}
    if key.startswith("vorab:"):
        return {"kind": "tax"}
    if key.startswith("paypal-credit:"):
        return {"kind": "paypal"}
    if kind == "transfer":
        return {"kind": "transfer", "rule_id": item.get("rule"),
                "detected_key": item.get("detected_key") if item.get("rule") else key,
                "source_id": item.get("source_id") or item.get("account_id"),
                "target_id": item.get("target_id") or item.get("account_id"), "day": item.get("day")}
    if key and item.get("due"):
        return {"kind": "contract", "key": key, "due": item["due"], "changed": bool(item.get("changed"))}
    return None


def budget_items(budgets: list[dict]) -> list[dict]:
    """Budgets in der Form, in der die App sie bekommt."""
    return [
        {
            "category_id": int(item["category_id"]),
            "name": _text(item.get("name"), 80),
            "limit_cents": int(item.get("budget_cents") or 0),
            "spent_cents": int(item.get("spent_cents") or 0),
            "remaining_cents": int(item.get("left_cents") or 0),
            "state": item.get("state") if item.get("state") in {"ok", "warn", "over"} else "ok",
            # Prozent-Budget: Anteil am Einkommen der Periode (Hundertstel Prozent), sonst fest
            "basis": "share" if item.get("budget_basis") == "prozent" else "fixed",
            "share_bp": None if item.get("budget_bp") is None else int(item["budget_bp"]),
            "income_cents": int(item.get("income_cents") or 0),
            "estimated": bool(item.get("budget_fallback", False)),
            "hint": _text(item.get("budget_hint"), 80) if item.get("budget_hint") else None,
            # Nach jedem Kauf melden, was übrig ist
            "brake": bool(item.get("brake")),
        }
        for item in budgets
    ]


def serialize_overview(
    summary: dict,
    alerts: list[dict],
    *,
    as_of: datetime | None = None,
    viewer: int | None = None,
) -> dict:
    """Map domain summaries to a stable, strictly allowlisted mobile DTO."""
    timestamp = as_of or datetime.now(UTC)
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("as_of must be timezone-aware.")
    timestamp = timestamp.astimezone(UTC).replace(microsecond=0)

    accounts = []
    for account in summary.get("accounts", []):
        accounts.append(
            {
                "id": int(account["id"]),
                "name": _text(account.get("name"), 80),
                "type": _text(account.get("kind"), 24),
                "balance_cents": int(account.get("balance_now") or 0),
                "balance_known": bool(account.get("balance_known", False)),
                "balance_date": account.get("balance_date"),
                "transaction_count": int(account.get("tx_count") or 0),
                "in_forecast": bool(account.get("in_forecast", True)),
                "group": account.get("group") or "alltag",
                **account_details.presentation(account),
                "matures_on": account.get("matures_on"),
                # Fahrzeug: Wertverlust in Tausendstel Prozent pro Jahr, sonst null
                "depreciation_milli": account.get("depreciation_milli"),
                # Sachwert: Beschreibung für die Schätzung; Kredit: Sachwert dahinter
                "asset_details": account.get("asset_details"),
                "loan_asset_id": account.get("loan_asset_id"),
                # Immobilie im Ausland: Wert in Landeswährung mit Kurs und Tag, sonst null
                "local_value": account.get("local_value"),
                "previous_value_cents": None
                if account.get("value_prev_cents") is None
                else int(account["value_prev_cents"]),
                "previous_value_date": account.get("value_prev_date"),
                # Girokonto: Dispo-Rahmen, Zinssatz, genutzt, noch verfügbar, Zinsen im Monat; sonst null
                "overdraft": account.get("dispo"),
                # Depot, Kredit und Ähnliches ohne Bankabruf: Der Wert lässt sich am Handy eintragen.
                "value_editable": mobile_write.value_editable(account),
                # Fremde eigene Konten kommen hier gar nicht an.
                "ownership": mobile_write.ownership(account, viewer),
            }
        )

    budgets = budget_items(summary.get("budgets", []))

    month = summary.get("month") or {}
    month_dto = {
        "month": month.get("month"),
        "income_cents": int(month.get("income_cents") or 0),
        "expense_cents": int(month.get("expense_cents") or 0),
        "balance_cents": int(month.get("saldo_cents") or 0),
        "breakdown": [
            {
                "category_id": item.get("category_id"),
                "name": _text(item.get("name"), 80),
                "amount_cents": int(item.get("cents") or 0),
            }
            for item in month.get("breakdown", [])
        ],
    }

    alert_dto = []
    for item in alerts:
        if not (item.get("title") and item.get("text")):
            continue
        if item.get("sync"):
            continue  # Der Stand des Abrufs hat in der App eine eigene Karte.
        dto = {
            "level": item["level"] if item.get("level") in {"critical", "warning", "info"} else "info",
            "title": _text(item.get("title"), 120),
            "message": _text(item.get("text"), 300),
        }
        # Nur Hinweise, die die App erledigen kann, verraten ihre Kennung; die übrigen bleiben, wie sie waren.
        actions = alert_actions(item)
        if actions:
            dto.update({"key": _text(item.get("key"), 120), "actions": actions})
        alert_dto.append(dto)

    return {
        "as_of": timestamp.isoformat(),
        "currency": "EUR",
        "accounts": accounts,
        "forecast": _forecast_dto(summary.get("forecast") or {}),
        "month": month_dto,
        "budgets": budgets,
        "budget_total": summary.get("budget_total"),
        "budget_plan": _budget_plan_dto(summary.get("budget_plan")),
        "alerts": alert_dto,
    }


def _budget_plan_dto(plan: dict | None) -> dict | None:
    """Budgets zusammen gegen das Einkommen; ``over_cents`` > 0 heißt: mehr verplant als reinkommt."""
    if not plan:
        return None
    return {"planned_cents": int(plan["planned_cents"]), "income_cents": int(plan["income_cents"]),
            "over_cents": int(plan["over_cents"]), "regular": plan.get("mode") == "stabil"}


def alert_actions(item: dict) -> list[str]:
    if item.get("anomaly"):
        return ["ack"]
    if item.get("expected"):
        return ["received", "drop"]
    if item.get("planned"):
        return ["paid", "drop"]
    if item.get("drift"):
        return ["reset_drift"]
    if item.get("wish"):
        # Öffnet die Wunschliste (GET /api/v1/wishes).
        return ["wish"]
    if item.get("card_debt"):
        # Kreditkarte in Raten: aus Kontostand und Prognose nehmen oder so lassen.
        return ["card_out", "keep"]
    if item.get("dispo"):
        # Öffnet die Aufschlüsselung der Prognose dieses Girokontos (GET /api/v1/accounts/{id}/forecast).
        return ["forecast"]
    return []


def _plan_candidates(item: dict) -> list[dict]:
    """Buchungen, die eine geplante Ausgabe oder ein erwarteter Eingang sein könnten (höchstens drei)."""
    return [{"tx_id": int(c["tx_id"]), "booking_date": c["booking_date"], "amount_cents": int(c["amount_cents"]),
             "counterparty": _text(c.get("counterparty"), 80)} for c in item.get("candidates") or []]


def plans(db: Database) -> dict:
    """Offene geplante Ausgaben und erwartete Eingänge, so weit die Person sie sieht."""
    open_planned = planned.overview(db)["open"]
    open_expected = expected.overview(db)["open"]
    return {
        "planned": [
            {"id": int(p["id"]), "label": _text(p["label"], 80), "cents": int(p["cents"]), "due_date": p["due_date"],
             "account": _text(p["account"], 80), "account_id": p.get("account_id"), "overdue": bool(p["overdue"]),
             "in_forecast": bool(p["in_forecast"]), "note": _text(p.get("note"), 200),
             "candidates": _plan_candidates(p)}
            for p in open_planned
        ],
        "expected": [
            {"id": int(e["id"]), "label": _text(e["label"], 80), "cents": int(e["cents"]), "since": e["since"],
             "due_date": e["due_date"], "account": _text(e["account"], 80), "overdue": bool(e["overdue"]),
             "candidates": _plan_candidates(e)}
            for e in open_expected
        ],
        "planned_cents": sum(int(p["cents"]) for p in open_planned),
        "expected_cents": sum(int(e["cents"]) for e in open_expected),
    }


def get_overview(db: Database, *, as_of: datetime | None = None, view=None, extra_alerts: list[dict] = (),
                 household_budgets: bool = True) -> dict:
    """Eine frische Übersicht für die Handy-App aus den bestehenden lokalen Fachdiensten bauen.

    Verträge werden auf der ganzen Datenbank erkannt; alles Angezeigte wird über ``view``
    gelesen, den Teil davon, den die Person des Geräts sehen darf. ``extra_alerts`` sind Hinweise,
    die nicht am Konto, sondern an der Person hängen, etwa zu ihrer Wunschliste.
    Mit ``household_budgets=False`` (Kinder) fehlen die Budgets des Haushalts, der Abgleich mit dem Einkommen und die
    Hinweise dazu.
    """
    contracts.detect(db)
    db = view or db
    summary = services.build_summary(db)
    if not household_budgets:
        # Vor den Hinweisen: Deren Texte nennen Budgets und Einkommen des Haushalts.
        summary.update(budgets=[], budget_total=None, budget_plan=None)
    alert_items = [*services.alerts(db, summary), *extra_alerts]
    overview = serialize_overview(summary, alert_items, as_of=as_of, viewer=getattr(db, "person_id", None))
    overview["goals"] = [
        {
            "id": int(goal["id"]),
            "name": _text(goal["name"], 60),
            "target_cents": int(goal["target_cents"]),
            "saved_cents": int(goal["saved_cents"]),
            "rest_cents": int(goal["rest_cents"]),
            "due_date": goal["due_date"],
            "monthly_cents": goal["monthly_cents"],
            "status": goal["status"],
            "progress": goal["progress"],
            "ownership": "shared" if goal.get("owner_person_id") is None else "mine",
        }
        for goal in savings.list_goals(db)
    ]
    overview["plans"] = plans(db)
    return overview


MAX_STATS_CATEGORIES = 40
CURVE_PAST_DAYS = 30


def get_stats(db: Database, *, month: str | None = None) -> dict:
    """Die Zahlen hinter der Auswertungsseite der App zurückgeben.

    Ausgaben eines Monats nach oberster Kategorie, Einnahmen und Ausgaben der letzten
    zwölf Monate und der Saldoverlauf: die letzten Tage wie gebucht, die kommenden Tage
    als Prognose. Umbuchungen zwischen eigenen Konten bleiben außen vor, wie überall.
    Nur Namen und Beträge verlassen den Server.
    """
    selected = _validate_month(month) or periods.month_of(db, date.today())
    stats = analytics.month_stats(db, selected)
    expense = int(stats["expense_cents"])
    categories = [
        {
            "category_id": item["category_id"],
            "name": str(item["name"]),
            "cents": int(item["cents"]),
            "share": round(item["cents"] / expense, 4) if expense > 0 else 0.0,
        }
        for item in stats["breakdown"][:MAX_STATS_CATEGORIES]
    ]
    history = [
        {
            "month": item["month"],
            "income_cents": int(item["income_cents"]),
            "expense_cents": int(item["expense_cents"]),
        }
        for item in analytics.monthly_totals(db, 12)
    ]
    forecast = analytics.forecast(db)
    points = [
        {"date": day, "cents": int(cents), "forecast": False}
        for day, cents in forecast["past"][-CURVE_PAST_DAYS:]
    ] + [
        {"date": day, "cents": int(cents), "forecast": True}
        for day, cents in forecast["future"]
    ]
    review = analytics.month_review(db, selected)
    return {
        "review": {
            "label": str(review["label"]),
            "has_data": bool(review["has_data"]),
            "complete": bool(review["complete"]),
            "saved_cents": int(review["saved_cents"]),
            "savings_rate": review["savings_rate"],
            "expense_change_cents": review["expense_change_cents"],
            "compared_months": int(review["compared_months"]),
            "notable": [str(name) for name in review["notable"]],
            # Warum eine Kategorie mehr kostet als sonst: die Empfänger mit dem größten Mehr.
            "why": [
                {
                    "name": str(c["name"]),
                    "cents": int(c["cents"]),
                    "usual_cents": int(c["usual_cents"] or 0),
                    "change_cents": int(c["change_cents"]),
                    "reasons": [
                        {"name": _text(r["name"], MAX_COUNTERPARTY_LENGTH), "cents": int(r["cents"]),
                         "usual_cents": int(r["usual_cents"]), "count": int(r["count"]), "new": bool(r["new"])}
                        for r in c.get("reasons") or []
                    ],
                }
                for c in review["categories"]
                if c.get("reasons")
            ],
        },
        "month": {
            "month": selected,
            "income_cents": int(stats["income_cents"]),
            "expense_cents": expense,
            "balance_cents": int(stats["saldo_cents"]),
            # Kalender- oder Gehaltsmonat; im Gehaltsmonat zeigt die App Beginn und Ende.
            "basis": str(stats.get("basis") or "calendar"),
            "start": stats.get("start"),
            "end": stats.get("end"),
        },
        "categories": categories,
        "history": history,
        "balance_curve": {
            "today": forecast["today"],
            "low_point": {
                "date": forecast["low_point"]["date"],
                "cents": int(forecast["low_point"]["cents"]),
            },
            "points": points,
        },
    }


def get_year(db: Database, year: Any) -> dict:
    """Der Jahresrückblick für die App: Summen, Monate, Kategorien und die größten Einzelausgaben.

    Verglichen mit dem Vorjahr, soweit es Buchungen gibt, im laufenden Jahr nur bis zum selben
    Tag. Umbuchungen zwischen eigenen Konten bleiben außen vor."""
    today = date.today()
    if year is None or year == "":
        year = today.year
    if isinstance(year, str):
        if not (year.isascii() and year.isdigit() and len(year) == 4):
            raise MobileQueryError("year")
        year = int(year)
    if isinstance(year, bool) or not isinstance(year, int) or not 2000 <= year <= today.year:
        raise MobileQueryError("year")
    r = analytics.year_review(db, year, today=today)
    prev = r["previous"]

    def month_ref(item):
        return item and {"month": item["month"], "label": str(item["label"]), "saldo_cents": int(item["saldo_cents"])}

    return {
        "year": r["year"],
        "running": r["running"],
        "until": r["until"],
        "has_data": r["has_data"],
        "years": [int(y) for y in r["years"]],
        "income_cents": int(r["income_cents"]),
        "expense_cents": int(r["expense_cents"]),
        "saved_cents": int(r["saved_cents"]),
        "savings_rate": r["savings_rate"],
        "fixed_cents": int(r["fixed_cents"]),
        "count": int(r["count"]),
        "previous": prev and {k: int(prev[k]) for k in ("income_cents", "expense_cents", "saved_cents")},
        "months": [{"month": m["month"], "income_cents": int(m["income_cents"]),
                    "expense_cents": int(m["expense_cents"])} for m in r["months"] if not m["future"]],
        "best_month": month_ref(r["best_month"]),
        "worst_month": month_ref(r["worst_month"]),
        "categories": [{"name": str(c["name"]), "cents": int(c["cents"]), "share": c["share"],
                        "previous_cents": c["previous_cents"]} for c in r["categories"]],
        "biggest": [{"name": str(b["name"]), "amount_cents": int(b["amount_cents"]), "date": b["date"]}
                    for b in r["biggest"]],
    }


PAYEE_RECENT = 30
PAYEE_MONTHS = 12


def get_payee(db: Database, name: Any, *, today: date | None = None) -> dict:
    """Alles bei einem Empfänger: Summen im Monat und im Jahr, zwölf Monate, die letzten Buchungen.

    Erkannt wird der Empfänger am normierten Namen wie beim Gruppieren der Prognose: „REWE Markt
    GmbH“ und „Rewe Markt“ sind derselbe. Umbuchungen zwischen eigenen Konten zählen nicht. Die
    Summen sind Ausgaben (positiv) abzüglich Gutschriften desselben Empfängers, etwa Erstattungen."""
    if not isinstance(name, str) or not name.strip() or len(name) > MAX_COUNTERPARTY_LENGTH:
        raise MobileQueryError("name")
    key = counterparty_key(name)
    if len(key) < 2:
        raise MobileQueryError("name")
    today = today or date.today()
    # Sehr ähnliche Namen zählen als derselbe Empfänger (siehe payees.py), getrennte stehen für sich.
    grouping = payees.groups(db)
    group = grouping.canon(key)
    rows = [
        r for r in db.query(
            "SELECT t.id, t.counterparty, t.booking_date, t.amount_cents FROM transactions AS t "
            "JOIN accounts AS a ON a.id = t.account_id "
            "WHERE a.archived = 0 AND t.is_transfer = 0 AND t.counterparty IS NOT NULL "
            "ORDER BY t.booking_date DESC, t.id DESC"
        )
        if grouping.of(r["counterparty"]) == group
    ]
    this_month = today.strftime("%Y-%m")
    this_year = str(today.year)
    last_year = str(today.year - 1)
    last_year_until = date(today.year - 1, today.month, min(today.day, 28)).isoformat()
    months: list[str] = []
    y, m = today.year, today.month
    for _ in range(PAYEE_MONTHS):
        months.insert(0, f"{y:04d}-{m:02d}")
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    per_month = dict.fromkeys(months, 0)
    month_cents = year_cents = last_year_cents = last_year_same_cents = 0
    for r in rows:
        spent = -int(r["amount_cents"])
        day = r["booking_date"] or ""
        if day[:7] in per_month:
            per_month[day[:7]] += spent
        if day[:7] == this_month:
            month_cents += spent
        if day[:4] == this_year:
            year_cents += spent
        elif day[:4] == last_year:
            last_year_cents += spent
            if day <= last_year_until:
                last_year_same_cents += spent
    spending = [r for r in rows if int(r["amount_cents"]) < 0]
    count_12 = sum(1 for r in spending if (r["booking_date"] or "")[:7] >= months[0])
    ids = [int(r["id"]) for r in rows[:PAYEE_RECENT]]
    recent = []
    if ids:
        # Dieselbe Form wie die Umsatzliste, damit die App die Buchung direkt öffnen kann.
        by_id = {item["id"]: item for item in list_transactions(db, limit=MAX_PAGE_SIZE, ids=ids)["items"]}
        recent = [by_id[i] for i in ids if i in by_id]
    names = [r["counterparty"] for r in rows]
    shown = max(set(names), key=names.count) if names else name.strip()
    # Die Schreibweisen, die hier zusammengefasst sind, je normiertem Namen die häufigste.
    spelled: dict[str, dict[str, int]] = {}
    for n in names:
        variant = spelled.setdefault(counterparty_key(n), {})
        variant[n] = variant.get(n, 0) + 1
    variants = sorted(
        ({"name": _text(max(v.items(), key=lambda kv: kv[1])[0], MAX_COUNTERPARTY_LENGTH), "count": sum(v.values())}
         for v in spelled.values()), key=lambda v: -v["count"])
    return {
        "name": _text(shown, MAX_COUNTERPARTY_LENGTH),
        "variants": variants if len(variants) > 1 else [],
        "separated": key in grouping.separate,
        "count": len(rows),
        "first_date": rows[-1]["booking_date"] if rows else None,
        "month_cents": month_cents,
        "year_cents": year_cents,
        "last_year_cents": last_year_cents,
        "last_year_same_cents": last_year_same_cents,
        "average_cents": (sum(per_month.values()) // PAYEE_MONTHS) if rows else 0,
        "average_ticket_cents": (-sum(int(r["amount_cents"]) for r in spending) // len(spending)) if spending else 0,
        "count_12": count_12,
        "months": [{"month": k, "cents": v} for k, v in per_month.items()],
        "recent": recent,
    }


HISTORY_MONTHS = 12


def get_income_history(db: Database, *, today: date | None = None) -> dict:
    """Was in den letzten zwölf Kalendermonaten an Einkommen einging, je Monat nach dem Buchungstag.

    Es zählt, was zu einem regelmäßigen Eingang gehört, auch zu einem beendeten, und was die Kategorie Gehalt trägt,
    etwa eine Nachzahlung. Ausgeblendete Eingänge zählen nie. Der Schnitt beginnt mit dem ersten Monat, in dem etwas
    einging; der laufende Monat zählt erst mit, wenn in ihm etwas eingegangen ist."""
    today = today or date.today()
    per_month = _history_months(today)
    ignored: dict[str, bool] = {
        r["key"]: r["status"] == "ignored" for r in db.query("SELECT key, status FROM contracts WHERE kind = 'income'")}
    salary = db.scalar("SELECT id FROM categories WHERE builtin_key = 'gehalt'")
    for e in ledger.entries(db, f"{next(iter(per_month))}-01", today.isoformat()):
        if e["is_transfer"]:
            continue
        hidden = ignored.get(e["contract_key"])
        by_category = hidden is None and e["amount_cents"] > 0 and salary is not None and e["category_id"] == salary
        if hidden is False or by_category:
            per_month[e["booking_date"][:7]] += int(e["amount_cents"])
    return _history(per_month)


def get_contract_history(db: Database, *, today: date | None = None) -> dict:
    """Was in den letzten zwölf Kalendermonaten für Verträge abging, je Monat nach dem Buchungstag.

    Es zählen auch beendete Verträge, ausgeblendete und Umbuchungen nicht. Eine Jahreszahlung steht ganz in ihrem
    Monat; auf Monate verteilt sind nur die Fixkosten der Übersicht. Eine Erstattung mindert ihren Monat."""
    today = today or date.today()
    per_month = _history_months(today)
    keys = {r["key"] for r in db.query("SELECT key FROM contracts WHERE kind = 'expense' AND status != 'ignored'")}
    for e in ledger.entries(db, f"{next(iter(per_month))}-01", today.isoformat()):
        if not e["is_transfer"] and e["contract_key"] in keys:
            per_month[e["booking_date"][:7]] -= int(e["amount_cents"])
    return _history(per_month)


def get_budget_history(db: Database, *, today: date | None = None) -> dict:
    """Was in den letzten zwölf Auswertungsmonaten in den Kategorien ausgegeben wurde, die heute ein Budget haben.

    Gezählt werden wie bei den Budgets die gemeinsamen Konten. Hat eine Oberkategorie ein Budget, enthält es ihre
    Unterkategorien; jede Ausgabe und jeder Betrag zählt also einmal. Frühere Budgetbeträge sind nicht gespeichert,
    ``limit_cents`` ist die Summe von heute. Der Schnitt lässt den laufenden Monat weg."""
    today = today or date.today()
    shared = db.part("shared")
    _cats, top = analytics.category_tree(shared)
    budgets = analytics.budgets(shared, today)
    rows = {r["category_id"] for r in budgets if r["budget_cents"] > 0}
    first = date.fromisoformat(f"{periods.month_of(shared, today)}-01")
    labels = [add_months(first, i - HISTORY_MONTHS + 1).strftime("%Y-%m") for i in range(HISTORY_MONTHS)]
    edges = [(*(day.isoformat() for day in periods.bounds(shared, label)), label) for label in labels]
    entries: dict[str, list[dict]] = {label: [] for label in labels}
    for e in sharing.spending(shared, edges[0][0], edges[-1][1]):
        label = next((k for lo, hi, k in edges if lo <= e["booking_date"][:10] <= hi), None)
        if label is not None:
            entries[label].append(e)
    per_month = {
        label: sum(cents for cid, cents in analytics.flows(es)[1].items() if cid in rows or top.get(cid) in rows)
        for label, es in entries.items()}
    return {**_history(per_month, running=False), "limit_cents": analytics.budget_total(budgets)["limit_cents"]}


def _history_months(today: date) -> dict[str, int]:
    """Die letzten zwölf Kalendermonate bis heute, jeder mit null Cent."""
    first = today.replace(day=1)
    return {add_months(first, i - HISTORY_MONTHS + 1).strftime("%Y-%m"): 0 for i in range(HISTORY_MONTHS)}


def _history(per_month: dict[str, int], *, running: bool = True) -> dict:
    """Monate und Schnitt ab dem ersten Monat mit Buchungen; der laufende nur mit ``running`` und erst ab der ersten."""
    counted = list(per_month.values())
    if not running or not counted[-1]:
        counted.pop()
    while counted and not counted[0]:
        counted.pop(0)
    return {
        "months": [{"month": k, "cents": v} for k, v in per_month.items()],
        "average_cents": round(sum(counted) / len(counted)) if counted else 0,
    }


def get_afford(db: Database, amount_cents: Any) -> dict:
    """Was ein Kauf in dieser Höhe heute für den Rest des Zeitraums bedeutet."""
    if isinstance(amount_cents, bool) or not isinstance(amount_cents, int):
        raise MobileQueryError("amount_cents")
    if not 0 < amount_cents <= analytics.MAX_AFFORD_CENTS:
        raise MobileQueryError("amount_cents")
    threshold = int(options.load().get("warn_threshold") or 0) * 100
    return analytics.afford(analytics.forecast(db), amount_cents, threshold)


def list_transactions(
    db: Database,
    *,
    limit: int | None = None,
    offset: int | None = 0,
    month: str | None = None,
    account_id: int | None = None,
    category_id: int | None = None,
    q: str | None = None,
    kind: str | None = None,
    triage: bool = False,
    ids: list[int] | None = None,
) -> dict:
    """Seitenweise Umsatz-DTOs ohne interne oder Bank-Metadaten zurückgeben.

    ``q`` durchsucht Gegenpartei, Verwendungszweck, Notiz und, wenn es ein Betrag ist, den Betrag; ``kind`` beschränkt die Liste auf
    Einnahmen ("in") oder Ausgaben ("out"), beide ohne Umbuchungen zwischen eigenen
    Konten, wie in der Weboberfläche.
    """
    page_size = _integer(
        limit,
        default=DEFAULT_PAGE_SIZE,
        minimum=1,
        maximum=MAX_PAGE_SIZE,
        name="limit",
    )
    page_offset = _integer(
        offset,
        default=0,
        minimum=0,
        maximum=2**31 - 1,
        name="offset",
    )
    selected_month = _validate_month(month)
    selected_account = _optional_positive_id(account_id, "account_id")
    selected_category = _optional_positive_id(category_id, "category_id")
    search = _validate_search(q)
    selected_kind = _validate_kind(kind)

    where = ["a.archived = 0"]
    params: list[Any] = []
    if selected_month:
        # Der Monat der Auswertung: Kalendermonat oder Gehaltsmonat, wie eingestellt.
        start, end = periods.bounds(db, selected_month)
        where.append("t.booking_date BETWEEN ? AND ?")
        params.extend([start.isoformat(), end.isoformat() + "~"])
    if selected_account is not None:
        where.append("t.account_id = ?")
        params.append(selected_account)
    if selected_category is not None:
        # Eine Kategorie umfasst ihre Unterkategorien und die aufgeteilten Teile anderer Buchungen.
        where.append(
            "(t.category_id IN (SELECT id FROM categories WHERE id = ? OR parent_id = ?) "
            "OR t.id IN (SELECT tx_id FROM splits WHERE category_id IN "
            "(SELECT id FROM categories WHERE id = ? OR parent_id = ?)))"
        )
        params.extend([selected_category] * 4)
    if search is not None:
        text_match = (
            "t.counterparty LIKE ? ESCAPE '\\' OR t.purpose LIKE ? ESCAPE '\\' "
            "OR t.note LIKE ? ESCAPE '\\'"
        )
        params.extend([_like_pattern(search)] * 3)
        # „12,99“ findet auch den Betrag, ob Ausgabe oder Einnahme.
        amount = search_amount(search)
        if amount is not None:
            text_match += " OR ABS(t.amount_cents) BETWEEN ? AND ?"
            params.extend(amount)
        where.append(f"({text_match})")
    if selected_kind == "in":
        where.append("t.amount_cents > 0 AND t.is_transfer = 0")
    elif selected_kind == "out":
        where.append("t.amount_cents < 0 AND t.is_transfer = 0")

    if ids is not None:
        # Nur diese Buchungen, etwa die letzten bei einem Empfänger; die Liste stellt der Server selbst auf.
        where.append(f"t.id IN ({','.join('?' * len(ids))})" if ids else "0")
        params.extend(int(i) for i in ids)

    if triage:
        # Was noch niemand zugeordnet hat: ohne Kategorie oder im Auffangbecken. Wer
        # „Sonstiges“ oder „Sonstige Einnahmen“ selbst wählt, hat zugeordnet (category_locked).
        where.append(
            "t.is_transfer = 0 AND (t.category_id IS NULL "
            "OR (c.builtin_key IN ('sonstiges', 'sonstige_einnahmen') AND t.category_locked = 0))"
        )

    predicate = " AND ".join(where)
    total = db.scalar(
        "SELECT COUNT(*) FROM transactions AS t "
        "JOIN accounts AS a ON a.id = t.account_id "
        "LEFT JOIN categories AS c ON c.id = t.category_id "
        f"WHERE {predicate}",
        tuple(params),
    )
    rows = db.query(
        """
        SELECT
            t.id,
            t.account_id,
            t.note,
            t.source,
            t.tax_kind,
            t.warranty_until,
            (SELECT COUNT(*) FROM receipts AS r WHERE r.tx_id = t.id) AS receipt_count,
            t.booking_date,
            t.value_date,
            t.amount_cents,
            t.currency,
            t.counterparty,
            t.purpose,
            a.name AS account_name,
            t.category_id,
            t.category_locked,
            c.name AS category_name
        FROM transactions AS t
        JOIN accounts AS a ON a.id = t.account_id
        LEFT JOIN categories AS c ON c.id = t.category_id
        WHERE
        """
        + predicate
        # Beim Zuordnen die größten Beträge zuerst: Sie verändern die Auswertung am meisten.
        + (" ORDER BY ABS(t.amount_cents) DESC, t.id DESC LIMIT ? OFFSET ?" if triage
           else " ORDER BY t.booking_date DESC, t.id DESC LIMIT ? OFFSET ?"),
        (*params, page_size, page_offset),
    )

    items = [
        {
            "id": int(row["id"]),
            "account_id": int(row["account_id"]),
            "booking_date": row["booking_date"],
            "value_date": row["value_date"],
            "amount_cents": int(row["amount_cents"]),
            "currency": row.get("currency") or "EUR",
            "counterparty": _text(row.get("counterparty"), MAX_COUNTERPARTY_LENGTH),
            "purpose": _text(row.get("purpose"), MAX_PURPOSE_LENGTH),
            "note": _text(row.get("note"), 300),
            "account_name": _text(row.get("account_name"), 80),
            "manual": row.get("source") == "manual",
            "tax_kind": row.get("tax_kind"),
            "warranty_until": row.get("warranty_until"),
            "receipt_count": int(row.get("receipt_count") or 0),
            # Von Hand zugeordnet: Kassensturz ändert die Kategorie dann nicht mehr von selbst.
            "category_locked": bool(row.get("category_locked")),
            "category": (
                {
                    "id": int(row["category_id"]),
                    "name": _text(row.get("category_name"), 80),
                }
                if row.get("category_id") is not None
                else None
            ),
        }
        for row in rows
    ]

    return {
        "items": items,
        "total": int(total or 0),
        "limit": page_size,
        "offset": page_offset,
    }


def triage(db: Database, limit: int | None = None) -> dict:
    """Buchungen, die noch keiner richtigen Kategorie zugeordnet sind."""
    page = list_transactions(db, limit=limit, triage=True)
    spent = db.scalar(
        "SELECT COALESCE(SUM(-t.amount_cents), 0) FROM transactions AS t "
        "JOIN accounts AS a ON a.id = t.account_id LEFT JOIN categories AS c ON c.id = t.category_id "
        "WHERE a.archived = 0 AND t.is_transfer = 0 AND t.amount_cents < 0 "
        "AND (t.category_id IS NULL OR (c.builtin_key = 'sonstiges' AND t.category_locked = 0))"
    )
    # Vorschlag je Buchung, wenn der Bestand einen klaren Hinweis hergibt.
    from . import categorize

    hints = categorize.suggestions(db, [
        {"id": i["id"], "counterparty": i["counterparty"], "purpose": i["purpose"], "amount_cents": i["amount_cents"]}
        for i in page["items"]
    ])
    names = {r["id"]: r["name"] for r in db.query("SELECT id, name FROM categories")} if hints else {}
    for item in page["items"]:
        hint = hints.get(item["id"])
        item["suggestion"] = {"id": hint, "name": names[hint]} if hint in names else None
    return {"items": page["items"], "total": page["total"], "expense_cents": int(spent or 0)}


NEWS_KEY = "mobile_news_seen"
NEWS_TOP = 3


def _news_marks(db: Database) -> dict:
    marks = db.get_setting(NEWS_KEY)
    return marks if isinstance(marks, dict) else {}


def news(db: Database, device_id: str) -> dict:
    """Was seit dem letzten „Gelesen" dieses Geräts dazugekommen ist.

    Gemerkt wird je Gerät die höchste gesehene Buchungs-ID. Beim ersten Aufruf
    gilt der aktuelle Stand als gelesen, damit nicht der ganze Bestand als neu erscheint.
    """
    newest = int(db.scalar("SELECT COALESCE(MAX(id), 0) FROM transactions") or 0)
    marks = _news_marks(db)
    seen = marks.get(device_id)
    if not isinstance(seen, int) or seen > newest:
        marks[device_id] = newest
        db.set_setting(NEWS_KEY, marks)
        seen = newest
    rows = db.query(
        "SELECT t.amount_cents, t.counterparty, t.purpose, t.booking_date, a.name AS account_name "
        "FROM transactions AS t JOIN accounts AS a ON a.id = t.account_id "
        "WHERE t.id > ? AND a.archived = 0 AND t.is_transfer = 0 ORDER BY ABS(t.amount_cents) DESC, t.id DESC",
        (seen,),
    )
    return {
        "count": len(rows),
        "income_cents": sum(r["amount_cents"] for r in rows if r["amount_cents"] > 0),
        "expense_cents": -sum(r["amount_cents"] for r in rows if r["amount_cents"] < 0),
        "largest": [
            {"label": _text(r["counterparty"] or r["purpose"], MAX_COUNTERPARTY_LENGTH) or "Buchung",
             "amount_cents": int(r["amount_cents"]), "booking_date": r["booking_date"],
             "account_name": _text(r["account_name"], 80)}
            for r in rows[:NEWS_TOP]
        ],
    }


def mark_news_seen(db: Database, device_id: str, known_devices: set[str] | None = None) -> None:
    marks = _news_marks(db)
    if known_devices is not None:
        marks = {key: value for key, value in marks.items() if key in known_devices}
    marks[device_id] = int(db.scalar("SELECT COALESCE(MAX(id), 0) FROM transactions") or 0)
    db.set_setting(NEWS_KEY, marks)


def papers_overview(db: Database, year: int | None = None) -> dict:
    """Steuerübersicht und Garantien ohne die einzelnen Buchungen der Steuerliste."""
    from . import papers

    tax = papers.tax_year(db, year if year and 1990 <= year <= 2200 else papers.default_year(db))

    def warranty(row: dict) -> dict:
        return {"id": int(row["id"]), "label": _text(row["label"], MAX_COUNTERPARTY_LENGTH),
                "amount_cents": int(row["amount_cents"]), "booking_date": row["booking_date"],
                "warranty_until": row["warranty_until"], "days_left": int(row["days_left"]),
                "receipt_count": int(row["receipt_count"] or 0)}

    found = papers.warranties(db)
    return {
        "tax": {
            "year": tax["year"], "years": tax["years"], "count": tax["count"], "total_cents": tax["total_cents"],
            "missing_receipts": tax["missing_receipts"],
            "groups": [{"kind": g["kind"], "label": g["label"], "count": g["count"], "total_cents": g["total_cents"],
                        "missing_receipts": g["missing_receipts"]} for g in tax["groups"]],
        },
        "warranties": {"running": [warranty(r) for r in found["running"]],
                       "expired": [warranty(r) for r in found["expired"]]},
    }
