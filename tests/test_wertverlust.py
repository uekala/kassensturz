"""Fahrzeuge mit Wertverlust – nur erfundene Daten."""
from datetime import date

from test_household import pair
from test_mobile_write import https_client, reset_mobile_guards

from kassensturz import household, ledger, services, wertverlust


def car(db, value=2_000_000, on="2026-01-15", milli=15_000, kind="fahrzeug"):
    acc = db.insert("accounts", {"name": "KS-Auto", "kind": kind, "in_forecast": 0, "depreciation_milli": milli})
    ledger.set_balance_anchor(db, acc, value, on)
    ledger.record_valuation(db, acc, value, on)
    return acc


def test_a_year_takes_exactly_the_yearly_loss(db):
    acc = car(db)
    assert wertverlust.apply(db, today=date(2027, 1, 15)) == 12
    rows = ledger.valuations(db, acc)
    assert len(rows) == 13 and rows[1]["on_date"] == "2026-02-15"
    # Nach zwölf Monaten fehlen 15 %, bis auf Rundung.
    assert abs(rows[-1]["value_cents"] - 1_700_000) <= 12
    assert db.one("SELECT balance_date FROM accounts WHERE id = ?", (acc,))["balance_date"] == "2027-01-15"
    # Ein zweiter Lauf am selben Tag zieht nichts mehr ab.
    assert wertverlust.apply(db, today=date(2027, 1, 20)) == 0


def test_a_new_value_counts_and_others_are_left_alone(db):
    acc = car(db)
    wertverlust.apply(db, today=date(2026, 3, 20))
    ledger.set_balance_anchor(db, acc, 1_500_000, "2026-03-20")
    ledger.record_valuation(db, acc, 1_500_000, "2026-03-20")
    assert wertverlust.apply(db, today=date(2026, 4, 19)) == 0
    assert wertverlust.apply(db, today=date(2026, 4, 20)) == 1
    assert ledger.valuations(db, acc)[-1]["value_cents"] == round(1_500_000 * wertverlust.monthly_factor(15_000))
    house = car(db, kind="immobilie")
    none = car(db, milli=None)
    wertverlust.apply(db, today=date(2027, 1, 1))
    assert len(ledger.valuations(db, house)) == 1 and len(ledger.valuations(db, none)) == 1


def test_long_pause_catches_up_at_most_two_years(db):
    car(db)
    assert wertverlust.apply(db, today=date(2030, 1, 15)) == wertverlust.MAX_CATCH_UP


def test_vehicle_counts_as_tangible_asset(client, db):
    aid = client.post("/api/accounts", json={"name": "KS-Kombi", "kind": "fahrzeug", "depreciation_milli": 12_500}).json()["id"]
    row = db.one("SELECT in_forecast, depreciation_milli FROM accounts WHERE id = ?", (aid,))
    assert row == {"in_forecast": 0, "depreciation_milli": 12_500}
    client.post(f"/api/accounts/{aid}/balance", json={"balance_cents": 1_800_000, "date": date.today().isoformat()})
    acc = next(a for a in client.get("/api/accounts").json() if a["id"] == aid)
    assert acc["group"] == "sachwerte" and acc["balance_now"] == 1_800_000
    assert services.net_worth([acc])["groups"]["sachwerte"] == 1_800_000
    assert client.post("/api/accounts", json={"name": "KS-Zu viel", "kind": "fahrzeug", "depreciation_milli": 60_000}).status_code == 400
    # Andere Kontoarten verlieren keinen Wert.
    other = client.post("/api/accounts", json={"name": "KS-Haus", "kind": "immobilie", "depreciation_milli": 2000}).json()["id"]
    assert db.scalar("SELECT depreciation_milli FROM accounts WHERE id = ?", (other,)) is None


def test_vehicle_from_the_phone(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    anna = household.create_person(db, {"name": "Anna"})["id"]
    with https_client() as client:
        phone = pair(client, anna, "Annas Handy")
        created = client.post("/api/v1/accounts", headers=phone, json={"name": "KS-Auto", "kind": "fahrzeug"})
        assert created.status_code == 201
        aid = created.json()["account"]["id"]
        assert client.put(f"/api/v1/accounts/{aid}/value", headers=phone, json={"value_cents": 2_400_000}).status_code == 200
        assert client.patch(f"/api/v1/accounts/{aid}", headers=phone, json={"depreciation_milli": 15_000}).status_code == 200
        assert client.patch(f"/api/v1/accounts/{aid}", headers=phone, json={"depreciation_milli": 99_000}).status_code == 400
        overview = client.get("/api/v1/overview", headers=phone).json()
        item = next(a for a in overview["accounts"] if a["id"] == aid)
        assert item["group"] == "sachwerte" and item["depreciation_milli"] == 15_000 and item["value_editable"]
        giro = client.post("/api/v1/accounts", headers=phone, json={"name": "KS-Giro", "kind": "giro"}).json()["account"]["id"]
        assert client.patch(f"/api/v1/accounts/{giro}", headers=phone, json={"depreciation_milli": 15_000}).status_code == 400
