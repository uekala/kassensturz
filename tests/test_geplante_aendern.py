"""Geplante Zahlungen in der App ändern, verschieben, ausfallen lassen und anders zuordnen."""
from datetime import date, timedelta

import pytest
from kassensturz.db import now_iso
from kassensturz.util import add_months
from test_household import pair
from test_mobile_projects_loans import setup
from test_mobile_write import https_client

from kassensturz import (
    analytics,
    calendar_feed,
    contracts,
    kategorien,
    ledger,
    mobile_read,
    mobile_write,
    transfers,
)


def _day(n):
    return (date.today() + timedelta(days=n)).isoformat()


@pytest.fixture()
def giro(db):
    aid = db.insert("accounts", {"name": "Giro", "kind": "giro", "created": now_iso()})
    ledger.set_balance_anchor(db, aid, 100_000, date.today().isoformat())
    return aid


def _contract(db, account, key="miete", cents=-50_000, due=5, interval="monatlich", **extra):
    db.insert("contracts", {"key": key, "name": key, "counterparty": key, "kind": "income" if cents > 0 else "expense",
                            "interval": interval, "amount_cents": cents, "next_due": _day(due), "account_id": account,
                            "status": "detected", "active": 1, "count": 3, **extra})
    return key


def _up(db, key="miete", days=20):
    return [(u["date"], u["amount_cents"], u["overdue"]) for u in
            contracts.upcoming(db, date.today() + timedelta(days=1), date.today() + timedelta(days=days)) if u["key"] == key]


def _change(db, key="miete", due=5, **fields):
    return mobile_write.change_upcoming(db, db, {"key": key, "due": _day(due), **fields})


def test_amount_and_day_apply_to_one_payment_only(db, giro):
    _contract(db, giro)
    _change(db, amount_cents=-60_000)
    _change(db, date=_day(9))
    after = add_months(date.today() + timedelta(days=5), 1).isoformat()
    assert _up(db, days=40) == [(_day(9), -60_000, False), (after, -50_000, False)]
    assert _day(9) in {e["date"].isoformat() for e in calendar_feed.events(db) if "miete" in e["summary"]}
    # Wieder der erkannte Betrag und Tag: nichts bleibt übrig.
    _change(db, amount_cents=-50_000, date=_day(5))
    assert db.query("SELECT * FROM planned_changes") == [] and _up(db) == [(_day(5), -50_000, False)]


def test_free_follows_the_change_and_skip_can_be_undone(db, giro):
    _contract(db, giro, due=1)
    end = analytics.forecast(db)["period_end"]
    if end < _day(1):
        pytest.skip("Der Zeitraum endet heute.")
    before = analytics.forecast(db)["free_cents"]
    _change(db, due=1, amount_cents=-60_000)
    assert analytics.forecast(db)["free_cents"] == before - 10_000
    _change(db, due=1, skip=True)
    assert _up(db) == [] and analytics.forecast(db)["free_cents"] == before + 50_000
    _change(db, due=1, skip=False)
    assert _up(db) == [(_day(1), -60_000, False)]


def test_overdue_payment_is_matched_by_its_calculated_day(db, giro):
    _contract(db, giro, due=-3)
    item = contracts.upcoming(db, date.today() + timedelta(days=1), date.today() + timedelta(days=9))[0]
    assert (item["date"], item["due"], item["overdue"]) == (_day(1), _day(-3), True)
    _change(db, due=-3, amount_cents=-40_000)
    assert _up(db) == [(_day(1), -40_000, True)]
    _change(db, due=-3, skip=True)
    assert _up(db) == []


def test_moved_payment_stays_when_its_old_day_is_long_gone(db, giro):
    _contract(db, giro, due=-15)
    db.insert("planned_changes", {"contract_key": "miete", "due": _day(-15), "moved_to": _day(6)})
    # Die Erkennung hält die Reihe nach so langer Pause schon für beendet.
    db.execute("UPDATE contracts SET active = 0")
    assert _up(db, days=10) == [(_day(6), -50_000, False)]


def test_moved_into_the_window_from_later(db, giro):
    _contract(db, giro, due=30)
    db.insert("planned_changes", {"contract_key": "miete", "due": _day(30), "moved_to": _day(3)})
    assert _up(db, days=10) == [(_day(3), -50_000, False)]


def test_change_follows_a_small_shift_and_ends_with_the_booking(db, giro):
    _contract(db, giro, due=5)
    _change(db, amount_cents=-60_000)
    db.execute("UPDATE contracts SET next_due = ?", (_day(7),))
    assert _up(db) == [(_day(7), -60_000, False)]
    _change(db, due=7, date=_day(8))
    assert [(r["due"], r["amount_cents"]) for r in db.query("SELECT * FROM planned_changes")] == [(_day(7), -60_000)]
    db.execute("UPDATE contracts SET next_due = ?", (_day(35),))
    assert _up(db, days=40) == [(_day(35), -50_000, False)]


def test_weekly_change_does_not_jump_to_the_next_week(db, giro):
    _contract(db, giro, due=2, interval="wöchentlich")
    _change(db, due=2, skip=True)
    assert [d for d, *_ in _up(db, days=17)] == [_day(9), _day(16)]
    db.execute("UPDATE contracts SET next_due = ?", (_day(9),))
    assert [d for d, *_ in _up(db, days=17)] == [_day(9), _day(16)]


def test_rare_payment_counts_either_as_fixed_or_as_reserve(db, giro):
    _contract(db, giro, due=60, interval="jährlich", cents=-120_000)
    db.set_setting("deduct_reserve", True)
    assert [i["next_due"] for i in analytics.forecast(db)["reserve_items"]] == [_day(60)]
    end = analytics.forecast(db)["period_end"]
    if end >= _day(1):
        _change(db, due=60, date=_day(1))
        fc = analytics.forecast(db)
        assert fc["reserve_items"] == [] and fc["fixed_out_cents"] == -120_000
    _change(db, due=60, date=_day(90), amount_cents=-60_000)
    fc = analytics.forecast(db)
    assert [(i["next_due"], i["amount_cents"]) for i in fc["reserve_items"]] == [(_day(90), 60_000)]
    assert fc["fixed_out_cents"] == 0
    # Fällt sie aus, wird für die im nächsten Jahr zurückgelegt.
    _change(db, due=60, skip=True)
    assert analytics.forecast(db)["reserve_items"][0]["next_due"] > _day(300)


def test_own_category_and_account_survive_detection(db, giro):
    other = db.insert("accounts", {"name": "Zweitkonto", "kind": "giro", "created": now_iso()})
    cats = [c["id"] for c in db.query("SELECT id FROM categories WHERE kind = 'expense' LIMIT 2")]
    for n in (92, 61, 31, 1):
        db.insert("transactions", {"account_id": giro, "amount_cents": -8500, "counterparty": "Erfundener Strom",
                                   "category_id": cats[0], "booking_date": _day(-n), "created": now_iso()})
    contracts.detect(db)
    c = contracts.list_contracts(db)[0]
    payload = {"key": c["key"], "due": c["next_due"], "category_id": cats[1], "account_id": other}
    mobile_write.change_upcoming(db, db, payload)
    contracts.detect(db)
    c = contracts.list_contracts(db)[0]
    assert (c["category_id"], c["account_id"], c["account_name"]) == (cats[1], other, "Zweitkonto")
    assert db.one("SELECT account_id FROM contracts")["account_id"] == giro
    # Ein gelöschtes Konto nimmt seine Zuordnung mit.
    ledger.delete_account(db, other)
    assert contracts.list_contracts(db)[0]["account_id"] == giro
    mobile_write.change_upcoming(db, db, {"key": c["key"], "due": c["next_due"], "reset": True})
    assert contracts.list_contracts(db)[0]["category_id"] == cats[0]


def test_deleted_category_moves_the_assignment(db, giro):
    parent = db.scalar("SELECT id FROM categories WHERE kind = 'expense' LIMIT 1")
    own = db.insert("categories", {"name": "Eigene", "kind": "expense", "parent_id": parent})
    _contract(db, giro)
    _change(db, category_id=own)
    kategorien.delete(db, own)
    assert contracts.list_contracts(db)[0]["category_id"] == parent


@pytest.mark.parametrize("fields", [
    {}, {"amount_cents": 0}, {"amount_cents": 500}, {"amount_cents": True}, {"date": "gestern"}, {"skip": 1}, {"unbekannt": 1},
    {"category_id": 999_999}, {"category_id": None}, {"account_id": 999_999}, {"reset": True, "skip": True}, {"date": _day(0)},
    {"date": _day(400)},
])
def test_invalid_changes_are_refused(db, giro, fields):
    _contract(db, giro)
    with pytest.raises(mobile_write.MobileWriteError) as error:
        _change(db, **fields)
    assert error.value.status == 400 and db.query("SELECT * FROM planned_changes") == []


def test_unknown_day_is_a_conflict_and_old_changes_are_cleaned(db, giro):
    _contract(db, giro)
    with pytest.raises(mobile_write.MobileWriteError) as error:
        _change(db, due=6, skip=True)
    assert error.value.status == 409
    db.insert("planned_changes", {"contract_key": "miete", "due": _day(-90), "skip": 1})
    db.insert("planned_changes", {"contract_key": "miete", "due": _day(-91), "moved_to": _day(4)})
    _change(db, skip=True)
    assert [r["due"] for r in db.query("SELECT due FROM planned_changes ORDER BY due")] == [_day(-91), _day(5)]


def test_refs_for_every_kind(db, giro):
    saving = db.insert("accounts", {"name": "Sparen", "kind": "tagesgeld", "in_forecast": 0, "created": now_iso()})
    _contract(db, giro)
    db.insert("planned_expenses", {"label": "Reifen", "cents": 30_000, "due_date": _day(4), "account_id": giro, "status": "open",
                                    "since": _day(0)})
    rule = transfers.create(db, db, {"source_id": giro, "target_id": saving, "cents": 5_000,
                                     "day": (date.today() + timedelta(days=3)).day})
    dto = mobile_read._forecast_dto(analytics.forecast(db))
    refs = {u["name"]: u["ref"] for u in dto["upcoming"]}
    assert refs["miete"] == {"kind": "contract", "key": "miete", "due": refs["miete"]["due"], "changed": False}
    assert refs["Reifen"]["kind"] == "planned" and refs["Reifen"]["id"] > 0
    moved = refs["Übertrag an Sparen"]
    assert (moved["kind"], moved["rule_id"], moved["source_id"], moved["target_id"]) == ("transfer", rule["id"], giro, saving)
    assert mobile_read._upcoming_ref({"key": "vorab:2026:1", "kind": "tax"}) == {"kind": "tax"}
    assert mobile_read._upcoming_ref({"key": "paypal-credit:3", "kind": "transfer"}) == {"kind": "paypal"}
    detected = mobile_read._upcoming_ref({"key": "transfer:1:2", "kind": "transfer", "account_id": 1, "target_id": 2, "day": 4})
    assert detected == {"kind": "transfer", "rule_id": None, "detected_key": "transfer:1:2", "source_id": 1, "target_id": 2, "day": 4}


def test_on_the_phone_only_for_visible_contracts_and_accounts(db, monkeypatch):
    s = setup(db, monkeypatch)
    _contract(db, s["shared"], key="gemeinsam")
    _contract(db, s["bens"], key="bens")
    with https_client() as client:
        anna = pair(client, s["anna"], "Annas Handy")
        url, body = "/api/v1/upcoming/change", {"key": "gemeinsam", "due": _day(5)}
        assert client.post(url, json={**body, "amount_cents": -100}, headers=anna).status_code == 200
        assert "gemeinsam" in db.scalar("SELECT text FROM audit_log ORDER BY id DESC LIMIT 1")
        assert client.post(url, json={**body, "key": "bens", "skip": True}, headers=anna).status_code == 404
        assert client.post(url, json={**body, "account_id": s["bens"]}, headers=anna).status_code == 400
        assert client.post(url, json=body, headers=anna).status_code == 400
        assert client.post(url, json={**body, "skip": True}).status_code == 401
        db.execute("UPDATE persons SET is_child = 1 WHERE id = ?", (s["anna"],))
        assert client.post(url, json={**body, "skip": True}, headers=anna).status_code == 403
