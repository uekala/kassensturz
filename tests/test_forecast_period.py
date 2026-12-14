"""Prognose bis zum Ende des Budgetzeitraums. Nur erfundene Daten."""
from datetime import date, timedelta

from kassensturz.db import now_iso

from kassensturz import analytics, ledger, periods, salary_rules


def _book(db, account, day, cents, **extra):
    row = {"account_id": account, "booking_date": day, "amount_cents": cents, "created": day,
           "is_transfer": 0}
    row.update(extra)
    db.insert("transactions", row)


def _giro(db):
    return db.insert("accounts", {"name": "Testgiro", "kind": "giro", "in_forecast": 1,
                                  "created": now_iso()})


def _freeze(monkeypatch, on):
    class Day(date):
        @classmethod
        def today(cls):
            return on

    monkeypatch.setattr(analytics, "date", Day)


def _rule(db, day):
    salary_rules.create_rule(db, {
        "name": "Gehalt", "payer": "Erfundene Verwaltung", "is_primary": True, "expected_day": day})


def _pay(db, account, key, due, cents, kind):
    db.insert("contracts", {
        "key": key, "name": key, "counterparty": key, "kind": kind, "interval": "monatlich",
        "amount_cents": cents, "next_due": due.isoformat(), "account_id": account,
        "status": "confirmed", "active": 1, "manual": 1, "count": 0, "updated": now_iso()})


def _run(db):
    return analytics.forecast(db)


def test_forecast_ends_the_day_before_the_next_salary(db, monkeypatch):
    """Gehalt am 5.: Ende am Tag davor, nicht am Vertrag innerhalb von 40 Tagen."""
    _freeze(monkeypatch, date(2026, 12, 12))
    account = _giro(db)
    periods.set_basis(db, periods.SALARY)
    _rule(db, 5)
    _book(db, account, "2026-12-05", 250000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    _book(db, account, "2027-01-05", 250000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    _pay(db, account, "manual:spaet", date(2027, 1, 10), 285000, "income")
    _pay(db, account, "manual:miete", date(2027, 1, 4), -8000, "expense")
    _pay(db, account, "manual:danach", date(2027, 1, 5), -7000, "expense")
    fc = _run(db)
    assert periods.bounds(db, "2026-12")[1] == date(2027, 1, 4)
    assert (fc["forecast_basis"], fc["forecast_end"], fc["period_end"]) == (
        "hauptgehalt", "2027-01-04", "2027-01-04")
    assert fc["fixed_out_cents"] == -8000
    assert fc["fixed_in_cents"] == 0


def test_forecast_ends_before_an_early_salary_on_the_27th(db, monkeypatch):
    """Erwartet am 1., gebucht am 27.: Prognose endet am 26."""
    _freeze(monkeypatch, date(2026, 12, 15))
    account = _giro(db)
    periods.set_basis(db, periods.SALARY)
    _rule(db, 1)
    _book(db, account, "2026-12-01", 250000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    _book(db, account, "2026-12-27", 250000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    assert periods.bounds(db, "2027-01")[0] == date(2026, 12, 27)
    fc = _run(db)
    assert (fc["forecast_basis"], fc["forecast_end"]) == ("hauptgehalt", "2026-12-26")
    assert fc["period_label"] == "bis zum nächsten Gehalt"


def test_forecast_falls_back_to_the_expected_day(db, monkeypatch):
    """Ohne Buchung im Fenster: Zahltag 28. im Vormonat eröffnet Dezember bis zum 27."""
    on = date(2026, 12, 10)
    _freeze(monkeypatch, on)
    _giro(db)
    periods.set_basis(db, periods.SALARY)
    _rule(db, 28)
    assert periods.month_of(db, on) == "2026-12"
    assert periods.bounds(db, "2026-12") == (date(2026, 11, 28), date(2026, 12, 27))
    fc = _run(db)
    assert (fc["forecast_basis"], fc["forecast_end"]) == ("hauptgehalt", "2026-12-27")


def test_forecast_without_a_rule_keeps_the_old_window(db, monkeypatch):
    """Ohne Hauptgehalt der Vertrag binnen 40 Tagen, sonst das Kalendermonatsende."""
    on = date(2026, 12, 12)
    _freeze(monkeypatch, on)
    account = _giro(db)
    periods.set_basis(db, periods.SALARY)
    fc = _run(db)
    assert (fc["forecast_basis"], fc["forecast_end"]) == ("bisher", "2026-12-31")
    _pay(db, account, "manual:haupt", date(2026, 12, 27), 285000, "income")
    _pay(db, account, "manual:neben", date(2026, 12, 17), 45000, "income")
    fc = _run(db)
    assert (fc["forecast_basis"], fc["forecast_end"], fc["fixed_in_cents"]) == (
        "bisher", "2026-12-26", 45000)
    db.execute("DELETE FROM contracts")
    _pay(db, account, "manual:spaet", on + timedelta(days=41), 285000, "income")
    fc = _run(db)
    assert (fc["forecast_basis"], fc["forecast_end"]) == ("bisher", "2026-12-31")
    db.execute("DELETE FROM contracts")
    periods.set_basis(db, periods.CALENDAR)
    _rule(db, 5)
    _pay(db, account, "manual:haupt", date(2026, 12, 27), 285000, "income")
    fc = _run(db)
    assert (fc["forecast_basis"], fc["forecast_end"]) == ("bisher", "2026-12-26")


def test_forecast_reserves_open_budgets_only_when_asked(client, db, monkeypatch):
    on = date(2026, 12, 15)
    _freeze(monkeypatch, on)
    account = _giro(db)
    ledger.set_balance_anchor(db, account, 100_000, on.isoformat())
    periods.set_basis(db, periods.CALENDAR)
    salary_rules.create_rule(db, {
        "name": "Gehalt", "payer": "Erfundene Verwaltung", "is_primary": True})
    _book(db, account, "2026-12-02", 200_000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    db.execute("UPDATE categories SET budget_cents = 0, budget_bp = NULL")
    db.insert("categories", {"name": "Anteil Test", "kind": "expense", "budget_bp": 1_000})
    fixed = db.insert("categories", {"name": "Fest Test", "kind": "expense", "budget_cents": 8_000})
    over = db.insert("categories", {"name": "Zu viel", "kind": "expense", "budget_cents": 1_000})
    _book(db, account, "2026-12-03", -3_000, category_id=fixed)
    _book(db, account, "2026-12-04", -4_000, category_id=over)
    assert client.get("/api/settings").json()["forecast_reserve_budgets"] is False
    base = _run(db)
    assert base["budgets_reserved_cents"] == 0
    saved = client.put("/api/settings", json={"forecast_reserve_budgets": True})
    assert saved.status_code == 200
    fc = _run(db)
    assert fc["budgets_reserved_cents"] == 25_000
    assert fc["free_cents"] == base["free_cents"] - 25_000
    client.put("/api/settings", json={"forecast_reserve_budgets": False})
    assert client.get("/api/settings").json()["forecast_reserve_budgets"] is False
    assert _run(db)["free_cents"] == base["free_cents"]
