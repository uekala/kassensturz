"""Pflege aus der App: Projekte, Sparziele, Kategorien, Gelerntes – nur erfundene Daten."""
from test_mobile_write import https_client, paired_headers, reset_mobile_guards

from kassensturz import household


def test_projects_are_created_and_changed(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    with https_client() as client:
        assert client.post("/api/v1/projects", json={"name": "Erfundener Umbau"}).status_code == 401
        headers = paired_headers(client)
        assert "manage" in client.get("/api/v1/me", headers=headers).json()["capabilities"]
        made = client.post("/api/v1/projects", json={"name": "Erfundener Umbau", "budget_cents": 500000}, headers=headers)
        assert made.status_code == 201, made.text
        project = made.json()["project"]
        assert (project["name"], project["budget_cents"], project["archived"]) == ("Erfundener Umbau", 500000, False)
        assert client.post("/api/v1/projects", json={"name": "erfundener umbau"}, headers=headers).status_code in (400, 409)
        assert client.post("/api/v1/projects", json={"name": "X", "archived": True}, headers=headers).status_code == 400
        url = f"/api/v1/projects/{project['id']}"
        changed = client.patch(url, json={"name": "Umbau Bad", "archived": True}, headers=headers)
        assert changed.status_code == 200 and changed.json()["project"]["name"] == "Umbau Bad"
        assert changed.json()["project"]["archived"] is True
        assert client.patch(url, json={}, headers=headers).status_code == 400
        assert client.patch("/api/v1/projects/999999", json={"name": "x"}, headers=headers).status_code == 404
        assert [p["name"] for p in client.get("/api/v1/projects", headers=headers).json()["items"]] == ["Umbau Bad"]


def test_goals_are_created_changed_and_deleted(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    with https_client() as client:
        headers = paired_headers(client)
        made = client.post("/api/v1/goals", json={"name": "Erfundener Urlaub", "target_cents": 200000, "saved_cents": 5000,
                                                 "due_date": "2027-08-01"}, headers=headers)
        assert made.status_code == 201, made.text
        goal_id = made.json()["id"]
        goals = client.get("/api/v1/overview", headers=headers).json()["goals"]
        assert [(g["name"], g["target_cents"], g["saved_cents"]) for g in goals] == [("Erfundener Urlaub", 200000, 5000)]
        for bad in ({"name": "x"}, {"name": "x", "target_cents": 0}, {"name": "x", "target_cents": 5, "account_id": 1}):
            assert client.post("/api/v1/goals", json=bad, headers=headers).status_code == 400, bad
        assert client.patch(f"/api/v1/goals/{goal_id}", json={"saved_cents": 9000}, headers=headers).status_code == 200
        assert db.scalar("SELECT saved_cents FROM goals WHERE id = ?", (goal_id,)) == 9000
        assert client.patch(f"/api/v1/goals/{goal_id}", json={"owner_person_id": 1}, headers=headers).status_code == 400
        assert client.patch("/api/v1/goals/999999", json={"saved_cents": 1}, headers=headers).status_code == 404
        assert client.delete(f"/api/v1/goals/{goal_id}", headers=headers).status_code == 200
        assert db.scalar("SELECT COUNT(*) FROM goals") == 0
        assert client.delete(f"/api/v1/goals/{goal_id}", headers=headers).status_code == 404


def test_a_goal_of_another_person_stays_out_of_reach(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    anna = household.create_person(db, {"name": "Anna"})["id"]
    ben = household.create_person(db, {"name": "Ben"})["id"]
    theirs = db.insert("goals", {"name": "Bens Rad", "target_cents": 90000, "saved_cents": 0, "owner_person_id": ben,
                                 "created": "2026-11-01T00:00:00"})
    with https_client() as client:
        secret = client.post("/api/mobile/pairings", json={"person_id": anna}).json()["pairing_secret"]
        token = client.post("/api/v1/pair", json={"pairing_secret": secret, "device_name": "Anna"}).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        assert client.patch(f"/api/v1/goals/{theirs}", json={"saved_cents": 1}, headers=headers).status_code == 404
        assert client.delete(f"/api/v1/goals/{theirs}", headers=headers).status_code == 404
        mine = client.post("/api/v1/goals", json={"name": "Annas Ziel", "target_cents": 1000}, headers=headers).json()["id"]
        assert db.scalar("SELECT owner_person_id FROM goals WHERE id = ?", (mine,)) == anna


def test_categories_are_added_and_renamed(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    parent = db.one("SELECT id, kind FROM categories WHERE parent_id IS NULL AND kind = 'expense' ORDER BY id LIMIT 1")
    child = db.one("SELECT id FROM categories WHERE parent_id IS NOT NULL ORDER BY id LIMIT 1")
    with https_client() as client:
        headers = paired_headers(client)
        made = client.post("/api/v1/categories", json={"name": " Erfundenes  Hobby ", "parent_id": parent["id"]}, headers=headers)
        assert made.status_code == 201 and made.json()["name"] == "Erfundenes Hobby"
        row = db.one("SELECT parent_id, kind FROM categories WHERE id = ?", (made.json()["id"],))
        assert (row["parent_id"], row["kind"]) == (parent["id"], "expense")
        assert client.post("/api/v1/categories", json={"name": "erfundenes hobby"}, headers=headers).status_code == 409
        for bad in ({"name": ""}, {"name": "x", "parent_id": child["id"]}, {"name": "x", "parent_id": "1"}, {"name": "x", "kind": "income"}):
            assert client.post("/api/v1/categories", json=bad, headers=headers).status_code == 400, bad
        url = f"/api/v1/categories/{made.json()['id']}"
        assert client.patch(url, json={"name": "Erfundener Sport"}, headers=headers).json()["name"] == "Erfundener Sport"
        assert client.patch(url, json={"name": "x", "budget_cents": 5}, headers=headers).status_code == 400
        assert client.patch("/api/v1/categories/999999", json={"name": "x"}, headers=headers).status_code == 404
        names = [c["name"] for c in client.get("/api/v1/categories", headers=headers).json()["items"]]
        assert "Erfundener Sport" in names


def test_own_categories_are_moved_and_deleted(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    ids = {r["builtin_key"]: r["id"] for r in db.query("SELECT id, builtin_key FROM categories WHERE builtin_key IS NOT NULL")}
    acc = db.insert("accounts", {"name": "KS-Giro", "kind": "giro"})
    with https_client() as client:
        headers = paired_headers(client)
        assert "categories.manage" in client.get("/api/v1/me", headers=headers).json()["capabilities"]
        bike = client.post("/api/v1/categories", json={"name": "Erfundenes Rad", "parent_id": ids["mobilitaet"]},
                           headers=headers).json()["id"]
        tx = db.insert("transactions", {"account_id": acc, "booking_date": "2026-12-01", "amount_cents": -5000,
                                        "counterparty": "Erfundener Laden", "category_id": bike, "category_locked": 1})
        items = {c["id"]: c for c in client.get("/api/v1/categories", headers=headers).json()["items"]}
        assert items[bike]["custom"] is True and items[ids["auto"]]["custom"] is False

        url = f"/api/v1/categories/{bike}"
        assert client.patch(url, json={"parent_id": ids["freizeit"]}, headers=headers).status_code == 200
        row = db.one("SELECT name, parent_id FROM categories WHERE id = ?", (bike,))
        assert (row["name"], row["parent_id"]) == ("Erfundenes Rad", ids["freizeit"])
        assert db.scalar("SELECT category_id FROM transactions WHERE id = ?", (tx,)) == bike
        assert db.scalar("SELECT text FROM audit_log ORDER BY id DESC LIMIT 1") == "Kategorie „Erfundenes Rad“ gehört jetzt zu „Freizeit“"

        # Nicht unter sich selbst, eine Unterkategorie, eine Einnahme oder die Umbuchung
        for bad in (bike, ids["auto"], ids["gehalt"], ids["umbuchung"], 999999, "1", True):
            assert client.patch(url, json={"parent_id": bad}, headers=headers).status_code == 400, bad
        # Eingebaute bleiben, wo sie sind
        assert client.patch(f"/api/v1/categories/{ids['auto']}", json={"parent_id": None}, headers=headers).status_code == 400
        assert client.delete(f"/api/v1/categories/{ids['auto']}", headers=headers).status_code == 400

        # Als Oberkategorie mit Kind darf sie nicht mehr unter eine andere
        assert client.patch(url, json={"parent_id": None}, headers=headers).status_code == 200
        child = client.post("/api/v1/categories", json={"name": "Erfundenes Zubehör", "parent_id": bike}, headers=headers).json()["id"]
        assert client.patch(url, json={"parent_id": ids["freizeit"]}, headers=headers).status_code == 400
        assert client.delete(f"/api/v1/categories/{child}", headers=headers).json() == {"ok": True}

        client.patch(url, json={"parent_id": ids["freizeit"]}, headers=headers)
        assert client.delete(url, headers=headers).json() == {"ok": True}
        assert db.scalar("SELECT category_id FROM transactions WHERE id = ?", (tx,)) == ids["freizeit"]
        assert client.delete(url, headers=headers).status_code == 404


def test_learned_entries_are_listed_and_forgotten(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    category = db.scalar("SELECT id FROM categories WHERE kind = 'expense' ORDER BY id LIMIT 1")
    learned = db.insert("learned_categories", {"key": "erfundener laden", "label": "Erfundener Laden", "sign": "out",
                                                "category_id": category})
    with https_client() as client:
        headers = paired_headers(client)
        items = client.get("/api/v1/learned", headers=headers).json()["items"]
        assert [(i["id"], i["label"], i["sign"]) for i in items] == [(learned, "Erfundener Laden", "out")]
        assert set(items[0]) == {"id", "label", "sign", "category"}
        assert client.delete(f"/api/v1/learned/{learned}", headers=headers).status_code == 200
        assert client.get("/api/v1/learned", headers=headers).json()["items"] == []
        assert client.delete(f"/api/v1/learned/{learned}", headers=headers).status_code == 404


def test_learned_entries_only_show_payees_the_person_sees(db, monkeypatch):
    """Gelerntes steht unter dem Namen der Gegenstelle: Empfänger aus Bens privatem Konto sieht Anna nicht."""
    from test_household import pair

    reset_mobile_guards(monkeypatch)
    anna = household.create_person(db, {"name": "Anna"})["id"]
    ben = household.create_person(db, {"name": "Ben"})["id"]
    shared = db.insert("accounts", {"name": "KS-Gemeinsam", "kind": "giro"})
    bens = db.insert("accounts", {"name": "KS-Bens Konto", "kind": "giro", "owner_person_id": ben})
    category = db.scalar("SELECT id FROM categories WHERE kind = 'expense' ORDER BY id LIMIT 1")
    for account, name in ((shared, "Erfundener Supermarkt"), (bens, "Erfundene Praxis")):
        db.insert("transactions", {"account_id": account, "booking_date": "2026-06-01", "amount_cents": -1000,
                                   "counterparty": name, "created": "2026-06-01T00:00:00"})
        db.insert("learned_categories", {"key": name.lower(), "label": name, "sign": "out", "category_id": category})
    private = db.scalar("SELECT id FROM learned_categories WHERE label = 'Erfundene Praxis'")
    with https_client() as client:
        a = pair(client, anna, "Annas Handy")
        b = pair(client, ben, "Bens Handy")
        assert [i["label"] for i in client.get("/api/v1/learned", headers=a).json()["items"]] == ["Erfundener Supermarkt"]
        assert {i["label"] for i in client.get("/api/v1/learned", headers=b).json()["items"]} == {
            "Erfundener Supermarkt", "Erfundene Praxis"}
        assert client.delete(f"/api/v1/learned/{private}", headers=a).status_code == 404
