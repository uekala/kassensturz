"""Vertrag aus einer Buchung anlegen: Vorschlag, ähnliche Beträge trennen, von selbst enden."""
from datetime import date, timedelta

import pytest
from test_contract_links import _account, _contract_of, _pay
from test_household import pair
from test_mobile_write import https_client, reset_mobile_guards

from kassensturz import contract_links, contracts, household

QUARTER = (280, 189, 97, 6)
MONTH = (100, 70, 40, 10)


@pytest.fixture()
def giro(db):
    return _account(db, "Giro")


def _create(db, tx, **changes):
    d = contract_links.draft(db, tx)
    body = {k: d[k] for k in ("name", "amount_cents", "interval", "next_due", "account_id", "category_id")}
    body["tx_ids"] = [t["id"] for t in d["transactions"] if t["selected"]]
    return contract_links.create(db, tx, {**body, **changes})


def _picked(draft):
    return {t["id"] for t in draft["transactions"] if t["selected"]}


def _state(db):
    rows = db.query("SELECT * FROM contracts ORDER BY key")
    links = db.query("SELECT * FROM contract_links ORDER BY id")
    return ([{**r, "updated": None} for r in rows], links, db.query("SELECT id, contract_key FROM transactions ORDER BY id"))


def _stable(db):
    once = _state(db)
    contracts.detect(db)
    assert _state(db) == once


def _pass_days(db, days):
    """Seit dem Anlegen sind ``days`` Tage ohne Abbuchung vergangen."""
    db.execute("UPDATE transactions SET booking_date = date(booking_date, ?)", (f"-{days} days",))
    db.execute("UPDATE contracts SET next_due = date(next_due, ?), last_date = date(last_date, ?)", (f"-{days} days",) * 2)
    contracts.detect(db)


def test_two_policies_with_similar_amounts_stay_apart(db, giro):
    first = [_pay(db, giro, d, -10000, "Erfundene Versicherung") for d in QUARTER]
    second = [_pay(db, giro, d - 3, -9800, "Erfundene Versicherung") for d in QUARTER[1:]]
    contracts.detect(db)

    draft = contract_links.draft(db, first[-1])
    assert _picked(draft) == set(first) and len(draft["transactions"]) == 7
    assert (draft["amount_cents"], draft["interval"], draft["future"]["by"]) == (-10000, "vierteljährlich", "amount")

    a = _create(db, first[-1])["contract_key"]
    assert db.scalar("SELECT tol_cents FROM contract_links WHERE contract_key = ? AND series_key IS NOT NULL", (a,)) == 99
    b = _create(db, second[-1])["contract_key"]
    _stable(db)
    later = [_pay(db, giro, 0, -10000, "Erfundene Versicherung"), _pay(db, giro, 0, -9800, "Erfundene Versicherung")]
    contracts.detect(db)
    assert {_contract_of(db, t) for t in (*first, later[0])} == {a}
    assert {_contract_of(db, t) for t in (*second, later[1])} == {b}
    amounts = {c["key"]: (c["amount_cents"], c["count"]) for c in contracts.list_contracts(db)}
    assert amounts == {a: (-10000, 5), b: (-9800, 4)}
    _stable(db)


def test_seventeen_cents_apart_are_two_contracts(db, giro):
    first = [_pay(db, giro, d, -2500, "Erfundene Police") for d in MONTH]
    second = [_pay(db, giro, d, -2483, "Erfundene Police") for d in MONTH]
    a = _create(db, first[0])["contract_key"]
    b = _create(db, second[0])["contract_key"]
    assert {_contract_of(db, t) for t in first} == {a}
    assert {_contract_of(db, t) for t in second} == {b}
    assert len(contracts.list_contracts(db)) == 2


def test_splitting_a_series_already_assigned_by_hand(db, giro):
    """Beide Reihen hingen an einem Vertrag; der neue nimmt seine mit, der andere behält den Rest samt künftigen."""
    first = [_pay(db, giro, d, -10000, "Erfundene Versicherung") for d in QUARTER]
    second = [_pay(db, giro, d - 30, -9800, "Erfundene Versicherung") for d in QUARTER[:3]]
    db.insert("contracts", {"key": "manual:alt", "name": "Alt", "kind": "expense", "interval": "vierteljährlich",
                            "amount_cents": -9800, "status": "confirmed", "active": 1, "manual": 1, "account_id": giro})
    contract_links.assign(db, second[-1], "manual:alt", series=True)
    assert {_contract_of(db, t) for t in first} == {"manual:alt"}

    new = _create(db, first[-1], tx_ids=first)["contract_key"]
    later = _pay(db, giro, 0, -9800, "Erfundene Versicherung")
    contracts.detect(db)

    assert {_contract_of(db, t) for t in first} == {new}
    assert {_contract_of(db, t) for t in (*second, later)} == {"manual:alt"}
    _stable(db)


def test_contract_number_becomes_the_search_word(db, giro):
    first = [_pay(db, giro, d, -3000, "Erfundener Anbieter", purpose=f"Vertrag KV-778812 vom {d:02d}.10.2026") for d in MONTH]
    second = [_pay(db, giro, d, -3000, "Erfundener Anbieter", purpose="Vertrag KV-990011") for d in MONTH]
    draft = contract_links.draft(db, first[0])
    assert _picked(draft) == set(first)
    assert draft["future"] == {"by": "word", "pattern": "kv-778812"}
    key = _create(db, first[0])["contract_key"]
    later = _pay(db, giro, 0, -3200, "Erfundener Anbieter", purpose="KV-778812 neuer Preis")
    other = _pay(db, giro, 0, -55000, "Erfundener Anbieter", purpose="KV-778812 Gerät")
    contracts.detect(db)
    assert {_contract_of(db, t) for t in (*first, later)} == {key}
    assert _contract_of(db, second[0]) != key and _contract_of(db, other) != key
    assert db.scalar("SELECT amount_cents FROM contracts WHERE key = ?", (key,)) == -3200
    _stable(db)


def test_dates_are_no_contract_number():
    text = "Rate 01.10.2026 2026-10 10/2026 20261001 01102026 2026 01.10.2026-31.12.2026"
    assert contract_links._numbers(text) == set()
    assert contract_links._numbers("VS-Nr. 4711/0815, Haftpflicht") == {"4711/0815"}


def test_new_phone_instalment_beside_the_tariff(db, giro):
    tariff = [_pay(db, giro, d, -2000, "Erfundenes Telefon") for d in MONTH]
    rate = _pay(db, giro, 8, -2400, "Erfundenes Telefon")
    assert _picked(contract_links.draft(db, rate)) == {rate}
    assert _picked(contract_links.draft(db, tariff[0])) == set(tariff)


def test_price_rise_belongs_to_the_same_contract(db, giro):
    old = [_pay(db, giro, d, -3000) for d in (130, 100, 70)]
    new = [_pay(db, giro, d, -3300) for d in (40, 10)]
    draft = contract_links.draft(db, new[-1])
    assert _picked(draft) == {*old, *new}
    assert (draft["amount_cents"], draft["interval"]) == (-3300, "monatlich")


def test_single_payment_becomes_a_yearly_contract(db, giro):
    tx = _pay(db, giro, 20, -41238, "Erfundene Police", purpose="Rechnung 88123456")
    draft = contract_links.draft(db, tx)
    assert (draft["interval"], draft["future"]["by"], draft["ended"]) == ("jährlich", "amount", False)
    key = _create(db, tx)["contract_key"]
    row = db.one("SELECT * FROM contracts WHERE key = ?", (key,))
    assert (row["interval"], row["count"], row["active"], row["match_pattern"]) == ("jährlich", 1, 1, None)
    assert row["next_due"] > date.today().isoformat()
    _stable(db)


def test_same_amount_left_out_means_no_guessing(db, giro):
    txs = [_pay(db, giro, d, -1500) for d in MONTH]
    result = _create(db, txs[-1], tx_ids=txs[1:])
    assert result["future"]["by"] == "none"
    later = _pay(db, giro, 0, -1500)
    contracts.detect(db)
    assert {_contract_of(db, t) for t in txs[1:]} == {result["contract_key"]}
    assert _contract_of(db, later) != result["contract_key"]


def test_form_values_hold_until_the_next_payment(db, giro):
    other = _account(db, "Zweitkonto")
    txs = [_pay(db, giro, d, -3000) for d in MONTH]
    due = (date.today() + timedelta(days=25)).isoformat()
    key = _create(db, txs[0], amount_cents=-3100, next_due=due, account_id=other)["contract_key"]
    contracts.detect(db)
    c = next(c for c in contracts.list_contracts(db) if c["key"] == key)
    assert (c["amount_cents"], c["next_due"], c["account_id"]) == (-3100, due, other)
    _pay(db, giro, 0, -3050)
    contracts.detect(db)
    c = next(c for c in contracts.list_contracts(db) if c["key"] == key)
    assert c["amount_cents"] == -3050 and c["next_due"] != due


def test_form_values_survive_a_booking_day_moved_by_the_bank(db, giro):
    txs = [_pay(db, giro, d, -3000) for d in MONTH]
    due = (date.today() + timedelta(days=25)).isoformat()
    key = _create(db, txs[-1], amount_cents=-3100, next_due=due)["contract_key"]
    moved = (date.today() - timedelta(days=9)).isoformat()
    db.update("transactions", "id", txs[-1], {"booking_date": moved})
    contracts.detect(db)
    row = db.one("SELECT amount_cents, next_due, last_date FROM contracts WHERE key = ?", (key,))
    assert row == {"amount_cents": -3100, "next_due": due, "last_date": moved}
    _stable(db)


def test_ends_by_itself_and_comes_back(db, giro):
    txs = [_pay(db, giro, d, -3000) for d in MONTH]
    key = _create(db, txs[0])["contract_key"]
    db.insert("contracts", {"key": "manual:alt", "name": "Alt", "kind": "expense", "interval": "monatlich", "amount_cents": -100,
                            "next_due": date.today().isoformat(), "status": "confirmed", "active": 1, "manual": 1})
    running = lambda: {c["key"] for c in contracts.list_contracts(db) if contracts.is_running(c, date.today())}  # noqa: E731
    assert running() == {key, "manual:alt"}
    _pass_days(db, 30)
    assert key in running()
    _pass_days(db, 20)
    assert running() == {"manual:alt"}
    assert not [u for u in contracts.upcoming(db, date.today(), date.today() + timedelta(days=90)) if u["key"] == key]
    _stable(db)
    _pay(db, giro, 0, -3000)
    contracts.detect(db)
    assert key in running()


def test_longest_search_word_wins_and_leaves_no_ghost(db, giro):
    for key, word in (("manual:lang", "erfundener strom"), ("manual:kurz", "strom")):
        db.insert("contracts", {"key": key, "name": key, "kind": "expense", "interval": "monatlich", "amount_cents": -3000,
                                "status": "confirmed", "active": 1, "manual": 1, "match_pattern": word})
    txs = [_pay(db, giro, d, -3000) for d in MONTH]
    contracts.detect(db)
    assert {_contract_of(db, t) for t in txs} == {"manual:lang"}
    assert {c["key"]: c["count"] for c in contracts.list_contracts(db)} == {"manual:lang": 4, "manual:kurz": 0}


def test_old_payments_count_too(db, giro):
    txs = [_pay(db, giro, d, -30000, "Erfundene Police") for d in (1100, 735, 370, 5)]
    key = _create(db, txs[-1])["contract_key"]
    assert db.one("SELECT count, interval FROM contracts WHERE key = ?", (key,)) == {"count": 4, "interval": "jährlich"}
    _stable(db)


def test_web_api_and_deleting_frees_the_bookings(client, db, giro):
    txs = [_pay(db, giro, d, -3000) for d in MONTH]
    url = f"/api/transactions/{txs[0]}/contract"
    assert client.get(url).json()["assignable"]
    draft = client.get(f"{url}/draft", params={"tx_ids": str(txs[0])}).json()
    assert _picked(draft) == {txs[0]} and draft["interval"] == "jährlich"
    body = {"name": "Strom", "amount_cents": -3000, "interval": "monatlich", "next_due": date.today().isoformat(), "tx_ids": txs}
    for wrong in ({"amount_cents": 3000}, {"tx_ids": txs[1:]}, {"tx_ids": [*txs, 99999]}, {"tx_ids": "1"}, {"interval": "nie"},
                  {"name": " "}, {"category_id": 99999}, {"account_id": 99999}, {"foo": 1}, {"next_due": None}):
        assert client.post(url, json={**body, **wrong}).status_code == 400, wrong
    assert client.get(f"{url}/draft", params={"tx_ids": "x"}).status_code == 400
    assert not db.query("SELECT 1 FROM contracts") and not db.query("SELECT 1 FROM contract_links")
    done = client.post(url, json=body)
    assert done.status_code == 200 and done.json()["count"] == 4
    assert "Vertrag „Strom“ angelegt, mit 4 Buchungen" in db.scalar("SELECT text FROM audit_log ORDER BY id DESC")

    assert client.delete(f"/api/contracts/{done.json()['contract_key']}").status_code == 200
    assert not db.query("SELECT 1 FROM contract_links")
    assert {_contract_of(db, t) for t in txs} == {None}


def test_transfer_is_refused(client, db, giro):
    tx = _pay(db, giro, 5, -3000, is_transfer=1)
    assert client.get(f"/api/transactions/{tx}/contract/draft").status_code == 400
    assert client.post(f"/api/transactions/{tx}/contract", json={"name": "X", "amount_cents": -3000, "interval": "monatlich",
                       "next_due": date.today().isoformat(), "tx_ids": [tx]}).status_code == 400


def test_phone_sees_and_takes_only_its_own(db, monkeypatch, giro):
    reset_mobile_guards(monkeypatch)
    anna = household.create_person(db, {"name": "Anna"})["id"]
    ben = household.create_person(db, {"name": "Ben"})["id"]
    bens = _account(db, "Bens Konto", owner_person_id=ben)
    mine = [_pay(db, giro, d, -3000) for d in MONTH]
    hidden = _pay(db, bens, 25, -3000)
    body = {"name": "Strom", "amount_cents": -3000, "interval": "monatlich", "next_due": date.today().isoformat(), "tx_ids": mine}
    with https_client() as client:
        headers = pair(client, anna, "Annas Handy")
        url = f"/api/v1/transactions/{mine[0]}/contract"
        assert hidden not in {t["id"] for t in client.get(f"{url}/draft", headers=headers).json()["transactions"]}
        assert client.get(f"/api/v1/transactions/{hidden}/contract/draft", headers=headers).status_code == 404
        assert client.post(f"/api/v1/transactions/{hidden}/contract", headers=headers, json=body).status_code == 404
        assert client.post(url, headers=headers, json={**body, "tx_ids": [*mine, hidden]}).status_code == 400
        assert client.post(url, headers=headers, json={**body, "account_id": bens}).status_code == 400
        done = client.post(url, headers=headers, json=body)
        assert done.status_code == 200 and done.json()["count"] == 4
        assert _contract_of(db, hidden) is None
