"""Verträge aus der App ändern und Kündigungsschreiben holen – nur erfundene Daten."""
from datetime import date, timedelta

from test_mobile_write import https_client, paired_headers, reset_mobile_guards

KEY = "manual:test-abo"


def _contract(db, **extra):
    data = {"key": KEY, "name": "Erfundenes Abo", "status": "confirmed", "manual": 1, "active": 1,
            "kind": "expense", "interval": "monatlich", "amount_cents": -1599}
    data.update(extra)
    db.insert("contracts", data)


def test_status_changes_and_price_acknowledgement(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    _contract(db, prev_amount_cents=-1399)
    with https_client() as client:
        headers = paired_headers(client)
        listed = client.get("/api/v1/contracts", headers=headers).json()["items"]
        item = next(c for c in listed if c["key"] == KEY)
        assert item["price_change_cents"] == -200 and item["manual"] is True

        r = client.patch(f"/api/v1/contracts/{KEY}", json={"price_change_ack": True}, headers=headers)
        assert r.status_code == 200 and r.json()["contract"]["price_change_cents"] is None

        r = client.patch(f"/api/v1/contracts/{KEY}", json={"status": "cancelled"}, headers=headers)
        assert r.status_code == 200 and r.json()["contract"]["status"] == "cancelled"
        assert db.scalar("SELECT cancelled_on FROM contracts WHERE key = ?", (KEY,)) == date.today().isoformat()

        r = client.patch(f"/api/v1/contracts/{KEY}", json={"status": "ignored"}, headers=headers)
        assert r.status_code == 200
        listed = client.get("/api/v1/contracts", headers=headers).json()["items"]
        assert all(c["key"] != KEY for c in listed)


def test_contract_changes_are_validated(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    _contract(db)
    with https_client() as client:
        headers = paired_headers(client)
        for body in ({}, {"status": "weg"}, {"name": ""}, {"amount_cents": 1200}, {"price_change_ack": False},
                     {"main_income": True}, {"interval": "täglich"}, {"customer_no": "x"},
                     {"status": "confirmed", "notes": "x"}):
            assert client.patch(f"/api/v1/contracts/{KEY}", json=body, headers=headers).status_code == 400, body
        assert client.patch("/api/v1/contracts/manual:gibtsnicht", json={"status": "confirmed"},
                            headers=headers).status_code == 404
        assert client.patch("/api/v1/contracts/" + "x" * 201, json={"status": "confirmed"},
                            headers=headers).status_code == 404
        assert client.patch(f"/api/v1/contracts/{KEY}", json={"status": "ignored"}).status_code == 401
        assert db.scalar("SELECT status FROM contracts WHERE key = ?", (KEY,)) == "confirmed"


def test_letter_uses_the_profile_and_the_mode(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    _contract(db, customer_no="K-0001", provider_email="kuendigung@example.org")
    db.set_setting("profile", {"name": "Erika Muster", "street": "Testweg 1", "city": "12345 Teststadt"})
    with https_client() as client:
        headers = paired_headers(client)
        r = client.post(f"/api/v1/contracts/{KEY}/letter", json={}, headers=headers)
        assert r.status_code == 200
        letter = r.json()
        assert letter["profile_complete"] is True
        assert letter["email"] == "kuendigung@example.org"
        assert "fristgerecht zum nächstmöglichen Zeitpunkt" in letter["body"]
        assert letter["letter"].startswith("Erika Muster\nTestweg 1\n12345 Teststadt")
        assert "K-0001" in letter["subject"]

        on = (date.today() + timedelta(days=40)).isoformat()
        r = client.post(f"/api/v1/contracts/{KEY}/letter", json={"mode": "termin", "date": on}, headers=headers)
        assert r.status_code == 200
        assert date.fromisoformat(on).strftime("%d.%m.%Y") in r.json()["body"]

        r = client.post(f"/api/v1/contracts/{KEY}/letter", json={"mode": "sonder"}, headers=headers)
        assert "Preiserhöhung" in r.json()["body"]


def test_letter_requests_are_validated(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    _contract(db)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    with https_client() as client:
        headers = paired_headers(client)
        for body in ({"mode": "fristlos"}, {"mode": "termin"}, {"mode": "termin", "date": "morgen"},
                     {"mode": "termin", "date": yesterday}, {"mode": "ordentlich", "date": "2030-01-01"},
                     {"mode": "ordentlich", "to": "x"}):
            assert client.post(f"/api/v1/contracts/{KEY}/letter", json=body, headers=headers).status_code == 400, body
        r = client.post(f"/api/v1/contracts/{KEY}/letter", json={}, headers=headers)
        assert r.json()["profile_complete"] is False
        assert client.post("/api/v1/contracts/manual:nix/letter", json={}, headers=headers).status_code == 404
        assert client.post(f"/api/v1/contracts/{KEY}/letter", json={}).status_code == 401


def _account(db):
    return db.insert("accounts", {"name": "Girokonto", "kind": "giro", "created": "2026-01-01T00:00:00"})


def _income(db, account_id, who, cents, back_months, purpose="Bezuege"):
    from kassensturz.util import add_months, last_bank_day
    first = date.today().replace(day=1)
    gehalt = db.scalar("SELECT id FROM categories WHERE builtin_key = 'gehalt'")
    for back in range(back_months, 0, -1):
        day = last_bank_day(add_months(first, -back))
        db.insert("transactions", {"account_id": account_id, "booking_date": day.isoformat(), "amount_cents": cents,
                                   "counterparty": who, "purpose": purpose, "category_id": gehalt,
                                   "created": "2026-01-01T00:00:00"})


def test_two_employers_are_two_incomes_and_one_is_the_main_salary(db, monkeypatch):
    """Zwei Arbeitgeber zum Monatsende: Beide stehen als Einkommen in der App, das größere ist das Hauptgehalt.
    Der zweite ist schon nach zwei Monaten erkannt und darf schwanken."""
    reset_mobile_guards(monkeypatch)
    account_id = _account(db)
    _income(db, account_id, "Stadt Beispielstadt", 285000, 6)
    from kassensturz.util import add_months, last_bank_day
    first = date.today().replace(day=1)
    gehalt = db.scalar("SELECT id FROM categories WHERE builtin_key = 'gehalt'")
    for back, cents in ((2, 61000), (1, 74500)):
        db.insert("transactions", {"account_id": account_id, "amount_cents": cents, "counterparty": "Stadt Musterhausen",
                                   "booking_date": last_bank_day(add_months(first, -back)).isoformat(),
                                   "purpose": "Entgelt", "category_id": gehalt, "created": "2026-01-01T00:00:00"})
    with https_client() as client:
        headers = paired_headers(client)
        body = client.get("/api/v1/contracts", headers=headers).json()
        incomes = {c["name"]: c for c in body["items"] if c["kind"] == "income" and c["running"]}
        assert set(incomes) == {"Stadt Beispielstadt", "Stadt Musterhausen"}
        assert incomes["Stadt Beispielstadt"]["main_income"] is True
        assert incomes["Stadt Musterhausen"]["main_income"] is False
        assert body["main_income"] == incomes["Stadt Beispielstadt"]["key"]

        second = incomes["Stadt Musterhausen"]["key"]
        r = client.patch(f"/api/v1/contracts/{second}", json={"main_income": True}, headers=headers)
        assert r.status_code == 200 and r.json()["contract"]["main_income"] is True
        body = client.get("/api/v1/contracts", headers=headers).json()
        assert body["main_income"] == second


def test_an_income_can_be_added_changed_and_deleted_from_the_app(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    account_id = _account(db)
    _income(db, account_id, "Stadt Musterhausen", 74500, 2, purpose="Entgelt Nebenjob")
    with https_client() as client:
        headers = paired_headers(client)
        for body in ({"name": "X"}, {"name": "X", "amount_cents": 0}, {"name": "X", "amount_cents": 100, "interval": "nie"},
                     {"name": "X", "amount_cents": 100, "account_id": 999}, {"name": "X", "amount_cents": 100, "notes": "y"}):
            assert client.post("/api/v1/contracts", json=body, headers=headers).status_code == 400, body
        r = client.post("/api/v1/contracts", json={
            "name": "Nebenjob", "amount_cents": 70000, "next_due": "2026-12-30", "match_pattern": "Musterhausen",
            "account_id": account_id}, headers=headers)
        assert r.status_code == 200, r.text
        income = r.json()["contract"]
        assert (income["kind"], income["interval"], income["manual"], income["running"]) == ("income", "monatlich", True, True)
        # Der Suchbegriff verknüpft die Buchung; der Betrag folgt dem letzten Eingang.
        assert income["amount_cents"] == 74500
        assert db.scalar("SELECT COUNT(*) FROM transactions WHERE contract_key = ?", (income["key"],)) == 2
        # Die schon erkannte Reihe derselben Buchungen zählt nicht mehr mit, sonst stünde das Geld doppelt da.
        running = [c for c in client.get("/api/v1/contracts", headers=headers).json()["items"]
                   if c["kind"] == "income" and c["running"]]
        assert [c["key"] for c in running] == [income["key"]]

        r = client.patch(f"/api/v1/contracts/{income['key']}", json={"name": "Stadt (Nebenjob)", "main_income": True},
                         headers=headers)
        assert r.status_code == 200 and r.json()["contract"]["name"] == "Stadt (Nebenjob)"
        assert r.json()["contract"]["main_income"] is True

        assert client.delete(f"/api/v1/contracts/{income['key']}", headers=headers).status_code == 200
        assert db.scalar("SELECT 1 FROM contracts WHERE key = ?", (income["key"],)) is None
        assert db.scalar("SELECT COUNT(*) FROM transactions WHERE contract_key = ?", (income["key"],)) == 0
        assert db.get_setting("main_income") is None
        assert client.delete("/api/v1/contracts/manual:weg", headers=headers).status_code == 404
