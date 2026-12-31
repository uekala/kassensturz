"""„Frei verfügbar“ mit eingerechneten Budgets: Feste Zahlungen zählen nicht doppelt. Nur erfundene Daten."""
from datetime import date

import pytest
from test_forecast_period import _book, _giro, _pay, _rule, _run

from kassensturz import ledger


@pytest.fixture
def account(db, freeze):
    """Gehaltstag, 3.000 € auf dem Konto, Budgets eingerechnet, noch keines vergeben."""
    freeze(date(2026, 12, 30))
    konto = _giro(db)
    _rule(db, 30)
    _book(db, konto, "2026-12-30", 300_000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    ledger.set_balance_anchor(db, konto, 300_000, "2026-12-30")
    db.execute("UPDATE categories SET budget_cents = NULL, budget_bp = NULL")
    db.set_setting("forecast_reserve_budgets", True)
    return konto


def _cat(db, name, cents=None, parent=None):
    return db.insert("categories", {"name": name, "kind": "expense", "budget_cents": cents, "parent_id": parent})


def _contract(db, account, key, cents, category, due=date(2027, 1, 2)):
    _pay(db, account, key, due, -cents, "expense")
    db.execute("UPDATE contracts SET category_id = ? WHERE key = ?", (category, key))


def test_rent_with_its_own_budget_counts_once(db, account):
    _contract(db, account, "manual:miete", 100_000, _cat(db, "Wohnen T", 100_000))
    fc = _run(db)
    assert (fc["fixed_out_cents"], fc["budgets_reserved_cents"], fc["free_cents"]) == (-100_000, 0, 200_000)


def test_only_the_rest_above_the_payment_stays_reserved(db, account):
    _contract(db, account, "manual:miete", 100_000, _cat(db, "Wohnen T", 130_000))
    fc = _run(db)
    assert (fc["budgets_reserved_cents"], fc["free_cents"]) == (30_000, 170_000)


def test_payment_above_the_budget_does_not_free_another_one(db, account):
    _contract(db, account, "manual:miete", 100_000, _cat(db, "Wohnen T", 80_000))
    _cat(db, "Essen T", 40_000)
    fc = _run(db)
    assert (fc["budgets_reserved_cents"], fc["free_cents"]) == (40_000, 160_000)


def test_payment_after_the_period_keeps_the_budget_open(db, account):
    _contract(db, account, "manual:miete", 100_000, _cat(db, "Wohnen T", 100_000), due=date(2027, 2, 2))
    fc = _run(db)
    assert (fc["fixed_out_cents"], fc["budgets_reserved_cents"]) == (0, 100_000)


def test_parent_budget_covers_payments_of_its_children(db, account):
    parent = _cat(db, "Wohnen T", 150_000)
    _contract(db, account, "manual:strom", 50_000, _cat(db, "Strom T", parent=parent))
    assert _run(db)["budgets_reserved_cents"] == 100_000


def test_parent_budget_already_contains_the_child_budgets(db, account):
    parent = _cat(db, "Wohnen T", 50_000)
    _cat(db, "Möbel T", 60_000, parent)
    _contract(db, account, "manual:strom", 50_000, _cat(db, "Strom T", parent=parent))
    assert _run(db)["budgets_reserved_cents"] == 0


def test_child_budgets_add_up_without_a_parent_budget(db, account):
    parent = _cat(db, "Wohnen T")
    _contract(db, account, "manual:strom", 5_000, _cat(db, "Strom T", 8_000, parent))
    _cat(db, "Möbel T", 6_000, parent)
    assert _run(db)["budgets_reserved_cents"] == 9_000


def test_spent_money_and_payment_without_category(db, account):
    food = _cat(db, "Essen T", 40_000)
    _book(db, account, "2026-12-30", -10_000, category_id=food)
    _pay(db, account, "manual:ohne", date(2027, 1, 2), -7_000, "expense")
    assert _run(db)["budgets_reserved_cents"] == 30_000


def test_household_budgets_do_not_reduce_a_childs_free_money(db, account):
    mia = db.insert("persons", {"name": "Mia", "is_child": 1})
    ben = db.insert("persons", {"name": "Ben"})
    own = _giro(db)
    db.execute("UPDATE accounts SET owner_person_id = ? WHERE id = ?", (mia, own))
    ledger.set_balance_anchor(db, own, 5_000, "2026-12-30")
    _cat(db, "Essen T", 40_000)
    child = _run(db.scoped(mia))
    assert (child["budgets_reserved_cents"], child["free_cents"]) == (0, 5_000)
    assert _run(db.scoped(ben))["budgets_reserved_cents"] == 40_000
