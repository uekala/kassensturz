"""Vorabpauschale – nur erfundene Daten, der Kursdienst ist nachgestellt."""
from datetime import date

import pytest
from test_household import home, pair  # noqa: F401
from test_mobile_write import https_client

from kassensturz import analytics, calendar_feed, holdings, steuer, vorab

TODAY = date(2026, 12, 23)
ISIN = "IE00TEST0001"


def _fund(db, depot, quantity=100, value=1_000_000, isin=ISIN, source="hand", symbol="TEST.DE", name="Erfundener ETF"):
    return db.insert("holdings", {"account_id": depot, "source": source, "kind": "wertpapier", "isin": isin, "symbol": symbol,
                                  "name": name, "quantity": quantity, "value_cents": value})


def _quote(db, year=2026, **extra):
    db.set_setting(vorab.QUOTES_KEY, {ISIN: {"year": year, "on": TODAY.isoformat(), "type": "ETF", "start": 80.0, "end": 100.0,
                                             "div": 0, **extra}})


@pytest.fixture
def depot(db):
    giro = db.insert("accounts", {"name": "Testgiro", "kind": "giro", "bank": "Musterbank", "balance_cents": 100_000,
                                  "balance_date": "2020-01-01"})
    return giro, db.insert("accounts", {"name": "Testdepot", "kind": "depot", "bank": "Musterbank"})


def test_the_estimate_follows_the_law(db, depot):
    giro, acc = depot
    _fund(db, acc)
    _quote(db)
    o = vorab.overview(db, db, TODAY)
    # Wert am Jahresanfang 8.000 € × 3,20 % × 70 % = 179,20 €, davon 70 % steuerpflichtig, darauf 26,375 %.
    assert (o["year"], o["due"], o["items"][0]["vorab_cents"], o["taxable_cents"]) == (2026, "2027-01-04", 17920, 12544)
    assert (o["tax_cents"], o["groups"][0]["payer_id"], o["upper_limit"]) == (3308, giro, True)


@pytest.mark.parametrize(("extra", "cents"), [
    ({"start": 99.5}, 5000),                 # höchstens der Zuwachs: 0,50 € je Anteil
    ({"start": 110.0}, 0),                   # Verlust im Jahr
    ({"div": 1.0}, 7920),                    # Ausschüttungen mindern
    ({"div": 5.0}, 0),
    ({"start": 99.5, "div": 1.0}, 5000),     # Zuwachs samt Ausschüttung ist die Grenze
])
def test_gain_and_distributions_limit_the_amount(db, depot, extra, cents):
    _fund(db, depot[1])
    _quote(db, **extra)
    assert vorab.overview(db, db, TODAY)["items"][0]["vorab_cents"] == cents


def test_single_shares_and_crypto_do_not_count(db, depot):
    _fund(db, depot[1])
    _quote(db, type="EQUITY")
    db.insert("holdings", {"account_id": depot[1], "source": "hand", "kind": "krypto", "symbol": "testcoin", "name": "Testcoin",
                           "quantity": 1, "value_cents": 500})
    assert vorab.overview(db, db, TODAY)["items"] == []


def test_shares_bought_during_the_year_count_for_their_months(db, depot):
    acc = depot[1]
    _fund(db, acc)
    _quote(db)
    key = f"{acc}:{ISIN}"
    vorab.set_position(db, db, {"key": key, "exempt_percent": 30, "start_quantity": 0})
    assert vorab.overview(db, db, TODAY)["items"][0]["vorab_cents"] == round(17920 * 6.5 / 12)
    # Aus dem Export: 60 Anteile vorher, 60 im Juli dazu, 20 verkauft (die ältesten zuerst).
    db.execute("UPDATE holdings SET source = 'datei'")
    for n, (day, shares) in enumerate([("2025-05-02", 60), ("2026-07-01", 60), ("2026-09-01", -20)]):
        db.insert("depot_trades", {"account_id": acc, "source_id": str(n), "on_date": day, "symbol": ISIN, "shares": shares})
    item = vorab.overview(db, db, TODAY)["items"][0]
    assert (item["basis"], item["vorab_cents"]) == ("trades", round(179.2 * (40 + 60 * 0.5)))


def test_the_exemption_order_covers_first(db, depot):
    giro, acc = depot
    _fund(db, acc)
    _quote(db)
    steuer.save_order(db, db, {"bank": "Musterbank", "cents": 10000, "account_ids": [giro, acc]})
    g = vorab.overview(db, db, TODAY)["groups"][0]
    assert (g["covered_cents"], g["tax_cents"], g["payer_id"]) == (10000, round(2544 * 0.26375), giro)
    steuer.save_order(db, db, {"bank": "Musterbank", "cents": 50000, "account_ids": [giro, acc]}, steuer._orders(db)[0]["id"])
    assert vorab.overview(db, db, TODAY)["tax_cents"] == 0
    assert vorab.upcoming(db, [giro], TODAY, date(2027, 2, 1), TODAY) == []


def test_church_tax_rate():
    assert vorab.tax_rate(0) == pytest.approx(0.26375)
    assert vorab.tax_rate(8) == pytest.approx(0.278186, abs=1e-5)
    assert vorab.tax_rate(9) == pytest.approx(0.279951, abs=1e-5)


def test_forecast_and_calendar_expect_the_debit_until_it_is_booked(db, depot, monkeypatch):
    giro, acc = depot
    _fund(db, acc)
    _quote(db)

    class Day(date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 23)

    monkeypatch.setattr(analytics, "date", Day)
    mine = [u for u in analytics.forecast(db)["upcoming"] if u["key"].startswith("vorab:")]
    assert [(u["date"], u["amount_cents"], u["account_id"]) for u in mine] == [("2027-01-04", -3308, giro)]
    monkeypatch.setattr(calendar_feed, "date", Day)
    # Nach dem Termin noch offen: steht auf dem nächsten Tag, ab Februar nicht mehr.
    late = vorab.upcoming(db, [giro], date(2027, 1, 13), date(2027, 2, 20), date(2027, 1, 12))
    assert [(u["date"], u["overdue"]) for u in late] == [("2027-01-13", True)]
    assert vorab.upcoming(db, [giro], date(2027, 2, 2), date(2027, 3, 1), date(2027, 2, 1)) == []
    db.insert("transactions", {"account_id": giro, "booking_date": "2027-01-11", "amount_cents": -3300, "counterparty": "Musterbank",
                               "purpose": "Steuer Vorabpauschale 2026", "source": "manual", "created": "2027-01-11"})
    assert vorab.upcoming(db, [giro], date(2027, 1, 13), date(2027, 2, 20), date(2027, 1, 12)) == []
    assert vorab.overview(db, db, date(2027, 1, 12))["groups"][0]["booked_cents"] == 3300


def test_without_a_matching_account_nothing_is_planned(db):
    giro = db.insert("accounts", {"name": "Testgiro", "kind": "giro", "bank": "Andere Bank"})
    _fund(db, db.insert("accounts", {"name": "Testdepot", "kind": "depot", "bank": "Musterbank"}))
    _quote(db)
    assert vorab.overview(db, db, TODAY)["groups"][0]["payer"] is None
    assert vorab.upcoming(db, [giro], TODAY, date(2027, 2, 1), TODAY) == []


def _chart(closes, div=None, kind="ETF"):
    return {"chart": {"result": [{"meta": {"instrumentType": kind}, "indicators": {"quote": [{"close": closes}]},
                                  "events": {"dividends": {"1": {"amount": div}}} if div else {}}]}}


def test_quotes_are_fetched_once_a_week_and_after_the_year(db, depot, monkeypatch):
    calls = []

    def fake(url, params=None):
        calls.append((url, params))
        if "search" in url:
            return {"quotes": [{"symbol": "TEST.DE", "quoteType": "ETF", "exchange": "GER"}]}
        return _chart([None, 80.0, 90.0, 100.0, None], div=0.5)

    monkeypatch.setattr(holdings, "_get_json", fake)
    # Eine Position von der Bank hat nur die ISIN; das Kürzel findet die Kurssuche.
    _fund(db, depot[1], source="bank", symbol=None)
    assert vorab.due(db, TODAY)
    assert vorab.refresh(db, TODAY) == 1
    entry = db.get_setting(vorab.QUOTES_KEY)[ISIN]
    assert (entry["start"], entry["end"], entry["div"], entry["symbol"]) == (80.0, 100.0, 0.5, "TEST.DE")
    assert not vorab.due(db, date(2026, 12, 28))
    assert vorab.due(db, date(2026, 12, 30))
    assert vorab.due(db, date(2027, 1, 1))
    vorab.refresh(db, date(2027, 1, 1))
    assert not vorab.due(db, date(2027, 1, 2))
    assert len(calls) == 3  # das gefundene Kürzel wird nicht noch einmal gesucht
    assert all(ISIN in str(c) or "TEST.DE" in c[0] for c in calls)

    def broken(url, params=None):
        raise holdings.PriceError("Der Kursdienst ist nicht erreichbar.")

    monkeypatch.setattr(holdings, "_get_json", broken)
    vorab.refresh(db, date(2027, 1, 3), force=True)
    entry = db.get_setting(vorab.QUOTES_KEY)[ISIN]
    assert entry["start"] == 80.0 and entry["error"]
    assert vorab.due(db, date(2027, 1, 4))
    db.execute("DELETE FROM holdings")
    vorab.refresh(db, date(2027, 1, 4))
    assert db.get_setting(vorab.QUOTES_KEY) == {}


def test_web_routes(client, db, depot, monkeypatch):
    acc = depot[1]
    _fund(db, acc)
    year = vorab.tax_year(date.today())
    monkeypatch.setattr(holdings, "_get_json", lambda url, params=None: _chart([80.0, 100.0]))
    assert client.get("/api/vorabpauschale").json()["items"][0]["error"]
    got = client.post("/api/vorabpauschale/refresh").json()
    assert got["year"] == year and got["items"][0]["vorab_cents"] > 0
    body = {"key": f"{acc}:{ISIN}", "exempt_percent": 0, "start_quantity": 12.5}
    item = client.put("/api/vorabpauschale/position", json=body).json()["items"][0]
    assert (item["exempt_percent"], item["start_quantity"], item["basis"]) == (0, 12.5, "entered")
    assert client.put("/api/vorabpauschale/church", json={"church": 9}).json()["church"] == 9
    for bad in ({"exempt_percent": 50}, {"start_quantity": -1}, {"start_quantity": "viel"}, {"start_quantity": True}):
        assert client.put("/api/vorabpauschale/position", json={**body, **bad}).status_code == 400
    assert client.put("/api/vorabpauschale/position", json={**body, "key": "999:X"}).status_code == 404
    assert client.put("/api/vorabpauschale/church", json={"church": 5}).status_code == 400


def test_a_phone_sees_only_its_persons_depots(client, db, home):  # noqa: F811
    _fund(db, db.insert("accounts", {"name": "Annas Depot", "kind": "depot", "owner_person_id": home["anna"]}))
    _quote(db, year=vorab.tax_year(date.today()))
    phone = https_client()
    anna, ben = pair(phone, home["anna"]), pair(phone, home["ben"])
    assert len(phone.get("/api/v1/vorabpauschale", headers=anna).json()["items"]) == 1
    assert phone.get("/api/v1/vorabpauschale", headers=ben).json()["items"] == []
    key = phone.get("/api/v1/vorabpauschale", headers=anna).json()["items"][0]["key"]
    body = {"key": key, "exempt_percent": 15, "start_quantity": None}
    assert phone.put("/api/v1/vorabpauschale/position", json=body, headers=ben).status_code == 404
    assert phone.put("/api/v1/vorabpauschale/position", json=body, headers=anna).status_code == 200
    assert phone.get("/api/v1/vorabpauschale").status_code == 401
