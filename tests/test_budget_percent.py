"""Prozent-Budgets der Kategorien. Nur erfundene Daten."""
import sqlite3
from datetime import date

from kassensturz import analytics, periods, salary_rules
from kassensturz import db as dbmod

ON = date(2026, 12, 15)


def _giro(db):
    return db.insert("accounts", {"name": "Testgiro", "kind": "giro", "created": "2026-12-01"})


def _book(db, account, day, cents, **extra):
    row = {"account_id": account, "booking_date": day, "amount_cents": cents, "created": day,
           "is_transfer": 0}
    row.update(extra)
    db.insert("transactions", row)


def _ready(db):
    periods.set_basis(db, periods.CALENDAR)
    # Diese Tests prüfen das tatsächliche Einkommen der Periode; das regelmäßige steht weiter unten.
    db.set_setting("budget_income_mode", "periode")
    return _giro(db)


def _cat(db, name, **fields):
    return db.insert("categories", {"name": name, "kind": "expense", **fields})


def _one(db, cid):
    rows = [row for row in analytics.budgets(db, ON) if row["category_id"] == cid]
    assert len(rows) == 1
    return rows[0]


def test_percent_budget_sums_two_incomes(db):
    account = _ready(db)
    salary_rules.create_rule(db, {
        "name": "Gehalt", "payer": "Erfundene Verwaltung", "is_primary": True})
    salary_rules.create_rule(db, {"name": "Honorar", "keyword": "Honorar"})
    _book(db, account, "2026-11-30", 999_999, counterparty="Erfundene Verwaltung", purpose="Lohn")
    _book(db, account, "2026-12-01", 200_000, counterparty="Erfundene Verwaltung", purpose="Lohn")
    _book(db, account, "2026-12-11", 80_000, counterparty="Erfundene Verwaltung", purpose="Lohn",
          is_transfer=1)
    _book(db, account, "2026-12-20", 50_000, purpose="Honorar Dezember")
    cid = _cat(db, "Essen Test", budget_cents=9_999, budget_bp=3_000)
    row = _one(db, cid)
    assert row["income_cents"] == 250_000
    assert row["budget_cents"] == 75_000
    assert row["budget_bp"] == 3_000
    assert row["budget_basis"] == "prozent"
    assert row["budget_fallback"] is False
    assert "budget_hint" not in row
    assert db.scalar("SELECT budget_cents FROM categories WHERE id = ?", (cid,)) == 9_999


def test_percent_budget_uses_expected_fallback(db):
    account = _ready(db)
    salary_rules.create_rule(db, {
        "name": "Gehalt", "payer": "Erfundene Verwaltung", "is_primary": True,
        "expected_cents": 300_000})
    salary_rules.create_rule(db, {
        "name": "Honorar", "keyword": "Honorar", "expected_cents": 8_000})
    _book(db, account, "2026-12-10", 40_000, purpose="Honorar")
    cid = _cat(db, "Miete Test", budget_bp=10_000)
    row = _one(db, cid)
    assert row["income_cents"] == 340_000
    assert row["budget_cents"] == 340_000
    assert row["budget_fallback"] is True


def test_percent_budget_without_rules_is_zero(db):
    _ready(db)
    cid = _cat(db, "Freizeit Test", budget_cents=12_000, budget_bp=5_000)
    row = _one(db, cid)
    assert row["budget_cents"] == 0 and row["income_cents"] == 0
    assert row["budget_hint"] == "Keine Einkommensregel"
    salary_rules.create_rule(db, {"name": "Alt", "keyword": "Lohn", "active": False,
                                  "expected_cents": 500_000})
    row = _one(db, cid)
    assert row["budget_cents"] == 0
    assert row["budget_hint"] == "Keine Einkommensregel"


def test_switch_fixed_to_percent_and_back(client, db):
    account = _ready(db)
    salary_rules.create_rule(db, {"name": "Gehalt", "keyword": "Lohn"})
    _book(db, account, "2026-12-02", 100_000, purpose="Lohn")
    cid = _cat(db, "Haushalt Test", budget_cents=8_000)
    row = _one(db, cid)
    assert (row["budget_basis"], row["budget_cents"], row["budget_bp"]) == ("fest", 8_000, None)
    saved = client.patch(f"/api/categories/{cid}", json={"budget_bp": 5_000})
    assert saved.status_code == 200
    assert saved.json()["budget_bp"] == 5_000 and saved.json()["budget_cents"] == 8_000
    row = _one(db, cid)
    assert (row["budget_basis"], row["budget_cents"], row["budget_bp"]) == ("prozent", 50_000, 5_000)
    cleared = client.patch(f"/api/categories/{cid}", json={"budget_bp": None})
    assert cleared.status_code == 200 and cleared.json()["budget_bp"] is None
    row = _one(db, cid)
    assert (row["budget_basis"], row["budget_cents"], row["budget_bp"]) == ("fest", 8_000, None)


def test_percent_budget_rounds_down(db):
    account = _ready(db)
    salary_rules.create_rule(db, {"name": "Gehalt", "keyword": "Lohn"})
    _book(db, account, "2026-12-03", 3, purpose="Lohn")
    cid = _cat(db, "Klein Test", budget_bp=5_000)
    assert _one(db, cid)["budget_cents"] == 1
    db.update("categories", "id", cid, {"budget_bp": 3_333})
    db.execute("UPDATE transactions SET amount_cents = 10001 WHERE purpose = 'Lohn'")
    assert _one(db, cid)["budget_cents"] == 3_333


def test_budget_bp_rejects_bad_values(client, db):
    cid = _cat(db, "Pruefung Test", budget_cents=100)
    for bad in (10_001, -1, 10.5, True, "30", "", 30.0):
        got = client.patch(f"/api/categories/{cid}", json={"budget_bp": bad})
        assert got.status_code == 400, bad
    assert db.scalar("SELECT budget_bp FROM categories WHERE id = ?", (cid,)) is None
    assert client.patch(f"/api/categories/{cid}", json={"budget_bp": 0}).status_code == 200
    assert db.scalar("SELECT budget_bp FROM categories WHERE id = ?", (cid,)) == 0
    assert client.patch(f"/api/categories/{cid}", json={"budget_bp": 10_000}).status_code == 200
    cleared = client.patch(f"/api/categories/{cid}", json={"budget_bp": None})
    assert cleared.status_code == 200
    assert db.scalar("SELECT budget_bp FROM categories WHERE id = ?", (cid,)) is None
    assert db.scalar("SELECT budget_cents FROM categories WHERE id = ?", (cid,)) == 100


def test_migration_24_to_25(tmp_path):
    fresh = dbmod.Database(tmp_path / "neu.sqlite")
    try:
        assert fresh.schema_before == 0
        assert fresh.conn.execute("PRAGMA user_version").fetchone()[0] == dbmod.SCHEMA_VERSION
        names = {row["name"] for row in fresh.query("PRAGMA table_info(categories)")}
        assert {"budget_bp", "budget_cents"} <= names
    finally:
        fresh.close()
    path = tmp_path / "alt.sqlite"
    opened = dbmod.Database(path)
    opened.close()
    raw = sqlite3.connect(path)
    raw.execute("ALTER TABLE categories DROP COLUMN budget_bp")
    raw.execute(
        "INSERT INTO categories(name, kind, budget_cents) VALUES('KS-ALT Essen', 'expense', 1234)")
    raw.execute("PRAGMA user_version = 24")
    raw.commit()
    raw.close()
    again = dbmod.Database(path)
    try:
        assert again.schema_before == 24
        assert again.conn.execute("PRAGMA user_version").fetchone()[0] == dbmod.SCHEMA_VERSION
        kept = again.scalar(
            "SELECT budget_cents FROM categories WHERE name = ?", ("KS-ALT Essen",))
        added = again.scalar(
            "SELECT budget_bp FROM categories WHERE name = ?", ("KS-ALT Essen",))
        assert (kept, added) == (1234, None)
    finally:
        again.close()
