"""Auswertungsmonat: Kalendermonat oder Gehaltsmonat.

Wer sein Gehalt zum Monatsende bekommt, lebt im Dezember vom Geld, das am 30. November kam. Im Kalendermonat
steht dieses Gehalt aber im November, und der Dezember zeigt Ausgaben ohne Einnahme. Mit dem Gehaltsmonat beginnt
ein Monat am Tag des Gehaltseingangs und endet am Tag vor dem nächsten. Er heißt nach dem Monat, in dem er
größtenteils liegt: Gehalt am 30. November, also Gehaltsmonat Dezember (30.11. bis 30.12.).

Als Gehaltseingang zählt eine Gutschrift von mindestens 200 € in der Kategorie Gehalt oder aus einem erkannten
monatlichen Eingang dieser Höhe, gebucht zwischen dem 15. des Vormonats und dem 5. des Monats; bei mehreren die,
die dem Monatsende am nächsten liegt. Ist noch keine da (der kommende Monat, die Zeit vor dem ersten Gehalt),
gilt der letzte Bankarbeitstag des Vormonats.

Ohne eigene Wahl rechnet Kassensturz automatisch: Gab es in den letzten zwei Monaten einen Gehaltseingang, gilt der
Gehaltsmonat, sonst der Kalendermonat. So steht mitten im Monat nicht „Einnahmen 0 €“ und ein Fehlbetrag da, nur weil
das Gehalt erst am Monatsende kommt.

Die Einstellung gilt für Auswertung, Budgets, Monatsabschluss und Monatsbericht. Mit einem aktiven
Hauptgehalt endet auch die Prognose am Ende dieses Zeitraums. Jahresrückblick und Durchschnittswerte
rechnen weiter in Kalendermonaten.

Ein aktives Hauptgehalt mit erwartetem Tag bestimmt den Beginn, wenn nicht der Kalendermonat
gewählt ist: die erste passende Buchung von fünf Tagen vor dem Tag bis fünf Tage danach,
sonst der erwartete Tag. Liegt der Tag ab dem 15., zählt er im Vormonat (Gehalt am 28.11.
öffnet den Gehaltsmonat Dezember); frühe Tage (1.–14.) liegen im Monat selbst. Ohne
erwarteten Tag oder ohne Hauptgehalt bleibt die Erkennung oben.
"""
from __future__ import annotations

from datetime import date, timedelta

from .db import Database
from .salary_rules import list_rules, match_rule
from .util import add_months, last_bank_day, month_end

SETTING = "month_basis"
CALENDAR, SALARY, AUTO = "calendar", "salary", "auto"
SALARY_MIN_CENTS = 20000
# Automatisch: So weit zurück muss ein Gehaltseingang liegen, damit der Gehaltsmonat gilt.
AUTO_LOOKBACK_DAYS = 62
# Fenster um das Monatsende, in dem ein Gehaltseingang den Gehaltsmonat beginnt.
WINDOW_BEFORE_DAY = 15
WINDOW_AFTER_DAY = 5
# Tage vor und nach dem erwarteten Zahltag, in denen die Buchung den Zeitraum beginnt.
RULE_WINDOW_DAYS = 5


def choice(db: Database) -> str:
    """Was eingestellt ist: "calendar", "salary" oder "auto" (ohne eigene Wahl)."""
    value = db.get_setting(SETTING)
    return value if value in (CALENDAR, SALARY) else AUTO


def basis(db: Database, today: date | None = None) -> str:
    """Wonach gerade gerechnet wird: "calendar" oder "salary"."""
    value = choice(db)
    if value != AUTO:
        return value
    if _ruling(db):
        return SALARY
    today = today or date.today()
    return SALARY if _salary_days(db, today - timedelta(days=AUTO_LOOKBACK_DAYS), today) else CALENDAR


MIGRATED = "month_basis_auto_migrated"


def migrate_to_auto(db: Database) -> bool:
    """Einmalig beim Update auf „automatisch“: Bis 0.3.130 schickte jedes Speichern der Einstellungen den
    vorausgewählten Kalendermonat mit, ein gespeicherter Kalendermonat war also meist keine bewusste Wahl.
    Ein gewählter Gehaltsmonat bleibt. ``True``, wenn umgestellt wurde."""
    if db.get_setting(MIGRATED):
        return False
    changed = db.get_setting(SETTING) == CALENDAR
    if changed:
        db.set_setting(SETTING, None)
    db.set_setting(MIGRATED, True)
    return changed


def set_basis(db: Database, value: str) -> None:
    if value not in (CALENDAR, SALARY, AUTO):
        raise ValueError("month_basis")
    db.set_setting(SETTING, None if value == AUTO else value)


def _first(month: str) -> date:
    y, m = (int(x) for x in month.split("-"))
    return date(y, m, 1)


def _salary_days(db: Database, lo: date, hi: date) -> list[date]:
    base = getattr(db, "parent", db)
    rows = base.query(
        "SELECT DISTINCT t.booking_date FROM transactions t "
        "LEFT JOIN categories c ON c.id = t.category_id "
        "LEFT JOIN contracts k ON k.key = t.contract_key "
        "WHERE t.amount_cents >= ? AND t.is_transfer = 0 AND t.booking_date BETWEEN ? AND ? "
        "AND (c.builtin_key = 'gehalt' OR (k.kind = 'income' AND k.interval = 'monatlich' AND k.amount_cents >= ?))",
        (SALARY_MIN_CENTS, lo.isoformat(), hi.isoformat(), SALARY_MIN_CENTS))
    return [date.fromisoformat(r["booking_date"][:10]) for r in rows]


def _ruling(db: Database) -> dict | None:
    """Aktives Hauptgehalt mit erwartetem Tag. Im Kalendermonat keine Regel."""
    if choice(db) == CALENDAR:
        return None
    base = getattr(db, "parent", db)
    for rule in list_rules(base):
        primary = rule.get("active") and int(rule.get("is_primary") or 0) == 1
        if primary and rule.get("expected_day"):
            return rule
    return None


def _on_expected(first: date, day: int) -> date:
    """Erwarteter Tag im Monat von ``first``. Fehlt der Tag, gilt der Monatsletzte."""
    return first.replace(day=min(day, month_end(first).day))


def _rule_days(db: Database, rule: dict, lo: date, hi: date) -> list[date]:
    """Tage, an denen match_rule genau diese Regel trifft."""
    base = getattr(db, "parent", db)
    rows = base.query(
        "SELECT account_id, booking_date, amount_cents, counterparty, counterparty_iban, purpose, "
        "is_transfer FROM transactions WHERE amount_cents > 0 AND COALESCE(is_transfer, 0) = 0 "
        "AND substr(booking_date, 1, 10) BETWEEN ? AND ?",
        (lo.isoformat(), hi.isoformat()))
    known = list_rules(base)
    found = []
    for tx in rows:
        hit = match_rule(base, tx, known)
        if hit and hit["id"] == rule["id"]:
            found.append(date.fromisoformat(str(tx["booking_date"])[:10]))
    return found


def _start(db: Database, first: date) -> date:
    """Der erste Tag des Gehaltsmonats, dessen Kalendermonat mit ``first`` beginnt.

    Liegt der erwartete Zahltag ab dem 15. (wie das Gehaltsfenster ohne Regel vom 15. des
    Vormonats bis zum 5.), beginnt der Monat mit diesem Tag im Vormonat: Gehalt am 28.11.
    eröffnet den Gehaltsmonat Dezember. Frühe Zahltage (1.–14.) liegen im Monat selbst.
    """
    rule = _ruling(db)
    if rule:
        day = int(rule["expected_day"])
        # Ab dem 15. liegt der Zahltag im Vormonat – sonst im Monat von ``first``.
        anchor_month = add_months(first, -1) if day >= WINDOW_BEFORE_DAY else first
        anchor = _on_expected(anchor_month, day)
        span = timedelta(days=RULE_WINDOW_DAYS)
        days = _rule_days(db, rule, anchor - span, anchor + span)
        if not days:
            return anchor
        return min(days)
    prev = add_months(first, -1)
    expected = last_bank_day(prev)
    days = _salary_days(db, prev.replace(day=WINDOW_BEFORE_DAY), first.replace(day=WINDOW_AFTER_DAY))
    if not days:
        return expected
    return min(days, key=lambda d: (abs((d - expected).days), d))


def bounds(db: Database, month: str) -> tuple[date, date]:
    """Erster und letzter Tag des Auswertungsmonats ``YYYY-MM``."""
    first = _first(month)
    if basis(db) != SALARY:
        return first, month_end(first)
    return _start(db, first), _start(db, add_months(first, 1)) - timedelta(days=1)


def month_of(db: Database, on: date) -> str:
    """Der Auswertungsmonat, in dem ``on`` liegt, als ``YYYY-MM``."""
    label = on.replace(day=1)
    if basis(db) == SALARY:
        following = add_months(label, 1)
        if on >= _start(db, following):
            label = following
        elif on < _start(db, label):
            label = add_months(label, -1)
    return label.strftime("%Y-%m")


def describe(db: Database, month: str) -> dict:
    """Die Angaben zum Monat für Oberfläche und App: Art und Zeitraum."""
    start, end = bounds(db, month)
    return {"basis": basis(db), "start": start.isoformat(), "end": end.isoformat()}
