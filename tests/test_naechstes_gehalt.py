"""„Frei verfügbar“ endet vor dem nächsten Hauptgehalt, auch wenn erwarteter Tag und Bankarbeitstag auseinanderliegen.
Nur erfundene Daten."""
from datetime import date

import pytest
from kassensturz.db import now_iso

from kassensturz import analytics, contracts, periods, salary_rules

PAY = 250000
RENT = -80000
PAYER = "Erfundene Verwaltung"


def _setup(db, day, paid=True):
    account = db.insert("accounts", {"name": "Testgiro", "kind": "giro", "in_forecast": 1, "created": now_iso()})
    if day:
        salary_rules.create_rule(db, {"name": "Gehalt", "payer": PAYER, "is_primary": True, "expected_day": day})
    salary = db.scalar("SELECT id FROM categories WHERE builtin_key = 'gehalt'")
    days = ["2026-07-31", "2026-08-31", "2026-09-30", "2026-10-30", "2026-11-30"] + (["2026-12-30"] if paid else [])
    for on in days:
        db.insert("transactions", {"account_id": account, "booking_date": on, "amount_cents": PAY, "created": on,
                                   "is_transfer": 0, "counterparty": PAYER, "purpose": "Lohn", "category_id": salary})
    contracts.detect(db)
    _contract(db, account, "manual:miete", "expense", RENT, date(2027, 1, 4))
    return account


def _contract(db, account, key, kind, cents, due):
    db.insert("contracts", {
        "key": key, "name": key, "counterparty": key, "kind": kind, "interval": "monatlich", "amount_cents": cents,
        "next_due": due.isoformat(), "account_id": account, "status": "confirmed", "active": 1, "manual": 1,
        "count": 0, "updated": now_iso()})


@pytest.mark.parametrize("day, end", [(None, "2027-01-28"), (28, "2027-01-27"), (29, "2027-01-28"),
                                      (30, "2027-01-28"), (31, "2027-01-28")])
def test_the_next_salary_does_not_count_after_payday(db, freeze, day, end):
    """Gehalt am 30.12. gebucht, das nächste kommt am Freitag, 29.01.: Es gehört nicht mehr in den Zeitraum."""
    freeze(date(2026, 12, 30))
    _setup(db, day)
    fc = analytics.forecast(db)
    assert (fc["period_end"], fc["fixed_in_cents"], fc["fixed_out_cents"]) == (end, 0, RENT)
    assert fc["free_cents"] == fc["balance_now"] + RENT


@pytest.mark.parametrize("day, end", [(28, "2027-01-27"), (29, "2027-01-28"), (30, "2027-01-28")])
def test_an_open_salary_counts_once(db, freeze, day, end):
    """Am Zahltag, bevor das Gehalt gebucht ist: Es zählt einmal, das Januar-Gehalt nicht."""
    freeze(date(2026, 12, 30))
    _setup(db, day, paid=False)
    fc = analytics.forecast(db)
    assert (fc["period_end"], fc["fixed_in_cents"]) == (end, PAY)
    assert fc["free_cents"] == fc["balance_now"] + PAY + RENT


def test_the_period_never_ends_before_today(db, freeze):
    """Gehalt am 29.01. fällig und noch offen, erwarteter Tag 31.: Der Zeitraum endet heute."""
    freeze(date(2027, 1, 29))
    _setup(db, 31)
    fc = analytics.forecast(db)
    assert (fc["period_end"], fc["days_left"], fc["fixed_in_cents"]) == ("2027-01-29", 1, 0)


def test_the_budget_period_stays_as_it_is(db, freeze):
    freeze(date(2026, 12, 30))
    _setup(db, 30)
    assert periods.bounds(db, "2027-01") == (date(2026, 12, 30), date(2027, 1, 29))


def test_a_salary_far_from_the_expected_day_stays_income(db, freeze):
    """Erwarteter Tag 10, der Vertrag kommt am 29.: Der Termin beginnt keine neue Periode und zählt weiter mit."""
    freeze(date(2027, 1, 12))
    _setup(db, 10)
    fc = analytics.forecast(db)
    assert (fc["period_end"], fc["fixed_in_cents"]) == ("2027-02-09", PAY)


def test_the_rule_decides_which_income_is_the_salary(db, freeze):
    """Ein größerer zweiter Eingang ist nicht das Hauptgehalt, wenn die Regel auf ein anderes zeigt."""
    freeze(date(2026, 12, 30))
    account = _setup(db, 30)
    _contract(db, account, "manual:zweiter", "income", 2 * PAY, date(2027, 1, 15))
    fc = analytics.forecast(db)
    assert (fc["period_end"], fc["fixed_in_cents"]) == ("2027-01-28", 2 * PAY)


def test_a_salary_moved_forward_ends_the_period(db, freeze):
    """Das nächste Gehalt von Hand auf den 27.01. vorgezogen: Der Zeitraum endet am 26."""
    freeze(date(2026, 12, 30))
    _setup(db, 30)
    key = db.scalar("SELECT key FROM contracts WHERE kind = 'income'")
    db.insert("planned_changes", {"contract_key": key, "due": "2027-01-29", "moved_to": "2027-01-27",
                                  "updated": now_iso()})
    fc = analytics.forecast(db)
    assert (fc["period_end"], fc["fixed_in_cents"]) == ("2027-01-26", 0)
