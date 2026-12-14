"""Kategorie- und Monatsfilter der Umsatzliste in der App. Nur erfundene Daten."""
from kassensturz.mobile_read import list_transactions

from kassensturz import periods


def _setup(db):
    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    parent = db.insert("categories", {"name": "Erfundener Haushalt", "kind": "expense"})
    child = db.insert("categories", {"name": "Erfundene Drogerie", "kind": "expense", "parent_id": parent})
    other = db.insert("categories", {"name": "Erfundene Freizeit", "kind": "expense"})

    def tx(day, cents, cat, name):
        return db.insert("transactions", {"account_id": acc, "booking_date": day, "amount_cents": cents,
                                          "counterparty": name, "category_id": cat, "hash": name})
    a = tx("2026-06-03", -1000, parent, "Erfundener Laden A")
    b = tx("2026-06-04", -2000, child, "Erfundener Laden B")
    c = tx("2026-06-05", -3000, other, "Erfundener Laden C")
    tx("2026-06-06", -4000, other, "Erfundener Laden D")
    db.insert("splits", {"tx_id": c, "amount_cents": -500, "category_id": child})
    return parent, child, other, {a, b, c}


def _ids(result):
    return {item["id"] for item in result["items"]}


def test_category_filter_takes_subcategories_and_split_parts(db):
    parent, child, _other, expected = _setup(db)
    assert _ids(list_transactions(db, category_id=parent)) == expected
    found = list_transactions(db, category_id=child)
    assert len(found["items"]) == 2


def test_month_follows_the_salary_month(db):
    _setup(db)
    acc = db.scalar("SELECT id FROM accounts")
    salary = db.scalar("SELECT id FROM categories WHERE builtin_key = 'gehalt'")
    for day in ("2026-05-29", "2026-06-29"):
        db.insert("transactions", {"account_id": acc, "booking_date": day, "amount_cents": 300000,
                                   "counterparty": "Erfundene Arbeitgeber GmbH", "category_id": salary,
                                   "hash": f"gehalt{day}"})
    assert list_transactions(db, month="2026-06")["total"] == 5
    periods.set_basis(db, periods.SALARY)
    start, _end = periods.bounds(db, "2026-06")
    assert start.isoformat() == "2026-05-29"
    days = {i["booking_date"] for i in list_transactions(db, month="2026-06", limit=100)["items"]}
    assert "2026-05-29" in days and "2026-06-29" not in days


def test_month_filter_with_expected_day_28_keeps_december_bookings(db):
    """Handy „Diesen Monat“: Bei Zahltag 28. liegen Dezember-Buchungen im Gehaltsmonat Dezember."""
    from kassensturz import salary_rules

    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    salary_rules.create_rule(db, {
        "name": "Gehalt", "payer": "Erfundene Verwaltung", "is_primary": True, "expected_day": 28})
    periods.set_basis(db, periods.SALARY)
    db.insert("transactions", {"account_id": acc, "booking_date": "2026-11-28", "amount_cents": 300000,
                               "counterparty": "Erfundene Verwaltung", "purpose": "Lohn", "hash": "g"})
    db.insert("transactions", {"account_id": acc, "booking_date": "2026-12-14", "amount_cents": -890,
                               "counterparty": "Laden", "purpose": "Einkauf", "hash": "e"})
    dec = {i["booking_date"] for i in list_transactions(db, month="2026-12", limit=50)["items"]}
    nov = {i["booking_date"] for i in list_transactions(db, month="2026-11", limit=50)["items"]}
    assert "2026-12-14" in dec and "2026-11-28" in dec
    assert "2026-12-14" not in nov
