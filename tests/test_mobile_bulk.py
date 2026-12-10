"""Mehrere Buchungen auf einmal zuordnen, vom Handy aus. Nur erfundene Daten."""
from kassensturz import ledger


def _setup(db):
    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    ledger.import_rows(db, acc, [
        {"booking_date": "2026-06-01", "amount_cents": -1000, "counterparty": "Erfundener Laden A", "purpose": "a"},
        {"booking_date": "2026-06-02", "amount_cents": -2000, "counterparty": "Erfundener Laden B", "purpose": "b"},
        {"booking_date": "2026-06-03", "amount_cents": -3000, "counterparty": "Erfundener Laden C", "purpose": "c"},
    ], "datei")
    ids = [r["id"] for r in db.query("SELECT id FROM transactions ORDER BY booking_date")]
    category = db.scalar("SELECT id FROM categories WHERE kind = 'expense' ORDER BY id LIMIT 1")
    transfer = db.scalar("SELECT id FROM categories WHERE kind = 'transfer' ORDER BY id LIMIT 1")
    return ids, category, transfer


def test_bulk_category_project_and_errors(client, db, monkeypatch):
    from test_mobile_write import https_client, paired_headers, reset_mobile_guards

    ids, category, transfer = _setup(db)
    reset_mobile_guards(monkeypatch)
    with https_client() as mobile:
        headers = paired_headers(mobile)
        url = "/api/v1/transactions/bulk"
        assert mobile.post(url, json={"ids": ids[:2], "category_id": category}).status_code == 401
        for bad in ({"ids": ids}, {"ids": [], "category_id": category}, {"ids": ["x"], "category_id": category},
                    {"ids": ids, "category_id": category, "project_id": None}, {"ids": [True], "category_id": category},
                    {"ids": list(range(1, 202)), "category_id": category}, {"ids": ids, "category_id": None}):
            assert mobile.post(url, json=bad, headers=headers).status_code == 400, bad
        assert mobile.post(url, json={"ids": [999999], "category_id": category}, headers=headers).status_code == 404

        r = mobile.post(url, json={"ids": ids[:2], "category_id": category}, headers=headers)
        assert r.status_code == 200 and r.json()["changed"] == 2
        got = {row["id"]: row for row in db.query("SELECT id, category_id, is_transfer FROM transactions")}
        assert got[ids[0]]["category_id"] == category and got[ids[1]]["category_id"] == category
        assert got[ids[2]]["category_id"] != category
        # Noch einmal dasselbe ändert nichts.
        assert mobile.post(url, json={"ids": ids[:2], "category_id": category}, headers=headers).json()["changed"] == 0

        assert mobile.post(url, json={"ids": [ids[2]], "category_id": transfer}, headers=headers).status_code == 200
        assert db.scalar("SELECT is_transfer FROM transactions WHERE id = ?", (ids[2],)) == 1

        project = mobile.post("/api/v1/projects", json={"name": "Erfundenes Projekt"}, headers=headers).json()
        project_id = project.get("id") or project.get("project", {}).get("id")
        r = mobile.post(url, json={"ids": ids, "project_id": project_id}, headers=headers)
        assert r.status_code == 200 and r.json()["changed"] == 3
        assert db.scalar("SELECT COUNT(*) FROM project_tx WHERE project_id = ?", (project_id,)) == 3
        assert mobile.post(url, json={"ids": ids[:1], "project_id": None}, headers=headers).status_code == 200
        assert db.scalar("SELECT COUNT(*) FROM project_tx WHERE project_id = ?", (project_id,)) == 2
        assert mobile.post(url, json={"ids": ids, "project_id": 987654}, headers=headers).status_code == 404

        texts = [c["text"] for c in mobile.get("/api/v1/changes", headers=headers).json()["items"]]
        assert any("2 Buchungen auf einmal: Kategorie" in t for t in texts)


def test_bulk_in_the_web(client, db):
    """Dasselbe in der Weboberfläche: Kategorie oder Projekt für mehrere Buchungen auf einmal."""
    ids, category, transfer = _setup(db)
    r = client.post("/api/transactions/bulk", json={"ids": ids[:2], "category_id": category})
    assert r.status_code == 200 and r.json()["changed"] == 2
    rows = db.query("SELECT category_id, category_locked, rule_ref, is_transfer FROM transactions WHERE id IN (?, ?)", tuple(ids[:2]))
    assert all((x["category_id"], x["category_locked"], x["rule_ref"], x["is_transfer"]) == (category, 1, "manual", 0) for x in rows)
    # Schon so zugeordnet: nichts zu ändern
    assert client.post("/api/transactions/bulk", json={"ids": ids[:2], "category_id": category}).json()["changed"] == 0
    assert client.post("/api/transactions/bulk", json={"ids": [ids[2]], "category_id": transfer}).json()["changed"] == 1
    assert db.scalar("SELECT is_transfer FROM transactions WHERE id = ?", (ids[2],)) == 1

    project = client.post("/api/projects", json={"name": "Erfundenes Projekt"}).json()["id"]
    assert client.post("/api/transactions/bulk", json={"ids": ids[:2], "project_id": project}).json()["changed"] == 2
    assert db.scalar("SELECT COUNT(*) FROM project_tx WHERE project_id = ?", (project,)) == 2
    assert client.post("/api/transactions/bulk", json={"ids": ids[:1], "project_id": None}).status_code == 200
    assert db.scalar("SELECT COUNT(*) FROM project_tx WHERE project_id = ?", (project,)) == 1

    for bad in ({"ids": ids}, {"ids": ids, "category_id": category, "project_id": project}, {"ids": [], "category_id": category},
                {"ids": [True], "category_id": category}, {"ids": ids, "category_id": None}, {"ids": list(range(1, 202)), "category_id": category}):
        assert client.post("/api/transactions/bulk", json=bad).status_code == 400, bad
    assert client.post("/api/transactions/bulk", json={"ids": [999999], "category_id": category}).status_code == 404
