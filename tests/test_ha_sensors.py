"""Sensoren zu Prognose, Einkommen und Prozent-Budgets. Nur erfundene Daten."""
from datetime import date

from kassensturz import analytics, ha, ledger, periods, salary_rules, services

ON = date(2026, 12, 15)
CORE = (
    "kontostand", "frei_verfuegbar", "prognose_monatsende", "tiefster_stand",
    "fixkosten_monat", "ausgaben_monat", "naechste_zahlung", "ruecklage_jahreskosten",
)


def _freeze(monkeypatch, on):
    class Day(date):
        @classmethod
        def today(cls):
            return on

    monkeypatch.setattr(analytics, "date", Day)
    monkeypatch.setattr(services, "date", Day)


def _giro(db, on):
    account = db.insert("accounts", {
        "name": "Testgiro", "kind": "giro", "in_forecast": 1, "created": on.isoformat()})
    ledger.set_balance_anchor(db, account, 100_000, on.isoformat())
    return account


def _book(db, account, day, cents, **extra):
    row = {"account_id": account, "booking_date": day, "amount_cents": cents,
           "created": day, "is_transfer": 0}
    row.update(extra)
    db.insert("transactions", row)


def _clear_budgets(db):
    db.execute("UPDATE categories SET budget_cents = 0, budget_bp = NULL")


def _push(db, monkeypatch, on=ON):
    _freeze(monkeypatch, on)
    posted = {}

    def post(path, body):
        posted[path] = body
        return True

    monkeypatch.setattr(ha, "available", lambda: True)
    monkeypatch.setattr(ha, "_post", post)
    summary = services.build_summary(db)
    ha.push_sensors(summary)
    return posted, summary


def _at(posted, name):
    return posted[f"/states/sensor.kassensturz_{name}"]


def test_without_rules_there_is_no_income_sensor_and_old_names_stay(db, monkeypatch):
    account = _giro(db, ON)
    periods.set_basis(db, periods.CALENDAR)
    _clear_budgets(db)
    fixed = db.insert("categories", {"name": "Fest Test", "kind": "expense", "budget_cents": 8_000})
    db.insert("categories", {"name": "Freizeit Test", "kind": "expense", "budget_bp": 5_000})
    _book(db, account, "2026-12-03", -3_000, category_id=fixed)
    db.set_setting("forecast_reserve_budgets", True)
    posted, summary = _push(db, monkeypatch)
    assert "/states/sensor.kassensturz_einkommen_periode" not in posted
    assert summary["income_period"] == {"cents": 0, "actual_cents": 0, "mode": "stabil", "fallback": False,
                                       "primary": "", "rules": []}
    for name in CORE:
        assert f"/states/sensor.kassensturz_{name}" in posted, name
    free = _at(posted, "frei_verfuegbar")["attributes"]
    forecast = summary["forecast"]
    assert free["friendly_name"] == "Kassensturz frei verfügbar"
    assert free["pro_tag"] == round(forecast["free_per_day_cents"] / 100, 2)
    assert free["prognose_bis"] == forecast["forecast_end"] == "2026-12-31"
    assert free["basis"] == forecast["forecast_basis"] == "bisher"
    assert free["budgets_reserviert"] == 50.0 and forecast["budgets_reserved_cents"] == 5_000
    fest = _at(posted, "budget_fest_test")
    assert fest["attributes"]["friendly_name"] == "Kassensturz Budget Fest Test"
    assert fest["state"] == 50.0
    assert fest["attributes"]["art"] == "fest" and fest["attributes"]["anteil"] is None
    assert fest["attributes"]["budget"] == 80.0 and fest["attributes"]["ausgegeben"] == 30.0
    ratio = next(row["ratio"] for row in summary["budgets"] if row["name"] == "Fest Test")
    assert fest["attributes"]["prozent"] == round(ratio * 100)
    assert "hinweis" not in fest["attributes"]
    share = _at(posted, "budget_freizeit_test")["attributes"]
    assert share["art"] == "prozent" and share["anteil"] == 50.0 and share["budget"] == 0.0
    assert share["hinweis"] == "Keine Einkommensregel"


def test_income_sensor_and_percent_budget(client, db, monkeypatch):
    account = _giro(db, ON)
    periods.set_basis(db, periods.CALENDAR)
    _clear_budgets(db)
    salary_rules.create_rule(db, {
        "name": "Gehalt", "payer": "Erfundene Verwaltung", "is_primary": True})
    salary_rules.create_rule(db, {"name": "Honorar", "keyword": "Honorar"})
    _book(db, account, "2026-11-30", 999_999, counterparty="Erfundene Verwaltung", purpose="Lohn")
    _book(db, account, "2026-12-01", 200_000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    _book(db, account, "2026-12-11", 80_000, counterparty="Erfundene Verwaltung", purpose="Lohn",
          is_transfer=1)
    _book(db, account, "2026-12-20", 50_000, purpose="Honorar Dezember")
    db.insert("categories", {"name": "Essen Test", "kind": "expense", "budget_cents": 9_999,
                             "budget_bp": 3_000})
    db.insert("categories", {"name": "Klein Test", "kind": "expense", "budget_bp": 3_333})
    posted, summary = _push(db, monkeypatch)
    income = _at(posted, "einkommen_periode")
    assert income["state"] == 2500.0
    assert income["attributes"]["rueckfall"] is False
    assert income["attributes"]["hauptgehalt"] == "Gehalt"
    assert income["attributes"]["regeln"] == [
        {"name": "Gehalt", "betrag": 2000.0}, {"name": "Honorar", "betrag": 500.0}]
    assert summary["income_period"]["cents"] == 250_000
    eaten = _at(posted, "budget_essen_test")["attributes"]
    assert eaten["art"] == "prozent" and eaten["anteil"] == 30.0 and eaten["budget"] == 750.0
    assert eaten["ausgegeben"] == 0.0 and "hinweis" not in eaten
    assert _at(posted, "budget_klein_test")["attributes"]["anteil"] == 33.33
    seen = client.get("/api/overview").json()
    assert seen["income_period"]["cents"] == 250_000
    row = next(item for item in seen["budgets"] if item["name"] == "Essen Test")
    assert (row["budget_basis"], row["budget_bp"], row["budget_cents"], row["income_cents"]) == (
        "prozent", 3_000, 75_000, 250_000)


def test_expected_amount_and_missing_primary(db, monkeypatch):
    account = _giro(db, ON)
    periods.set_basis(db, periods.CALENDAR)
    db.set_setting("budget_income_mode", "periode")
    salary_rules.create_rule(db, {
        "name": "Gehalt", "payer": "Erfundene Verwaltung", "expected_cents": 300_000})
    salary_rules.create_rule(db, {
        "name": "Honorar", "keyword": "Honorar", "expected_cents": 8_000})
    _book(db, account, "2026-12-10", 40_000, purpose="Honorar")
    posted, summary = _push(db, monkeypatch)
    income = _at(posted, "einkommen_periode")
    assert income["state"] == 3400.0 and income["attributes"]["rueckfall"] is True
    assert income["attributes"]["hauptgehalt"] == ""
    assert [rule["betrag"] for rule in income["attributes"]["regeln"]] == [3000.0, 400.0]
    assert summary["income_period"]["fallback"] is True


def test_inactive_rule_does_not_create_the_income_sensor(db, monkeypatch):
    _giro(db, ON)
    periods.set_basis(db, periods.CALENDAR)
    salary_rules.create_rule(db, {
        "name": "Alt", "keyword": "Lohn", "active": False, "expected_cents": 500_000})
    posted, summary = _push(db, monkeypatch)
    assert "/states/sensor.kassensturz_einkommen_periode" not in posted
    assert summary["income_period"]["cents"] == 0 and summary["income_period"]["rules"] == []


def test_frei_verfuegbar_follows_the_salary_period(db, monkeypatch):
    on = date(2026, 12, 10)
    _giro(db, on)
    periods.set_basis(db, periods.SALARY)
    salary_rules.create_rule(db, {
        "name": "Gehalt", "payer": "Erfundene Verwaltung", "is_primary": True, "expected_day": 28})
    posted, summary = _push(db, monkeypatch, on)
    free = _at(posted, "frei_verfuegbar")["attributes"]
    assert (free["basis"], free["prognose_bis"]) == ("hauptgehalt", "2026-12-27")
    assert summary["forecast"]["forecast_end"] == "2026-12-27"
    assert free["budgets_reserviert"] == 0.0
