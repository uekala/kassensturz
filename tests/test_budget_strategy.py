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
    # Alle Ausgaben liegen in einem 30-Tage-Abschnitt: der typische Monat sind diese 155.000
    assert target == (90_000 + 30_000 + 20_000 + 10_000 + 5_000) * 3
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


def test_fixed_budgets_stay_and_the_rest_is_split(client, db):
    _setup(db)
    wohnen = _key(db, "wohnen")
    # Wohnen fest auf 1.200 € = 40 % von 3.000 €; Bedarf hat 50 %, für den Rest bleiben 10 %
    db.update("categories", "id", wohnen, {"budget_cents": 120_000})
    r = client.post("/api/budget-strategy", json={"template": "ausgewogen", "apply": True}).json()
    rows = {x["name"]: x for x in r["categories"]}
    assert rows["Wohnen"]["fixed"] is True and rows["Wohnen"]["budget_cents"] == 120_000
    assert db.scalar("SELECT budget_bp FROM categories WHERE id = ?", (wohnen,)) is None
    assert db.scalar("SELECT budget_cents FROM categories WHERE id = ?", (wohnen,)) == 120_000
    bedarf_rest = sum(x["share_bp"] for x in r["categories"] if x["group"] == "bedarf" and not x["fixed"])
    assert bedarf_rest == 1000
    assert sum(x["share_bp"] for x in r["categories"] if x["group"] == "wuensche") == 3000


def test_suggestions_leave_out_percent_budgets(client, db):
    _setup(db)
    budget_strategy.apply(db, budget_strategy.TEMPLATES["ausgewogen"]["shares"], "ausgewogen")
    from kassensturz import analytics
    names = {i["name"] for i in analytics.budget_suggestions(db)["items"]}
    assert "Wohnen" not in names and "Freizeit" not in names and "Finanzen" not in names


def test_emergency_fund_ignores_one_expensive_month(db):
    account = _setup(db)
    _book(db, account, -150_000, _key(db, "miete"), days_ago=40)
    _book(db, account, -150_000, _key(db, "miete"), days_ago=70)
    # Ein Monat mit Weihnachtsgeld und großen Einkäufen
    _book(db, account, -900_000, _key(db, "restaurant"), days_ago=5)
    target = budget_strategy.emergency_target(db)
    assert target == 150_000 * 3


def test_emergency_fund_is_capped_by_regular_income(db):
    account = _setup(db)
    for days in (5, 40, 70):
        _book(db, account, -500_000, _key(db, "restaurant"), days_ago=days)
    # Höchstens drei regelmäßige Monatseinkommen (3.000 € aus der Regel)
    assert budget_strategy.emergency_target(db) == 300_000 * 3


def test_regular_income_ignores_a_bonus(db):
    from kassensturz import analytics
    periods.set_basis(db, periods.CALENDAR)
    account = db.insert("accounts", {"name": "Testgiro", "kind": "giro", "created": "2026-01-01"})
    salary_rules.create_rule(db, {"name": "Gehalt", "keyword": "Lohn", "is_primary": True})
    start = periods.bounds(db, periods.month_of(db, TODAY))[0]
    day = start
    for i in range(6):
        cents = 600_000 if i == 0 else 300_000  # diese Periode mit Weihnachtsgeld
        db.insert("transactions", {"account_id": account, "booking_date": day.isoformat(), "amount_cents": cents,
                                   "created": day.isoformat(), "is_transfer": 0, "purpose": "Lohn"})
        day = periods.bounds(db, periods.month_of(db, day - timedelta(days=1)))[0]
    income = analytics.period_income(db, TODAY)
    assert income["mode"] == "stabil"
    assert income["cents"] == 300_000 and income["actual_cents"] == 600_000
    db.set_setting("budget_income_mode", "periode")
    assert analytics.period_income(db, TODAY)["cents"] == 600_000


def test_warns_when_budgets_exceed_regular_income(client, db):
    from kassensturz import services
    _setup(db)
    db.update("categories", "id", _key(db, "wohnen"), {"budget_cents": 250_000})
    db.update("categories", "id", _key(db, "freizeit"), {"budget_cents": 100_000})
    summary = services.build_summary(db)
    plan = summary["budget_plan"]
    assert (plan["planned_cents"], plan["income_cents"], plan["over_cents"]) == (350_000, 300_000, 50_000)
    alert = next(a for a in services.alerts(db, summary) if a["key"].startswith("budget-plan:"))
    assert "500,00" in alert["text"] or "500" in alert["text"]
    assert client.get("/api/budgets").json()["plan_text"]
    db.update("categories", "id", _key(db, "freizeit"), {"budget_cents": 20_000})
    summary = services.build_summary(db)
    assert summary["budget_plan"]["over_cents"] == 0
    assert not [a for a in services.alerts(db, summary) if a["key"].startswith("budget-plan:")]


def test_shares_can_not_plan_more_than_the_income(client, db):
    _setup(db)
    wohnen, freizeit = _key(db, "wohnen"), _key(db, "freizeit")
    db.update("categories", "id", wohnen, {"budget_cents": 150_000})  # 50 % von 3.000 €
    ok = client.patch(f"/api/categories/{freizeit}", json={"budget_bp": 5_000})
    assert ok.status_code == 200
    too_much = client.patch(f"/api/categories/{_key(db, 'supermarkt')}", json={"budget_bp": 100})
    assert too_much.status_code == 400 and "0 % sind noch frei" in too_much.json()["detail"]
    # Die Kategorie selbst zählt nicht mit: ändern geht
    assert client.patch(f"/api/categories/{freizeit}", json={"budget_bp": 4_000}).status_code == 200
    assert budget_strategy.free_share_bp(db) == 1_000


def test_fixed_budgets_can_not_plan_more_than_the_income(client, db):
    _setup(db)
    wohnen, freizeit, lebensmittel = _key(db, "wohnen"), _key(db, "freizeit"), _key(db, "lebensmittel")
    assert client.patch(f"/api/categories/{wohnen}", json={"budget_cents": 250_000}).status_code == 200
    # 2.500 + 1.000 = 3.500 über dem regelmäßigen Einkommen von 3.000 €
    too = client.patch(f"/api/categories/{freizeit}", json={"budget_cents": 100_000})
    assert too.status_code == 400
    detail = too.json()["detail"]
    assert "500,00 € sind noch frei" in detail
    assert "höher als das Einkommen" in detail
    # Genau der Rest geht
    assert client.patch(f"/api/categories/{freizeit}", json={"budget_cents": 50_000}).status_code == 200
    assert budget_strategy.free_budget_cents(db) == 0
    # Die Kategorie selbst zählt nicht mit: nach Freigabe von Freizeit darf Wohnen wachsen
    assert client.patch(f"/api/categories/{freizeit}", json={"budget_cents": 20_000}).status_code == 200
    assert client.patch(f"/api/categories/{wohnen}", json={"budget_cents": 280_000}).status_code == 200
    # Prozent und Festbetrag zusammen: 2.800 fest + 10 % = 3.100 > 3.000
    assert client.patch(f"/api/categories/{lebensmittel}", json={"budget_bp": 1_000}).status_code == 400


def test_strategy_stays_within_the_income_when_fixed_budgets_are_big(db):
    _setup(db)
    db.update("categories", "id", _key(db, "wohnen"), {"budget_cents": 240_000})  # 80 % > 50 % Bedarf
    r = budget_strategy.plan(db, budget_strategy.TEMPLATES["ausgewogen"]["shares"])
    assert sum(x["share_bp"] for x in r["categories"]) <= 10_000


def test_suggestions_never_plan_more_than_the_income(db):
    from kassensturz.util import month_start

    from kassensturz import analytics
    periods.set_basis(db, periods.CALENDAR)
    account = db.insert("accounts", {"name": "Testgiro", "kind": "giro", "created": "2026-01-01"})
    salary_rules.create_rule(db, {"name": "Gehalt", "keyword": "Lohn", "expected_cents": 300_000,
                                  "is_primary": True})
    db.update("categories", "id", _key(db, "wohnen"), {"budget_cents": 250_000})
    cursor = month_start(month_start(TODAY) - timedelta(days=1))
    for _ in range(3):
        # Viele kleine Buchungen: große Einzelausgaben lassen die Vorschläge bewusst aus
        for key, cents in [("restaurant", -15_000)] * 10 + [("supermarkt", -10_000)] * 4:
            day = cursor.isoformat()
            db.insert("transactions", {"account_id": account, "booking_date": day, "amount_cents": cents,
                                       "created": day, "is_transfer": 0, "category_id": _key(db, key)})
        cursor = month_start(cursor - timedelta(days=1))
    data = analytics.budget_suggestions(db)
    planned = sum(i["suggested_cents"] - (i["current_cents"] or 0) for i in data["items"])
    assert 250_000 + planned <= 300_000
    assert any(i.get("capped") for i in data["items"])
    assert data["free_cents"] >= 0
    for item in data["items"]:
        assert budget_strategy.fixed_error(db, item["category_id"], item["suggested_cents"]) is None


def test_suggestions_cap_when_salary_is_on_a_private_account(db):
    """Vorschläge laufen über die gemeinsamen Konten; Gehalt kann privat liegen – Deckel trotzdem greifen.

    Repro: frei 100,39 €, Schnitt Shopping 280 € / Lebensmittel 120 € → ohne Fix ungekappt und Speichern
    mit „Höchstens 100,39 € sind noch frei“."""
    from kassensturz.util import month_start

    from kassensturz import analytics, household

    periods.set_basis(db, periods.CALENDAR)
    db.set_setting("budget_income_mode", "periode")
    anna = household.create_person(db, {"name": "Anna"})["id"]
    shared = db.insert("accounts", {"name": "Gemeinsam", "kind": "giro", "created": "2026-01-01"})
    own = db.insert("accounts", {"name": "Anna", "kind": "giro", "created": "2026-01-01",
                                 "owner_person_id": anna})
    # Ohne expected_cents: Einkommen nur aus Buchungen – und die liegen auf dem privaten Konto.
    salary_rules.create_rule(db, {"name": "Gehalt", "keyword": "Lohn", "is_primary": True})
    db.insert("transactions", {"account_id": own, "booking_date": TODAY.replace(day=1).isoformat(),
                               "amount_cents": 300_000, "created": TODAY.replace(day=1).isoformat(),
                               "is_transfer": 0, "counterparty": "Arbeitgeber Lohn", "purpose": "Lohn"})
    db.update("categories", "id", _key(db, "wohnen"), {"budget_cents": 200_000})
    db.update("categories", "id", _key(db, "mobilitaet"), {"budget_cents": 89_961})
    assert budget_strategy.free_budget_cents(db, today=TODAY) == 10_039

    cursor = month_start(month_start(TODAY) - timedelta(days=1))
    for _ in range(3):
        day = cursor.isoformat()
        for _i in range(5):
            db.insert("transactions", {"account_id": shared, "booking_date": day, "amount_cents": -5600,
                                       "created": day, "is_transfer": 0, "category_id": _key(db, "shopping"),
                                       "counterparty": f"Shop{_i}", "purpose": "x"})
            db.insert("transactions", {"account_id": shared, "booking_date": day, "amount_cents": -2400,
                                       "created": day, "is_transfer": 0, "category_id": _key(db, "lebensmittel"),
                                       "counterparty": f"Food{_i}", "purpose": "x"})
        cursor = month_start(cursor - timedelta(days=1))

    view = db.part("shared")
    data = analytics.budget_suggestions(view, TODAY)
    assert data["free_cents"] is not None and data["free_cents"] >= 0
    planned = sum(i["suggested_cents"] - (i["current_cents"] or 0) for i in data["items"])
    assert planned <= 10_039
    assert all(i["suggested_cents"] <= 10_039 for i in data["items"])
    # Ungekappte Schnitte (280 / 120) dürfen nicht mehr als Vorschlag stehen.
    assert all(i["suggested_cents"] < 28_000 for i in data["items"])
    for item in data["items"]:
        assert budget_strategy.fixed_error(db, item["category_id"], item["suggested_cents"], TODAY) is None
    # Alle nacheinander übernehmen (wie die Oberfläche) bleibt unter dem Einkommen.
    for item in sorted(data["items"],
                       key=lambda i: i["suggested_cents"] - (i["current_cents"] or 0)):
        assert budget_strategy.fixed_error(db, item["category_id"], item["suggested_cents"], TODAY) is None
        db.update("categories", "id", item["category_id"],
                  {"budget_cents": item["suggested_cents"], "budget_bp": None})


def test_fixed_budgets_can_be_split_too(client, db):
    _setup(db)
    wohnen, freizeit = _key(db, "wohnen"), _key(db, "freizeit")
    db.update("categories", "id", wohnen, {"budget_cents": 250_000})
    db.update("categories", "id", freizeit, {"budget_cents": 200_000})
    r = client.post("/api/budget-strategy", json={"template": "ausgewogen", "keep_fixed": False}).json()
    assert r["fixed_count"] == 2 and not any(x["fixed"] for x in r["categories"])
    client.post("/api/budget-strategy", json={"template": "ausgewogen", "apply": True, "keep_fixed": False})
    assert db.scalar("SELECT budget_bp FROM categories WHERE id = ?", (wohnen,)) is not None
    from kassensturz import services
    plan = services.build_summary(db)["budget_plan"]
    assert plan["planned_cents"] <= plan["income_cents"] and plan["over_cents"] == 0


def test_keep_fixed_does_not_overshoot_income_from_rounding(client, db):
    """Festbeträge → Basispunkte rundet ab; die restlichen Anteile dürfen das Einkommen nicht überziehen."""
    from kassensturz import services

    _setup(db)
    # Drei mal 500 €: je 16,66… % → abgerundet 4998 bp statt 5000, früher +60 Cent Überhang
    for key in ("wohnen", "lebensmittel", "mobilitaet"):
        db.update("categories", "id", _key(db, key), {"budget_cents": 50_000})
    client.post("/api/budget-strategy", json={"template": "ausgewogen", "apply": True, "keep_fixed": True})
    plan = services.build_summary(db)["budget_plan"]
    assert plan["planned_cents"] <= plan["income_cents"]
    assert plan["over_cents"] == 0


def test_plan_marks_when_fixed_alone_exceed_income(client, db):
    _setup(db)
    db.update("categories", "id", _key(db, "wohnen"), {"budget_cents": 250_000})
    db.update("categories", "id", _key(db, "freizeit"), {"budget_cents": 100_000})
    kept = client.post("/api/budget-strategy", json={"template": "ausgewogen", "keep_fixed": True}).json()
    assert kept["fixed_over_income"] is True
    assert any("Festbeträge" in h and "über dem Einkommen" in h for h in kept["hints"])
    freed = client.post("/api/budget-strategy", json={"template": "ausgewogen", "keep_fixed": False}).json()
    assert freed["fixed_over_income"] is False
    assert sum(x["budget_cents"] for x in freed["categories"]) <= freed["income_cents"]


def test_primary_salary_reapplies_strategy_keeping_fixed(db):
    """Neues Hauptgehalt: Strategie erneut, Festbeträge unverändert, Rest neu als Anteile."""
    account = _setup(db)
    wohnen, freizeit = _key(db, "wohnen"), _key(db, "freizeit")
    db.update("categories", "id", wohnen, {"budget_cents": 100_000})
    budget_strategy.apply(db, budget_strategy.TEMPLATES["ausgewogen"]["shares"], "ausgewogen", keep_fixed=True)
    fixed_before = db.scalar("SELECT budget_cents FROM categories WHERE id = ?", (wohnen,))
    freizeit_bp_before = db.scalar("SELECT budget_bp FROM categories WHERE id = ?", (freizeit,))
    assert fixed_before == 100_000 and freizeit_bp_before

    # Stand merken, ohne die bisherigen Buchungen als Gehalt zu werten.
    assert budget_strategy.maybe_reapply_on_primary_salary(db) is None
    assert db.get_setting(budget_strategy.SALARY_TX_KEY) is not None

    # Weiteres Ausgabenmuster: Freizeit stärker → neuer Anteil nach Gehalt
    _book(db, account, -40_000, _key(db, "restaurant"), days_ago=5)
    day = TODAY.isoformat()
    db.insert("transactions", {"account_id": account, "booking_date": day, "amount_cents": 300_000,
                               "created": day, "is_transfer": 0, "counterparty": "Arbeitgeber Lohn",
                               "purpose": "Lohn", "source": "fints"})

    result = budget_strategy.maybe_reapply_on_primary_salary(db)
    assert result is not None and result["keep_fixed"] is True
    assert db.scalar("SELECT budget_cents FROM categories WHERE id = ?", (wohnen,)) == 100_000
    assert db.scalar("SELECT budget_bp FROM categories WHERE id = ?", (wohnen,)) is None
    # Freizeit hat weiter einen Anteil; festes Wohnen bleibt Festbetrag.
    assert db.scalar("SELECT budget_bp FROM categories WHERE id = ?", (freizeit,)) is not None
    # Ohne neues Gehalt kein zweites Mal.
    assert budget_strategy.maybe_reapply_on_primary_salary(db) is None


def test_primary_salary_does_nothing_without_strategy(db):
    account = _setup(db)
    budget_strategy.maybe_reapply_on_primary_salary(db)  # Stand setzen
    day = TODAY.isoformat()
    db.insert("transactions", {"account_id": account, "booking_date": day, "amount_cents": 300_000,
                               "created": day, "is_transfer": 0, "counterparty": "Arbeitgeber Lohn",
                               "purpose": "Lohn", "source": "fints"})
    assert budget_strategy.maybe_reapply_on_primary_salary(db) is None
    assert db.scalar("SELECT COUNT(*) FROM categories WHERE budget_bp IS NOT NULL") == 0


def test_non_primary_income_does_not_reapply(db):
    account = _setup(db)
    salary_rules.create_rule(db, {"name": "Nebenjob", "keyword": "Honorar", "expected_cents": 50_000})
    budget_strategy.apply(db, budget_strategy.TEMPLATES["ausgewogen"]["shares"], "ausgewogen")
    budget_strategy.maybe_reapply_on_primary_salary(db)
    before = db.scalar("SELECT budget_bp FROM categories WHERE builtin_key = 'freizeit'")
    day = TODAY.isoformat()
    db.insert("transactions", {"account_id": account, "booking_date": day, "amount_cents": 50_000,
                               "created": day, "is_transfer": 0, "counterparty": "Kunde",
                               "purpose": "Honorar", "source": "fints"})
    assert budget_strategy.maybe_reapply_on_primary_salary(db) is None
    assert db.scalar("SELECT budget_bp FROM categories WHERE builtin_key = 'freizeit'") == before


def test_refresh_reapplies_budgets_after_primary_salary(db):
    from kassensturz import services

    account = _setup(db)
    wohnen = _key(db, "wohnen")
    db.update("categories", "id", wohnen, {"budget_cents": 80_000})
    budget_strategy.apply(db, budget_strategy.TEMPLATES["sparfokus"]["shares"], "sparfokus", keep_fixed=True)
    budget_strategy.maybe_reapply_on_primary_salary(db)
    day = TODAY.isoformat()
    db.insert("transactions", {"account_id": account, "booking_date": day, "amount_cents": 300_000,
                               "created": day, "is_transfer": 0, "counterparty": "Arbeitgeber Lohn",
                               "purpose": "Lohn", "source": "fints"})
    services.refresh(db, notify=False)
    assert db.scalar("SELECT budget_cents FROM categories WHERE id = ?", (wohnen,)) == 80_000
    assert db.get_setting(budget_strategy.SETTING)["template"] == "sparfokus"
    assert db.scalar("SELECT SUM(budget_bp) FROM categories") is not None


def test_free_budget_counts_parent_and_child_once(client, db):
    _setup(db)
    wohnen, miete, freizeit = _key(db, "wohnen"), _key(db, "miete"), _key(db, "freizeit")
    for cid, cents in ((wohnen, 150_000), (miete, 60_000), (freizeit, 90_000)):
        db.update("categories", "id", cid, {"budget_cents": cents})
    # 3.000 − 1.500 − 900; die 600 € für Miete stecken schon in Wohnen
    assert budget_strategy.free_budget_cents(db) == 60_000
    assert budget_strategy.free_share_bp(db) == 2_000
    # Wohnen und Miete dürfen je bis zu dem, was neben Freizeit bleibt
    for cid in (wohnen, miete):
        assert budget_strategy.free_budget_cents(db, cid) == 210_000
        assert budget_strategy.free_share_bp(db, cid) == 7_000
    assert budget_strategy.free_budget_cents(db, freizeit) == 150_000
    assert client.patch(f"/api/categories/{wohnen}", json={"budget_cents": 210_000}).status_code == 200
    assert client.patch(f"/api/categories/{wohnen}", json={"budget_cents": 210_001}).status_code == 400

    # Ein Anteil der Oberkategorie zählt genauso
    db.update("categories", "id", wohnen, {"budget_cents": None, "budget_bp": 5_000})
    assert budget_strategy.free_budget_cents(db) == 60_000 and budget_strategy.free_share_bp(db) == 2_000

    # Ohne Budget der Oberkategorie zählen die Unterkategorien einzeln
    db.update("categories", "id", wohnen, {"budget_bp": None})
    nebenkosten = db.insert("categories", {"name": "Test Nebenkosten", "parent_id": wohnen, "kind": "expense",
                                           "budget_cents": 30_000})
    assert budget_strategy.free_budget_cents(db) == 120_000
    assert budget_strategy.free_budget_cents(db, miete) == 180_000
    assert budget_strategy.free_budget_cents(db, nebenkosten) == 150_000
    assert budget_strategy.free_budget_cents(db, wohnen) == 210_000


def _planned(db):
    """Was nach dem Anwenden verplant ist: Einkommen ohne den freien Rest."""
    return 300_000 - budget_strategy.free_budget_cents(db)


def test_plan_counts_fixed_parent_and_child_once(db):
    _setup(db)
    shares = budget_strategy.TEMPLATES["ausgewogen"]["shares"]
    db.update("categories", "id", _key(db, "wohnen"), {"budget_cents": 120_000})
    before = budget_strategy.plan(db, shares)
    # Die Miete steckt schon in Wohnen: Am Vorschlag ändert sie nichts
    db.update("categories", "id", _key(db, "miete"), {"budget_cents": 90_000})
    assert budget_strategy.plan(db, shares)["categories"] == before["categories"]
    budget_strategy.apply(db, shares)
    assert 299_900 <= _planned(db) <= 300_000


def test_plan_fixed_child_is_part_of_the_parents_share(db):
    _setup(db)
    shares = budget_strategy.TEMPLATES["ausgewogen"]["shares"]
    before = budget_strategy.plan(db, shares)
    # Wohnen bekommt einen Anteil, der Festbetrag der Miete liegt darin
    db.update("categories", "id", _key(db, "miete"), {"budget_cents": 80_000})
    assert budget_strategy.plan(db, shares)["categories"] == before["categories"]
    budget_strategy.apply(db, shares)
    assert 299_900 <= _planned(db) <= 300_000


def test_plan_counts_fixed_child_when_the_parent_gets_nothing(db):
    _setup(db)
    # Mobilität hatte keine Ausgaben und bekommt keinen Anteil: Der Festbetrag darunter zählt selbst
    child = db.insert("categories", {"name": "Test Fahrkarte", "parent_id": _key(db, "mobilitaet"),
                                     "kind": "expense", "budget_cents": 60_000})
    r = budget_strategy.apply(db, budget_strategy.TEMPLATES["ausgewogen"]["shares"])
    rows = {x["category_id"]: x for x in r["categories"]}
    assert rows[_key(db, "mobilitaet")]["share_bp"] == 0 and child not in rows
    assert sum(x["share_bp"] for x in r["categories"]) == 8_000
    assert 299_900 <= _planned(db) <= 300_000
