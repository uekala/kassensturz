"""Verträge und Budgets der letzten zwölf Monate für die App. Nur erfundene Daten."""
from datetime import date

from test_income_history import _contract, _months, _tx

from kassensturz import analytics, mobile_read, periods

TODAY = date(2026, 12, 15)


def test_contract_history_counts_what_was_debited(db):
    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    _contract(db, "strom", kind="expense")
    _contract(db, "beendet", kind="expense", active=0)
    _contract(db, "weg", kind="expense", status="ignored")
    _contract(db, "job")
    _tx(db, acc, "2025-12-31", -9900, contract_key="strom")  # vor dem Zeitraum
    _tx(db, acc, "2026-02-01", -8000, contract_key="strom")
    _tx(db, acc, "2026-02-03", -2000, contract_key="beendet")
    _tx(db, acc, "2026-02-04", -3000, contract_key="weg")
    _tx(db, acc, "2026-02-05", -4000)
    _tx(db, acc, "2026-02-06", -5000, contract_key="strom", is_transfer=1)
    _tx(db, acc, "2026-02-27", 300000, contract_key="job")
    split = _tx(db, acc, "2026-04-01", -60000, contract_key="strom")
    db.insert("splits", {"tx_id": split, "amount_cents": -10000,
                         "category_id": db.scalar("SELECT id FROM categories WHERE builtin_key = 'miete'")})
    _tx(db, acc, "2026-04-20", 1000, contract_key="strom")  # Erstattung

    result = mobile_read.get_contract_history(db, today=TODAY)
    assert [m["month"] for m in result["months"]] == [f"2026-{m:02d}" for m in range(1, 13)]
    assert _months(result) == {"2026-02": 10000, "2026-04": 59000}
    assert result["average_cents"] == round(69000 / 10)  # Februar bis November
    assert "limit_cents" not in result


def _budget(db, key, cents):
    db.execute("UPDATE categories SET budget_cents = ? WHERE builtin_key = ?", (cents, key))
    return db.scalar("SELECT id FROM categories WHERE builtin_key = ?", (key,))


def _family(db):
    """Eine Oberkategorie mit ihrer Unterkategorie und eine fremde Oberkategorie."""
    child = db.one("SELECT c.builtin_key AS child, p.builtin_key AS parent FROM categories c JOIN categories p "
                   "ON p.id = c.parent_id WHERE c.kind = 'expense' ORDER BY c.id LIMIT 1")
    other = db.scalar("SELECT builtin_key FROM categories WHERE kind = 'expense' AND parent_id IS NULL "
                      "AND builtin_key != ? ORDER BY id LIMIT 1", (child["parent"],))
    return child["parent"], child["child"], other


def test_budget_history_counts_parent_and_child_once(db):
    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    parent_key, child_key, other_key = _family(db)
    parent, child = _budget(db, parent_key, 50000), _budget(db, child_key, 20000)
    other = db.scalar("SELECT id FROM categories WHERE builtin_key = ?", (other_key,))
    _tx(db, acc, "2026-10-05", -30000, category_id=child)
    _tx(db, acc, "2026-10-06", -40000, category_id=parent)
    _tx(db, acc, "2026-10-07", -9000, category_id=other)
    _tx(db, acc, "2026-12-05", -10000, category_id=child)

    result = mobile_read.get_budget_history(db, today=TODAY)
    assert _months(result) == {"2026-10": 70000, "2026-12": 10000}
    assert result["limit_cents"] == 50000
    assert result["average_cents"] == 35000  # Oktober und November, ohne den laufenden Monat

    _budget(db, parent_key, None)
    result = mobile_read.get_budget_history(db, today=TODAY)
    assert result["limit_cents"] == 20000 and _months(result) == {"2026-10": 30000, "2026-12": 10000}


def test_budget_total_counts_parent_and_child_once(db):
    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    parent_key, child_key, other_key = _family(db)
    parent, child, other = _budget(db, parent_key, 50000), _budget(db, child_key, 20000), _budget(db, other_key, 5000)
    for cents, category in ((-10000, child), (-20000, parent), (-1000, other)):
        _tx(db, acc, "2026-12-05", cents, category_id=category)

    def total():
        return analytics.budget_total(analytics.budgets(db, TODAY))

    assert total() == {"limit_cents": 55000, "spent_cents": 31000}
    plan = analytics.budget_plan(analytics.budgets(db, TODAY), {"cents": 60000})
    assert (plan["planned_cents"], plan["over_cents"]) == (55000, 0)
    _budget(db, parent_key, None)
    assert total() == {"limit_cents": 25000, "spent_cents": 11000}
    assert analytics.budget_total([]) == {"limit_cents": 0, "spent_cents": 0}


def test_budget_history_follows_the_evaluation_month(db, monkeypatch):
    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    cat = _budget(db, _family(db)[2], 50000)
    _tx(db, acc, "2026-10-29", -7000, category_id=cat)
    real = periods.bounds
    monkeypatch.setattr(periods, "bounds", lambda d, label: (
        (date(2026, 10, 28), date(2026, 11, 27)) if label == "2026-11" else
        (date(2026, 9, 28), date(2026, 10, 27)) if label == "2026-10" else real(d, label)))
    assert _months(mobile_read.get_budget_history(db, today=TODAY)) == {"2026-11": 7000}


def test_without_budgets_the_history_is_empty(db):
    result = mobile_read.get_budget_history(db, today=TODAY)
    assert result["limit_cents"] == 0 and result["average_cents"] == 0 and not _months(result)


def test_planning_history_respects_private_accounts_and_children(db, monkeypatch):
    from test_mobile_plans import home
    from test_mobile_write import https_client, paired_headers

    h = home(db, monkeypatch)
    _contract(db, "strom", kind="expense")
    cat = _budget(db, _family(db)[2], 50000)
    day = date.today().replace(day=1).isoformat()
    _tx(db, h["shared"], day, -2000, contract_key="strom", category_id=cat)
    _tx(db, h["bens"], day, -500, contract_key="strom", category_id=cat)
    with https_client() as client:
        paths = ("/api/v1/contracts/history", "/api/v1/budgets/history")
        assert [client.get(path).status_code for path in paths] == [401, 401]
        headers = paired_headers(client)
        assert "planning.history" in client.get("/api/v1/me", headers=headers).json()["capabilities"]

        def answers(person):
            db.execute("UPDATE mobile_devices SET person_id = ?", (person,))
            return [client.get(path, headers=headers) for path in paths]

        def last(person):
            return [a.json()["months"][-1]["cents"] for a in answers(person)]

        assert last(h["anna"]) == [2000, 2000]
        assert last(h["ben"]) == [2500, 2000]  # Budgets zählen die gemeinsamen Konten
        assert [a.status_code for a in answers(h["mia"])] == [403, 403]
        assert client.get("/api/v1/overview", headers=headers).json()["budget_total"] is None
        db.execute("UPDATE mobile_devices SET person_id = ?", (h["anna"],))
        seen = client.get("/api/v1/overview", headers=headers).json()["budget_total"]
        assert seen == {"limit_cents": 50000, "spent_cents": 2000}


def test_child_overview_hides_household_income_and_budget_alerts(db, monkeypatch):
    from test_mobile_plans import home
    from test_mobile_write import https_client, paired_headers

    h = home(db, monkeypatch)
    monkeypatch.setattr(analytics, "period_income", lambda *a, **k: {"cents": 312345, "mode": "stabil"})
    _budget(db, _family(db)[2], 500000)
    small = _budget(db, _family(db)[0], 1000)
    _tx(db, h["shared"], date.today().isoformat(), -2000, category_id=small)
    with https_client() as client:
        headers = paired_headers(client)

        def seen(person):
            db.execute("UPDATE mobile_devices SET person_id = ?", (person,))
            answer = client.get("/api/v1/overview", headers=headers)
            assert answer.status_code == 200
            titles = [a["title"] for a in answer.json()["alerts"]]
            return answer, [t for t in titles if "Budget" in t]

        adult, titles = seen(h["anna"])
        assert adult.json()["budget_plan"]["income_cents"] == 312345
        assert "Budgets höher als das Einkommen" in titles and any("überschritten" in t for t in titles)
        child, titles = seen(h["mia"])
        body = child.json()
        assert titles == [] and body["budgets"] == []
        assert body["budget_plan"] is None and body["budget_total"] is None
        assert "312345" not in child.text and "3.123,45" not in child.text
