"""App: Depot-Positionen ansehen und pflegen – nur erfundene Daten."""
from test_holdings import chart, fake_net
from test_mobile_write import https_client, paired_headers, reset_mobile_guards

from kassensturz import holdings, household


def test_positions_in_the_app(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    fake_net(monkeypatch, {"chart/EUNL.DE": chart(100.0),
                           "search": {"quotes": [{"symbol": "EUNL.DE", "quoteType": "ETF", "exchange": "GER", "longname": "KS World"}]}})
    depot = db.insert("accounts", {"name": "KS-Testdepot", "kind": "depot", "in_forecast": 0})
    with https_client() as client:
        assert client.get(f"/api/v1/accounts/{depot}/holdings").status_code == 401
        headers = paired_headers(client)
        assert "holdings" in client.get("/api/v1/me", headers=headers).json()["capabilities"]

        found = client.get("/api/v1/holdings/search", params={"q": "KS World"}, headers=headers).json()["items"]
        assert found[0]["symbol"] == "EUNL.DE"

        bad = client.post(f"/api/v1/accounts/{depot}/holdings", json={"symbol": "EUNL.DE", "quantity": 1, "x": 1}, headers=headers)
        assert bad.status_code == 400
        got = client.post(f"/api/v1/accounts/{depot}/holdings",
                          json={"symbol": "EUNL.DE", "name": "KS World", "quantity": 4, "cost_cents": 30000}, headers=headers)
        assert got.status_code == 201, got.text
        item = got.json()["holding"]
        assert item["value_cents"] == 40000 and item["gain_cents"] == 10000

        listed = client.get(f"/api/v1/accounts/{depot}/holdings", headers=headers).json()
        assert listed["total_cents"] == 40000 and len(listed["items"]) == 1
        acc = next(a for a in client.get("/api/v1/accounts", headers=headers).json()["items"] if a["id"] == depot)
        assert acc["holdings_count"] == 1 and acc["value_editable"] is False and acc["balance_cents"] == 40000
        assert client.put(f"/api/v1/accounts/{depot}/value", json={"value_cents": 5}, headers=headers).status_code == 409

        changed = client.patch(f"/api/v1/holdings/{item['id']}", json={"quantity": 5}, headers=headers).json()["holding"]
        assert changed["value_cents"] == 50000
        assert client.post("/api/v1/holdings/prices", headers=headers).json() == {"updated": 1, "failed": 0}
        assert client.delete(f"/api/v1/holdings/{item['id']}", headers=headers).json() == {"ok": True}
        assert client.delete(f"/api/v1/holdings/{item['id']}", headers=headers).status_code == 404
        texts = [r["text"] for r in db.query("SELECT text FROM audit_log ORDER BY id")]
        assert any("Position „KS World“ angelegt" in t for t in texts)


def test_positions_respect_persons(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    fake_net(monkeypatch, {"chart/": chart(10.0)})
    anna = household.create_person(db, {"name": "Anna"})["id"]
    ben = household.create_person(db, {"name": "Ben"})["id"]
    depot = db.insert("accounts", {"name": "KS-Annas Depot", "kind": "depot", "in_forecast": 0, "owner_person_id": anna})
    hid = holdings.add(db, depot, {"symbol": "KSA.DE", "name": "KS A", "quantity": 1})["id"]

    def headers_for(client, person):
        secret = client.post("/api/mobile/pairings", json={"person_id": person}).json()["pairing_secret"]
        token = client.post("/api/v1/pair", json={"pairing_secret": secret, "device_name": "KS-Handy"}).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    with https_client() as client:
        ben_h = headers_for(client, ben)
        assert client.get(f"/api/v1/accounts/{depot}/holdings", headers=ben_h).status_code == 404
        assert client.patch(f"/api/v1/holdings/{hid}", json={"quantity": 2}, headers=ben_h).status_code == 404
        assert client.post(f"/api/v1/accounts/{depot}/holdings", json={"symbol": "X", "quantity": 1}, headers=ben_h).status_code == 404
        anna_h = headers_for(client, anna)
        assert client.get(f"/api/v1/accounts/{depot}/holdings", headers=anna_h).json()["total_cents"] == 1000
        # „Kurse abrufen“ beim Bankabruf zählt nur die Positionen, die diese Person sieht.
        assert client.get("/api/v1/sync", headers=anna_h).json()["prices"]["count"] == 1
        assert client.get("/api/v1/sync", headers=ben_h).json()["prices"] == {"count": 0, "prices_at": None}
