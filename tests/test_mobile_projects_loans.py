"""App: Projekte und Tilgungsplan – nur erfundene Daten."""
from datetime import date

from kassensturz.util import add_months
from test_household import pair
from test_mobile_write import https_client, reset_mobile_guards

from kassensturz import household, ledger, projects


def book(db, acc, day, cents, who):
    ledger.import_rows(db, acc, [{"booking_date": day, "amount_cents": cents, "counterparty": who,
                                  "purpose": f"Beleg {who}"}], "openbanking")
    return db.scalar("SELECT MAX(id) FROM transactions")


def setup(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    anna = household.create_person(db, {"name": "Anna"})["id"]
    ben = household.create_person(db, {"name": "Ben"})["id"]
    shared = db.insert("accounts", {"name": "KS-Gemeinsam", "kind": "giro"})
    bens = db.insert("accounts", {"name": "KS-Bens Konto", "kind": "giro", "owner_person_id": ben})
    trip = projects.create(db, {"name": "KS-Urlaub", "budget_cents": 100000})["id"]
    flight = book(db, shared, "2026-10-01", -40000, "KS-Flug")
    hotel = book(db, bens, "2026-10-05", -30000, "KS-Hotel")
    projects.assign(db, trip, [flight, hotel])
    return {"anna": anna, "ben": ben, "shared": shared, "bens": bens, "trip": trip, "flight": flight, "hotel": hotel}


def test_projects_show_only_what_the_person_sees(db, monkeypatch):
    s = setup(db, monkeypatch)
    with https_client() as client:
        anna = pair(client, s["anna"], "Annas Handy")
        ben = pair(client, s["ben"], "Bens Handy")
        mine = client.get("/api/v1/projects", headers=anna).json()["items"]
        assert [(p["name"], p["cost_cents"], p["count"], p["left_cents"]) for p in mine] == [("KS-Urlaub", 40000, 1, 60000)]
        assert client.get("/api/v1/projects", headers=ben).json()["items"][0]["cost_cents"] == 70000
        detail = client.get(f"/api/v1/projects/{s['trip']}", headers=anna).json()
        assert [t["counterparty"] for t in detail["transactions"]] == ["KS-Flug"]
        assert detail["months"] == [{"month": "2026-10", "cents": 40000}]
        assert client.get("/api/v1/projects/4711", headers=anna).status_code == 404
        assert client.get("/api/v1/projects/abc", headers=anna).status_code == 404


def test_transaction_can_be_put_into_a_project_from_the_phone(db, monkeypatch):
    s = setup(db, monkeypatch)
    other = projects.create(db, {"name": "KS-Auto"})["id"]
    old = projects.create(db, {"name": "KS-Alt"})["id"]
    projects.change(db, old, {"archived": True})
    with https_client() as client:
        anna = pair(client, s["anna"], "Annas Handy")
        seen = client.get(f"/api/v1/transactions/{s['flight']}/project", headers=anna).json()
        assert seen["project_id"] == s["trip"] and [p["name"] for p in seen["projects"]] == ["KS-Urlaub", "KS-Auto"]
        assert client.put(f"/api/v1/transactions/{s['flight']}/project", headers=anna, json={"project_id": other}).status_code == 200
        assert db.scalar("SELECT project_id FROM project_tx WHERE tx_id = ?", (s["flight"],)) == other
        assert client.put(f"/api/v1/transactions/{s['flight']}/project", headers=anna, json={"project_id": None}).status_code == 200
        assert db.scalar("SELECT project_id FROM project_tx WHERE tx_id = ?", (s["flight"],)) is None
        # Bens Buchung sieht Anna nicht; falsche Felder und unbekannte Projekte werden abgelehnt.
        assert client.put(f"/api/v1/transactions/{s['hotel']}/project", headers=anna, json={"project_id": other}).status_code == 404
        assert client.get(f"/api/v1/transactions/{s['hotel']}/project", headers=anna).status_code == 404
        assert client.put(f"/api/v1/transactions/{s['flight']}/project", headers=anna, json={"project_id": 4711}).status_code == 404
        assert client.put(f"/api/v1/transactions/{s['flight']}/project", headers=anna, json={"x": 1}).status_code == 400
        texts = [r["text"] for r in db.query("SELECT text FROM audit_log WHERE actor = 'Anna' ORDER BY id")]
        assert texts == ["KS-Flug, −400,00 € am 01.10.2026: Projekt „KS-Auto“", "KS-Flug, −400,00 € am 01.10.2026: aus dem Projekt genommen"]


def test_loan_plan_for_a_visible_loan(db, monkeypatch):
    s = setup(db, monkeypatch)
    loan = db.insert("accounts", {"name": "KS-Autokredit", "kind": "kredit", "loan_rate_milli": 3600, "loan_payment_cents": 100000})
    ledger.record_valuation(db, loan, -10_000_000, date.today().isoformat())
    hidden = db.insert("accounts", {"name": "KS-Bens Kredit", "kind": "kredit", "owner_person_id": s["ben"]})
    with https_client() as client:
        anna = pair(client, s["anna"], "Annas Handy")
        plan = client.get(f"/api/v1/accounts/{loan}/loan", headers=anna).json()
        assert plan["ready"] and plan["today_cents"] == 10_000_000 and plan["months"] > 100 and "account_id" not in plan
        extra = client.get(f"/api/v1/accounts/{loan}/loan?extra_cents=500000", headers=anna).json()["extra"]
        assert extra["months_saved"] > 0 and extra["interest_saved_cents"] > 0
        assert client.get(f"/api/v1/accounts/{hidden}/loan", headers=anna).status_code == 404
        assert client.get(f"/api/v1/accounts/{s['shared']}/loan", headers=anna).status_code == 409
        assert client.get(f"/api/v1/accounts/{loan}/loan?extra_cents=-5", headers=anna).status_code == 400


def test_booked_rates_on_the_phone_come_only_from_visible_accounts(db, monkeypatch):
    s = setup(db, monkeypatch)
    loan = db.insert("accounts", {"name": "KS-Autokredit", "kind": "kredit", "loan_rate_milli": 3600, "loan_payment_cents": 100000})
    entered = date.today().replace(day=1)
    ledger.record_valuation(db, loan, -10_000_000, (entered.replace(year=entered.year - 1)).isoformat())
    day = entered.isoformat()
    book(db, s["bens"], day, -100000, "KS-Kreditbank")
    with https_client() as client:
        anna = pair(client, s["anna"], "Annas Handy")
        ben = pair(client, s["ben"], "Bens Handy")
        assert client.get(f"/api/v1/accounts/{loan}/loan", headers=anna).json()["booked"]["count"] == 0
        assert client.get(f"/api/v1/accounts/{loan}/loan", headers=ben).json()["booked"]["count"] == 1


def test_loan_list_shows_rest_progress_and_history(db, monkeypatch):
    s = setup(db, monkeypatch)
    car = db.insert("accounts", {"name": "KS-Autokredit", "kind": "kredit", "loan_rate_milli": 3600, "loan_payment_cents": 100000})
    start = add_months(date.today(), -3)
    ledger.record_valuation(db, car, -2_000_000, add_months(date.today(), -14).isoformat())
    ledger.record_valuation(db, car, -1_500_000, start.isoformat())
    open_loan = db.insert("accounts", {"name": "KS-Ohne Rate", "kind": "kredit"})
    ledger.record_valuation(db, open_loan, -50_000, date.today().isoformat())
    db.insert("accounts", {"name": "KS-Bens Kredit", "kind": "kredit", "owner_person_id": s["ben"]})
    with https_client() as client:
        anna = pair(client, s["anna"], "Annas Handy")
        data = client.get("/api/v1/loans", headers=anna).json()
        assert [i["name"] for i in data["items"]] == ["KS-Autokredit", "KS-Ohne Rate"]
        car_item, other = data["items"]
        assert car_item["ready"] and car_item["estimated"] and car_item["start_cents"] == 2_000_000
        assert 1_200_000 < car_item["rest_cents"] < 1_500_000
        assert car_item["paid_off_cents"] == 2_000_000 - car_item["rest_cents"]
        assert car_item["end_date"] and car_item["months"] > 0
        assert other["ready"] is False and set(other["missing"]) == {"rate", "payment"} and other["rest_cents"] == 50_000
        assert data["rest_cents"] == car_item["rest_cents"] + 50_000
        # Ein Kredit ohne Ende: dann gibt es kein „schuldenfrei am“.
        assert data["payment_cents"] == 100000 and data["debt_free_on"] is None
        plan = client.get(f"/api/v1/accounts/{car}/loan", headers=anna).json()
        assert [h["rest_cents"] for h in plan["history"]] == [2_000_000, 1_500_000]
        assert len(plan["since_entry"]) == 3 and plan["since_entry"][-1]["rest_cents"] == plan["today_cents"]
        ben = pair(client, s["ben"], "Bens Handy")
        assert "KS-Bens Kredit" in [i["name"] for i in client.get("/api/v1/loans", headers=ben).json()["items"]]


def test_loan_list_without_loans_and_debt_free_date(db, monkeypatch):
    s = setup(db, monkeypatch)
    with https_client() as client:
        anna = pair(client, s["anna"], "Annas Handy")
        assert client.get("/api/v1/loans", headers=anna).json() == {
            "items": [], "rest_cents": 0, "payment_cents": 0, "interest_cents": 0, "debt_free_on": None,
            "overdrafts": {"items": [], "used_cents": 0, "limit_cents": 0, "interest_month_cents": 0}}
        loan = db.insert("accounts", {"name": "KS-Klein", "kind": "kredit", "loan_rate_milli": 0, "loan_payment_cents": 10000})
        ledger.record_valuation(db, loan, -30000, date.today().isoformat())
        data = client.get("/api/v1/loans", headers=anna).json()
        assert data["debt_free_on"] == add_months(date.today(), 3).isoformat()
        assert client.get("/api/v1/loans").status_code == 401


def test_loan_linked_to_payee_counts_every_payment(db, monkeypatch):
    s = setup(db, monkeypatch)
    loan = db.insert("accounts", {"name": "KS-Autokredit", "kind": "kredit", "loan_rate_milli": 0})
    start = add_months(date.today(), -3)
    ledger.record_valuation(db, loan, -1_000_000, start.isoformat())
    # Raten mit schwankendem Betrag an dieselbe Bank, eine fremde Abbuchung dazwischen.
    days = [add_months(start, i).isoformat() for i in (1, 2, 3)]
    first = book(db, s["shared"], days[0], -30000, "KS-Kreditbank")
    book(db, s["shared"], days[1], -30500, "ks-kreditbank ")
    book(db, s["shared"], days[2], -31000, "KS-Kreditbank")
    book(db, s["shared"], days[2], -31000, "KS-Supermarkt")
    hidden = book(db, s["bens"], days[2], -5000, "KS-Bens Bank")
    with https_client() as client:
        anna = pair(client, s["anna"], "Annas Handy")
        before = client.get(f"/api/v1/accounts/{loan}/loan", headers=anna).json()
        assert before["ready"] is False and "payment" in before["missing"]
        url = f"/api/v1/accounts/{loan}/loan/payee"
        plan = client.put(url, headers=anna, json={"transaction_id": first}).json()
        assert plan["payee"] == "KS-Kreditbank" and plan["ready"]
        # Ohne Rate am Konto gilt die letzte Abbuchung; die Restschuld folgt den gebuchten Raten.
        assert plan["payment_cents"] == 31000 and plan["payment_from_bookings"]
        assert plan["booked"]["linked"] and plan["booked"]["count"] == 3 and plan["booked"]["missing"] == []
        assert plan["today_cents"] == 1_000_000 - 30000 - 30500 - 31000
        assert [p["rest_cents"] for p in plan["since_entry"]][-1] == plan["today_cents"]
        listed = client.get("/api/v1/loans", headers=anna).json()["items"][0]
        assert listed["payee"] == "KS-Kreditbank" and listed["rest_cents"] == plan["today_cents"]
        assert "KS-Kreditbank" in db.scalar("SELECT text FROM audit_log ORDER BY id DESC LIMIT 1")
        # Fremde Buchungen, Einnahmen, falsche Felder und Nicht-Kredite werden abgelehnt.
        assert client.put(url, headers=anna, json={"transaction_id": hidden}).status_code == 404
        income = book(db, s["shared"], days[2], 5000, "KS-Erstattung")
        assert client.put(url, headers=anna, json={"transaction_id": income}).status_code == 400
        assert client.put(url, headers=anna, json={"tx": first}).status_code == 400
        assert client.put(f"/api/v1/accounts/{s['shared']}/loan/payee", headers=anna,
                          json={"transaction_id": first}).status_code == 409
        loose = client.put(url, headers=anna, json={"transaction_id": None}).json()
        assert loose["payee"] is None and "payment" in loose["missing"]


def test_balloon_loan_pays_the_rest_at_the_end(db, monkeypatch):
    s = setup(db, monkeypatch)
    today = date.today()
    end = add_months(today, 24)
    with https_client() as client:
        anna = pair(client, s["anna"], "Annas Handy")
        created = client.post("/api/v1/accounts", headers=anna, json={"name": "KS-Ballon", "kind": "kredit"}).json()
        loan = created["account"]["id"]
        assert client.put(f"/api/v1/accounts/{loan}/value", headers=anna, json={"value_cents": 2_000_000}).status_code == 200
        terms = {"loan_rate_milli": 3000, "loan_payment_cents": 30000, "loan_balloon_cents": 1_400_000}
        assert client.patch(f"/api/v1/accounts/{loan}", headers=anna, json=terms).status_code == 200
        # Ohne Laufzeitende fehlt etwas.
        plan = client.get(f"/api/v1/accounts/{loan}/loan", headers=anna).json()
        assert plan["ready"] is False and plan["missing"] == ["end"] and plan["balloon"]
        assert client.patch(f"/api/v1/accounts/{loan}", headers=anna, json={"matures_on": "kein Datum"}).status_code == 400
        assert client.patch(f"/api/v1/accounts/{loan}", headers=anna, json={"matures_on": end.isoformat()}).status_code == 200
        plan = client.get(f"/api/v1/accounts/{loan}/loan", headers=anna).json()
        assert plan["ready"] and plan["months"] == 24 and plan["end_date"] == end.isoformat()
        assert plan["balloon_on"] == end.isoformat() and plan["balloon_contract_cents"] == 1_400_000
        # 24 Raten à 300 € bei 3 % tilgen gut 6.100 €; der Rest ist die Schlussrate.
        assert 1_350_000 < plan["balloon_cents"] < 1_400_000
        assert plan["years"][-1]["rest_cents"] == 0 and plan["end_differs"] is False
        extra = client.get(f"/api/v1/accounts/{loan}/loan?extra_cents=100000", headers=anna).json()["extra"]
        assert extra["months_saved"] == 0 and extra["balloon_cents"] < plan["balloon_cents"] - 99_000
        listed = client.get("/api/v1/loans", headers=anna).json()["items"][0]
        assert listed["balloon"] and listed["balloon_cents"] == plan["balloon_cents"]
        assert client.patch(f"/api/v1/accounts/{loan}", headers=anna, json={"loan_balloon_cents": -1}).status_code == 400
        # Endfällig: Die Rate deckt nur die Zinsen, die ganze Schuld kommt am Ende.
        client.patch(f"/api/v1/accounts/{loan}", headers=anna, json={"loan_payment_cents": 5000})
        plan = client.get(f"/api/v1/accounts/{loan}/loan", headers=anna).json()
        assert plan["ready"] and plan["covers_interest"] and plan["balloon_cents"] == 2_000_000


def test_loan_from_contract_without_entered_rest(db, monkeypatch):
    s = setup(db, monkeypatch)
    today = date.today()
    start = add_months(today, -12)
    end = add_months(start, 48)
    with https_client() as client:
        anna = pair(client, s["anna"], "Annas Handy")
        loan = client.post("/api/v1/accounts", headers=anna, json={"name": "KS-Auto", "kind": "kredit"}).json()["account"]["id"]
        terms = {"loan_amount_cents": 2_400_000, "loan_start": start.isoformat(), "loan_down_cents": 500_000,
                 "matures_on": end.isoformat(), "loan_rate_milli": 0, "loan_payment_cents": 50_000}
        assert client.patch(f"/api/v1/accounts/{loan}", headers=anna, json=terms).status_code == 200
        plan = client.get(f"/api/v1/accounts/{loan}/loan", headers=anna).json()
        # Ohne eingetragene Restschuld rechnet Kassensturz vom Kreditbeginn: 12 Raten à 500 € ohne Zins.
        assert plan["ready"] and plan["today_cents"] == 1_800_000 and plan["months_since_entry"] == 12
        assert (plan["term_months"], plan["elapsed_months"]) == (48, 12)
        assert plan["start_on"] == start.isoformat() and plan["history"][0]["rest_cents"] == 2_400_000
        assert plan["loan_down_cents"] == 500_000 and plan["months"] == 36
        item = client.get("/api/v1/loans", headers=anna).json()["items"][0]
        assert item["paid_off_cents"] == 600_000 and item["start_cents"] == 2_400_000 and item["term_months"] == 48
        # Eine eingetragene Restschuld gilt; der Fortschritt bleibt am Kreditbetrag gemessen.
        assert client.put(f"/api/v1/accounts/{loan}/value", headers=anna, json={"value_cents": 1_750_000}).status_code == 200
        item = client.get("/api/v1/loans", headers=anna).json()["items"][0]
        assert item["rest_cents"] == 1_750_000 and item["paid_off_cents"] == 650_000
        for bad in ({"loan_start": "gestern"}, {"loan_amount_cents": -5}, {"loan_down_cents": "viel"}):
            assert client.patch(f"/api/v1/accounts/{loan}", headers=anna, json=bad).status_code == 400


def test_first_linked_rate_is_offered_as_loan_start(db, monkeypatch):
    s = setup(db, monkeypatch)
    loan = db.insert("accounts", {"name": "KS-Motorradkredit", "kind": "kredit", "loan_rate_milli": 0})
    ledger.record_valuation(db, loan, -500_000, add_months(date.today(), -1).isoformat())
    old = db.insert("accounts", {"name": "KS-Altkonto", "kind": "giro"})
    book(db, old, "2024-01-02", -1000, "KS-Bäcker")
    book(db, old, "2024-05-15", -20000, "KS-Motorradbank")
    late = book(db, old, add_months(date.today(), -1).isoformat(), -20000, "KS-Motorradbank")
    with https_client() as client:
        anna = pair(client, s["anna"], "Annas Handy")
        plan = client.put(f"/api/v1/accounts/{loan}/loan/payee", headers=anna, json={"transaction_id": late}).json()
        # Die erste Rate liegt Monate nach der ersten Buchung des Kontos: ein echter Beginn.
        assert plan["start_hint"] == {"date": "2024-05-15", "older": False}
        # Am Anfang der Daten ist der Kredit wohl älter.
        db.execute("UPDATE transactions SET booking_date = '2024-05-01' WHERE counterparty = 'KS-Bäcker'")
        plan = client.get(f"/api/v1/accounts/{loan}/loan", headers=anna).json()
        assert plan["start_hint"] == {"date": "2024-05-15", "older": True}
        # Mit eingetragenem Beginn gibt es keinen Vorschlag mehr.
        db.execute("UPDATE accounts SET loan_start = '2024-05-01' WHERE id = ?", (loan,))
        assert "start_hint" not in client.get(f"/api/v1/accounts/{loan}/loan", headers=anna).json()


def test_account_forecast_only_for_visible_giro(db, monkeypatch):
    s = setup(db, monkeypatch)
    ledger.set_balance_anchor(db, s["shared"], 50_000, date.today().isoformat())
    with https_client() as client:
        anna = pair(client, s["anna"], "Annas Handy")
        data = client.get(f"/api/v1/accounts/{s['shared']}/forecast", headers=anna).json()
        assert data["ready"] and data["account"]["name"] == "KS-Gemeinsam" and data["days"]
        assert client.get(f"/api/v1/accounts/{s['bens']}/forecast", headers=anna).status_code == 404
        assert client.get("/api/v1/accounts/x/forecast", headers=anna).status_code == 404
        assert client.get(f"/api/v1/accounts/{s['shared']}/forecast").status_code == 401


def test_transfers_on_the_phone_only_between_visible_accounts(db, monkeypatch):
    s = setup(db, monkeypatch)
    other = db.insert("accounts", {"name": "KS-Haushalt", "kind": "giro"})
    with https_client() as client:
        anna = pair(client, s["anna"], "Annas Handy")
        body = {"source_id": s["shared"], "target_id": other, "cents": 10_000, "day": 1}
        made = client.post("/api/v1/transfers", json=body, headers=anna)
        assert made.status_code == 200, made.text
        assert made.json()["item"]["target"] == "KS-Haushalt" and len(made.json()["rules"]) == 1
        assert client.post("/api/v1/transfers", json={**body, "target_id": s["bens"]}, headers=anna).status_code == 404
        rid = made.json()["item"]["id"]
        assert client.patch(f"/api/v1/transfers/{rid}", json={"cents": 5_000}, headers=anna).json()["item"]["cents"] == 5_000
        ben = pair(client, s["ben"], "Bens Handy")
        mine = client.post("/api/v1/transfers", json={**body, "target_id": s["bens"]}, headers=ben).json()["item"]["id"]
        # Anna sieht Bens Regel nicht und kann sie nicht löschen.
        assert [r["id"] for r in client.get("/api/v1/transfers", headers=anna).json()["rules"]] == [rid]
        assert client.delete(f"/api/v1/transfers/{mine}", headers=anna).status_code == 404
        assert client.delete(f"/api/v1/transfers/{rid}", headers=anna).json()["rules"] == []
