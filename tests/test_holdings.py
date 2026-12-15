"""Depot-Positionen: Bestand von der Bank, Positionen von Hand, Kurse aus dem Netz – nur erfundene Daten."""
from datetime import date, datetime, timedelta

import pytest
from fints.models import Holding

from kassensturz import fints_sync, holdings, ledger, sparrate

TODAY = date.today().isoformat()

MT535 = "\r\n".join([
    "",
    ":16R:GENL", ":28E:1/ONLY", ":20C::SEME//NONREF", ":23G:NEWM", ":98A::STAT//20261210", ":16S:GENL",
    ":16R:FIN",
    ":35B:ISIN IE00B4L5Y983", "/DE/A0RPWH", "KS-TEST WORLD ETF",
    ":90B::MRKT//ACTU/EUR101,20",
    ":98A::PRIC//20261209",
    ":93B::AGGR//UNIT/12,5",
    ":19A::HOLD//EUR1265,",
    ":70E::HOLD//1STK", "280,00+EUR",
    ":16S:FIN",
    "-",
])


def fake_net(monkeypatch, answers: dict):
    """Ersetzt den Kursabruf: Schlüssel ist ein Teil der Adresse, Wert die Antwort (oder ein Fehler)."""
    calls = []

    def get_json(url, params=None):
        calls.append((url, params))
        for key, value in answers.items():
            if key in url:
                if isinstance(value, Exception):
                    raise value
                return value(params) if callable(value) else value
        raise holdings.PriceError("unbekannte Adresse")

    monkeypatch.setattr(holdings, "_get_json", get_json)
    return calls


def chart(price, currency="EUR", stamp=1_765_300_000):
    return {"chart": {"result": [{"meta": {"regularMarketPrice": price, "currency": currency, "regularMarketTime": stamp}}]}}


def depot(client, name="KS-Testdepot"):
    return client.post("/api/accounts", json={"name": name, "kind": "depot"}).json()["id"]


# --- Bank ------------------------------------------------------------------------------

def test_raw_bank_answer_after_a_tan_is_read():
    class Segment:
        holdings = MT535.encode("iso-8859-1")

    rows = fints_sync._holding_rows([Segment()])
    assert rows == [{"isin": "IE00B4L5Y983", "name": "KS-TEST WORLD ETF", "quantity": 12.5, "price": 101.2,
                     "price_date": "2026-12-09", "value_cents": 126500, "cost_cents": 100000}]


def test_parsed_holdings_without_total_use_price_times_pieces():
    h = Holding(ISIN="DE000KS00001", name="KS-Aktie", market_value=10.0, value_symbol="EUR", valuation_date=None,
                pieces=3.0, total_value=None, acquisitionprice=None)
    assert fints_sync._holding_rows([h])[0]["value_cents"] == 3000


class FakeJob:
    def set_step(self, _text):
        pass

    def clear_question(self):
        pass


def build_hkwpd_accounts(account):
    """Baut die Kontoverbindung der Depotanfrage wie python-fints (HKWPD5 und HKWPD6)."""
    from fints.segments.depot import HKWPD5, HKWPD6

    return [seg._fields["account"].type.from_sepa_account(account) for seg in (HKWPD5, HKWPD6)]


class FakeClient:
    def __init__(self, result):
        self.result = result
        self.asked = []

    def get_holdings(self, account):
        self.asked.append(account)
        build_hkwpd_accounts(account)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def depot_info(number="0012345"):
    return {"bank": {}, "accounts": [
        {"iban": "DE11123456780000000001", "account_number": "1", "type": 1, "supported_operations": {}},
        {"iban": None, "account_number": number, "subaccount_number": None, "type": 30, "product_name": "Depot",
         "currency": "EUR", "supported_operations": {}},
    ]}


def test_depot_holdings_come_with_the_bank_sync(db):
    cid = db.insert("connections", {"name": "KS-Bank", "blz": "12345678", "login": "x", "server": "https://example.invalid"})
    conn = db.one("SELECT * FROM connections WHERE id = ?", (cid,))
    rows = [Holding(ISIN="IE00B4L5Y983", name="KS-TEST WORLD ETF", market_value=100.0, value_symbol="EUR",
                    valuation_date=date(2026, 12, 9), pieces=10.0, total_value=1000.0, acquisitionprice=80.0)]
    client, summary = FakeClient(rows), {"accounts": [], "added": 0, "skipped": 0}
    fints_sync._sync_depots(FakeJob(), client, db, conn, depot_info(), False, summary)

    assert [a.accountnumber for a in client.asked] == ["0012345"]
    acc = db.one("SELECT * FROM accounts WHERE kind = 'depot'")
    assert acc["name"] == "Depot KS-Bank" and acc["connection_id"] == cid and acc["in_forecast"] == 0
    assert acc["balance_cents"] == 100000 and acc["balance_date"] == TODAY
    assert ledger.valuations(db, acc["id"]) == [{"on_date": TODAY, "value_cents": 100000}]
    listed = holdings.for_account(db, acc["id"])
    assert listed["total_cents"] == 100000 and listed["gain_cents"] == 20000 and listed["from_bank"]
    assert summary["accounts"][0]["holdings"] == 1

    # Der nächste Abruf ersetzt den Bestand im selben Depot.
    client.result = [rows[0]._replace(pieces=12.0, total_value=1200.0)]
    fints_sync._sync_depots(FakeJob(), client, db, conn, depot_info(), False, summary)
    assert db.scalar("SELECT COUNT(*) FROM accounts WHERE kind = 'depot'") == 1
    assert db.scalar("SELECT COUNT(*) FROM holdings") == 1
    assert db.scalar("SELECT balance_cents FROM accounts WHERE kind = 'depot'") == 120000


def test_depot_error_does_not_stop_the_sync(db):
    cid = db.insert("connections", {"name": "KS-Bank", "blz": "12345678", "login": "x", "server": "https://example.invalid"})
    conn = db.one("SELECT * FROM connections WHERE id = ?", (cid,))
    summary = {"accounts": [], "added": 0, "skipped": 0}
    fints_sync._sync_depots(FakeJob(), FakeClient(RuntimeError("kaputt")), db, conn, depot_info(), False, summary)
    assert summary["depot_errors"][0]["name"] == "Depot KS-Bank"
    assert db.scalar("SELECT COUNT(*) FROM holdings") == 0


def test_depot_request_works_without_bic_in_the_account_list(db):
    """Depots stehen ohne BIC in der Kontenliste; python-fints brach dann mit 'NoneType' ab (10.12.2026)."""
    cid = db.insert("connections", {"name": "KS-Bank", "blz": "12345678", "login": "x", "server": "https://example.invalid"})
    conn = db.one("SELECT * FROM connections WHERE id = ?", (cid,))
    client, summary = FakeClient([]), {"accounts": [], "added": 0, "skipped": 0}
    fints_sync._sync_depots(FakeJob(), client, db, conn, depot_info(), False, summary)
    assert "depot_errors" not in summary
    seg5, seg6 = build_hkwpd_accounts(client.asked[0])
    assert seg6.bank_identifier.country_identifier == "280" and seg6.bank_identifier.bank_code == "12345678"
    assert seg5.account_number == "0012345"


def test_depot_bic_prefers_the_banks_own_bic():
    from types import SimpleNamespace

    meta = {"account_number": "0012345", "iban": None}
    giro = SimpleNamespace(bic="KSTEATWWXXX", accountnumber="1")
    assert fints_sync._depot_bic(meta, [SimpleNamespace(bic="ERFUNDEN", accountnumber="9"), giro]) == "KSTEATWWXXX"
    assert fints_sync._depot_bic({**meta, "iban": "AT611904300234573201"}, []) == "XXXXATXX"
    assert fints_sync._depot_bic(meta, None) == "XXXXDEXX"


def test_depot_program_error_names_bank_and_depot(db, caplog):
    cid = db.insert("connections", {"name": "KS-Bank", "blz": "12345678", "login": "x", "server": "https://example.invalid"})
    conn = db.one("SELECT * FROM connections WHERE id = ?", (cid,))
    summary = {"accounts": [], "added": 0, "skipped": 0}
    with caplog.at_level("INFO", logger="kassensturz.fints"):
        fints_sync._sync_depots(FakeJob(), FakeClient(TypeError("kaputt")), db, conn, depot_info(), False, summary)
    error = summary["depot_errors"][0]["error"]
    assert "KS-Bank" in error and "Fehler im Programm" in error
    assert "KS-Bank, Depot KS-Bank (Depot …2345)" in caplog.text and "0012345" not in caplog.text


def test_bank_without_depot_support_is_not_asked(db):
    from fints.client import FinTSOperations

    cid = db.insert("connections", {"name": "KS-Bank", "blz": "12345678", "login": "x", "server": "https://example.invalid"})
    conn = db.one("SELECT * FROM connections WHERE id = ?", (cid,))
    info = depot_info()
    info["bank"]["supported_operations"] = {FinTSOperations.GET_HOLDINGS: False}
    client = FakeClient([])
    fints_sync._sync_depots(FakeJob(), client, db, conn, info, False, {"accounts": []})
    assert client.asked == [] and db.scalar("SELECT COUNT(*) FROM accounts") == 0


def test_bank_positions_cannot_be_changed_by_hand(client, db):
    aid = depot(client)
    holdings.store_bank(db, aid, [{"isin": None, "name": "KS-Fonds", "quantity": 1.0, "price": 5.0, "value_cents": 500}])
    hid = db.scalar("SELECT id FROM holdings")
    assert client.patch(f"/api/holdings/{hid}", json={"quantity": 2}).status_code == 409
    assert client.delete(f"/api/holdings/{hid}").status_code == 409


# --- Von Hand und Kurse ------------------------------------------------------------------

def test_security_found_by_isin_prefers_euro_exchanges(monkeypatch):
    fake_net(monkeypatch, {"search": {"quotes": [
        {"symbol": "SWDA.L", "quoteType": "ETF", "exchange": "LSE", "longname": "KS World"},
        {"symbol": "EUNL.DE", "quoteType": "ETF", "exchange": "GER", "exchDisp": "XETRA", "longname": "KS World"},
        {"symbol": "KSNEWS", "quoteType": "NEWS"},
    ]}})
    found = holdings.search("IE00B4L5Y983", "wertpapier")
    assert [f["symbol"] for f in found] == ["EUNL.DE", "SWDA.L"]
    assert found[0]["isin"] == "IE00B4L5Y983" and found[0]["exchange"] == "XETRA"


def test_manual_position_gets_its_price_and_sets_the_depot_value(client, db, monkeypatch):
    fake_net(monkeypatch, {"chart/EUNL.DE": chart(100.5)})
    aid = depot(client)
    item = client.post(f"/api/accounts/{aid}/holdings", json={"kind": "wertpapier", "symbol": "EUNL.DE", "name": "KS World",
                                                              "quantity": 10, "cost_cents": 90000}).json()
    assert item["price"] == 100.5 and item["value_cents"] == 100500 and item["gain_cents"] == 10500
    acc = next(a for a in client.get("/api/accounts").json() if a["id"] == aid)
    assert acc["balance_now"] == 100500 and acc["holdings_count"] == 1
    # Den Wert von Hand eintragen geht nicht mehr, er kommt aus den Positionen.
    assert client.post(f"/api/accounts/{aid}/balance", json={"balance_cents": 1}).status_code == 409

    changed = client.patch(f"/api/holdings/{item['id']}", json={"quantity": 12.5}).json()
    assert changed["value_cents"] == 125625
    assert db.scalar("SELECT balance_cents FROM accounts WHERE id = ?", (aid,)) == 125625


def test_isin_without_symbol_is_looked_up(client, monkeypatch):
    fake_net(monkeypatch, {"search": {"quotes": [{"symbol": "EUNL.DE", "quoteType": "ETF", "exchange": "GER", "longname": "KS World"}]},
                           "chart/EUNL.DE": chart(50.0)})
    aid = depot(client)
    item = client.post(f"/api/accounts/{aid}/holdings", json={"isin": "ie00b4l5y983", "quantity": 2}).json()
    assert item["symbol"] == "EUNL.DE" and item["name"] == "KS World" and item["isin"] == "IE00B4L5Y983"
    assert item["value_cents"] == 10000


def test_foreign_currency_is_converted_to_euro(monkeypatch):
    fake_net(monkeypatch, {"chart/EURUSD=X": chart(1.25, "USD"), "chart/KSUS": chart(50.0, "USD"),
                           "chart/EURGBP=X": chart(0.8, "GBP"), "chart/KSUK.L": chart(400.0, "GBp")})
    assert holdings.security_price("KSUS")[0] == pytest.approx(40.0)
    assert holdings.security_price("KSUK.L")[0] == pytest.approx(5.0)


def test_crypto_prices_come_in_one_request(client, db, monkeypatch):
    calls = fake_net(monkeypatch, {"coingecko.com/api/v3/simple/price": lambda p: {
        cid: {"eur": price, "last_updated_at": 1_765_300_000}
        for cid, price in {"bitcoin": 80000.0, "ethereum": 3000.0}.items() if cid in p["ids"].split(",")}})
    aid = depot(client, "KS-Krypto")
    btc = holdings.add(db, aid, {"kind": "krypto", "symbol": "bitcoin", "name": "Bitcoin", "quantity": 0.01})
    holdings.add(db, aid, {"kind": "krypto", "symbol": "ethereum", "name": "Ethereum", "quantity": 0.5})
    assert btc["value_cents"] == 80000
    assert db.scalar("SELECT balance_cents FROM accounts WHERE id = ?", (aid,)) == 230000

    calls.clear()
    assert holdings.update_prices(db) == {"updated": 2, "failed": 0}
    assert len(calls) == 1
    assert db.get_setting(holdings.PRICES_AT_KEY)


def test_failed_price_keeps_the_old_value_and_says_why(client, db, monkeypatch):
    fake_net(monkeypatch, {"chart/EUNL.DE": chart(10.0)})
    aid = depot(client)
    item = holdings.add(db, aid, {"symbol": "EUNL.DE", "name": "KS World", "quantity": 3})
    fake_net(monkeypatch, {"chart/EUNL.DE": holdings.PriceError("Der Kursdienst ist nicht erreichbar.")})
    assert holdings.update_prices(db) == {"updated": 0, "failed": 1}
    again = holdings.get(db, item["id"])
    assert again["value_cents"] == 3000 and again["error"] == "Der Kursdienst ist nicht erreichbar."


def test_prices_are_due_every_few_hours(client, db, monkeypatch):
    assert not holdings.prices_due(db)
    fake_net(monkeypatch, {"chart/EUNL.DE": chart(10.0)})
    holdings.add(db, depot(client), {"symbol": "EUNL.DE", "name": "KS World", "quantity": 1}, fetch=False)
    assert holdings.prices_due(db)
    holdings.update_prices(db)
    assert not holdings.prices_due(db)
    assert holdings.prices_due(db, datetime.now() + timedelta(hours=7))


def test_bad_input_is_refused(client, db):
    aid = depot(client)
    giro = client.post("/api/accounts", json={"name": "KS-Giro", "kind": "giro"}).json()["id"]
    assert client.post(f"/api/accounts/{giro}/holdings", json={"symbol": "X", "quantity": 1}).status_code == 400
    assert client.post(f"/api/accounts/{aid}/holdings", json={"symbol": "X", "quantity": 0}).status_code == 400
    assert client.post(f"/api/accounts/{aid}/holdings", json={"quantity": 1}).status_code == 400
    assert client.post(f"/api/accounts/{aid}/holdings", json={"isin": "KEINE", "quantity": 1}).status_code == 400
    assert client.post(f"/api/accounts/{aid}/holdings", json={"symbol": "a b", "quantity": 1}).status_code == 400
    assert client.post("/api/accounts/99999/holdings", json={"symbol": "X", "quantity": 1}).status_code == 404


def test_delete_position_and_account(client, db, monkeypatch):
    fake_net(monkeypatch, {"chart/": chart(10.0)})
    aid = depot(client)
    a = holdings.add(db, aid, {"symbol": "KSA.DE", "name": "KS A", "quantity": 1})
    holdings.add(db, aid, {"symbol": "KSB.DE", "name": "KS B", "quantity": 2})
    assert client.delete(f"/api/holdings/{a['id']}").status_code == 200
    assert db.scalar("SELECT balance_cents FROM accounts WHERE id = ?", (aid,)) == 2000
    client.delete(f"/api/accounts/{aid}")
    assert db.scalar("SELECT COUNT(*) FROM holdings") == 0


def test_saving_plan_does_not_touch_a_depot_with_positions(client, db, monkeypatch):
    fake_net(monkeypatch, {"chart/": chart(10.0)})
    aid = depot(client)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    db.update("accounts", "id", aid, {"saving_cents": 5000, "saving_next": yesterday})
    holdings.add(db, aid, {"symbol": "KSA.DE", "name": "KS A", "quantity": 1})
    assert sparrate.apply(db) == 0
    assert db.scalar("SELECT balance_cents FROM accounts WHERE id = ?", (aid,)) == 1000


def test_search_route_reports_a_missing_price_service(client, monkeypatch):
    fake_net(monkeypatch, {"search": holdings.PriceError("Der Kursdienst ist nicht erreichbar.")})
    r = client.get("/api/holdings/search", params={"q": "KS World", "kind": "wertpapier"})
    assert r.status_code == 502
    fake_net(monkeypatch, {"coingecko.com/api/v3/search": {"coins": [{"id": "bitcoin", "name": "Bitcoin", "symbol": "btc"}]}})
    r = client.get("/api/holdings/search", params={"q": "btc", "kind": "krypto"})
    assert r.json()["items"] == [{"symbol": "bitcoin", "name": "Bitcoin", "code": "BTC", "exchange": None, "isin": None}]


def test_vl_contract_can_hold_a_fund_and_the_saving_rate_buys_shares(client, db, monkeypatch):
    fake_net(monkeypatch, {"chart/": chart(50.0)})
    aid = client.post("/api/accounts", json={"name": "KS-VL", "kind": "vl"}).json()["id"]
    item = holdings.add(db, aid, {"symbol": "KSVL.DE", "name": "KS VL-Fonds", "quantity": 10, "cost_cents": 45000})
    first = (date.today() - timedelta(days=1)).isoformat()
    db.update("accounts", "id", aid, {"saving_cents": 4000, "saving_next": first})

    assert sparrate.apply(db) == 0
    assert holdings.apply_savings(db) == 1
    again = holdings.get(db, item["id"])
    assert again["quantity"] == pytest.approx(10.8) and again["cost_cents"] == 49000 and again["value_cents"] == 54000
    acc = db.one("SELECT balance_cents, saving_next FROM accounts WHERE id = ?", (aid,))
    assert acc["balance_cents"] == 54000 and acc["saving_next"] > date.today().isoformat()
    assert holdings.apply_savings(db) == 0


def test_saving_rate_leaves_bank_positions_and_several_positions_alone(client, db, monkeypatch):
    fake_net(monkeypatch, {"chart/": chart(10.0)})
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    bank = depot(client, "KS-Bankdepot")
    holdings.store_bank(db, bank, [{"isin": None, "name": "KS-Fonds", "quantity": 1.0, "price": 5.0, "value_cents": 500}])
    two = depot(client, "KS-Zwei")
    holdings.add(db, two, {"symbol": "KSA.DE", "name": "KS A", "quantity": 1})
    holdings.add(db, two, {"symbol": "KSB.DE", "name": "KS B", "quantity": 1})
    for aid in (bank, two):
        db.update("accounts", "id", aid, {"saving_cents": 5000, "saving_next": yesterday})
    assert holdings.apply_savings(db) == 0
    assert db.scalar("SELECT SUM(quantity) FROM holdings") == 3.0
    # Der Termin rückt trotzdem weiter, sonst käme er bei jedem Lauf wieder.
    assert db.scalar("SELECT COUNT(*) FROM accounts WHERE saving_next > ?", (yesterday,)) == 2


def test_fints_leaves_accounts_alone_that_come_through_open_banking(db):
    db.insert("accounts", {"name": "KS-Giro", "kind": "giro", "iban": "DE11123456780000000001", "eb_session_id": 7})
    db.insert("accounts", {"name": "KS-Beides", "kind": "giro", "iban": "DE22123456780000000002", "eb_session_id": 7,
                           "connection_id": 3})
    db.insert("accounts", {"name": "KS-Datei", "kind": "giro", "iban": "DE33123456780000000003"})
    assert fints_sync.via_open_banking(db, "DE11123456780000000001")
    assert not fints_sync.via_open_banking(db, "DE22123456780000000002")
    assert not fints_sync.via_open_banking(db, "DE33123456780000000003")
    assert not fints_sync.via_open_banking(db, None)


def test_price_state_counts_only_positions_with_prices_from_the_net(client, db, monkeypatch):
    assert client.get("/api/holdings/prices").json() == {"count": 0, "prices_at": None}
    fake_net(monkeypatch, {"chart/": chart(10.0)})
    aid, old = depot(client, "KS-Aktiv"), depot(client, "KS-Archiv")
    holdings.add(db, aid, {"symbol": "KSA.DE", "name": "KS A", "quantity": 1})
    holdings.add(db, old, {"symbol": "KSB.DE", "name": "KS B", "quantity": 1})
    db.update("accounts", "id", old, {"archived": 1})
    assert client.post("/api/holdings/prices").json() == {"updated": 1, "failed": 0}
    state = client.get("/api/holdings/prices").json()
    assert state["count"] == 1 and state["prices_at"] == db.get_setting(holdings.PRICES_AT_KEY)
    db.execute("UPDATE holdings SET source = 'bank' WHERE account_id = ?", (aid,))
    assert client.get("/api/holdings/prices").json()["count"] == 0
