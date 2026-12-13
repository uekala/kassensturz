"""Budgets aus der App setzen – nur erfundene Daten."""
from test_mobile_write import https_client, paired_headers, reset_mobile_guards


def _category(db, name="Testkategorie", kind="expense"):
    return db.insert("categories", {"name": name, "kind": kind})


def test_set_change_and_remove_budget(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    cid = _category(db)
    with https_client() as client:
        headers = paired_headers(client)
        r = client.put(f"/api/v1/budgets/{cid}", json={"limit_cents": 30000}, headers=headers)
        assert r.status_code == 200
        assert r.json()["budget"] == {"category_id": cid, "name": "Testkategorie", "limit_cents": 30000}
        assert db.scalar("SELECT budget_cents FROM categories WHERE id = ?", (cid,)) == 30000

        listed = client.get("/api/v1/categories", headers=headers).json()["items"]
        assert next(c for c in listed if c["id"] == cid)["budget_cents"] == 30000

        overview = client.get("/api/v1/overview", headers=headers).json()
        assert any(b["category_id"] == cid and b["limit_cents"] == 30000 for b in overview["budgets"])

        r = client.put(f"/api/v1/budgets/{cid}", json={"limit_cents": None}, headers=headers)
        assert r.status_code == 200
        assert db.scalar("SELECT budget_cents FROM categories WHERE id = ?", (cid,)) is None


def test_budget_requests_are_validated(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    expense = _category(db)
    income = _category(db, "Testeinnahme", "income")
    with https_client() as client:
        headers = paired_headers(client)
        for body in ({"limit_cents": 0}, {"limit_cents": -5}, {"limit_cents": 10_000_001}, {"limit_cents": "100"},
                     {"limit_cents": 1.5}, {"limit_cents": True}, {}, {"limit_cents": 100, "name": "x"}):
            r = client.put(f"/api/v1/budgets/{expense}", json=body, headers=headers)
            assert r.status_code == 400, body
        assert client.put(f"/api/v1/budgets/{income}", json={"limit_cents": 100}, headers=headers).status_code == 400
        assert client.put("/api/v1/budgets/999999", json={"limit_cents": 100}, headers=headers).status_code == 404
        assert client.put("/api/v1/budgets/abc", json={"limit_cents": 100}, headers=headers).status_code == 404
        assert db.scalar("SELECT budget_cents FROM categories WHERE id = ?", (expense,)) is None


def test_budget_write_needs_a_paired_device(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    cid = _category(db)
    with https_client() as client:
        r = client.put(f"/api/v1/budgets/{cid}", json={"limit_cents": 100})
        assert r.status_code == 401
        r = client.put(f"/api/v1/budgets/{cid}", json={"limit_cents": 100}, headers={"Authorization": "Bearer falsch"})
        assert r.status_code == 401
        assert db.scalar("SELECT budget_cents FROM categories WHERE id = ?", (cid,)) is None


def test_budget_write_is_rate_limited(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    cid = _category(db)
    with https_client() as client:
        headers = paired_headers(client)
        codes = [client.put(f"/api/v1/budgets/{cid}", json={"limit_cents": 100 + i}, headers=headers).status_code
                 for i in range(61)]
    assert codes[:60] == [200] * 60 and codes[60] == 429


def test_share_budget_from_the_app(db, monkeypatch):
    from kassensturz import periods, salary_rules
    reset_mobile_guards(monkeypatch)
    periods.set_basis(db, periods.CALENDAR)
    cid = _category(db)
    salary_rules.create_rule(db, {"name": "Gehalt", "keyword": "Lohn", "expected_cents": 200_000})
    with https_client() as client:
        headers = paired_headers(client)
        r = client.put(f"/api/v1/budgets/{cid}", json={"share_bp": 2_500}, headers=headers)
        assert r.status_code == 200
        assert r.json()["budget"]["share_bp"] == 2_500
        assert db.scalar("SELECT budget_bp FROM categories WHERE id = ?", (cid,)) == 2_500
        overview = client.get("/api/v1/overview", headers=headers).json()
        item = next(b for b in overview["budgets"] if b["category_id"] == cid)
        assert (item["basis"], item["share_bp"], item["limit_cents"]) == ("share", 2_500, 50_000)
        assert (item["income_cents"], item["estimated"]) == (200_000, True)
        assert "forecast_end" in overview["forecast"]
        assert overview["forecast"]["forecast_basis"] == "default"
        for body in ({"share_bp": 10_001}, {"share_bp": -1}, {"share_bp": 1.5},
                     {"share_bp": 10, "limit_cents": 100}):
            assert client.put(f"/api/v1/budgets/{cid}", json=body, headers=headers).status_code == 400
        r = client.put(f"/api/v1/budgets/{cid}", json={"limit_cents": 30_000}, headers=headers)
        assert r.status_code == 200
        assert db.scalar("SELECT budget_bp FROM categories WHERE id = ?", (cid,)) is None
        item = next(b for b in client.get("/api/v1/overview", headers=headers).json()["budgets"]
                    if b["category_id"] == cid)
        assert (item["basis"], item["limit_cents"]) == ("fixed", 30_000)


def test_budget_strategy_from_the_app(db, monkeypatch):
    from kassensturz import periods, salary_rules
    reset_mobile_guards(monkeypatch)
    periods.set_basis(db, periods.CALENDAR)
    salary_rules.create_rule(db, {"name": "Gehalt", "keyword": "Lohn", "expected_cents": 200_000})
    with https_client() as client:
        headers = paired_headers(client)
        info = client.get("/api/v1/budget-strategy", headers=headers).json()
        assert "ausgewogen" in info["templates"] and info["review"] is None
        preview = client.post("/api/v1/budget-strategy", json={"template": "sparfokus"}, headers=headers)
        assert preview.status_code == 200 and preview.json()["shares"]["sparen"] == 3500
        assert db.scalar("SELECT COUNT(*) FROM categories WHERE budget_bp IS NOT NULL") == 0
        applied = client.post("/api/v1/budget-strategy", json={"template": "sparfokus", "apply": True}, headers=headers)
        assert applied.status_code == 200
        assert db.scalar("SELECT budget_bp FROM categories WHERE builtin_key = 'sparen'") == 3500
        assert client.get("/api/v1/budget-strategy", headers=headers).json()["review"]["groups"][2]["plan_bp"] == 3500
        bad = client.post("/api/v1/budget-strategy", json={"shares": {"bedarf": 1}}, headers=headers)
        assert bad.status_code == 400
        assert client.post("/api/v1/budget-strategy", json={"x": 1}, headers=headers).status_code == 400
