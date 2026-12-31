"""Die Bank ändert den Buchungstag einer Kartenzahlung nachträglich (C24 über Open Banking)."""
from datetime import date, timedelta

import pytest
from test_openbanking import _connect, _sync_again, bank  # noqa: F401

from kassensturz import anomalies, ledger

SINCE = date(2026, 12, 10)


@pytest.fixture
def account(db):
    return db.insert("accounts", {"name": "Haushalt", "kind": "giro", "created": "2026-12-01"})


def _row(day, cents=-13105, name="Testmarkt Nord", purpose="Kartenzahlung"):
    return {"booking_date": day, "value_date": day, "amount_cents": cents, "currency": "EUR", "counterparty": name, "purpose": purpose}


def _sync(db, account, *rows, source="openbanking"):
    fixed = ledger.follow_moved_dates(db, account, [dict(r) for r in rows], SINCE)
    ledger.import_rows(db, account, [dict(r) for r in rows], source)
    return fixed


def _days(db):
    return [r["booking_date"] for r in db.query("SELECT booking_date FROM transactions ORDER BY booking_date, id")]


def test_moved_booking_stays_one(db, account):
    _sync(db, account, _row("2026-12-23"))
    tx = db.one("SELECT id FROM transactions")
    db.update("transactions", "id", tx["id"], {"note": "Weihnachtsessen", "category_locked": 1})
    assert _sync(db, account, _row("2026-12-24")) == {"moved": 1, "removed": 0}
    rows = db.query("SELECT id, booking_date, value_date, note, category_locked FROM transactions")
    assert rows == [{"id": tx["id"], "booking_date": "2026-12-24", "value_date": "2026-12-24", "note": "Weihnachtsessen", "category_locked": 1}]
    assert anomalies.find(db, date(2026, 12, 31)) == []
    assert _sync(db, account, _row("2026-12-24")) == {"moved": 0, "removed": 0}
    assert _days(db) == ["2026-12-24"]


def test_two_real_purchases_stay(db, account):
    _sync(db, account, _row("2026-12-23"))
    _sync(db, account, _row("2026-12-23"), _row("2026-12-24"))
    assert _sync(db, account, _row("2026-12-23"), _row("2026-12-24")) == {"moved": 0, "removed": 0}
    assert _days(db) == ["2026-12-23", "2026-12-24"]


def test_moved_and_new_purchase_on_the_same_day(db, account):
    _sync(db, account, _row("2026-12-23"))
    _sync(db, account, _row("2026-12-24"), _row("2026-12-24"))
    assert _days(db) == ["2026-12-24", "2026-12-24"]


@pytest.mark.parametrize("other", [
    _row("2026-12-24", cents=-13106), _row("2026-12-24", name="Baumarkt Süd"), _row("2026-12-29"), _row("2026-12-24", cents=13105)])
def test_different_booking_is_not_taken_for_the_same(db, account, other):
    _sync(db, account, _row("2026-12-23"))
    assert _sync(db, account, other) == {"moved": 0, "removed": 0}
    assert len(_days(db)) == 2


def test_old_duplicate_is_cleaned_up_and_balance_check_agrees(db, account):
    ledger.check_balance(db, account, 100000, date(2026, 12, 22))
    ledger.import_rows(db, account, [_row("2026-12-23")], "openbanking")
    ledger.check_balance(db, account, 86895, date(2026, 12, 23))
    ledger.import_rows(db, account, [_row("2026-12-24")], "openbanking")
    ledger.check_balance(db, account, 86895, date(2026, 12, 24))
    assert ledger.balance_drift(db, account, date(2026, 12, 31))["cents"] == 13105
    assert _sync(db, account, _row("2026-12-24")) == {"moved": 0, "removed": 1}
    assert _days(db) == ["2026-12-24"]
    ledger.check_balance(db, account, 86895, date(2026, 12, 31))
    assert ledger.balance_drift(db, account, date(2027, 1, 7)) is None


def test_cleanup_keeps_what_someone_worked_on(db, account):
    ledger.import_rows(db, account, [_row("2026-12-23"), _row("2026-12-24")], "openbanking")
    first = db.one("SELECT id FROM transactions ORDER BY booking_date")["id"]
    db.insert("splits", {"tx_id": first, "amount_cents": -100})
    assert _sync(db, account, _row("2026-12-24")) == {"moved": 0, "removed": 0}
    assert len(_days(db)) == 2


def test_only_bank_rows_inside_the_window_are_touched(db, account):
    ledger.import_rows(db, account, [_row("2026-12-09")], "openbanking")
    ledger.import_rows(db, account, [_row("2026-12-23", cents=-500)], "manual")
    assert _sync(db, account, _row("2026-12-11"), _row("2026-12-24", cents=-500)) == {"moved": 0, "removed": 0}
    assert _days(db) == ["2026-12-09", "2026-12-11", "2026-12-23", "2026-12-24"]


def test_empty_answer_changes_nothing(db, account):
    _sync(db, account, _row("2026-12-23"), _row("2026-12-24"))
    assert _sync(db, account) == {"moved": 0, "removed": 0}
    assert len(_days(db)) == 2


def test_whole_sync_follows_the_new_date(client, db, bank):  # noqa: F811
    eb_id, aid = _connect(client, bank, "good-moved")
    card = next(t for t in bank.txs if t["entry_reference"] == "card")
    before = db.scalar("SELECT COUNT(*) FROM transactions WHERE account_id = ?", (aid,))
    card["booking_date"] = (date.fromisoformat(card["booking_date"]) + timedelta(days=1)).isoformat()
    assert _sync_again(eb_id).state == "done"
    assert db.scalar("SELECT COUNT(*) FROM transactions WHERE account_id = ?", (aid,)) == before
    assert db.scalar("SELECT COUNT(*) FROM transactions WHERE account_id = ? AND booking_date = ? AND amount_cents = -480",
                     (aid, card["booking_date"])) == 1
