"""Auswertungsmonat: Kalendermonat oder Gehaltsmonat – nur erfundene Daten."""
from datetime import date

from kassensturz.db import now_iso

from kassensturz import analytics, periods, salary_rules, services


def _setup(db):
    account = db.insert("accounts", {"name": "Testgiro", "kind": "giro", "created": now_iso()})
    gehalt = db.scalar("SELECT id FROM categories WHERE builtin_key = 'gehalt'")
    lebensmittel = db.scalar("SELECT id FROM categories WHERE kind = 'expense' AND parent_id IS NULL ORDER BY sort LIMIT 1")

    def book(day, cents, category, who="Erfundener Laden"):
        db.insert("transactions", {"account_id": account, "booking_date": day, "amount_cents": cents, "category_id": category,
                                   "counterparty": who, "purpose": "Test", "created": now_iso()})

    # Gehalt am 30.10. und 30.11.2026, am 23.12.2026 einmal früher (Weihnachten).
    for day in ("2026-10-30", "2026-11-30", "2026-12-23"):
        book(day, 358633, gehalt, "Erfundene Verwaltung")
    book("2026-11-15", -5000, lebensmittel)
    book("2026-11-30", -1000, lebensmittel)     # am Gehaltstag: gehört schon zum Gehaltsmonat Dezember
    book("2026-12-10", -2000, lebensmittel)
    book("2026-12-24", -3000, lebensmittel)     # nach dem frühen Gehalt: Gehaltsmonat Januar
    return account


def test_calendar_month_by_choice(db):
    _setup(db)
    periods.set_basis(db, periods.CALENDAR)
    assert periods.basis(db) == periods.CALENDAR
    assert periods.bounds(db, "2026-12") == (date(2026, 12, 1), date(2026, 12, 31))
    stats = analytics.month_stats(db, "2026-11")
    assert (stats["income_cents"], stats["expense_cents"], stats["basis"]) == (358633, 6000, "calendar")


def test_salary_month_runs_from_salary_to_salary(db):
    _setup(db)
    periods.set_basis(db, periods.SALARY)

    assert periods.bounds(db, "2026-12") == (date(2026, 11, 30), date(2026, 12, 22))
    assert periods.bounds(db, "2026-11") == (date(2026, 10, 30), date(2026, 11, 29))
    # Noch kein Gehalt: Es gilt der letzte Bankarbeitstag des Vormonats (31.12. buchen Banken nicht).
    assert periods.bounds(db, "2027-02")[0] == date(2027, 1, 29)
    assert periods.month_of(db, date(2026, 11, 29)) == "2026-11"
    assert periods.month_of(db, date(2026, 11, 30)) == "2026-12"
    assert periods.month_of(db, date(2026, 12, 24)) == "2027-01"

    dec = analytics.month_stats(db, "2026-12")
    assert (dec["income_cents"], dec["expense_cents"]) == (358633, 3000)
    assert (dec["basis"], dec["start"], dec["end"]) == ("salary", "2026-11-30", "2026-12-22")
    nov = analytics.month_stats(db, "2026-11")
    assert (nov["income_cents"], nov["expense_cents"]) == (358633, 5000)


def test_auto_follows_the_salary(db):
    """Ohne eigene Wahl: Gehaltsmonat, sobald in den letzten zwei Monaten ein Gehalt kam, sonst Kalendermonat."""
    assert periods.choice(db) == periods.AUTO
    assert periods.basis(db, date(2026, 12, 10)) == periods.CALENDAR   # noch kein Gehalt
    _setup(db)
    assert periods.basis(db, date(2026, 12, 10)) == periods.SALARY     # Gehalt am 30.11.
    assert periods.basis(db, date(2027, 3, 10)) == periods.CALENDAR    # seit über zwei Monaten keins mehr
    # Eine eigene Wahl gilt immer, „auto“ hebt sie wieder auf.
    periods.set_basis(db, periods.CALENDAR)
    assert periods.basis(db, date(2026, 12, 10)) == periods.CALENDAR
    periods.set_basis(db, periods.AUTO)
    assert (periods.choice(db), periods.basis(db, date(2026, 12, 10))) == (periods.AUTO, periods.SALARY)


def test_switch_is_a_setting(client, db):
    first = client.get("/api/settings").json()
    assert (first["month_basis"], first["month_basis_choice"]) == ("calendar", "auto")
    assert client.put("/api/settings", json={"month_basis": "salary"}).json()["month_basis"] == "salary"
    assert periods.basis(db) == periods.SALARY
    assert client.put("/api/settings", json={"month_basis": "woche"}).status_code == 400
    assert client.put("/api/settings", json={"month_basis": "calendar"}).json()["month_basis"] == "calendar"
    assert client.put("/api/settings", json={"month_basis": "auto"}).json()["month_basis_choice"] == "auto"


def test_budget_pace_follows_the_salary_month(db):
    _setup(db)
    periods.set_basis(db, periods.SALARY)
    cat = db.scalar("SELECT id FROM categories WHERE kind = 'expense' AND parent_id IS NULL ORDER BY sort LIMIT 1")
    db.update("categories", "id", cat, {"budget_cents": 10000})

    rows = analytics.budgets(db, date(2026, 12, 10))
    row = next(r for r in rows if r["category_id"] == cat)
    assert row["spent_cents"] == 3000                           # 30.11. und 10.12.
    assert row["pace"] == round(11 / 23, 3)                     # Tag 11 von 23 (30.11. bis 22.12.)


def test_review_notice_comes_in_the_first_week_of_the_salary_month(db):
    _setup(db)
    periods.set_basis(db, periods.SALARY)
    notice = services.month_review_notice(db, date(2026, 12, 2))
    assert notice is None or "November" in str(notice)
    assert services.month_review_notice(db, date(2026, 12, 12)) is None


def test_update_turns_a_preselected_calendar_month_into_auto(db):
    """Bis 0.3.130 speicherte jedes Speichern der Einstellungen den Kalendermonat mit; das Update stellt einmal um."""
    db.set_setting(periods.SETTING, periods.CALENDAR)
    assert periods.migrate_to_auto(db) is True
    assert periods.choice(db) == periods.AUTO
    # Nur einmal: Wer danach bewusst den Kalendermonat wählt, behält ihn.
    periods.set_basis(db, periods.CALENDAR)
    assert periods.migrate_to_auto(db) is False
    assert periods.choice(db) == periods.CALENDAR


def test_update_keeps_a_chosen_salary_month(db):
    db.set_setting(periods.SETTING, periods.SALARY)
    assert periods.migrate_to_auto(db) is False
    assert periods.choice(db) == periods.SALARY


def _book(db, account, day, cents, **extra):
    row = {"account_id": account, "booking_date": day, "amount_cents": cents, "created": day,
           "is_transfer": 0}
    row.update(extra)
    db.insert("transactions", row)


def _giro(db):
    return db.insert("accounts", {"name": "Testgiro", "kind": "giro", "created": now_iso()})


def _primary_rule(db, day=1, active=True):
    body = {"name": "Gehalt", "payer": "Erfundene Verwaltung", "is_primary": True, "active": active}
    if day is not None:
        body["expected_day"] = day
    salary_rules.create_rule(db, body)


def test_primary_salary_on_the_expected_day(db):
    """Pünktlich am 1. Buchungen außerhalb des Fensters und von anderen Auftraggebern zählen nicht."""
    account = _giro(db)
    _primary_rule(db)
    periods.set_basis(db, periods.SALARY)
    _book(db, account, "2026-11-25", 250000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    _book(db, account, "2026-11-28", 250000, counterparty="Anderer Auftraggeber", purpose="Lohn")
    _book(db, account, "2026-12-01", 250000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    _book(db, account, "2027-01-01", 250000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    assert periods.bounds(db, "2026-12") == (date(2026, 12, 1), date(2026, 12, 31))
    assert periods.month_of(db, date(2026, 12, 1)) == "2026-12"
    assert periods.month_of(db, date(2026, 11, 30)) == "2026-11"


def test_primary_salary_on_the_28th_opens_the_next_month(db):
    """Zahltag am 28.: Gehalt Ende November eröffnet den Gehaltsmonat Dezember – nicht erst ab 28.12."""
    account = _giro(db)
    _primary_rule(db, day=28)
    periods.set_basis(db, periods.SALARY)
    _book(db, account, "2026-11-28", 250000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    _book(db, account, "2026-12-01", -1200, counterparty="Erfundener Laden", purpose="Einkauf")
    _book(db, account, "2026-12-14", -890, counterparty="Erfundener Laden", purpose="Einkauf")
    assert periods.bounds(db, "2026-12") == (date(2026, 11, 28), date(2026, 12, 27))
    assert periods.bounds(db, "2026-11") == (date(2026, 10, 28), date(2026, 11, 27))
    assert periods.month_of(db, date(2026, 12, 14)) == "2026-12"
    assert periods.month_of(db, date(2026, 11, 27)) == "2026-11"
    assert periods.month_of(db, date(2026, 11, 28)) == "2026-12"


def test_primary_salary_early_on_the_27th(db):
    """Gehalt am 27. vor dem erwarteten 1.: der Zeitraum beginnt an diesem Tag."""
    account = _giro(db)
    _primary_rule(db)
    periods.set_basis(db, periods.SALARY)
    _book(db, account, "2026-12-27", 250000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    _book(db, account, "2027-02-01", 250000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    assert periods.bounds(db, "2027-01") == (date(2026, 12, 27), date(2027, 1, 31))
    assert periods.month_of(db, date(2026, 12, 26)) == "2026-12"
    assert periods.month_of(db, date(2026, 12, 27)) == "2027-01"


def test_primary_salary_late_falls_back_after_five_days(db):
    """Der fünfte Tag danach zählt noch. Einen Tag später beginnt der Zeitraum am erwarteten Tag."""
    account = _giro(db)
    _primary_rule(db)
    periods.set_basis(db, periods.SALARY)
    _book(db, account, "2027-01-07", 250000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    _book(db, account, "2027-02-06", 250000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    assert periods.bounds(db, "2027-01") == (date(2027, 1, 1), date(2027, 2, 5))
    assert periods.bounds(db, "2027-02")[0] == date(2027, 2, 6)
    assert periods.month_of(db, date(2027, 1, 7)) == "2027-01"


def test_inactive_primary_rule_keeps_the_old_salary_month(db):
    _setup(db)
    _primary_rule(db, active=False)
    periods.set_basis(db, periods.SALARY)
    assert periods.bounds(db, "2026-12") == (date(2026, 11, 30), date(2026, 12, 22))
    assert periods.month_of(db, date(2026, 12, 24)) == "2027-01"


def test_primary_rule_without_expected_day_keeps_the_old_start(db):
    _setup(db)
    _primary_rule(db, day=None)
    periods.set_basis(db, periods.SALARY)
    assert periods.bounds(db, "2026-12") == (date(2026, 11, 30), date(2026, 12, 22))


def test_calendar_basis_ignores_the_primary_rule(db):
    account = _giro(db)
    _primary_rule(db)
    periods.set_basis(db, periods.CALENDAR)
    _book(db, account, "2026-12-27", 250000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    assert periods.basis(db) == periods.CALENDAR
    assert periods.bounds(db, "2027-01") == (date(2027, 1, 1), date(2027, 1, 31))
    assert periods.month_of(db, date(2026, 12, 27)) == "2026-12"


def test_auto_basis_follows_the_primary_rule(db):
    """Automatik mit Hauptgehalt folgt der Regel, auch ohne Kategorie Gehalt."""
    account = _giro(db)
    _primary_rule(db)
    assert periods.choice(db) == periods.AUTO
    _book(db, account, "2026-12-01", 250000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    _book(db, account, "2027-01-01", 250000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    assert periods.basis(db, date(2026, 12, 10)) == periods.SALARY
    assert periods.bounds(db, "2026-12") == (date(2026, 12, 1), date(2026, 12, 31))
    assert periods.month_of(db, date(2026, 11, 30)) == "2026-11"


def test_fixed_pay_day_28_matches_the_contract_forecast(db):
    """Zahltag am 28.: Prognose (kein Monatsende) und Gehaltsmonat zeigen denselben nächsten Tag."""
    from kassensturz.contracts import next_after, paid_at_month_end

    account = _giro(db)
    _primary_rule(db, day=28)
    periods.set_basis(db, periods.SALARY)
    days = [date(2026, 9, 28), date(2026, 10, 28), date(2026, 11, 28)]
    for day in days:
        _book(db, account, day.isoformat(), 250000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    assert not paid_at_month_end(days)
    nxt = next_after(days[-1], "monatlich", paid_at_month_end(days))
    assert nxt == date(2026, 12, 28)
    assert periods.bounds(db, "2027-01")[0] == nxt
    assert periods.bounds(db, "2026-12") == (date(2026, 11, 28), date(2026, 12, 27))
