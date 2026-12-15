"""Buchungen von Hand einem Vertrag zuordnen, auch über Konten hinweg."""
from datetime import date, timedelta

import pytest
from kassensturz.db import now_iso
from test_household import pair
from test_mobile_write import https_client, reset_mobile_guards

from kassensturz import contract_links, contracts, household


def _account(db, name, **extra):
    return db.insert("accounts", {"name": name, "kind": "giro", "created": now_iso(), **extra})


def _pay(db, account, days_ago, cents, name="Erfundener Strom", **extra):
    return db.insert("transactions", {"account_id": account, "amount_cents": cents, "counterparty": name,
                                      "booking_date": (date.today() - timedelta(days=days_ago)).isoformat(),
                                      "created": now_iso(), **extra})


def _detect_back_then(db, days):
    """Die Erkennung lief schon, als die bisherigen Buchungen neu waren; seitdem sind ``days`` Tage vergangen."""
    contracts.detect(db)
    db.execute("UPDATE transactions SET booking_date = date(booking_date, ?)", (f"-{days} days",))
    contracts.detect(db)


def _contract_of(db, tx):
    return db.scalar("SELECT contract_key FROM transactions WHERE id = ?", (tx,))


@pytest.fixture()
def switched(db):
    """Vier Zahlungen vom alten Konto, danach bucht der Anbieter unter anderem Namen vom neuen ab."""
    old, new = _account(db, "Altes Konto"), _account(db, "Neues Konto")
    before = [_pay(db, old, d, -8500) for d in (100, 70, 40, 10)]
    _detect_back_then(db, 90)
    after = [_pay(db, new, d, -8700, "SWK Abrechnung") for d in (70, 40, 10)]
    contracts.detect(db)
    return {"old": old, "new": new, "before": before, "after": after, "key": _contract_of(db, before[0])}


def test_series_from_another_account_continues_the_contract(db, switched):
    assert len(db.query("SELECT key FROM contracts")) == 2
    assert db.scalar("SELECT active FROM contracts WHERE key = ?", (switched["key"],)) == 0

    result = contract_links.assign(db, switched["after"][0], switched["key"], series=True)

    assert result["count"] == 2
    row = db.one("SELECT * FROM contracts")
    assert row["key"] == switched["key"] and row["name"] == "Erfundener Strom"
    assert (row["active"], row["count"], row["amount_cents"], row["status"]) == (1, 7, -8700, "confirmed")
    assert row["account_id"] == switched["new"]
    assert row["next_due"] > date.today().isoformat()
    # Die nächste Abbuchung kommt von selbst dazu, und ein weiterer Lauf ändert nichts.
    later = _pay(db, switched["new"], 0, -8700, "SWK Abrechnung")
    contracts.detect(db)
    once = db.one("SELECT * FROM contracts")
    contracts.detect(db)
    assert _contract_of(db, later) == switched["key"]
    assert {**db.one("SELECT * FROM contracts"), "updated": None} == {**once, "updated": None}


def test_single_payment_from_another_account_fills_the_gap(db):
    main, other = _account(db, "Giro"), _account(db, "Zweitkonto")
    regular = [_pay(db, main, d, -3000) for d in (160, 130, 100, 70, 10)]
    odd = _pay(db, other, 40, -3000, "Ganz anderer Name")
    contracts.detect(db)
    key = _contract_of(db, regular[0])
    assert _contract_of(db, odd) is None

    contract_links.assign(db, odd, key)
    contracts.detect(db)

    row = db.one("SELECT * FROM contracts")
    assert _contract_of(db, odd) == key
    assert (row["count"], row["amount_cents"], row["account_id"]) == (6, -3000, main)


def test_back_payment_belongs_to_the_contract_but_changes_no_forecast(db):
    main, other = _account(db, "Giro"), _account(db, "Zweitkonto")
    regular = [_pay(db, main, d, -8500) for d in (130, 100, 70, 40, 10)]
    contracts.detect(db)
    key = _contract_of(db, regular[0])
    due = db.scalar("SELECT next_due FROM contracts")
    extra = _pay(db, other, 3, -31000, "Nachzahlung Energie")

    contract_links.assign(db, extra, key)

    row = db.one("SELECT * FROM contracts")
    assert _contract_of(db, extra) == key
    assert (row["amount_cents"], row["next_due"], row["prev_amount_cents"], row["account_id"]) == (-8500, due, None, main)


def test_unassigning_restores_what_the_detection_found(db, switched):
    own = _contract_of(db, switched["after"][0])
    contract_links.assign(db, switched["after"][1], switched["key"], series=True)
    assert contract_links.info(db, switched["after"][0])["link"] == "series"

    contract_links.assign(db, switched["after"][0], None)

    assert {_contract_of(db, t) for t in switched["after"]} == {own}
    assert {_contract_of(db, t) for t in switched["before"]} == {switched["key"]}
    assert not db.query("SELECT * FROM contract_links")


def test_manual_contract_without_pattern_takes_bookings_and_lets_go(db):
    main, other = _account(db, "Giro"), _account(db, "Zweitkonto")
    db.insert("contracts", {"key": "manual:x", "name": "Versicherung", "kind": "expense", "interval": "jährlich", "manual": 1,
                            "amount_cents": -41200, "status": "confirmed", "active": 1, "account_id": main, "next_due": "2020-01-01"})
    tx = _pay(db, other, 20, -42000, "HUK")
    contract_links.assign(db, tx, "manual:x")
    row = db.one("SELECT * FROM contracts")
    assert (row["amount_cents"], row["count"], row["account_id"]) == (-42000, 1, other)
    assert row["next_due"] > date.today().isoformat()

    contract_links.assign(db, tx, None)
    assert _contract_of(db, tx) is None


def test_mixed_merchant_only_takes_nearly_the_same_amount(db):
    main = _account(db, "Giro")
    old = [_pay(db, main, d, -999, "Musikdienst") for d in (100, 70, 40, 10)]
    _detect_back_then(db, 60)
    music = _pay(db, main, 40, -999, "PayPal Europe")
    again = _pay(db, main, 9, -999, "PayPal Europe")
    others = [_pay(db, main, d, c, "PayPal Europe") for d, c in ((35, -1199), (30, -4999), (20, -2500), (12, -750))]
    contracts.detect(db)
    key = _contract_of(db, old[0])
    assert contract_links.info(db, music)["series_count"] == 1
    contract_links.assign(db, music, key, series=True)
    assert _contract_of(db, again) == key
    assert all(_contract_of(db, t) != key for t in others)


def test_parallel_payments_stay_two_contracts(db):
    a, b = _account(db, "Giro"), _account(db, "Zweitkonto")
    one = [_pay(db, a, d, -50000, "Vermieter") for d in (100, 70, 40, 10)]
    two = [_pay(db, b, d, -50000, "Hausverwaltung") for d in (99, 69, 39, 9)]
    contracts.detect(db)
    with pytest.raises(contract_links.LinkError) as error:
        contract_links.assign(db, two[0], _contract_of(db, one[0]), series=True)
    assert error.value.status == 409
    assert not db.query("SELECT * FROM contract_links")


def test_link_survives_a_changing_amount_key(db):
    """Verträge bei gemischten Händlern tragen den Betrag im Schlüssel; eine Zuordnung hält sie trotzdem zusammen."""
    main, other = _account(db, "Giro"), _account(db, "Zweitkonto")
    subs = [_pay(db, main, d, -1000, "Kaufhaus") for d in (100, 70, 40, 10)]
    for d, cents in ((95, -5100), (21, -7200), (5, -2300)):
        _pay(db, main, d, cents, "Kaufhaus")
    contracts.detect(db)
    key = _contract_of(db, subs[0])
    assert key.endswith(":-1000")
    linked = _pay(db, other, 130, -1000, "Anderer Name")
    contract_links.assign(db, linked, key)
    # Der Preis steigt leicht: Der mittlere Betrag und damit der Schlüssel der Reihe wandern.
    more = [_pay(db, main, d, -1030, "Kaufhaus") for d in (190, 160, 220, 250, 280)]
    contracts.detect(db)
    assert {_contract_of(db, t) for t in (*subs, linked)} == {key}
    assert {_contract_of(db, t) for t in more} == {key}
    assert [c["key"] for c in db.query("SELECT key FROM contracts")] == [key]


def test_wrong_assignments_are_refused(db, switched):
    income = _pay(db, switched["old"], 5, 200000, "Arbeitgeber")
    transfer = _pay(db, switched["old"], 5, -8500, "Ich", is_transfer=1)
    for tx, key, status in ((income, switched["key"], 400), (transfer, switched["key"], 400),
                            (switched["after"][0], "gibt-es-nicht", 404), (999999, switched["key"], 404)):
        with pytest.raises(contract_links.LinkError) as error:
            contract_links.assign(db, tx, key)
        assert error.value.status == status


def test_deleting_an_account_takes_its_links_along(db, switched):
    from kassensturz import ledger

    contract_links.assign(db, switched["after"][2], switched["key"])
    ledger.delete_account(db, switched["new"])
    assert not db.query("SELECT * FROM contract_links")


def test_web_api(client, db, switched):
    tx = switched["after"][2]
    info = client.get(f"/api/transactions/{tx}/contract").json()
    assert info["assignable"] and info["series_count"] == 2
    assert {c["account_name"] for c in info["choices"]} == {"Altes Konto", "Neues Konto"}
    done = client.put(f"/api/transactions/{tx}/contract", json={"contract_key": switched["key"], "series": True})
    assert done.status_code == 200 and done.json()["count"] == 2
    assert client.get(f"/api/transactions/{tx}/contract").json()["contract_name"] == "Erfundener Strom"
    assert "Vertrag „Erfundener Strom“, auch 2 weitere" in db.scalar("SELECT text FROM audit_log ORDER BY id DESC")
    assert client.put(f"/api/transactions/{tx}/contract", json={}).status_code == 400
    assert client.put(f"/api/transactions/{tx}/contract", json={"contract_key": None}).status_code == 200


def test_phone_only_offers_what_the_person_sees(db, monkeypatch, switched):
    reset_mobile_guards(monkeypatch)
    anna = household.create_person(db, {"name": "Anna"})["id"]
    ben = household.create_person(db, {"name": "Ben"})["id"]
    bens = _account(db, "Bens Konto", owner_person_id=ben)
    private = [_pay(db, bens, d, -2500, "Bens Verein") for d in (100, 70, 40, 10)]
    contracts.detect(db)
    tx, hidden = switched["after"][1], _contract_of(db, private[0])
    with https_client() as client:
        headers = pair(client, anna, "Annas Handy")
        url = f"/api/v1/transactions/{tx}/contract"
        info = client.get(url, headers=headers).json()
        assert switched["key"] in {c["key"] for c in info["choices"]}
        assert hidden not in {c["key"] for c in info["choices"]}
        assert client.put(url, headers=headers, json={"contract_key": hidden}).status_code == 404
        assert client.get(f"/api/v1/transactions/{private[0]}/contract", headers=headers).status_code == 404
        assert client.put(url, headers=headers, json={"contract_key": switched["key"], "foo": 1}).status_code == 400
        done = client.put(url, headers=headers, json={"contract_key": switched["key"], "series": True})
        assert done.status_code == 200 and done.json() == {"contract_key": switched["key"], "count": 2}
        assert client.get(url, headers=headers).json()["link"] == "series"
