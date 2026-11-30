"""Bargeld-Konto aus der App – nur erfundene Daten."""
from datetime import date

from test_mobile_write import https_client, paired_headers, reset_mobile_guards


def test_cash_account_is_created_and_takes_entries(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    with https_client() as client:
        headers = paired_headers(client)
        r = client.post("/api/v1/accounts", json={"name": "  Test  Bargeld ", "balance_cents": 5000}, headers=headers)
        assert r.status_code == 201
        account = r.json()["account"]
        assert account["name"] == "Test Bargeld"
        assert account["type"] == "bargeld"
        assert account["manual_entries"] is True
        assert account["balance_cents"] == 5000

        booked = client.post("/api/v1/transactions", headers=headers, json={
            "client_request_id": "a" * 32, "account_id": account["id"], "booking_date": date.today().isoformat(),
            "amount_cents": -450, "counterparty": "KS-MOBILTEST Bäckerei"})
        assert booked.status_code == 201
        listed = client.get("/api/v1/accounts", headers=headers).json()["items"]
        assert [a["balance_cents"] for a in listed] == [4550]

        again = client.post("/api/v1/accounts", json={"name": "test bargeld"}, headers=headers)
        assert again.status_code == 409
        assert db.scalar("SELECT COUNT(*) FROM accounts") == 1


def test_cash_account_without_balance_and_validation(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    with https_client() as client:
        assert client.post("/api/v1/accounts", json={"name": "Testkasse"}).status_code == 401
        headers = paired_headers(client)
        for bad in ({}, {"name": ""}, {"name": 5}, {"name": "Testkasse", "balance_cents": -1}, {"name": "Testkasse", "balance_cents": "5"},
                    {"name": "Testkasse", "balance_cents": True}, {"name": "Testkasse", "kind": "taschengeld"},
                    {"name": "Testkasse", "iban": "DE00"}):
            assert client.post("/api/v1/accounts", json=bad, headers=headers).status_code == 400, bad
        assert db.scalar("SELECT COUNT(*) FROM accounts") == 0
        r = client.post("/api/v1/accounts", json={"name": "Testkasse"}, headers=headers)
        assert r.status_code == 201
        row = db.one("SELECT kind, balance_date, connection_id, iban FROM accounts")
        assert (row["kind"], row["balance_date"], row["connection_id"], row["iban"]) == ("bargeld", None, None, None)


def test_account_creation_is_rate_limited(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    with https_client() as client:
        headers = paired_headers(client)
        codes = [client.post("/api/v1/accounts", json={"name": ""}, headers=headers).status_code for _ in range(11)]
        assert codes == [400] * 10 + [429]


def test_any_kind_can_be_created_renamed_and_hidden(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    with https_client() as client:
        headers = paired_headers(client)
        assert "accounts.manage" in client.get("/api/v1/me", headers=headers).json()["capabilities"]
        loan = client.post("/api/v1/accounts", json={"name": " Erfundener  Autokredit ", "kind": "kredit"}, headers=headers)
        assert loan.status_code == 201
        acc = loan.json()["account"]
        assert (acc["name"], acc["type"], acc["value_editable"]) == ("Erfundener Autokredit", "kredit", True)
        assert db.scalar("SELECT in_forecast FROM accounts WHERE id = ?", (acc["id"],)) == 0
        giro = client.post("/api/v1/accounts", json={"name": "Erfundenes Giro", "kind": "giro"}, headers=headers).json()["account"]
        assert db.scalar("SELECT in_forecast FROM accounts WHERE id = ?", (giro["id"],)) == 1
        with_balance = {"name": "Noch ein Giro", "kind": "giro", "balance_cents": 5}
        assert client.post("/api/v1/accounts", json=with_balance, headers=headers).status_code == 400
        dup = client.post("/api/v1/accounts", json={"name": "erfundenes giro", "kind": "giro"}, headers=headers)
        assert dup.status_code == 409

        url = f"/api/v1/accounts/{acc['id']}"
        r = client.patch(url, json={"name": "Autokredit", "loan_rate_milli": 3990, "loan_payment_cents": 25000}, headers=headers)
        assert r.status_code == 200 and r.json()["account"]["name"] == "Autokredit"
        row = db.one("SELECT loan_rate_milli, loan_payment_cents FROM accounts WHERE id = ?", (acc["id"],))
        assert (row["loan_rate_milli"], row["loan_payment_cents"]) == (3990, 25000)
        for bad in ({}, {"name": ""}, {"name": "Erfundenes Giro"}, {"archived": False}, {"kind": "giro"}, {"loan_rate_milli": 99999},
                    {"iban": "DE00"}):
            assert client.patch(url, json=bad, headers=headers).status_code in (400, 409), bad
        assert client.patch(f"/api/v1/accounts/{giro['id']}", json={"loan_rate_milli": 100}, headers=headers).status_code == 400
        assert client.patch("/api/v1/accounts/999999", json={"name": "x"}, headers=headers).status_code == 404

        hidden = client.patch(f"/api/v1/accounts/{giro['id']}", json={"archived": True}, headers=headers)
        assert hidden.status_code == 200 and hidden.json()["account"] is None
        assert db.scalar("SELECT archived FROM accounts WHERE id = ?", (giro["id"],)) == 1
        assert [a["name"] for a in client.get("/api/v1/accounts", headers=headers).json()["items"]] == ["Autokredit"]
        texts = [r["text"] for r in db.query("SELECT text FROM audit_log ORDER BY id")]
        assert any("heißt jetzt „Autokredit“" in t for t in texts) and any("ausgeblendet" in t for t in texts)
