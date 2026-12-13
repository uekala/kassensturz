"""Budget-Strategie 50/30/20 und Co. Nur erfundene Daten."""
from datetime import date, timedelta

from kassensturz import budget_strategy, periods, salary_rules

TODAY = date.today()


def _key(db, key):
    return db.scalar("SELECT id FROM categories WHERE builtin_key = ?", (key,))


def _book(db, account, cents, cid, days_ago=10, **extra):
    day = (TODAY - timedelta(days=days_ago)).isoformat()
    row = {"account_id": account, "booking_date": day, "amount_cents": cents, "created": day,
           "is_transfer": 0, "category_id": cid}
    row.update(extra)
    db.insert("transactions", row)


def _setup(db):
    periods.set_basis(db, periods.CALENDAR)
    account = db.insert("accounts", {"name": "Testgiro", "kind": "giro", "created": "2026-01-01"})
    salary_rules.create_rule(db, {"name": "Gehalt", "keyword": "Lohn", "expected_cents": 300_000,
                                  "is_primary": True})
    _book(db, account, -90_000, _key(db, "miete"))
    _book(db, account, -30_000, _key(db, "supermarkt"))
    _book(db, account, -20_000, _key(db, "restaurant"))
    _book(db, account, -10_000, _key(db, "streaming"))
    _book(db, account, -5_000, _key(db, "steuern"))
    return account


def test_plan_splits_groups_by_spending(db):
    _setup(db)
    result = budget_strategy.plan(db, budget_strategy.TEMPLATES["ausgewogen"]["shares"])
    rows = {r["name"]: r for r in result["categories"]}
    by_group = {}
    for r in result["categories"]:
        by_group[r["group"]] = by_group.get(r["group"], 0) + r["share_bp"]
    assert by_group == {"bedarf": 5000, "wuensche": 3000, "sparen": 2000}
    # Wohnen hatte 90.000 von 125.000 Bedarf-Ausgaben, also rund 72 % des Bedarf-Anteils
    assert abs(rows["Wohnen"]["share_bp"] - 3600) <= 1
    assert rows["Freizeit"]["share_bp"] == 2000 and rows["Abos & Medien"]["share_bp"] == 1000
    # Finanzen hat Unterkategorien aus zwei Gruppen: die Unterkategorien bekommen die Budgets
    assert "Finanzen" not in rows and rows["Sparen & Investieren"]["share_bp"] == 2000
    assert rows["Steuern"]["group"] == "bedarf"
    assert rows["Sparen & Investieren"]["budget_cents"] == 60_000


def test_apply_sets_percent_budgets_and_clears_old_ones(client, db):
    _setup(db)
    finanzen = _key(db, "finanzen")
    db.update("categories", "id", finanzen, {"budget_bp": 1234})
    r = client.post("/api/budget-strategy", json={"template": "sparfokus", "apply": True})
    assert r.status_code == 200, r.text
    assert db.scalar("SELECT budget_bp FROM categories WHERE id = ?", (finanzen,)) is None
    assert db.scalar("SELECT budget_bp FROM categories WHERE builtin_key = 'sparen'") == 3500
    total = db.scalar("SELECT SUM(budget_bp) FROM categories")
    assert total == 10_000
    assert client.get("/api/budget-strategy").json()["chosen"]["template"] == "sparfokus"


def test_preview_does_not_write_and_validates(client, db):
    _setup(db)
    r = client.post("/api/budget-strategy", json={"shares": {"bedarf": 6000, "wuensche": 2000, "sparen": 2000}})
    assert r.status_code == 200
    assert db.scalar("SELECT COUNT(*) FROM categories WHERE budget_bp IS NOT NULL") == 0
    for bad in ({"bedarf": 6000, "wuensche": 2000, "sparen": 1000}, {"bedarf": 6000},
                {"bedarf": 6000.0, "wuensche": 2000, "sparen": 2000}, None):
        assert client.post("/api/budget-strategy", json={"shares": bad}).status_code == 400


def test_group_can_be_changed(client, db):
    _setup(db)
    bildung = _key(db, "bildung")
    assert client.patch(f"/api/categories/{bildung}", json={"budget_group": "sparen"}).status_code == 200
    rows = {r["name"]: r for r in budget_strategy.plan(db, budget_strategy.TEMPLATES["ausgewogen"]["shares"])["categories"]}
    assert rows["Bildung"]["group"] == "sparen"
    assert client.patch(f"/api/categories/{bildung}", json={"budget_group": "x"}).status_code == 400


def test_hints_when_need_is_higher_than_the_share(db):
    _setup(db)
    result = budget_strategy.plan(db, {"bedarf": 1000, "wuensche": 5000, "sparen": 4000})
    assert any("Bedarf" in h for h in result["hints"])


def test_review_compares_plan_and_actual(client, db):
    _setup(db)
    budget_strategy.apply(db, budget_strategy.TEMPLATES["ausgewogen"]["shares"], "ausgewogen")
    label = periods.month_of(db, TODAY - timedelta(days=10))
    review = client.get(f"/api/budget-strategy?month={label}").json()["review"]
    groups = {g["key"]: g for g in review["groups"]}
    assert groups["bedarf"]["plan_bp"] == 5000
    assert groups["bedarf"]["spent_cents"] == 125_000
    assert groups["wuensche"]["spent_cents"] == 30_000
    assert groups["bedarf"]["actual_bp"] == 125_000 * 10_000 // review["income_cents"]


def test_savings_plan_fills_goals_in_order_then_invests(client, db):
    _setup(db)
    budget_strategy.apply(db, budget_strategy.TEMPLATES["ausgewogen"]["shares"], "ausgewogen")
    first = client.post("/api/goals", json={"name": "Urlaub", "target_cents": 20_000}).json()["id"]
    r = client.post("/api/budget-strategy/notgroschen")
    assert r.status_code == 200
    target = budget_strategy.emergency_target(db)
    assert target == (90_000 + 30_000 + 20_000 + 10_000 + 5_000) * 30 // 90 * 3
    plan = client.get("/api/budget-strategy").json()["savings_plan"]
    assert plan["budget_cents"] == 60_000
    names = [g["name"] for g in plan["goals"]]
    assert names[0] == "Notgroschen"
    assert plan["goals"][0]["cents"] == 60_000 and plan["invest_cents"] == 0
    assert db.scalar("SELECT priority FROM goals WHERE name = 'Notgroschen'") == 0
    assert first
    # Notgroschen erreicht: der Spar-Anteil geht an das nächste Ziel, der Rest ins Investieren
    db.execute("UPDATE goals SET saved_cents = target_cents WHERE name = 'Notgroschen'")
    plan = client.get("/api/budget-strategy").json()["savings_plan"]
    assert [(g["name"], g["cents"]) for g in plan["goals"]] == [("Urlaub", 20_000)]
    assert plan["invest_cents"] == 40_000


def test_no_review_without_strategy(client, db):
    _setup(db)
    data = client.get("/api/budget-strategy").json()
    assert data["review"] is None and data["savings_plan"] is None
