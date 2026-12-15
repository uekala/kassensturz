"""Erfolge: Monatsmedaille, Abzeichen, Sparziel und Wochen-Challenge – nur erfundene Daten."""
from datetime import date

import pytest
from test_mobile_write import https_client, paired_headers, reset_mobile_guards

from kassensturz import erfolge, household, periods, savings

TODAY = date(2026, 12, 15)


def _cat(db, key):
    return db.scalar("SELECT id FROM categories WHERE builtin_key = ?", (key,))


def _book(db, acc, day, cents, cat=None, **extra):
    return db.insert("transactions", {"account_id": acc, "booking_date": day, "amount_cents": cents,
                                      "category_id": _cat(db, cat) if cat else None, "counterparty": "Erfunden",
                                      "category_locked": 1, **extra})


def _giro(db, **extra):
    periods.set_basis(db, periods.CALENDAR)
    acc = db.insert("accounts", {"name": "KS-Giro", "kind": "giro", "balance_cents": 500_000,
                                 "balance_date": "2026-12-15", **extra})
    _book(db, acc, "2026-10-20", -100, "supermarkt")
    return acc


def _new(db, person=None, today=TODAY):
    return {n["key"]: n for n in erfolge.overview(db, person, today)["new"]}


@pytest.mark.parametrize("spent,level,text", [
    ((1000, 1000, 1000, 1000), "gold", "4 von 4 Budgets gehalten"),
    ((1000, 1000, 1000, 1001), "silver", "3 von 4 Budgets gehalten"),
    ((1000, 1000, 1001, 1001), "bronze", "2 von 4 Budgets gehalten"),
    ((1000, 1001, 1001, 1001), None, "1 von 4 Budgets gehalten"),
])
def test_the_medal_follows_the_kept_budgets(db, spent, level, text):
    acc = _giro(db)
    for key, cents in zip(("lebensmittel", "mobilitaet", "freizeit", "shopping"), spent, strict=True):
        db.update("categories", "id", _cat(db, key), {"budget_cents": 1000})
        _book(db, acc, "2026-11-10", -cents, key)
    out = erfolge.overview(db, None, TODAY)
    assert [(m["title"], m["detail"], m["level"]) for m in out["months"]] == [("November 2026", text, level)]
    # Ohne Medaille gibt es keine Meldung
    assert ("month:2026-11" in {n["key"] for n in out["new"]}) is (level is not None)


def test_the_medal_waits_for_late_bookings_and_then_stays(db):
    acc = _giro(db)
    food = _cat(db, "lebensmittel")
    db.update("categories", "id", food, {"budget_cents": 1000})
    assert erfolge.overview(db, None, date(2026, 12, 3))["months"] == []
    assert erfolge.overview(db, None, date(2026, 12, 4))["months"][0]["level"] == "gold"
    db.update("categories", "id", food, {"budget_cents": 1})
    _book(db, acc, "2026-11-10", -5000, "lebensmittel")
    months = erfolge.overview(db, None, TODAY)["months"]
    assert [(m["level"], m["detail"]) for m in months] == [("gold", "Dein Budget gehalten")]


def test_no_medal_without_budgets_or_a_full_month(db):
    periods.set_basis(db, periods.CALENDAR)
    acc = db.insert("accounts", {"name": "KS-Giro", "kind": "giro"})
    _book(db, acc, "2026-11-20", -100, "supermarkt")
    db.update("categories", "id", _cat(db, "lebensmittel"), {"budget_cents": 1000})
    assert erfolge.overview(db, None, TODAY)["months"] == []
    _book(db, acc, "2026-10-01", -100, "supermarkt")
    db.update("categories", "id", _cat(db, "lebensmittel"), {"budget_cents": None})
    assert erfolge.overview(db, None, TODAY)["months"] == []


def test_a_goal_is_celebrated_once(db):
    _giro(db)
    savings.create_goal(db, {"name": "Altes Ziel", "target_cents": 1000, "saved_cents": 1000})
    # Schon erreichte Ziele zählen beim ersten Mal nur für das Abzeichen
    first = _new(db)
    assert "badge:goal_1" in first and not [k for k in first if k.startswith("goal:")]
    erfolge.mark_seen(db, None, list(first))
    goal = savings.create_goal(db, {"name": "Erfundene Tour", "target_cents": 5000, "saved_cents": 4000})
    assert _new(db) == {}
    db.update("goals", "id", goal, {"saved_cents": 5000})
    new = _new(db)
    assert [(n["kind"], n["title"], n["detail"]) for n in new.values()] == [("goal", "Erfundene Tour", "Sparziel erreicht")]
    erfolge.mark_seen(db, None, list(new))
    assert _new(db) == {}


def test_month_badges(db):
    acc = _giro(db)
    _book(db, acc, "2026-11-02", 200_000, "gehalt")
    _book(db, acc, "2026-11-10", -150_000, "shopping")
    new = _new(db)
    assert {"badge:surplus", "badge:saver", "badge:no_dispo"} <= set(new)
    assert "badge:sorted" not in new and "badge:medal_1" not in new


def test_no_dispo_needs_every_day_above_zero(db):
    acc = _giro(db, balance_cents=1000)
    _book(db, acc, "2026-11-20", 50_000, "gehalt")   # davor stand das Konto im Minus
    assert "badge:no_dispo" not in _new(db)


def test_three_medals_in_a_row(db):
    for label in ("2026-11", "2026-12", "2027-02"):
        erfolge._earn(db, 0, f"month:{label}", "month", label, "", "bronze")
    assert erfolge._medal_row(db, 0) is False
    erfolge._earn(db, 0, "month:2027-01", "month", "2027-01", "", "gold")
    assert erfolge._medal_row(db, 0) is True


def test_a_challenge_is_won_or_quietly_lost(db):
    acc = _giro(db)
    leisure = _cat(db, "freizeit")
    erfolge.start_challenge(db, None, leisure, 3000, date(2026, 12, 1))
    with pytest.raises(erfolge.ErfolgError):
        erfolge.start_challenge(db, None, leisure, 3000, date(2026, 12, 1))
    _book(db, acc, "2026-11-30", -9000, "restaurant")
    _book(db, acc, "2026-12-07", -2500, "restaurant")   # Unterkategorie zählt mit
    _book(db, acc, "2026-12-08", -9000, "restaurant")
    running = erfolge.overview(db, None, date(2026, 12, 7))["challenge"]
    assert (running["category"], running["spent_cents"], running["end"], running["days_left"]) == ("Freizeit", 2500, "2026-12-07", 1)
    waiting = erfolge.overview(db, None, date(2026, 12, 9))["challenge"]
    assert (waiting["days_left"], waiting["result_on"]) == (0, "2026-12-10")
    done = erfolge.overview(db, None, date(2026, 12, 10))
    assert done["challenge"] is None and done["won"] == 1
    assert {"badge:challenge_1"} <= {n["key"] for n in done["new"]}
    assert "Freizeit" in next(n["detail"] for n in done["new"] if n["kind"] == "challenge")

    erfolge.start_challenge(db, None, leisure, 100, date(2026, 12, 8))
    erfolge.mark_seen(db, None, [n["key"] for n in done["new"]])
    lost = erfolge.overview(db, None, date(2026, 12, 17))
    assert lost["challenge"] is None and lost["won"] == 1 and lost["new"] == []


def test_suggestions_come_from_wishes_without_contracts(db):
    acc = _giro(db)
    for day in ("2026-11-03", "2026-11-10", "2026-11-17", "2026-12-01"):
        _book(db, acc, day, -10_000, "restaurant")
        _book(db, acc, day, -50_000, "supermarkt")                        # Bedarf
        _book(db, acc, day, -50_000, "streaming")                         # Abo
        _book(db, acc, day, -50_000, "kleidung", contract_key="ks-rate")  # fester Vertrag
    got = erfolge.overview(db, None, TODAY)["suggestions"]
    assert [(s["category_id"], s["usual_cents"], s["limit_cents"]) for s in got] == [(_cat(db, "restaurant"), 5000, 3500)]


def test_bad_challenges_are_refused(db):
    for category, limit in ((_cat(db, "gehalt"), 1000), (_cat(db, "umbuchung"), 1000), (999999, 1000), ("1", 1000),
                            (_cat(db, "freizeit"), 0), (_cat(db, "freizeit"), True), (_cat(db, "freizeit"), 10**9)):
        with pytest.raises(erfolge.ErfolgError):
            erfolge.start_challenge(db, None, category, limit)


def test_everyone_has_their_own_and_private_things_stay_private(db):
    _giro(db)
    anna = household.create_person(db, {"name": "Anna"})["id"]
    ben = household.create_person(db, {"name": "Ben"})["id"]
    erfolge.overview(db, anna, TODAY)
    erfolge.overview(db, ben, TODAY)
    savings.create_goal(db, {"name": "Geheime Überraschung", "target_cents": 100, "saved_cents": 100, "owner_person_id": anna})
    assert "Geheime Überraschung" in {n["title"] for n in _new(db, anna).values()}
    assert "Geheime Überraschung" not in str(erfolge.overview(db, ben, TODAY))
    db.execute("DELETE FROM goals")
    household.delete_person(db, anna)
    assert db.scalar("SELECT COUNT(*) FROM achievements WHERE person_id = ?", (anna,)) == 0


def test_the_app_reads_switches_and_challenges(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    _giro(db)
    savings.create_goal(db, {"name": "Erfundene Tour", "target_cents": 100, "saved_cents": 100})
    with https_client() as client:
        assert client.get("/api/v1/rewards").status_code == 401
        headers = paired_headers(client)
        assert "rewards" in client.get("/api/v1/me", headers=headers).json()["capabilities"]
        got = client.get("/api/v1/rewards", headers=headers).json()
        assert got["enabled"] is True and len(got["badges"]) == len(erfolge.BADGES)
        keys = [n["key"] for n in got["new"]]
        assert "badge:goal_1" in keys
        assert client.post("/api/v1/rewards/seen", json={"keys": keys}, headers=headers).json() == {"ok": True}
        assert client.get("/api/v1/rewards", headers=headers).json()["new"] == []
        for bad in ({}, {"keys": "x"}, {"keys": [1]}, {"keys": [], "x": 1}):
            assert client.post("/api/v1/rewards/seen", json=bad, headers=headers).status_code == 400, bad

        url = "/api/v1/rewards/challenge"
        body = {"category_id": _cat(db, "freizeit"), "limit_cents": 3000}
        assert client.post(url, json={**body, "limit_cents": 1}, headers=headers).status_code == 400
        assert client.post(url, json=body, headers=headers).json() == {"ok": True}
        assert client.get("/api/v1/rewards", headers=headers).json()["challenge"]["limit_cents"] == 3000
        assert client.post(url, json=body, headers=headers).status_code == 400
        assert client.delete(url, headers=headers).json() == {"ok": True}
        assert client.delete(url, headers=headers).status_code == 404

        assert client.put("/api/v1/rewards", json={"enabled": 1}, headers=headers).status_code == 400
        assert client.put("/api/v1/rewards", json={"enabled": False}, headers=headers).json() == {"enabled": False}
        off = client.get("/api/v1/rewards", headers=headers).json()
        assert (off["enabled"], off["new"], off["badges"]) == (False, [], [])
        client.put("/api/v1/rewards", json={"enabled": True}, headers=headers)
        assert any(b["earned_on"] for b in client.get("/api/v1/rewards", headers=headers).json()["badges"])


def test_a_childs_phone_gets_none(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    mia = household.create_person(db, {"name": "Mia", "is_child": True})["id"]
    with https_client() as client:
        secret = client.post("/api/mobile/pairings", json={"person_id": mia}).json()["pairing_secret"]
        token = client.post("/api/v1/pair", json={"pairing_secret": secret, "device_name": "Mia"}).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        assert "rewards" not in client.get("/api/v1/me", headers=headers).json()["capabilities"]
        assert client.get("/api/v1/rewards", headers=headers).status_code == 403
