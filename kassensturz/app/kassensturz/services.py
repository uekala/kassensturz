"""Neuberechnung nach Änderungen, HA-Abgleich, täglicher Abruf."""
from __future__ import annotations

import logging
import threading
import time
from datetime import date, datetime, timedelta

from . import (
    allowance,
    analytics,
    anomalies,
    audit,
    backup,
    budget_strategy,
    card_bills,
    charging,
    contracts,
    dispo,
    expected,
    fints_sync,
    freshness,
    ha,
    health,
    holdings,
    household,
    inbox,
    landeswaehrung,
    ledger,
    marktwert,
    mitteilungen,
    openbanking,
    options,
    papers,
    periods,
    planned,
    projects,
    savings,
    secrets_store,
    sicherung,
    sparrate,
    vorab,
    wertverlust,
    wuensche,
)
from .db import Database, get_db
from .util import euro

log = logging.getLogger("kassensturz.services")


def build_summary(db: Database) -> dict:
    # Fälliges Taschengeld zuerst, über die ganze Datenbank: Die Sicht einer Person kann nicht schreiben.
    allowance.apply(getattr(db, "parent", db))
    start = sparrate.starting_values(getattr(db, "parent", db))
    sparrate.apply(getattr(db, "parent", db), start=start)
    holdings.apply_savings(getattr(db, "parent", db), start=start)
    wertverlust.apply(getattr(db, "parent", db))
    cons = contracts.list_contracts(db)
    fc = analytics.forecast(db)
    today = date.today()
    month = analytics.month_stats(db, periods.month_of(db, today))
    running = [c for c in cons if c["status"] != "ignored" and contracts.is_running(c, today)]
    accounts = ledger.accounts_with_balance(db)
    shared = db.part("shared")
    budget_rows = analytics.budgets(shared)
    income = analytics.period_income(shared)
    return {
        "forecast": fc,
        "accounts": accounts,
        "freshness": freshness.summary(db, accounts, today),
        "worth": net_worth(accounts),
        "goals": savings.list_goals(db, today),
        # Budgets des Haushalts zählen die gemeinsamen Konten; eigene Budgets stehen bei der Person.
        "budgets": budget_rows,
        "budget_total": analytics.budget_total(budget_rows),
        "income_period": income,
        "budget_plan": analytics.budget_plan(budget_rows, income),
        "month": month,
        "fixed_monthly_cents": analytics.fixed_costs_monthly(running),
        "contract_count": sum(1 for c in running if c["kind"] == "expense"),
        "next_payment": next((u for u in fc["upcoming"] if u["amount_cents"] < 0), None),
        "contracts": cons,
    }


def net_worth(accounts: list[dict], *, include_excluded: bool = False) -> dict:
    """Vermögen aus den Konten mit bekanntem Stand, aufgeteilt wie auf der Kontenseite."""
    groups = {g: 0 for g in ledger.WORTH_GROUPS}
    loans = 0
    for a in accounts:
        if not ledger.included_in_worth(a, include_excluded=include_excluded) or a["group"] not in groups:
            continue
        groups[a["group"]] += a["balance_now"]
        loans += a["group"] == "kredite"
    return {"total_cents": sum(groups.values()), "groups": groups, "loan_count": loans}


# Eine Kreditkarte gilt als in Raten abbezahlt, wenn ihr Minus deutlich größer ist als alles, was in den
# letzten sechs Wochen mit ihr bezahlt wurde: Dann stammt die Schuld aus früheren Abrechnungen.
CARD_DEBT_MIN_CENTS = 50_000
CARD_DEBT_WINDOW_DAYS = 45
CARD_DEBT_FACTOR = 1.5
HINT_OFF_PREFIX = "hint_off:"


def hint_dismissed(db: Database, key: str) -> bool:
    return bool(db.get_setting(HINT_OFF_PREFIX + key, False))


def dismiss_hint(db: Database, key: str) -> bool:
    """Blendet einen Hinweis aus, der sich so entscheiden lässt („So lassen“)."""
    if not isinstance(key, str) or not key.startswith("card-debt:") or not key[10:].isdigit():
        return False
    db.set_setting(HINT_OFF_PREFIX + key, True)
    return True


def card_debt_hints(db: Database, summary: dict, today: date | None = None) -> list[dict]:
    """Eine Kreditkarte, die in Raten abbezahlt wird, macht „frei verfügbar“ unbrauchbar.

    In der Rechnung steht ihr ganzes Minus, als wäre es bis zum Gehalt fällig. Stimmt das nicht, gehört die
    Karte aus Kontostand und Prognose heraus; ihre Monatsrate zählt dann als feste Abbuchung."""
    today = today or date.today()
    out = []
    for a in summary["accounts"]:
        if a["kind"] != "kreditkarte" or not a["in_forecast"] or not a["balance_known"]:
            continue
        debt = -a["balance_now"]
        if debt < CARD_DEBT_MIN_CENTS:
            continue
        key = f"card-debt:{a['id']}"
        if hint_dismissed(db, key):
            continue
        charged = -int(db.scalar(
            "SELECT COALESCE(SUM(amount_cents), 0) FROM transactions WHERE account_id = ? AND amount_cents < 0 "
            "AND is_transfer = 0 AND booking_date >= ?",
            (a["id"], (today - timedelta(days=CARD_DEBT_WINDOW_DAYS)).isoformat())) or 0)
        if debt <= charged * CARD_DEBT_FACTOR:
            continue
        out.append({"key": key, "level": "info", "card_debt": a["id"],
                    "title": f"{a['name']} zählt ganz gegen „frei verfügbar“",
                    "text": f"Die Karte steht mit {euro(a['balance_now'])} in der Rechnung, als wäre alles bis zum "
                            "nächsten Gehalt fällig. Zahlst du sie in Raten ab, nimm sie aus Kontostand und Prognose: "
                            "Dann zählt nur deine Rate."})
    return out


# Tage vor Ablauf einer Bankfreigabe, an denen erinnert wird.
EB_NOTICE_DAYS = (14, 7, 2)


def alerts(db: Database, summary: dict) -> list[dict]:
    """Hinweise für die Übersicht (und Grundlage der Benachrichtigungen)."""
    out = health.alerts(db)
    opts = options.load()
    fc = summary["forecast"]
    threshold = int(opts.get("warn_threshold") or 0) * 100
    today = date.today()
    # Zuerst, worauf alles Weitere beruht: ob die Zahlen überhaupt aktuell sind.
    out += freshness.alerts(db, summary.get("freshness") or freshness.summary(db, summary["accounts"], today), today)
    cards = card_debt_hints(db, summary, today)
    out += cards
    out += dispo.alerts(db, summary, today)
    if fc["accounts"] and fc["low_point"]["cents"] < threshold:
        d = date.fromisoformat(fc["low_point"]["date"])
        text = f"Die Prognose fällt am {d.strftime('%d.%m.')} auf {euro(fc['low_point']['cents'])}."
        level = "critical"
        # Eine Kreditkarte in Raten zählt mit ihrem ganzen Minus mit (Hinweis oben). Sagen, wie viel davon sie
        # ausmacht; liegt es nur an ihr, ist das keine kritische Warnung, sondern dieselbe Frage wie oben.
        by_id = {a["id"]: a for a in summary["accounts"]}
        card_debt = sum(-int(by_id[h["card_debt"]]["balance_now"]) for h in cards if h["card_debt"] in by_id)
        if card_debt:
            without = fc["low_point"]["cents"] + card_debt
            names = ", ".join(by_id[h["card_debt"]]["name"] for h in cards if h["card_debt"] in by_id)
            text += (f" Davon kommen {euro(-card_debt)} von {names}, die ganz mitzählt; ohne sie wären es "
                     f"{euro(without)}.")
            if without >= threshold:
                level = "warning"
        out.append({"key": f"low:{today.isocalendar()[0]}-{today.isocalendar()[1]}", "level": level,
                    "title": "Kontostand wird knapp", "text": text})
    for a in db.query("SELECT id, name FROM accounts WHERE archived = 0"):
        drift = ledger.balance_drift(db, a["id"], today)
        if drift:
            since = date.fromisoformat(drift["since"]).strftime("%d.%m.")
            what = ("Die Bank zeigt {} mehr, als die abgerufenen Buchungen erklären" if drift["cents"] > 0
                    else "Die Bank zeigt {} weniger, als die abgerufenen Buchungen erklären").format(euro(abs(drift["cents"])))
            out.append({"key": f"drift:{a['id']}:{drift['cents']}", "level": "warning", "drift": a["id"],
                        "title": f"Kontostand {a['name']} passt nicht",
                        "text": f"{what} (seit {since}). Vermutlich fehlt eine Buchung oder ist doppelt."})
    for a in db.query("SELECT id, name, kind, matures_on FROM accounts WHERE archived = 0 AND matures_on IS NOT NULL"):
        if a["kind"] not in ledger.MATURING_KINDS:
            continue
        try:
            due = date.fromisoformat(a["matures_on"])
        except ValueError:
            continue
        left = (due - today).days
        if 0 <= left <= 30:
            what = "Festgeld wird fällig" if a["kind"] == "festgeld" else "Kredit läuft aus"
            when = "heute" if left == 0 else "morgen" if left == 1 else f"in {left} Tagen"
            out.append({"key": f"maturity:{a['id']}:{a['matures_on']}", "level": "warning",
                        "title": f"{what}: {a['name']}", "text": f"Am {due.strftime('%d.%m.%Y')}, {when}."})
    for w in papers.warranties(db, today)["running"]:
        if w["days_left"] <= papers.WARRANTY_NOTICE_DAYS:
            end = date.fromisoformat(w["warranty_until"]).strftime("%d.%m.%Y")
            when = "heute" if w["days_left"] == 0 else "morgen" if w["days_left"] == 1 else f"in {w['days_left']} Tagen"
            hint = "" if w["receipt_count"] else " Ein Beleg ist noch nicht hinterlegt."
            out.append({"key": f"warranty:{w['id']}:{w['warranty_until']}", "level": "warning",
                        "title": f"Garantie läuft ab: {w['label']}",
                        "text": f"Am {end}, {when}. Wenn etwas nicht stimmt, jetzt noch reklamieren.{hint}"})
    for c in summary["contracts"]:
        if c["status"] == "ignored":
            continue
        ch = c.get("price_change_cents")
        recent = c.get("last_date") and (today - date.fromisoformat(c["last_date"])).days <= 40
        if ch and recent and c["kind"] == "expense" and ch < 0:
            out.append({"key": f"price:{c['key']}:{c['amount_cents']}", "level": "warning", "contract": c["key"],
                        "title": f"{c['name']} wird teurer",
                        "text": f"Zuletzt {euro(-c['amount_cents'])} statt {euro(-c['prev_amount_cents'])} – "
                                f"{euro(-ch * round(12 * contracts.monthly_factor(c['interval'])))} mehr im Jahr."})
        dl = c.get("days_to_deadline")
        if (dl is not None and c["kind"] == "expense" and contracts.is_running(c, today)
                and c["status"] != "cancelled"):
            # Jede Stufe wird genau einmal pro Vertrag und Frist gemeldet.
            # Der vorhandene notices-Speicher verhindert Wiederholungen bei jedem Refresh.
            if dl < 0:
                stage, level = "overdue", "critical"
                message = f"Die Kündigungsfrist endete am {date.fromisoformat(c['deadline']).strftime('%d.%m.%Y')}. Bitte Vertragsstatus prüfen."
            else:
                offsets = options.cancellation_reminder_days()
                threshold = next((value for value in offsets if dl <= value), None)
                if threshold is None:
                    stage = None
                else:
                    stage = f"{threshold}d"
                    level = "critical" if threshold == min(offsets) else "warning"
                    timing = "Noch" if threshold == max(offsets) else "Nur noch"
                    message = f"{timing} {dl} Tage. Spätestens kündigen bis {date.fromisoformat(c['deadline']).strftime('%d.%m.%Y')}."
            if stage:
                out.append({"key": f"deadline:{stage}:{c['key']}:{c['deadline']}", "level": level,
                            "contract": c["key"], "title": f"Kündigungsfrist {c['name']}", "text": message})
    # An Kündigungsereignisse erinnern, die nicht ausdrücklich als versendet bestätigt wurden.
    # Der feste Ereignisschlüssel verhindert Wiederholungen im regulären Aktualisierungstakt.
    pending_events = db.query(
        "SELECT e.id, e.contract_key, e.status, e.prepared_at, c.name "
        "FROM cancellation_events e JOIN contracts c ON c.key = e.contract_key "
        "WHERE e.status IN ('prepared', 'handed_off') AND c.status NOT IN ('cancelled', 'ignored')"
    )
    now = datetime.now()
    for event in pending_events:
        try:
            prepared_at = datetime.fromisoformat(event["prepared_at"])
        except (TypeError, ValueError):
            continue
        age = now - prepared_at
        if age < timedelta(hours=24):
            continue
        age_days = max(1, age.days)
        action = "an die Mail-App übergeben" if event["status"] == "handed_off" else "vorbereitet"
        out.append({
            "key": f"cancellation-pending:{event['id']}",
            "level": "warning",
            "contract": event["contract_key"],
            "title": f"Kündigung noch nicht bestätigt: {event['name']}",
            "text": f"Vor {age_days} Tagen {action}. Bitte prüfen, ob die Kündigung tatsächlich versendet wurde.",
        })
    # Budgets laufen im Auswertungsmonat. Mit dem Kalendermonat bliebe im neuen Gehaltsmonat die Meldung bis zum
    # Ersten aus und käme danach doppelt. bremse.notices baut dieselben Schlüssel.
    month = periods.month_of(db, today)
    plan = summary.get("budget_plan")
    if plan and plan["over_cents"] > 0:
        # Schlüssel mit Monat und Betrag: Ändern sich die Budgets, kommt der Hinweis neu.
        out.append({"key": f"budget-plan:{month}:{plan['planned_cents']}:{plan['income_cents']}",
                    "level": "warning", "title": "Budgets höher als das Einkommen",
                    "text": analytics.budget_plan_text(plan)})
    for b in summary["budgets"]:
        if b["state"] == "over":
            out.append({"key": f"budget:{b['category_id']}:{month}", "level": "warning", "title": f"Budget {b['name']} überschritten",
                        "text": f"{euro(b['spent_cents'])} von {euro(b['budget_cents'])} ausgegeben."})
    for person, rows in household.all_own_budgets(db, today):
        for b in rows:
            if b["state"] == "over":
                out.append({"key": f"own-budget:{person['id']}:{b['category_id']}:{month}", "level": "warning",
                            "owner_person_id": person["id"], "title": f"Eigenes Budget {b['name']} überschritten",
                            "text": f"{person['name']}: {euro(b['spent_cents'])} von {euro(b['budget_cents'])} ausgegeben."})
    for s in openbanking.list_sessions(db):
        if s["status"] == "expired" or (s["days_left"] is not None and s["days_left"] < 0):
            out.append({"key": f"eb-expired:{s['id']}:{s['valid_until']}", "level": "warning", "eb": s["id"],
                        "title": f"Freigabe für {s['aspsp_name']} abgelaufen",
                        "text": "Neue Umsätze kommen erst wieder, wenn du die Freigabe erneuerst."})
        elif s["days_left"] is not None and s["days_left"] <= EB_NOTICE_DAYS[0]:
            # Drei Stufen, damit die Mitteilung nicht nur einmal zwei Wochen vorher kommt.
            stage = min(d for d in EB_NOTICE_DAYS if s["days_left"] <= d)
            days = max(0, s["days_left"])
            left = "Heute ist der letzte Tag." if days == 0 else "Noch 1 Tag." if days == 1 else f"Noch {days} Tage."
            out.append({"key": f"eb-expiring:{s['id']}:{s['valid_until']}:{stage}", "level": "warning", "eb": s["id"],
                        "title": f"Freigabe für {s['aspsp_name']} läuft ab",
                        "text": f"{left} Danach kommen keine neuen Umsätze mehr. Erneuern dauert eine Minute "
                                "in der Kassensturz-Weboberfläche unter Konten."})
    out += anomalies.alerts(db, today)
    out += expected.alerts(db, today)
    out += planned.alerts(db, today)
    out += card_bills.alerts(db, today)
    pending = db.scalar("SELECT COUNT(*) FROM inbox")
    if pending:
        out.append({"key": f"inbox:{pending}", "level": "info", "inbox": True,
                    "title": "Dateien im Eingangsordner warten",
                    "text": f"{pending} {'Datei braucht' if pending == 1 else 'Dateien brauchen'} eine Zuordnung zu einem Konto."})
    for a in summary["accounts"]:
        if a["in_forecast"] and not a["balance_known"] and a["tx_count"]:
            out.append({"key": f"balance:{a['id']}", "level": "info", "title": f"Kontostand für {a['name']} fehlt",
                        "text": "Trag den aktuellen Stand einmal ein, damit Prognose und Summe stimmen.", "account": a["id"]})
    return out


# Quellen, die ohne dein Zutun Buchungen liefern. Was du selbst importierst oder anlegst,
# kennst du schon und wird nicht gemeldet.
AUTO_SOURCES = ("fints", "openbanking", "ordner")
TX_NOTICE_KEY = "notified_tx_id"
TX_NOTICE_LIST = 5
TX_NOTICE_MAX_LISTED = 20


def _tx_label(row: dict) -> str:
    text = (row.get("counterparty") or row.get("booking_text") or row.get("purpose") or "Buchung").strip()
    text = " ".join(text.split())
    return text if len(text) <= 40 else text[:39] + "…"


def new_auto_transactions(db: Database) -> list[dict]:
    """Neue Buchungen aus dem automatischen Abruf seit dem letzten Aufruf, neueste zuerst.

    Merkt sich die höchste gesehene Buchungs-ID. Beim ersten Lauf wird nur der Stand
    festgehalten, damit ein Update nicht den ganzen Bestand als neu meldet."""
    max_id = int(db.scalar("SELECT COALESCE(MAX(id), 0) FROM transactions") or 0)
    seen = db.get_setting(TX_NOTICE_KEY)
    if seen is None:
        db.set_setting(TX_NOTICE_KEY, max_id)
        return []
    seen = int(seen)
    if max_id <= seen:
        if max_id < seen:  # Buchungen gelöscht: Stand zurücksetzen
            db.set_setting(TX_NOTICE_KEY, max_id)
        return []
    marks = ",".join("?" for _ in AUTO_SOURCES)
    rows = db.query(
        f"""SELECT t.id, t.booking_date, t.amount_cents, t.counterparty, t.booking_text, t.purpose, t.is_transfer,
                   a.name AS account, a.owner_person_id, c.builtin_key AS category_key
            FROM transactions t JOIN accounts a ON a.id = t.account_id
            LEFT JOIN categories c ON c.id = t.category_id
            WHERE t.id > ? AND t.source IN ({marks})
            ORDER BY t.booking_date DESC, t.id DESC""",
        (seen, *AUTO_SOURCES),
    )
    db.set_setting(TX_NOTICE_KEY, max_id)
    return rows


def transactions_notice(rows: list[dict]) -> dict | None:
    """Text der Mitteilung zu neuen Buchungen."""
    if not rows:
        return None
    count = len(rows)
    title = "Kassensturz: neue Buchung" if count == 1 else f"Kassensturz: {count} neue Buchungen"
    if count > TX_NOTICE_MAX_LISTED:
        accounts = sorted({r["account"] for r in rows})
        message = f"{count} Buchungen auf {', '.join(accounts)} abgerufen."
    else:
        lines = [f"{'+' if r['amount_cents'] > 0 else ''}{euro(r['amount_cents'])} {_tx_label(r)} ({r['account']})" for r in rows[:TX_NOTICE_LIST]]
        if count > TX_NOTICE_LIST:
            rest = count - TX_NOTICE_LIST
            lines.append(f"und {rest} {'weitere' if rest > 1 else 'weitere Buchung'}")
        message = "\n".join(lines)
    return {"key": f"tx:{max(r['id'] for r in rows)}", "title": title, "message": message, "count": count}


def new_transactions_notice(db: Database) -> dict | None:
    return transactions_notice(new_auto_transactions(db))


SALARY_MIN_CENTS = 20000
BUDGET_LEVELS = (100, 80)
EVENT_MAX_PER_KIND = 10


def transaction_events(rows: list[dict], large_cents: int) -> list[tuple[str, dict]]:
    """Ereignisse aus neuen Buchungen: Sammelmeldung, Gehalt, große Abbuchungen."""
    if not rows:
        return []
    out = [("neue_buchungen", {"anzahl": len(rows), "konten": sorted({r["account"] for r in rows}),
                               "summe": round(sum(r["amount_cents"] for r in rows) / 100, 2)})]
    salaries = [r for r in rows if r["category_key"] == "gehalt" and r["amount_cents"] >= SALARY_MIN_CENTS]
    for r in salaries[:EVENT_MAX_PER_KIND]:
        out.append(("gehalt_eingegangen", {"betrag": round(r["amount_cents"] / 100, 2), "konto": r["account"],
                                           "von": _tx_label(r), "datum": r["booking_date"]}))
    if large_cents > 0:
        large = [r for r in rows if r["amount_cents"] <= -large_cents and not r["is_transfer"]]
        for r in large[:EVENT_MAX_PER_KIND]:
            out.append(("grosse_abbuchung", {"betrag": round(-r["amount_cents"] / 100, 2), "konto": r["account"],
                                             "an": _tx_label(r), "datum": r["booking_date"]}))
    return out


def budget_events(summary: dict, today: date | None = None,
                  own: list[tuple[dict, list[dict]]] = ()) -> list[tuple[str, str, dict]]:
    """Je Budget und Monat höchstens zwei Ereignisse: bei 80 % und bei 100 %.

    ``own`` sind die eigenen Budgets je Person; ihre Ereignisse tragen zusätzlich die Person."""
    # Im Gehaltsmonat trägt der Schlüssel dessen Namen, sonst käme dieselbe Meldung am Monatswechsel noch einmal.
    month = (summary.get("month") or {}).get("month") if today is None else None
    month = month or (today or date.today()).strftime("%Y-%m")
    out = []
    for person, rows in [(None, summary["budgets"]), *own]:
        for b in rows:
            percent = round(b["ratio"] * 100)
            for level in BUDGET_LEVELS:
                if percent < level:
                    continue
                key = f"ev-budget:{month}:{b['category_id']}:{level}" if person is None else \
                    f"ev-budget:{month}:p{person['id']}:{b['category_id']}:{level}"
                data = {"kategorie": b["name"], "schwelle": level, "prozent": percent,
                        "budget": round(b["budget_cents"] / 100, 2), "ausgegeben": round(b["spent_cents"] / 100, 2),
                        "rest": round(b["left_cents"] / 100, 2), "monat": month}
                if person is not None:
                    data.update({"person": person["name"], "person_id": person["id"]})
                out.append((key, "budget_schwelle", data))
    return out


ANOMALY_NAMES = {"double": "doppelt", "debit": "erste_lastschrift", "high": "hoher_betrag"}


def anomaly_event(found: dict) -> dict:
    """Eine Auffälligkeit als Ereignis für Automationen."""
    return {"art": ANOMALY_NAMES[found["kind"]], "empfaenger": _tx_label(found),
            "betrag": round(-found["amount_cents"] / 100, 2), "konto": found["account"], "datum": found["booking_date"],
            "rueckgabe_bis": found.get("return_until")}


def large_transaction_cents(opts: dict) -> int:
    try:
        return max(0, int(opts.get("large_transaction", 500))) * 100
    except (TypeError, ValueError):
        return 50000


REVIEW_DAYS = 7


def month_review_notice(db: Database, today: date | None = None) -> dict | None:
    """Monatsabschluss des Vormonats, in der ersten Woche des neuen Monats.

    Jede Meldung trägt den Monat im Schlüssel und geht deshalb nur einmal raus."""
    today = today or date.today()
    current = periods.month_of(db, today)
    # Die erste Woche zählt ab Monatsbeginn, im Gehaltsmonat also ab dem Gehaltseingang.
    if (today - periods.bounds(db, current)[0]).days >= REVIEW_DAYS:
        return None
    last = date.fromisoformat(current + "-01") - timedelta(days=1)
    review = analytics.month_review(db, last.strftime("%Y-%m"))
    if not review["has_data"]:
        return None
    return {"key": f"review:{review['month']}", "title": f"Kassensturz: Monatsabschluss {review['label']}",
            "message": analytics.review_message(review)}


def week_review_notice(db: Database, summary: dict, now: datetime | None = None) -> dict | None:
    """Wochenrückblick am Sonntag ab 18 Uhr, einmal je Woche (der Schlüssel trägt die Kalenderwoche)."""
    now = now or datetime.now()
    if now.weekday() != 6 or now.hour < analytics.WEEK_NOTICE_HOUR:
        return None
    review = analytics.week_review(db, now.date())
    if not review["spent_cents"] and not review["compared_weeks"]:
        return None
    return {"key": f"week:{review['week']}", "title": "Kassensturz: Deine Woche",
            "message": analytics.week_message(review, summary.get("budgets"))}


def _alert_service(db: Database, alert: dict, default: str | None) -> str | None:
    """Wohin ein Hinweis geht: zu einem eigenen Konto an die Person, der es gehört, sonst an alle."""
    owner = alert.get("owner_person_id")
    if owner is None:
        return default
    own = (db.scalar("SELECT notify_service FROM persons WHERE id = ?", (owner,)) or "").strip()
    return own or default


def refresh(db: Database | None = None, notify: bool = True) -> dict:
    db = db or get_db()
    contracts.detect(db)
    papers.prune(db)  # Belege gelöschter Buchungen und Konten
    expected.prune(db)
    expected.settle(db)  # erwartete Eingänge abhaken, die angekommen sind
    planned.prune(db)
    projects.prune(db)
    audit.prune(db)
    charging.prune(db)
    try:
        if not charging.poll(db):
            charging.match(db)  # neue Abbuchungen zu bekannten Ladevorgängen
    except Exception:
        log.exception("Ladevorgänge aus Ladecockpit nicht gelesen")
    planned.settle(db)  # geplante Ausgaben abhaken, die eindeutig bezahlt sind
    try:
        # Vor der Übersicht: Festbeträge behalten, Rest nach gewählter Strategie neu verteilen.
        budget_strategy.maybe_reapply_on_primary_salary(getattr(db, "parent", db))
    except Exception:
        log.exception("Budgets nach Gehalt nicht neu aufgeteilt")
    if ha.available():
        try:
            marktwert.pull(getattr(db, "parent", db), ha.state(marktwert.ENTITY))
        except Exception:
            log.exception("Marktwert-Schätzung nicht übernommen")
    summary = build_summary(db)
    opts = options.load()
    if opts.get("sensors", True):
        summary["assets"] = marktwert.describe(db)
        summary["all_balances"] = net_worth(summary["accounts"], include_excluded=True)
        ha.push_sensors(summary)
    elif opts.get("sensor_assets") and ha.available():
        assets = marktwert.describe(db)
        if assets:
            ha.push_assets(assets)
    if notify:
        default = opts.get("notify_service")

        def tell(key: str, title: str, text: str, service: str | None = default) -> None:
            ha.notify(db, key, title, text, service, muted=mitteilungen.replaces(db, service, default))

        for a in [*alerts(db, summary), *wuensche.alerts(db, wuensche.EVERYONE)]:
            if a["level"] in ("critical", "warning"):
                tell(a["key"], f"Kassensturz: {a['title']}", a["text"], _alert_service(db, a, default))
        for arrival in expected.arrivals(db):
            tell(arrival["key"], f"Kassensturz: {arrival['title']}", arrival["text"], _alert_service(db, arrival, default))
        # Ein Fehler in einem Rückblick darf Meldungen zu neuen Buchungen und Ereignisse nicht aufhalten.
        try:
            review = month_review_notice(db)
            if review and opts.get("notify_month_review", True):
                tell(review["key"], review["title"], review["message"])
        except Exception:
            log.exception("Monatsabschluss nicht erstellt")
        try:
            week = week_review_notice(db, summary) if opts.get("notify_week_review", True) else None
            if week:
                tell(week["key"], week["title"], week["message"])
        except Exception:
            log.exception("Wochenrückblick nicht erstellt")
        rows = new_auto_transactions(db)
        if opts.get("notify_new_transactions", True):
            # Je Empfänger eine Meldung mit dem, was er sehen darf.
            for service, own_rows in household.notice_targets(db, rows, default).items():
                notice = transactions_notice(own_rows)
                key = notice["key"] + (f":{service}" if service else "")
                tell(key, notice["title"], notice["message"], service or default)
        mitteilungen.collect(db, rows, summary)
        if opts.get("events", True):
            for event, data in transaction_events(rows, large_transaction_cents(opts)):
                ha.fire(event, data)
            # Erst die höhere Schwelle: Wer in einem Schritt über 100 % springt, bekommt beide Ereignisse.
            for key, event, data in budget_events(summary, own=household.all_own_budgets(db)):
                ha.fire_once(db, key, event, data)
            for found in anomalies.find(db):
                ha.fire_once(db, f"ev-{found['key']}", "auffaelligkeit", anomaly_event(found))
    return summary


# --- Entprellte Neuberechnung ------------------------------------------------------
_pending = threading.Event()


def schedule_refresh() -> None:
    _pending.set()


def _refresh_loop() -> None:
    while True:
        _pending.wait()
        time.sleep(1.5)
        _pending.clear()
        try:
            refresh()
        except Exception:
            log.exception("Neuberechnung fehlgeschlagen")


# Wie oft geprüft wird, ob Home Assistant die Sensoren nach einem Neustart verloren hat
SENSOR_PROBE_SECONDS = 60


def sensor_probe(db: Database, opts: dict) -> str | None:
    """Der Sensor, an dem sich zeigt, ob Home Assistant ihn nach einem Neustart vergessen hat; ``None`` ohne Sensoren."""
    if opts.get("sensors", True):
        return ha.SENSOR_PROBE
    # Ohne Sachwerte wird nichts geschrieben; die Nachfrage fände den Sensor nie und liefe jede Minute ins Leere.
    if opts.get("sensor_assets") and marktwert.describe(db):
        return ha.ASSETS_PROBE
    return None


# Zeitpunkt des letzten Durchlaufs; /healthz meldet, wenn der Zeitplan steht.
_last_tick = time.monotonic()


def scheduler_age_seconds() -> float:
    return time.monotonic() - _last_tick


def _scheduler_loop() -> None:
    global _last_tick
    last_slot = None
    last_push = 0.0
    last_probe = 0.0
    backup_retry_at = 0.0
    while True:
        _last_tick = time.monotonic()
        if time.monotonic() >= backup_retry_at:
            try:
                backup.run_if_due(get_db())
            except Exception:
                # Nicht alle 30 Sekunden erneut versuchen und protokollieren.
                backup_retry_at = time.monotonic() + 3600
                log.exception("Sicherungskopie fehlgeschlagen, nächster Versuch in einer Stunde")
        try:
            opts = options.load()
            sicherung.run_if_due(get_db(), opts=opts)
            now = datetime.now()
            slot = due_slot(now, options.sync_slots(opts))
            if slot and slot != last_slot:
                last_slot = slot
                run_daily_sync(slot)
            if holdings.prices_due(get_db()):
                try:
                    holdings.update_prices(get_db())
                    schedule_refresh()
                except Exception:
                    log.exception("Kurse nicht geholt")
            if currencies := landeswaehrung.due(get_db()):
                try:
                    landeswaehrung.refresh(get_db(), currencies)
                except Exception:
                    log.exception("Wechselkurse nicht geholt")
            if vorab.due(get_db()):
                try:
                    vorab.refresh(get_db())
                    schedule_refresh()
                except Exception:
                    log.exception("Jahreskurse für die Vorabpauschale nicht geholt")
            if inbox.folder():
                res = inbox.scan(get_db())
                if res["imported"]:
                    schedule_refresh()
            if time.time() - last_push > 900:
                last_push = time.time()
                schedule_refresh()
            elif time.time() - last_probe > SENSOR_PROBE_SECONDS and (probe := sensor_probe(get_db(), opts)):
                # Nach einem Neustart von Home Assistant fehlen die Sensoren, bis Kassensturz sie wieder schreibt.
                last_probe = time.time()
                if ha.missing(probe):
                    log.info("Sensoren fehlen in Home Assistant, werden neu geschrieben")
                    last_push = time.time()
                    schedule_refresh()
        except Exception:
            log.exception("Zeitplan-Fehler")
        time.sleep(30)


def due_slot(now: datetime, slots: list[str]) -> datetime | None:
    """Der jüngste Abruftermin von heute, der schon vorbei ist."""
    past = [s for s in slots if s <= now.strftime("%H:%M")]
    if not past:
        return None
    hour, minute = (int(part) for part in past[-1].split(":"))
    return now.replace(hour=hour, minute=minute, second=0, microsecond=0)


def _fresh(last_sync: str | None, slot: datetime | None) -> bool:
    """Ob ein Zugang für diesen Termin schon frisch genug ist, etwa nach einem Abruf von Hand kurz davor."""
    if not last_sync:
        return False
    if slot is None or slot.strftime("%H:%M") == options.sync_slots()[0]:
        return last_sync[:10] == date.today().isoformat()
    try:
        last = datetime.fromisoformat(last_sync)
    except ValueError:
        return False
    if last.tzinfo:
        last = last.astimezone().replace(tzinfo=None)
    return last >= slot - timedelta(hours=options.SYNC_HOURS / 2)


# Tag des letzten automatischen FinTS-Abrufs
_fints_day: date | None = None


def run_daily_sync(slot: datetime | None = None) -> None:
    """Der automatische Abruf. Ab dem zweiten Termin des Tages nur Open Banking: Bei FinTS kann jeder Abruf eine
    TAN verlangen, dort bleibt es bei einem Versuch am Tag."""
    global _fints_day
    db = get_db()
    first = slot is None or slot.strftime("%H:%M") == options.sync_slots()[0]
    fints_done, _fints_day = not first and _fints_day == date.today(), date.today()
    for conn in [] if fints_done else db.query("SELECT * FROM connections"):
        if not secrets_store.has_pin(conn["id"]) or fints_sync.login_rejected(db, conn["id"]):
            continue
        last = conn["last_sync"]
        if last and last[:10] == date.today().isoformat():
            continue
        job = fints_sync.start(conn["id"], None, background=True, on_done=schedule_refresh)
        threading.Thread(target=_watch_background_job, args=(job,), daemon=True).start()
    if openbanking.is_configured(db):
        for s in openbanking.list_sessions(db):
            if s["status"] != "active" or _fresh(s["last_sync"], slot):
                continue
            job = openbanking.start_sync(s["id"], background=True, on_done=schedule_refresh, extra=not first)
            threading.Thread(target=_watch_background_job, args=(job,), daemon=True).start()


def _watch_background_job(job) -> None:
    while job.state in ("running", "waiting"):
        time.sleep(5)
    if job.state == "error" and not job.limited:
        db = get_db()
        key, title, text = f"sync:{job.connection_id}:{date.today()}", "Kassensturz: Abruf braucht dich", f"{job.name}: {job.error}"
        service = options.load().get("notify_service")
        ha.notify(db, key, title, text, service, muted=mitteilungen.replaces(db, service, service))
        mitteilungen.sync_failed(db, job.connection_id, key, title, text)


def start_background() -> None:
    global _last_tick
    _last_tick = time.monotonic()
    threading.Thread(target=_refresh_loop, name="refresh", daemon=True).start()
    threading.Thread(target=_scheduler_loop, name="scheduler", daemon=True).start()


def tomorrow() -> date:
    return date.today() + timedelta(days=1)
