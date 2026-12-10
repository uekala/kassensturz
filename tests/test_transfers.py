"""Regelmäßige Umbuchungen von Hand, bestätigt oder ausgeschlossen – nur erfundene Konten und Zahlen."""
from datetime import date, timedelta

from kassensturz.util import add_months, month_start

from kassensturz import analytics, dispo, ledger, services, transfers


def giro(db, name, balance=0, **extra):
    acc = db.insert("accounts", {"name": name, "kind": "giro", "in_forecast": 1, **extra})
    ledger.set_balance_anchor(db, acc, balance, date.today().isoformat())
    return acc


def detected_series(db, source, target_iban, cents=50_000):
    today = date.today()
    for i in (1, 2, 3):
        day = month_start(add_months(today, -i)) + timedelta(days=1)
        db.insert("transactions", {"account_id": source, "booking_date": day.isoformat(), "amount_cents": -cents,
                                   "counterparty_iban": target_iban, "is_transfer": 1, "counterparty": "KS-Ziel"})
    ledger.set_balance_anchor(db, source, 300_000, today.isoformat())


def plans(db):
    summary = services.build_summary(db)
    return dispo.projections(db, summary["accounts"], summary["forecast"], date.today())


def test_occurrences_follow_day_interval_start_and_end():
    rule = {"day": 31, "months": 3, "start_on": "2027-01-15", "end_on": "2027-10-01"}
    got = transfers.occurrences(rule, date(2027, 1, 1), date(2027, 12, 31))
    assert got == [date(2027, 1, 31), date(2027, 4, 30), date(2027, 7, 31)]


def test_manual_rule_moves_money_between_accounts(client, db):
    a = giro(db, "KS-Gehalt", 300_000)
    b = giro(db, "KS-Alltag", 0)
    today = date.today()
    made = client.post("/api/transfers", json={"source_id": a, "target_id": b, "cents": 40_000, "day": 1,
                                                "start_on": today.isoformat()})
    assert made.status_code == 200, made.text
    p = plans(db)
    gained = p[b]["series"][-1][1]
    assert gained >= 40_000 and p[a]["series"][-1][1] == 300_000 - gained
    assert any(i["name"] == "Übertrag von KS-Gehalt" for i in p[b]["items"])
    # Innerhalb der Prognose hebt es sich in der Summe auf.
    fc = analytics.forecast(db)
    assert not [u for u in fc["upcoming"] if u.get("rule")]


def test_rule_into_the_forecast_from_outside_counts_as_income(client, db):
    tg = db.insert("accounts", {"name": "KS-Tagesgeld", "kind": "tagesgeld", "in_forecast": 0})
    b = giro(db, "KS-Alltag", 0)
    client.post("/api/transfers", json={"source_id": tg, "target_id": b, "cents": 20_000, "day": 1,
                                        "start_on": date.today().isoformat()})
    fc = analytics.forecast(db)
    assert any(u.get("rule") and u["amount_cents"] == 20_000 and u["account_id"] == b for u in fc["upcoming"])


def test_rule_replaces_the_detected_series_so_nothing_counts_twice(client, db):
    a = giro(db, "KS-Gehalt")
    b = giro(db, "KS-Alltag", 0, iban="DE11KSALLTAG")
    detected_series(db, a, "DE11KSALLTAG")
    before = plans(db)[b]["series"][-1][1]
    assert before > 0
    over = client.get("/api/transfers").json()
    (found,) = over["detected"]
    assert (found["state"], found["cents"]) == ("counted", 50_000)
    # Bestätigen mit anderem Betrag: zählt nur noch die Regel.
    client.post("/api/transfers", json={"source_id": a, "target_id": b, "cents": 30_000, "day": found["day"],
                                        "start_on": date.today().isoformat(), "detected_key": found["key"]})
    after = plans(db)[b]["series"][-1][1]
    assert 0 < after < before and after % 30_000 == 0
    assert client.get("/api/transfers").json()["detected"][0]["state"] == "confirmed"


def test_detected_series_can_be_excluded_and_back(client, db):
    a = giro(db, "KS-Gehalt")
    b = giro(db, "KS-Alltag", 0, iban="DE11KSALLTAG")
    detected_series(db, a, "DE11KSALLTAG")
    key = client.get("/api/transfers").json()["detected"][0]["key"]
    rule = client.post("/api/transfers/exclude", json={"detected_key": key}).json()
    assert plans(db)[b]["series"][-1][1] <= 0
    assert client.get("/api/transfers").json()["detected"][0]["state"] == "excluded"
    assert client.delete(f"/api/transfers/{rule['id']}").status_code == 200
    assert plans(db)[b]["series"][-1][1] > 0


def test_rules_are_checked(client, db):
    a = giro(db, "KS-A")
    b = giro(db, "KS-B")
    ok = {"source_id": a, "target_id": b, "cents": 100, "day": 1}
    for bad in ({**ok, "target_id": a}, {**ok, "cents": 0}, {**ok, "day": 32}, {**ok, "months": 2},
                {**ok, "start_on": "2027-02-01", "end_on": "2027-01-01"}, {**ok, "start_on": "morgen"},
                {**ok, "detected_key": "x"}):
        assert client.post("/api/transfers", json=bad).status_code == 400, bad
    assert client.post("/api/transfers", json={**ok, "source_id": 4711}).status_code == 404
    rid = client.post("/api/transfers", json=ok).json()["id"]
    assert client.patch(f"/api/transfers/{rid}", json={"cents": 250}).json()["cents"] == 250
    assert client.post("/api/transfers/exclude", json={"detected_key": "transfer:a:b"}).status_code == 400
