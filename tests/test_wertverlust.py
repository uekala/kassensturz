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
    house = car(db, kind="immobilie", milli=-2000)
    none = car(db, milli=None)
    wertverlust.apply(db, today=date(2027, 1, 15))
    assert len(ledger.valuations(db, none)) == 1
    # Eine Immobilie mit −2 % gewinnt im Jahr 2 %.
    assert abs(ledger.valuations(db, house)[-1]["value_cents"] - 2_040_000) <= 12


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
    other = client.post("/api/accounts", json={"name": "KS-Tagesgeld", "kind": "tagesgeld", "depreciation_milli": 2000}).json()["id"]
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
        assert client.patch(f"/api/v1/accounts/{aid}", headers=phone, json={"depreciation_milli": -30_000}).status_code == 400
        overview = client.get("/api/v1/overview", headers=phone).json()
        item = next(a for a in overview["accounts"] if a["id"] == aid)
        assert item["group"] == "sachwerte" and item["depreciation_milli"] == 15_000 and item["value_editable"]
        giro = client.post("/api/v1/accounts", headers=phone, json={"name": "KS-Giro", "kind": "giro"}).json()["account"]["id"]
        assert client.patch(f"/api/v1/accounts/{giro}", headers=phone, json={"depreciation_milli": 15_000}).status_code == 400


def test_market_estimate_from_home_assistant(db, monkeypatch):
    from kassensturz import marktwert

    reset_mobile_guards(monkeypatch)
    anna = household.create_person(db, {"name": "Anna"})["id"]
    vehicle = car(db, value=2_400_000, on="2026-01-01")
    giro = db.insert("accounts", {"name": "KS-Giro", "kind": "giro"})
    with https_client() as client:
        phone = pair(client, anna, "Annas Handy")
        loan = client.post("/api/v1/accounts", headers=phone, json={"name": "KS-Autokredit", "kind": "kredit"}).json()["account"]["id"]
        url = f"/api/v1/accounts/{loan}"
        assert client.patch(url, headers=phone, json={"loan_asset_id": vehicle, "matures_on": "2029-12-31"}).status_code == 200
        assert client.patch(url, headers=phone, json={"loan_asset_id": giro}).status_code == 400
        assert client.patch(f"/api/v1/accounts/{vehicle}", headers=phone,
                            json={"asset_details": "  Erfundener Kombi,  Baujahr 2022, 35.000 km "}).status_code == 200
        assert client.patch(f"/api/v1/accounts/{giro}", headers=phone, json={"asset_details": "x"}).status_code == 400
        described = marktwert.describe(db)
        assert described == [{"id": vehicle, "name": "KS-Auto", "art": "fahrzeug", "angaben": "Erfundener Kombi, Baujahr 2022, 35.000 km",
                              "wert": 24000.0, "stand": "2026-01-01", "geschaetzt_am": None, "kredit": "KS-Autokredit",
                              "kreditende": "2029-12-31", "wert_kreditende": None,
                              "wertverlust_prozent": 15.0}]
        # Unlesbares wird übersprungen, fremde Konten und Kredite bleiben unberührt.
        raw = f"{vehicle}:1950000:1200000:11000; {giro}:5; kaputt; {loan}:100"
        assert marktwert.pull(db, {"state": raw}) == 1
        assert marktwert.pull(db, {"state": raw}) == 0
        assert db.one("SELECT balance_cents, asset_end_cents, estimate_on, depreciation_milli FROM accounts WHERE id = ?",
                      (vehicle,)) == {"balance_cents": 1_950_000, "asset_end_cents": 1_200_000,
                                      "estimate_on": date.today().isoformat(), "depreciation_milli": 11_000}
        # Ein Fahrzeug gewinnt nicht an Wert; ohne Angabe bleibt der Wertverlust, wie er ist.
        assert marktwert.pull(db, {"state": f"{vehicle}:1900000::-2000"}) == 1
        assert db.scalar("SELECT depreciation_milli FROM accounts WHERE id = ?", (vehicle,)) == 11_000
        assert marktwert.pull(db, {"state": f"{vehicle}:1890000"}) == 1
        assert db.scalar("SELECT depreciation_milli FROM accounts WHERE id = ?", (vehicle,)) == 11_000
        house = car(db, value=30_000_000, milli=None, kind="immobilie")
        assert marktwert.pull(db, {"state": f"{house}:31000000::-2500"}) == 1
        assert db.scalar("SELECT depreciation_milli FROM accounts WHERE id = ?", (house,)) == -2_500
        plan = client.get(f"{url}/loan", headers=phone).json()
        assert plan["asset"]["name"] == "KS-Auto" and plan["asset"]["end_value_cents"] == 1_200_000
    assert marktwert.parse("1:2:3;4:5;x:1;6:-1;7:8::-2000;9:10:11:99999;12:13:14:abc") == [
        (1, 2, 3, None), (4, 5, None, None), (7, 8, None, -2000), (9, 10, 11, None), (12, 13, 14, None)]
