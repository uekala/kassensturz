"""Einkommensregeln – nur erfundene Daten."""
import sqlite3
from datetime import date

import pytest

from kassensturz import db as dbmod
from kassensturz import periods, salary_rules

IBAN = "DE89370400440532013000"


def _book(db, account, day, cents, **extra):
    row = {"account_id": account, "booking_date": day, "amount_cents": cents, "created": day,
           "is_transfer": 0}
    row.update(extra)
    db.insert("transactions", row)


def test_create_validates_and_rejects_a_second_primary(client, db):
    assert client.get("/api/salary-rules").json()["rules"] == []
    for body in ({"name": "Nur Betrag", "min_cents": 1, "expected_cents": 100},
                 {"name": "X", "payer": "Amt", "account_id": 999},
                 {"name": "X", "payer": "Amt", "expected_day": 32},
                 {"name": "X", "keyword": "Lohn", "is_primary": "ja"}):
        assert client.post("/api/salary-rules", json=body).status_code == 400, body
    made = client.post("/api/salary-rules", json={
        "name": "  Haupt  ", "payer": "DE89 3704 0044 0532 0130 00", "is_primary": True,
        "min_cents": 100000})
    assert made.status_code == 200, made.text
    rid = made.json()["id"]
    assert db.scalar("SELECT payer FROM salary_rules WHERE id = ?", (rid,)) == IBAN
    assert db.scalar("SELECT name FROM salary_rules WHERE id = ?", (rid,)) == "Haupt"
    denied = client.post("/api/salary-rules",
                         json={"name": "Nebenjob", "keyword": "Honorar", "is_primary": True})
    assert denied.status_code == 400 and "Hauptgehalt" in denied.text
    other = client.post("/api/salary-rules",
                        json={"name": "Nebenjob", "keyword": "Honorar"}).json()["id"]
    assert client.patch(f"/api/salary-rules/{other}", json={"is_primary": True}).status_code == 400
    assert client.patch(f"/api/salary-rules/{rid}", json={"is_primary": False}).status_code == 200
    assert client.patch(f"/api/salary-rules/{other}", json={"is_primary": True}).status_code == 200
    assert client.patch("/api/salary-rules/999", json={"name": "Y"}).status_code == 404
    assert client.delete(f"/api/salary-rules/{rid}").status_code == 200
    assert client.delete("/api/salary-rules/999").status_code == 404
    periods.set_basis(db, periods.CALENDAR)
    assert periods.bounds(db, "2026-12") == (date(2026, 12, 1), date(2026, 12, 31))


def test_match_by_iban_keyword_minimum_and_period_sum(db):
    account = db.insert("accounts", {"name": "Testgiro", "kind": "giro", "created": "2026-12-01"})
    assert salary_rules.income_by_rule(db, "2026-12-01", "2026-12-31") == []
    salary_rules.create_rule(db, {"name": "Gehalt", "payer": IBAN, "min_cents": 200000,
                                  "is_primary": True, "expected_cents": 300000})
    salary_rules.create_rule(db, {"name": "Honorar", "keyword": "Honorar", "min_cents": 5000})
    salary_rules.create_rule(db, {"name": "Arbeit", "payer": "Erfundene Verwaltung",
                                  "min_cents": 1, "expected_cents": 5000})
    iban = {"account_id": account, "amount_cents": 250000,
            "counterparty_iban": "DE89 3704 0044 0532 0130 00", "purpose": "Lohn"}
    assert salary_rules.match_rule(db, iban)["name"] == "Gehalt"
    assert salary_rules.match_rule(db, {**iban, "amount_cents": 199999}) is None
    honorar = {"account_id": account, "amount_cents": 8000, "purpose": "HONORAR März"}
    assert salary_rules.match_rule(db, honorar)["name"] == "Honorar"
    assert salary_rules.match_rule(db, {**honorar, "amount_cents": 4999}) is None
    name = {"account_id": account, "amount_cents": 1000,
            "counterparty": "Erfundene Verwaltung GmbH", "purpose": "x"}
    assert salary_rules.match_rule(db, name)["name"] == "Arbeit"
    _book(db, account, "2026-12-01", 150000, counterparty_iban=IBAN, purpose="Lohn")
    _book(db, account, "2026-12-31", 150000, counterparty_iban=IBAN, purpose="Lohn")
    _book(db, account, "2026-11-30", 150000, counterparty_iban=IBAN, purpose="Lohn")
    _book(db, account, "2026-12-15", 7000, purpose="Honorar")
    _book(db, account, "2026-12-16", 5000, purpose="Honorar", is_transfer=1)
    sums = {row["name"]: row
            for row in salary_rules.income_by_rule(db, date(2026, 12, 1), date(2026, 12, 31))}
    # 150000 liegt unter dem Mindestbetrag: kein Treffer, also gilt der erwartete Betrag
    assert (sums["Gehalt"]["cents"], sums["Gehalt"]["fallback"]) == (300000, True)
    assert (sums["Honorar"]["cents"], sums["Honorar"]["fallback"]) == (7000, False)
    assert (sums["Arbeit"]["cents"], sums["Arbeit"]["fallback"]) == (5000, True)
    _book(db, account, "2026-12-28", 260000, counterparty_iban=IBAN, purpose="Lohn")
    sums = {row["name"]: row
            for row in salary_rules.income_by_rule(db, date(2026, 12, 1), date(2026, 12, 31))}
    assert (sums["Gehalt"]["cents"], sums["Gehalt"]["fallback"]) == (260000, False)


def test_more_specific_rule_wins(db):
    account = db.insert("accounts", {"name": "Testgiro", "kind": "giro", "created": "2026-12-01"})
    salary_rules.create_rule(db, {"name": "Breit", "keyword": "Lohn"})
    salary_rules.create_rule(db, {"name": "Genau", "keyword": "Lohn", "account_id": account})
    tx = {"account_id": account, "amount_cents": 1000, "purpose": "Lohn Dezember"}
    assert salary_rules.match_rule(db, tx)["name"] == "Genau"


def test_migration_on_empty_and_existing_database(tmp_path):
    empty = dbmod.Database(tmp_path / "leer.sqlite")
    try:
        assert empty.schema_before == 0
        assert empty.conn.execute("PRAGMA user_version").fetchone()[0] == dbmod.SCHEMA_VERSION
        cols = {row["name"] for row in empty.query("PRAGMA table_info(salary_rules)")}
        assert {"payer", "keyword", "min_cents", "expected_day", "expected_cents",
                "is_primary", "active"} <= cols
    finally:
        empty.close()
    path = tmp_path / "bestand.sqlite"
    first = dbmod.Database(path)
    first.close()
    raw = sqlite3.connect(path)
    raw.execute("DROP TABLE salary_rules")
    raw.execute("INSERT INTO accounts(name, kind) VALUES('KS-ALT Kasse', 'giro')")
    raw.execute("PRAGMA user_version = 23")
    raw.commit()
    raw.close()
    again = dbmod.Database(path)
    try:
        assert again.schema_before == 23
        assert again.conn.execute("PRAGMA user_version").fetchone()[0] == dbmod.SCHEMA_VERSION
        assert again.scalar("SELECT name FROM accounts WHERE name = 'KS-ALT Kasse'") == "KS-ALT Kasse"
        again.insert("salary_rules", {"name": "A", "payer": "A", "min_cents": 0,
                                      "is_primary": 1, "active": 1})
        with pytest.raises(sqlite3.IntegrityError):
            again.insert("salary_rules", {"name": "B", "payer": "B", "min_cents": 0,
                                          "is_primary": 1, "active": 1})
    finally:
        again.close()
