"""Transaktionsexport von Trade Republic: Kontobuchungen und Depot-Positionen – nur erfundene Daten."""
import os
import time

import pytest
from conftest import FIXTURES

from kassensturz import holdings, importers, inbox, traderepublic

DATA = (FIXTURES / "traderepublic.csv").read_bytes()


@pytest.fixture()
def no_net(monkeypatch):
    """Die Kurssuche antwortet mit festen Kürzeln, ohne ins Netz zu gehen."""
    def search(query, kind):
        if kind == "krypto":
            return [{"symbol": "bitcoin", "name": "Bitcoin", "code": "BTC", "exchange": None, "isin": None}]
        return [{"symbol": "KSTEST.DE", "name": "KS-TEST WORLD ETF", "code": "KSTEST.DE", "exchange": "XETRA", "isin": query}]

    monkeypatch.setattr(holdings, "search", search)


def test_export_is_recognised_and_cash_rows_carry_text():
    res = importers.analyze(DATA, "export.csv")
    assert (res["kind"], res["format"], res["suggest"]["name"]) == ("traderepublic", "Trade Republic", "Trade Republic")
    amounts = [r["amount_cents"] for r in res["rows"]]
    # Kauf mit Gebühr, Verkauf abzüglich Gebühr und Steuer, Steuerausgleich nur über die Steuerspalte
    assert sorted(amounts) == sorted([100000, -50100, -5000, 21400, 320, -1234, 456, -6000, 750])
    card = next(r for r in res["rows"] if r["amount_cents"] == -1234)
    assert (card["counterparty"], card["booking_text"]) == ("KS Testbaecker", "Kartenzahlung")
    inbound = next(r for r in res["rows"] if r["amount_cents"] == 100000)
    assert inbound["counterparty_iban"] == "DE89370400440532013000" and inbound["purpose"] == "Sparen November"
    buy = next(r for r in res["rows"] if r["amount_cents"] == -50100)
    assert buy["counterparty"] == "KS-TEST WORLD ETF" and "IE00B4L5Y983" in buy["purpose"]
    assert res["skipped"] == {"anderes Konto (junior)": 1}
    assert res["trade_count"] == 4


def test_import_builds_depot_positions_once(client, db, no_net):
    up = client.post("/api/import/analyze", files={"file": ("tr.csv", DATA, "text/csv")}).json()
    assert "tr_trades" not in up and up["format"] == "Trade Republic"
    done = client.post("/api/import/commit", json={"token": up["token"], "account_id": None}).json()
    assert done["added"] == 9 and done["depot"]["added"] == 4
    depot = db.one("SELECT * FROM accounts WHERE kind = 'depot'")
    assert depot["name"] == "Trade Republic Depot"
    rows = {r["isin"]: r for r in db.query("SELECT * FROM holdings WHERE account_id = ?", (depot["id"],))}
    etf, btc = rows["IE00B4L5Y983"], rows["BTC"]
    assert (etf["source"], etf["quantity"], etf["symbol"], etf["cost_cents"]) == ("datei", 3.5, "KSTEST.DE", 35000)
    assert (btc["kind"], btc["quantity"], btc["symbol"]) == ("krypto", 0.001, "bitcoin")

    # Der gleiche Export noch einmal ändert nichts.
    up = client.post("/api/import/analyze", files={"file": ("tr.csv", DATA, "text/csv")}).json()
    again = client.post("/api/import/commit", json={"token": up["token"], "account_id": done["account_id"]}).json()
    assert again["added"] == 0 and again["depot"]["added"] == 0
    assert db.scalar("SELECT quantity FROM holdings WHERE isin = 'IE00B4L5Y983'") == 3.5
    # Positionen aus dem Export ändert man nicht von Hand.
    assert client.patch(f"/api/holdings/{etf['id']}", json={"quantity": 1}).status_code == 409


def test_existing_depot_and_hand_position_are_taken_over(db, no_net):
    depot = db.insert("accounts", {"name": "Trade Republic", "kind": "depot", "created": "2026-01-01"})
    cash = db.insert("accounts", {"name": "TR Verrechnungskonto", "kind": "giro", "created": "2026-01-01"})
    db.insert("holdings", {"account_id": depot, "source": "hand", "kind": "wertpapier", "isin": "IE00B4L5Y983",
                           "symbol": "EUNL.DE", "name": "Von Hand", "quantity": 9.0, "price": 100.0})
    res = importers.analyze(DATA, "x.csv")
    out = traderepublic.record(db, cash, res["tr_trades"])
    assert out["depot_id"] == depot and out["positions_updated"] == 1
    row = db.one("SELECT * FROM holdings WHERE isin = 'IE00B4L5Y983'")
    assert (row["source"], row["quantity"], row["symbol"], row["value_cents"]) == ("datei", 3.5, "EUNL.DE", 35000)
    assert db.scalar("SELECT COUNT(*) FROM holdings WHERE account_id = ?", (depot,)) == 2


def test_sold_out_position_disappears(db, no_net):
    cash = db.insert("accounts", {"name": "Trade Republic", "kind": "giro", "created": "2026-01-01"})
    trades = importers.analyze(DATA, "x.csv")["tr_trades"]
    traderepublic.record(db, cash, trades)
    sell = {"id": "ks-0099", "date": "2026-12-05", "symbol": "IE00B4L5Y983", "name": "KS-TEST WORLD ETF",
            "kind": "wertpapier", "shares": -3.5, "cost_cents": -40000, "type": "SELL"}
    out = traderepublic.record(db, cash, [sell])
    assert out["positions_removed"] == 1
    assert not db.one("SELECT 1 FROM holdings WHERE isin = 'IE00B4L5Y983'")


def test_inbox_puts_cash_on_the_account_not_the_depot(client, db, tmp_path, monkeypatch, no_net):
    folder = tmp_path / "eingang"
    monkeypatch.setenv("KASSENSTURZ_INBOX", str(folder))
    db.insert("accounts", {"name": "Trade Republic Depot", "kind": "depot", "created": "2026-01-01"})
    cash = db.insert("accounts", {"name": "Trade Republic", "kind": "giro", "created": "2026-01-01"})
    folder.mkdir()
    f = folder / "transaktionen.csv"
    f.write_bytes(DATA)
    old = time.time() - 60
    os.utime(f, (old, old))
    res = inbox.scan(db)
    assert res["imported"] and res["imported"][0]["added"] == 9
    assert db.scalar("SELECT COUNT(*) FROM transactions WHERE account_id = ?", (cash,)) == 9
    assert db.scalar("SELECT COUNT(*) FROM depot_trades") == 4
