from base64 import b64decode
from datetime import date

from test_ha_events import _capture, _states
from test_household import pair
from test_mobile_write import https_client, reset_mobile_guards

from kassensturz import ledger, services

PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+oVKsAAAAASUVORK5CYII="


def test_wealth_selection_does_not_change_the_debt_and_savings_sensors(db, monkeypatch):
    today = date.today().isoformat()
    savings = db.insert("accounts", {"name": "Tagesgeld", "kind": "tagesgeld", "in_forecast": 0, "in_net_worth": 0})
    debt = db.insert("accounts", {"name": "Kredit", "kind": "kredit", "in_forecast": 0, "in_net_worth": 0})
    ledger.set_balance_anchor(db, savings, 500000, today)
    ledger.set_balance_anchor(db, debt, -200000, today)
    sent = _capture(monkeypatch)
    services.refresh(db, notify=False)
    sensors = _states(sent)
    assert sensors["vermoegen"]["state"] == 0.0
    assert sensors["ersparnisse"]["state"] == 5000.0
    assert sensors["schulden"]["state"] == 2000.0


def test_category_grouping_and_worth_are_independent(client, db):
    category = client.post("/api/account-categories", json={"name": " Auto  und Reisen "})
    assert category.status_code == 201
    assert client.post("/api/account-categories", json={"name": "auto und reisen"}).status_code == 409
    account = client.post("/api/accounts", json={"name": "Giro", "kind": "giro"}).json()
    aid = account["id"]
    ledger.set_balance_anchor(db, aid, 100000, date.today().isoformat())
    assert services.net_worth(ledger.accounts_with_balance(db))["total_cents"] == 100000

    updated = client.patch(f"/api/accounts/{aid}", json={"account_category_id": category.json()["id"],
                                                        "account_icon": "wallet", "in_net_worth": False})
    assert updated.status_code == 200
    result = client.get("/api/accounts").json()[0]
    assert result["account_category_name"] == "Auto und Reisen"
    assert result["account_icon"] == "wallet"
    assert result["group"] == "alltag" and result["in_forecast"] == 1
    assert services.net_worth(ledger.accounts_with_balance(db))["total_cents"] == 0
    assert client.get("/api/networth").json()["history"] == []

    assert client.patch(f"/api/accounts/{aid}", json={"in_net_worth": True}).status_code == 200
    assert client.get("/api/networth").json()["history"][-1]["cents"] == 100000


def test_mobile_presentation_and_scoped_image(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    anna = db.insert("persons", {"name": "Anna"})
    ben = db.insert("persons", {"name": "Ben"})
    with https_client() as client:
        my_phone = pair(client, anna, "Anna")
        other_phone = pair(client, ben, "Ben")
        response = client.post("/api/v1/account-categories", headers=my_phone, json={"name": "Persönlich"})
        assert response.status_code == 201
        category = response.json()["id"]
        response = client.post("/api/v1/accounts", headers=my_phone, json={"name": "Privates Giro", "kind": "giro",
                                "account_category_id": category, "account_icon": "bank", "account_image": PNG,
                                "in_net_worth": False})
        assert response.status_code == 201, response.text
        account = response.json()["account"]
        assert account["account_category_name"] == "Persönlich"
        assert account["in_net_worth"] is False and account["account_image_revision"]
        path = f"/api/v1/accounts/{account['id']}"
        assert client.get(f"{path}/image", headers=other_phone).status_code == 404
        image = client.get(f"{path}/image", headers=my_phone)
        assert image.content == b64decode(PNG) and image.headers["content-type"] == "image/png"
        bad = client.patch(path, headers=my_phone, json={"name": "Niemals speichern", "account_image": "invalid"})
        assert bad.status_code == 400
        assert client.get("/api/v1/accounts", headers=my_phone).json()["items"][0]["name"] == "Privates Giro"
        assert client.patch(path, headers=my_phone, json={"account_image": None}).status_code == 200
        assert client.get(f"{path}/image", headers=my_phone).status_code == 404
