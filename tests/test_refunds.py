"""Erstattungen in einer Ausgaben-Kategorie mindern deren Ausgaben, statt als Einnahme zu zählen."""
from datetime import date

from kassensturz import analytics


def _setup(db):
    account = db.insert("accounts", {"name": "Erfundenes Girokonto", "kind": "giro"})
    clothes = db.scalar("SELECT id FROM categories WHERE kind = 'expense' AND parent_id IS NULL "
                        "AND builtin_key != 'sonstiges' ORDER BY id LIMIT 1")
    salary = db.scalar("SELECT id FROM categories WHERE builtin_key = 'gehalt'")
    refunds = db.scalar("SELECT id FROM categories WHERE builtin_key = 'erstattungen'")
    return account, clothes, salary, refunds


def _tx(db, account, day, cents, category, name="Beispiel Modehaus"):
    return db.insert("transactions", {"account_id": account, "booking_date": day, "amount_cents": cents,
                                      "counterparty": name, "category_id": category, "hash": f"{day}{cents}{name}"})


def test_refund_lowers_its_category_and_is_no_income(db):
    account, clothes, salary, refunds = _setup(db)
    _tx(db, account, "2026-10-01", 250000, salary, "Erfundene Arbeitgeber GmbH")
    _tx(db, account, "2026-10-03", -12000, clothes)
    _tx(db, account, "2026-10-10", 4000, clothes)  # Retoure
    _tx(db, account, "2026-10-12", 1500, refunds, "Erfundene Versicherung")  # bleibt Einnahme

    stats = analytics.month_stats(db, "2026-10")
    assert stats["income_cents"] == 251500
    assert stats["expense_cents"] == 8000
    item = next(i for i in stats["breakdown"] if i["category_id"] == clothes)
    assert item["cents"] == 8000

    totals = {m["month"]: m for m in analytics.monthly_totals(db, 24)}
    if "2026-10" in totals:
        assert totals["2026-10"]["expense_cents"] == 8000
        assert totals["2026-10"]["income_cents"] == 251500


def test_refund_beyond_the_month_counts_as_income(db):
    account, clothes, _salary, _refunds = _setup(db)
    _tx(db, account, "2026-10-03", -2000, clothes)
    _tx(db, account, "2026-10-20", 5000, clothes)  # Kauf lag im Monat davor

    stats = analytics.month_stats(db, "2026-10")
    assert stats["expense_cents"] == 0
    assert stats["income_cents"] == 3000
    assert all(i["cents"] > 0 for i in stats["breakdown"])


def test_refund_frees_budget_but_not_below_zero(db):
    account, clothes, _salary, _refunds = _setup(db)
    db.execute("UPDATE categories SET budget_cents = 10000 WHERE id = ?", (clothes,))
    _tx(db, account, "2026-10-03", -9000, clothes)
    _tx(db, account, "2026-10-10", 3000, clothes)
    item = next(b for b in analytics.budgets(db, date(2026, 10, 20)) if b["category_id"] == clothes)
    assert item["spent_cents"] == 6000
    assert item["left_cents"] == 4000

    _tx(db, account, "2026-10-15", 9000, clothes, "Anderes Modehaus")
    item = next(b for b in analytics.budgets(db, date(2026, 10, 20)) if b["category_id"] == clothes)
    assert item["spent_cents"] == 0



def test_budget_counts_refunds_like_the_analysis(db):
    """Eine Retoure in einer Unterkategorie ohne Kauf dort senkt das Budget der Oberkategorie nicht."""
    account, clothes, _salary, _refunds = _setup(db)
    db.execute("UPDATE categories SET budget_cents = 20000 WHERE id = ?", (clothes,))
    shoes = db.insert("categories", {"name": "Erfundene Schuhe", "kind": "expense", "parent_id": clothes})
    trousers = db.insert("categories", {"name": "Erfundene Hosen", "kind": "expense", "parent_id": clothes})
    _tx(db, account, "2026-10-03", -10000, trousers)
    _tx(db, account, "2026-10-10", 5000, shoes)  # Retoure eines Kaufs aus dem Vormonat
    item = next(b for b in analytics.budgets(db, date(2026, 10, 20)) if b["category_id"] == clothes)
    stats = analytics.month_stats(db, "2026-10")
    shown = next(t for t in stats["breakdown"] if t["category_id"] == clothes)
    assert item["spent_cents"] == shown["cents"] == 10000


def test_spend_cents():
    assert analytics.spend_cents({"amount_cents": -500, "cat_kind": "expense"}) == 500
    assert analytics.spend_cents({"amount_cents": 500, "cat_kind": "expense"}) == -500
    assert analytics.spend_cents({"amount_cents": 500, "cat_kind": "income"}) is None
    assert analytics.spend_cents({"amount_cents": 500, "cat_kind": None}) is None
