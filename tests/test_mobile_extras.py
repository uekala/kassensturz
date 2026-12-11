"""App wie Web, Schritt 2: Alltag, Hinweise, Pläne, Buchungen, Projekte, Laden – nur erfundene Daten."""
from datetime import date, timedelta

from test_household import pair
from test_mobile_plans import book, d, home
from test_mobile_write import https_client, paired_headers, reset_mobile_guards

from kassensturz import analytics, planned, projects, services

TODAY = date.today()


def test_new_capabilities_are_offered_to_adults_only(db, monkeypatch):
    h = home(db, monkeypatch)
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        mia = pair(client, h["mia"], "Mias Handy")
        caps = set(client.get("/api/v1/me", headers=anna).json()["capabilities"])
        assert {"everyday", "hints", "plans.edit", "transactions.reset", "projects.manage", "charging.link"} <= caps
        assert "everyday" not in client.get("/api/v1/me", headers=mia).json()["capabilities"]
        assert client.get("/api/v1/forecast/everyday", headers=mia).status_code == 403


def test_everyday_breakdown_and_payee_exclusion(db, monkeypatch):
    h = home(db, monkeypatch)
    for i in range(1, 100, 9):
        book(db, h["shared"], -i, -2500, "KS-Bäcker")
    book(db, h["bens"], -3, -9900, "KS-Bens Geheimladen")
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        data = client.get("/api/v1/forecast/everyday", headers=anna)
        assert data.status_code == 200, data.text
        assert "KS-Bens Geheimladen" not in data.text
        out = client.post("/api/v1/forecast/everyday/payee", headers=anna, json={"name": "KS-Bäcker", "excluded": True})
        assert out.status_code == 200, out.text
        assert [p["name"] for p in analytics.excluded_payees(db)] == ["KS-Bäcker"]
        # Fremde Empfänger lassen sich nicht herausnehmen, auch nicht durch Raten.
        assert client.post("/api/v1/forecast/everyday/payee", headers=anna,
                           json={"name": "KS-Bens Geheimladen", "excluded": True}).status_code == 404
        back = client.post("/api/v1/forecast/everyday/payee", headers=anna, json={"name": "KS-Bäcker", "excluded": False})
        assert back.status_code == 200 and analytics.excluded_payees(db) == []
        assert client.post("/api/v1/forecast/everyday/payee", headers=anna, json={"name": "x"}).status_code == 400


def test_card_debt_hint_offers_actions(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    card = db.insert("accounts", {"name": "KS-Karte", "kind": "kreditkarte", "in_forecast": 1})
    book(db, card, -5, -2000, "KS-Shop")
    db.update("accounts", "id", card, {"balance_cents": -450000, "balance_date": TODAY.isoformat()})
    hints = services.card_debt_hints(db, services.build_summary(db))
    with https_client() as client:
        headers = paired_headers(client)
        alerts = client.get("/api/v1/overview", headers=headers).json()["alerts"]
        card_alerts = [a for a in alerts if a.get("key", "").startswith("card-debt:")]
        assert len(card_alerts) == len(hints) == 1
        for alert in card_alerts:
            assert alert["actions"] == ["card_out", "keep"]
        assert client.post("/api/v1/hints/dismiss", headers=headers, json={"key": f"card-debt:{card}"}).status_code == 200
        assert services.hint_dismissed(db, f"card-debt:{card}")
        assert client.post("/api/v1/hints/dismiss", headers=headers, json={"key": "drift:1"}).status_code == 400
        out = client.patch(f"/api/v1/accounts/{card}", headers=headers, json={"in_forecast": False})
        assert out.status_code == 200, out.text
        assert db.scalar("SELECT in_forecast FROM accounts WHERE id = ?", (card,)) == 0
        assert client.patch(f"/api/v1/accounts/{card}", headers=headers, json={"in_forecast": "nein"}).status_code == 400


def test_planned_is_changed_and_ticked_off_with_its_booking(db, monkeypatch):
    h = home(db, monkeypatch)
    item = planned.create(db, {"label": "KS-Handwerker", "cents": 85000, "due_date": d(2), "account_id": h["shared"]},
                          today=TODAY - timedelta(days=5))
    tx = book(db, h["shared"], -1, -84000, "KS-Malerbetrieb")
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        plans = client.get("/api/v1/overview", headers=anna).json()["plans"]
        assert plans["planned"][0]["candidates"][0]["tx_id"] == tx
        changed = client.patch(f"/api/v1/planned/{item['id']}", headers=anna, json={"cents": 84000, "label": "KS-Maler"})
        assert changed.status_code == 200, changed.text
        assert changed.json()["planned"][0]["label"] == "KS-Maler"
        assert client.patch(f"/api/v1/planned/{item['id']}", headers=anna,
                            json={"account_id": h["bens"]}).status_code == 404
        assert client.patch(f"/api/v1/planned/{item['id']}", headers=anna, json={"status": "paid"}).status_code == 400
        assert client.post(f"/api/v1/planned/{item['id']}/paid", headers=anna, json={"tx_id": 999999}).status_code == 400
        done = client.post(f"/api/v1/planned/{item['id']}/paid", headers=anna, json={"tx_id": tx})
        assert done.status_code == 200, done.text
        assert db.scalar("SELECT paid_tx_id FROM planned_expenses WHERE id = ?", (item["id"],)) == tx


def test_reset_category_and_suggest_rule(db, monkeypatch):
    h = home(db, monkeypatch)
    tx = book(db, h["shared"], -2, -1999, "KS-REWE Markt")
    theirs = book(db, h["bens"], -2, -500, "KS-Geheim")
    other = db.scalar("SELECT id FROM categories WHERE kind = 'expense' ORDER BY id DESC LIMIT 1")
    db.update("transactions", "id", tx, {"category_id": other, "category_locked": 1})
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        reset = client.post(f"/api/v1/transactions/{tx}/reset", headers=anna)
        assert reset.status_code == 200, reset.text
        assert db.scalar("SELECT category_locked FROM transactions WHERE id = ?", (tx,)) == 0
        assert client.post(f"/api/v1/transactions/{theirs}/reset", headers=anna).status_code == 404
        rule = client.get(f"/api/v1/transactions/{tx}/suggest-rule", headers=anna).json()
        assert rule["sign"] == "out" and rule["matches"] >= 1
        assert client.get(f"/api/v1/transactions/{theirs}/suggest-rule", headers=anna).status_code == 404


def test_projects_are_deleted_and_get_all_matches(db, monkeypatch):
    h = home(db, monkeypatch)
    a = book(db, h["shared"], -3, -12000, "KS-Baumarkt Nord")
    b = book(db, h["shared"], -2, -3000, "KS-Baumarkt Süd")
    hidden = book(db, h["bens"], -2, -4000, "KS-Baumarkt Ben")
    moved = book(db, h["shared"], -1, -500, "KS-Baumarkt Umbuchung")
    db.update("transactions", "id", moved, {"is_transfer": 1})
    project = projects.create(db, {"name": "KS-Umbau"})
    pid = (project.get("project") or project)["id"]
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        assert client.post(f"/api/v1/projects/{pid}/assign", headers=anna, json={}).status_code == 400
        done = client.post(f"/api/v1/projects/{pid}/assign", headers=anna, json={"q": "Baumarkt"})
        assert done.status_code == 200, done.text
        assigned = {r["tx_id"] for r in db.query("SELECT tx_id FROM project_tx WHERE project_id = ?", (pid,))}
        assert {a, b} <= assigned and hidden not in assigned and moved not in assigned
        assert client.post(f"/api/v1/projects/{pid}/assign", headers=anna, json={"q": "gibtsnicht"}).status_code == 404
        assert client.delete(f"/api/v1/projects/{pid}", headers=anna).status_code == 200
        assert client.delete(f"/api/v1/projects/{pid}", headers=anna).status_code == 404


def test_charging_sessions_are_linked(db, monkeypatch):
    h = home(db, monkeypatch)
    tx = book(db, h["shared"], -2, -1234, "KS-TESLA Supercharger")
    sid = db.insert("charging_sessions", {"started": f"{d(-3)}T10:00:00", "site": "KS-Ladepark", "kwh_wh": 30000,
                                          "total_cents": 1234, "idle_cents": 0, "network": "Tesla",
                                          "session_id": "ks-1", "source": "test"})
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        unlinked = client.get("/api/v1/charging/unlinked", headers=anna).json()
        assert unlinked["count"] == 1 and unlinked["items"][0]["id"] == sid
        sugg = client.get(f"/api/v1/charging/{sid}/suggestions", headers=anna).json()["items"]
        assert [s["id"] for s in sugg] == [tx]
        assert client.post(f"/api/v1/charging/{sid}/link", headers=anna, json={"tx_id": tx}).status_code == 200
        assert db.scalar("SELECT tx_id FROM charging_sessions WHERE id = ?", (sid,)) == tx
        assert client.post(f"/api/v1/charging/{sid}/link", headers=anna, json={"tx_id": None}).status_code == 200
        assert client.post("/api/v1/charging/999/link", headers=anna, json={"tx_id": None}).status_code == 404
