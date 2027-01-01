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
    _row("2026-12-24", cents=-13106), _row("2026-12-27", name="Baumarkt Süd"), _row("2026-12-29"), _row("2026-12-24", cents=13105)])
def test_different_booking_is_not_taken_for_the_same(db, account, other):
    _sync(db, account, _row("2026-12-23"))
    assert _sync(db, account, other) == {"moved": 0, "removed": 0}
    assert len(_days(db)) == 2


@pytest.mark.parametrize("before,after,day", [
    ("dm", "DM DROGERIE SAGT DANKE", "2026-12-24"), ("Kaufland", "KAUFLAND STADT 1234", "2026-12-25"),
    ("Rewe", "REWE T. Muster", "2026-12-24"), ("Deutsche Post", "DHL*AB12CD34", "2026-12-24")])
def test_payee_changes_with_the_date(db, account, before, after, day):
    # neu: gleich beim ersten Wechsel erkannt
    _sync(db, account, _row("2026-12-23", name=before))
    assert _sync(db, account, _row(day, name=after)) == {"moved": 1, "removed": 0}
    assert _days(db) == [day]
    # Altlast: beide schon gespeichert
    db.execute("DELETE FROM transactions")
    ledger.import_rows(db, account, [_row("2026-12-23", name=before)], "openbanking")
    ledger.import_rows(db, account, [_row(day, name=after)], "openbanking")
    assert _sync(db, account, _row(day, name=after)) == {"moved": 0, "removed": 1}
    assert _days(db) == [day]


def test_two_purchases_at_renamed_payees_stay_two(db, account):
    first, second = _row("2026-12-23", name="dm"), _row("2026-12-23", name="dm")
    _sync(db, account, first, second)
    later = _row("2026-12-24", name="DM DROGERIE SAGT DANKE")
    assert _sync(db, account, later, later) == {"moved": 2, "removed": 0}
    assert _days(db) == ["2026-12-24", "2026-12-24"]


@pytest.mark.parametrize("listed", [
    [_row("2026-12-24", name="Baumarkt Süd"), _row("2026-12-25", name="Kiosk")],  # zwei kämen in Frage
    [_row("2026-12-26", name="Baumarkt Süd")],  # zu weit weg
    [_row("2026-12-22", name="Baumarkt Süd")]])  # davor statt danach
def test_other_payee_only_with_a_single_close_match(db, account, listed):
    _sync(db, account, _row("2026-12-23"))
    assert _sync(db, account, *listed) == {"moved": 0, "removed": 0}
    assert len(_days(db)) == 1 + len(listed)


def test_exact_payee_wins_over_similar_one(db, account):
    _sync(db, account, _row("2026-12-23", name="Lidl Nord"), _row("2026-12-23", name="Lidl Süd"))
    assert _sync(db, account, _row("2026-12-24", name="Lidl Süd"), _row("2026-12-24", name="Lidl Nord")) == {"moved": 2, "removed": 0}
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


@pytest.mark.parametrize("mark", [{"tax_kind": "handwerker"}, {"warranty_until": "2028-12-23"}])
def test_cleanup_keeps_tax_kind_and_warranty(db, account, mark):
    ledger.import_rows(db, account, [_row("2026-12-23"), _row("2026-12-24")], "openbanking")
    db.update("transactions", "id", db.scalar("SELECT MIN(id) FROM transactions"), mark)
    assert _sync(db, account, _row("2026-12-24")) == {"moved": 0, "removed": 0}
    assert len(_days(db)) == 2


def test_open_question_on_the_phone_moves_to_the_booking_that_stays(db, account):
    ledger.import_rows(db, account, [_row("2026-12-23"), _row("2026-12-24")], "openbanking")
    old, kept = (r["id"] for r in db.query("SELECT id FROM transactions ORDER BY booking_date"))
    db.insert("phone_notices", {"person_id": 0, "key": f"category:{old}", "title": "Frage", "message": "", "kind": "buchungen",
                                "target": "triage", "created": "2026-12-23T10:00:00", "tx_id": old})
    assert _sync(db, account, _row("2026-12-24")) == {"moved": 0, "removed": 1}
    assert db.scalar("SELECT tx_id FROM phone_notices") == kept


def test_booking_just_before_the_window_keeps_its_place(db, account):
    # Die Buchung vom 9. liegt vor dem Zeitraum, steht aber in der Liste der Bank. Die vom 11. fehlt dort.
    ledger.import_rows(db, account, [_row("2026-12-09"), _row("2026-12-11")], "openbanking")
    assert _sync(db, account, _row("2026-12-09")) == {"moved": 0, "removed": 0}
    assert _days(db) == ["2026-12-09", "2026-12-11"]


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
