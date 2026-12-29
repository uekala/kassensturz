"""Wert einer Immobilie zusätzlich in Landeswährung: Rechnung, Kursabruf, Kontoart, Web und App."""
import re
from datetime import datetime, timedelta

import pytest
from conftest import ROOT


def _chart(rate, stamp=1798545600):  # 29.12.2026, 12 Uhr UTC
    return {"chart": {"result": [{"meta": {"regularMarketPrice": rate, "regularMarketTime": stamp}}]}}


@pytest.fixture
def quotes(monkeypatch):
    """Kursdienst ohne Netz: Kurse je Kürzel; fehlt eines, scheitert der Abruf."""
    from kassensturz import holdings

    state = {"rates": {"TRY": 50.1234, "CHF": 0.93}, "asked": []}

    def fake(url, params=None):
        currency = re.search(r"EUR([A-Z]{3})=X", url).group(1)
        state["asked"].append(currency)
        if currency not in state["rates"]:
            raise holdings.PriceError("Der Kursdienst ist nicht erreichbar.")
        return _chart(state["rates"][currency])

    monkeypatch.setattr(holdings, "_get_json", fake)
    return state


def _house(client, **extra):
    aid = client.post("/api/accounts", json={"name": "KS-Ferienwohnung", "kind": "immobilie"} | extra).json()["id"]
    client.post(f"/api/accounts/{aid}/balance", json={"balance_cents": 10_000_000})
    return aid


def _account(client, aid):
    return next(a for a in client.get("/api/accounts").json() if a["id"] == aid)


def test_conversion_rounds_half_up_to_whole_units():
    from kassensturz.landeswaehrung import convert

    assert convert(10_000_000, 50.1234) == 5_012_340
    assert convert(100, 2.5) == 3 and convert(100, 0.5) == 1 and convert(100, 1.4999) == 1
    assert convert(100, 1.005) == 1 and convert(0, 50.0) == 0


def test_local_value_next_to_the_euro_value(client, db, quotes):
    aid = _house(client, local_currency="TRY")
    a = _account(client, aid)
    assert a["balance_now"] == 10_000_000
    assert a["local_value"] == {"currency": "TRY", "amount": 5_012_340, "rate": 50.1234, "rate_on": "2026-12-29"}
    assert quotes["asked"] == ["TRY"]  # nur das Kürzel, und nur einmal
    assert client.patch(f"/api/accounts/{aid}", json={"local_currency": None}).status_code == 200
    assert _account(client, aid)["local_value"] is None


def test_only_known_currencies_and_only_for_real_estate(client, db, quotes):
    aid = _house(client)
    for wrong in ("XXX", "try", "../x", 5):
        assert client.patch(f"/api/accounts/{aid}", json={"local_currency": wrong}).status_code == 400
    assert quotes["asked"] == []
    giro = client.post("/api/accounts", json={"name": "KS-Giro", "kind": "giro", "local_currency": "TRY"}).json()["id"]
    assert db.scalar("SELECT local_currency FROM accounts WHERE id = ?", (giro,)) is None
    client.patch(f"/api/accounts/{aid}", json={"local_currency": "TRY"})
    client.patch(f"/api/accounts/{aid}", json={"kind": "fahrzeug"})
    assert db.scalar("SELECT local_currency FROM accounts WHERE id = ?", (aid,)) is None


def test_failed_fetch_keeps_the_last_rate_and_waits(client, db, quotes):
    from kassensturz import landeswaehrung as lw

    aid = _house(client, local_currency="TRY")
    now = datetime.now()
    assert lw.due(db, now) == [] and lw.due(db, now + timedelta(hours=7)) == ["TRY"]
    quotes["rates"].clear()
    assert lw.refresh(db, ["TRY"]) == 0
    assert _account(client, aid)["local_value"]["amount"] == 5_012_340
    assert lw.due(db, now) == [] and lw.due(db, now + timedelta(hours=2)) == ["TRY"]


@pytest.mark.parametrize("rate", [None, 0, -1, True, float("nan"), float("inf"), "50"])
def test_a_useless_rate_is_a_failure(client, db, quotes, rate):
    quotes["rates"]["TRY"] = rate
    aid = _house(client, local_currency="TRY")
    assert _account(client, aid)["local_value"] == {"currency": "TRY", "amount": None, "rate": None, "rate_on": None}


def test_without_a_value_there_is_no_amount(client, db, quotes):
    aid = client.post("/api/accounts", json={"name": "KS-Haus", "kind": "immobilie", "local_currency": "CHF"}).json()["id"]
    value = _account(client, aid)["local_value"]
    assert value["amount"] is None and value["rate"] == 0.93


def test_old_database_gets_the_column(db):
    from kassensturz import db as dbmod

    path = db.path
    db.execute("ALTER TABLE accounts DROP COLUMN local_currency")
    db.execute("DROP TABLE fx_rates")
    db.execute("INSERT INTO accounts(name, kind, balance_cents) VALUES('KS-Alt', 'immobilie', 5)")
    db.execute("PRAGMA user_version = 35")
    again = dbmod.reset_db_for_tests(path)
    assert again.one("SELECT balance_cents, local_currency FROM accounts WHERE name = 'KS-Alt'") == {
        "balance_cents": 5, "local_currency": None}
    assert again.query("SELECT * FROM fx_rates") == [] and again.scalar("PRAGMA user_version") == dbmod.SCHEMA_VERSION


def test_from_the_phone(db, monkeypatch, quotes):
    from test_household import pair
    from test_mobile_write import https_client, reset_mobile_guards

    from kassensturz import household

    reset_mobile_guards(monkeypatch)
    anna = household.create_person(db, {"name": "Anna"})["id"]
    with https_client() as client:
        phone = pair(client, anna, "Annas Handy")
        aid = client.post("/api/v1/accounts", headers=phone, json={"name": "KS-Haus", "kind": "immobilie"}).json()["account"]["id"]
        client.put(f"/api/v1/accounts/{aid}/value", headers=phone, json={"value_cents": 10_000_000})
        url = f"/api/v1/accounts/{aid}"
        got = client.patch(url, headers=phone, json={"local_currency": "TRY"})
        assert got.status_code == 200 and got.json()["account"]["local_value"]["amount"] == 5_012_340
        overview = client.get("/api/v1/overview", headers=phone).json()
        item = next(a for a in overview["accounts"] if a["id"] == aid)
        assert item["local_value"]["amount"] == 5_012_340 and item["balance_cents"] == 10_000_000
        assert client.patch(url, headers=phone, json={"local_currency": "XXX"}).status_code == 400
        car = client.post("/api/v1/accounts", headers=phone, json={"name": "KS-Auto", "kind": "fahrzeug"}).json()["account"]["id"]
        assert client.patch(f"/api/v1/accounts/{car}", headers=phone, json={"local_currency": "TRY"}).status_code == 400


def test_web_and_app_offer_the_same_currencies():
    from kassensturz.landeswaehrung import CURRENCIES

    core = (ROOT / "kassensturz/app/kassensturz/static/js/core.js").read_text(encoding="utf-8")
    block = core.split("LOCAL_CURRENCIES = {", 1)[1].split("}", 1)[0]
    assert sorted(re.findall(r"\b([A-Z]{3}): \"", block)) == sorted(CURRENCIES)
    dart = (ROOT / "mobile/app/lib/core/local_currency.dart").read_text(encoding="utf-8")
    assert sorted(re.findall(r"^  '([A-Z]{3})': \(", dart, re.M)) == sorted(CURRENCIES)
