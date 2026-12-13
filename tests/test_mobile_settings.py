"""Einstellungen und Verwaltung aus der App wie im Web – nur erfundene Daten."""
from test_mobile_write import https_client, paired_headers, reset_mobile_guards

from kassensturz import household


def _pair(client, person_id=None, name="Testhandy"):
    secret = client.post("/api/mobile/pairings", json={"person_id": person_id} if person_id else {}).json()["pairing_secret"]
    pair = client.post("/api/v1/pair", json={"pairing_secret": secret, "device_name": name}).json()
    return {"Authorization": f"Bearer {pair['access_token']}"}


def test_settings_are_read_and_changed(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    with https_client() as client:
        assert client.get("/api/v1/settings").status_code == 401
        headers = paired_headers(client)
        caps = client.get("/api/v1/me", headers=headers).json()["capabilities"]
        assert {"settings", "persons", "calendar", "devices", "export", "health.check"} <= set(caps)
        start = client.get("/api/v1/settings", headers=headers).json()
        assert set(start) == {"profile", "buffer_cents", "deduct_reserve", "month_basis", "month_basis_choice",
                              "payee_similarity", "budget_income_mode"}
        assert start["budget_income_mode"] == "stabil"
        bad = client.put("/api/v1/settings", headers=headers, json={"budget_income_mode": "egal"})
        assert bad.status_code == 400
        flat = client.put("/api/v1/settings", headers=headers, json={"budget_income_mode": "periode"})
        assert flat.status_code == 200 and flat.json()["budget_income_mode"] == "periode"
        assert db.get_setting("budget_income_mode") == "periode"
        changed = client.put("/api/v1/settings", headers=headers, json={
            "profile": {"name": "Erika Muster", "street": "Testweg 1", "city": "12345 Musterstadt", "email": "e@example.org"},
            "buffer_cents": 25000, "month_basis": "calendar", "payee_similarity": 0, "deduct_reserve": True})
        assert changed.status_code == 200, changed.text
        body = changed.json()
        assert body["profile"]["name"] == "Erika Muster" and body["buffer_cents"] == 25000
        assert body["month_basis_choice"] == "calendar" and body["payee_similarity"] == 0 and body["deduct_reserve"] is True
        assert db.get_setting("buffer_cents") == 25000
        for bad in ({}, {"options": {}}, {"buffer_cents": -1}, {"buffer_cents": "5"}, {"month_basis": "sometimes"},
                    {"payee_similarity": 20}, {"profile": {"iban": "x"}}, {"profile": {"name": "x" * 500}}):
            assert client.put("/api/v1/settings", headers=headers, json=bad).status_code == 400, bad


def test_persons_and_their_budgets(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    category = db.scalar("SELECT id FROM categories WHERE kind = 'expense' ORDER BY id LIMIT 1")
    with https_client() as client:
        headers = paired_headers(client)
        made = client.post("/api/v1/persons", headers=headers, json={"name": "Anna"})
        assert made.status_code == 201, made.text
        anna = made.json()["person"]["id"]
        assert client.post("/api/v1/persons", headers=headers, json={"name": "anna"}).status_code == 409
        assert client.post("/api/v1/persons", headers=headers, json={"name": "Ben", "role": "admin"}).status_code == 400
        assert client.patch(f"/api/v1/persons/{anna}", headers=headers, json={"name": "Anna M."}).json()["person"]["name"] == "Anna M."
        assert [p["name"] for p in client.get("/api/v1/persons", headers=headers).json()["items"]] == ["Anna M."]
        budget = client.put(f"/api/v1/persons/{anna}/budgets/{category}", headers=headers, json={"budget_cents": 12000})
        assert budget.status_code == 200, budget.text
        limits = client.get(f"/api/v1/persons/{anna}/budgets", headers=headers).json()["limits"]
        assert limits == [{"category_id": category, "cents": 12000}]
        assert client.put(f"/api/v1/persons/{anna}/budgets/{category}", headers=headers,
                          json={"budget_cents": None}).status_code == 200
        assert client.get("/api/v1/persons/9999/budgets", headers=headers).status_code == 404
        assert client.delete(f"/api/v1/persons/{anna}", headers=headers).status_code == 200
        assert client.delete(f"/api/v1/persons/{anna}", headers=headers).status_code == 404


def test_a_phone_cannot_turn_itself_into_a_child(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    anna = household.create_person(db, {"name": "Anna"})["id"]
    with https_client() as client:
        headers = _pair(client, anna)
        assert client.patch(f"/api/v1/persons/{anna}", headers=headers, json={"is_child": True}).status_code == 409


def test_a_child_phone_manages_nothing(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    kid = household.create_person(db, {"name": "Kind", "is_child": True})["id"]
    with https_client() as client:
        headers = _pair(client, kid)
        caps = client.get("/api/v1/me", headers=headers).json()["capabilities"]
        assert "settings" not in caps and "persons" not in caps
        for path in ("/api/v1/settings", "/api/v1/persons", "/api/v1/calendar", "/api/v1/devices", "/api/v1/export.csv",
                     "/api/v1/payees/groups"):
            assert client.get(path, headers=headers).status_code == 403, path
        assert client.post("/api/v1/persons", headers=headers, json={"name": "X"}).status_code == 403


def test_settlement_is_removed_only_by_those_involved(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    anna = household.create_person(db, {"name": "Anna"})["id"]
    ben = household.create_person(db, {"name": "Ben"})["id"]
    cara = household.create_person(db, {"name": "Cara"})["id"]
    with https_client() as client:
        annas = _pair(client, anna, "Anna")
        caras = _pair(client, cara, "Cara")
        made = client.post("/api/v1/household/settlements", headers=annas, json={"to_person_id": ben, "cents": 1500,
                                                                                    "note": "Test"})
        assert made.status_code == 201, made.text
        sid = db.scalar("SELECT id FROM settlements")
        assert client.delete(f"/api/v1/household/settlements/{sid}", headers=caras).status_code == 404
        assert client.delete(f"/api/v1/household/settlements/{sid}", headers=annas).status_code == 200
        assert db.scalar("SELECT COUNT(*) FROM settlements") == 0


def test_calendar_devices_export_and_backups(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    with https_client() as client:
        headers = paired_headers(client)
        other = _pair(client, None, "Altes Handy")
        assert client.get("/api/v1/calendar", headers=headers).json()["enabled"] is False
        on = client.post("/api/v1/calendar", headers=headers, json={"action": "on"}).json()
        assert on["enabled"] is True and on["url"]
        renewed = client.post("/api/v1/calendar", headers=headers, json={"action": "renew"}).json()
        assert renewed["url"] != on["url"]
        assert client.post("/api/v1/calendar", headers=headers, json={"action": "explode"}).status_code == 400
        assert client.post("/api/v1/calendar", headers=headers, json={"action": "off"}).json()["enabled"] is False

        items = client.get("/api/v1/devices", headers=headers).json()["items"]
        assert len(items) == 2 and sum(1 for d in items if d["this_device"]) == 1
        assert all("token" not in key for d in items for key in d)
        mine = next(d["id"] for d in items if d["this_device"])
        theirs = next(d["id"] for d in items if not d["this_device"])
        assert client.delete(f"/api/v1/devices/{mine}", headers=headers).status_code == 409
        assert client.delete(f"/api/v1/devices/{theirs}", headers=headers).status_code == 200
        assert client.get("/api/v1/me", headers=other).status_code == 401
        assert client.delete("/api/v1/devices/unbekannt", headers=headers).status_code == 404

        account = db.insert("accounts", {"name": "Testkonto", "kind": "giro", "created": "2026-11-01T00:00:00"})
        db.insert("transactions", {"account_id": account, "booking_date": "2026-11-02", "amount_cents": -1234,
                                   "counterparty": "=SUMME(A1)", "purpose": "Test", "hash": "x1", "created": "2026-11-02"})
        csv = client.get("/api/v1/export.csv", headers=headers)
        assert csv.status_code == 200 and csv.headers["content-type"].startswith("text/csv")
        text = csv.content.decode("utf-8-sig")
        assert "-12,34" in text and "'=SUMME(A1)" in text

        assert client.post("/api/v1/health/backup-check", headers=headers).status_code == 200
        assert client.post("/api/v1/health/restore-rehearsal", headers=headers).status_code == 200


def test_payee_groups_only_show_what_the_phone_sees(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    anna = household.create_person(db, {"name": "Anna"})["id"]
    ben = household.create_person(db, {"name": "Ben"})["id"]
    own = db.insert("accounts", {"name": "Bens Konto", "kind": "giro", "owner_person_id": ben, "created": "2026-11-01T00:00:00"})
    for i, name in enumerate(("Geheimladen GmbH", "Geheimladen GmbH Filiale", "Geheimladen")):
        db.insert("transactions", {"account_id": own, "booking_date": f"2026-11-0{i + 1}", "amount_cents": -100,
                                   "counterparty": name, "purpose": "", "hash": f"g{i}", "created": "2026-11-01"})
    with https_client() as client:
        headers = _pair(client, anna)
        text = client.get("/api/v1/payees/groups", headers=headers).text
        assert "Geheimladen" not in text
