"""Sparrate für Depot und VL – nur erfundene Daten."""
from datetime import date, timedelta

from kassensturz.util import add_months, month_end

from kassensturz import analytics, ledger, services, sparrate

TODAY = date.today()
NEXT_FIRST = add_months(TODAY.replace(day=1), 1)


def _vl(client, **extra):
    made = client.post("/api/accounts", json={"name": "Test-VL", "kind": "vl", **extra})
    assert made.status_code == 200, made.text
    return made.json()


def test_vl_without_a_date_starts_at_month_end(client, db):
    """VL zieht der Arbeitgeber vom Gehalt ab, und das kommt zum Monatsende."""
    acc = _vl(client, saving_cents=4000)
    end = month_end(TODAY)
    expected = end if end > TODAY else month_end(add_months(end.replace(day=1), 1))
    assert (acc["saving_cents"], acc["saving_next"], acc["in_forecast"]) == (4000, expected.isoformat(), 0)
    assert sparrate.apply(db, TODAY) == 0                       # noch nicht fällig


def test_depot_without_a_date_starts_on_the_first_of_next_month(client):
    acc = client.post("/api/accounts", json={"name": "Testdepot", "kind": "depot", "saving_cents": 27500}).json()
    assert acc["saving_next"] == NEXT_FIRST.isoformat()


def test_a_rate_at_month_end_stays_at_month_end(client, db):
    aid = _vl(client, saving_cents=4000)["id"]
    db.update("accounts", "id", aid, {"saving_next": "2026-11-30", "balance_cents": 100000, "balance_date": "2026-11-01"})

    assert sparrate.apply(db, date(2027, 3, 1)) == 4
    assert [v["on_date"] for v in ledger.valuations(db, aid)] == ["2026-11-30", "2026-12-31", "2027-01-31", "2027-02-28"]
    assert db.scalar("SELECT saving_next FROM accounts WHERE id = ?", (aid,)) == "2027-03-31"


def test_due_rate_raises_the_value_and_is_kept_in_the_history(client, db):
    aid = _vl(client, saving_cents=4000, saving_next=TODAY.isoformat())["id"]
    client.post(f"/api/accounts/{aid}/balance", json={"balance_cents": 100000, "date": (TODAY - timedelta(days=10)).isoformat()})

    services.build_summary(db)                                  # der tägliche Lauf
    services.build_summary(db)                                  # ein zweiter Lauf zahlt nicht noch einmal ein

    acc = next(a for a in client.get("/api/accounts").json() if a["id"] == aid)
    assert (acc["balance_now"], acc["balance_date"]) == (104000, TODAY.isoformat())
    # Am Monatsletzten bleibt es beim Monatsletzten (28.02. auf 31.03.).
    following = add_months(TODAY, 1)
    assert acc["saving_next"] == (month_end(following) if month_end(TODAY) == TODAY else following).isoformat()
    assert ledger.valuations(db, aid)[-1] == {"on_date": TODAY.isoformat(), "value_cents": 104000}
    assert acc["value_prev_cents"] == 100000


def test_missed_months_are_caught_up_but_an_entered_value_already_holds_its_rate(client, db):
    aid = _vl(client, saving_cents=4000)["id"]
    db.update("accounts", "id", aid, {"saving_next": "2026-03-31", "balance_cents": 50000, "balance_date": "2026-04-30"})

    # Fällig waren vier Termine. Der Wert stammt vom zweiten: Die ersten beiden stecken schon darin.
    assert sparrate.apply(db, date(2026, 6, 30)) == 2
    row = db.one("SELECT balance_cents, balance_date, saving_next FROM accounts WHERE id = ?", (aid,))
    assert row == {"balance_cents": 58000, "balance_date": "2026-06-30", "saving_next": "2026-07-31"}   # der Tag bleibt der 31.
    assert [v["on_date"] for v in ledger.valuations(db, aid)] == ["2026-05-31", "2026-06-30"]


def test_rate_belongs_to_depot_and_vl_only_and_can_be_switched_off(client, db):
    giro = client.post("/api/accounts", json={"name": "Testgiro", "kind": "giro", "saving_cents": 4000}).json()
    assert giro["saving_cents"] is None and giro["saving_next"] is None
    depot = client.post("/api/accounts", json={"name": "Testdepot", "kind": "depot", "saving_cents": 25150}).json()
    assert depot["saving_cents"] == 25150

    assert client.patch(f"/api/accounts/{depot['id']}", json={"name": "Depot neu"}).status_code == 200   # Rate bleibt
    assert db.scalar("SELECT saving_cents FROM accounts WHERE id = ?", (depot["id"],)) == 25150
    assert client.patch(f"/api/accounts/{depot['id']}", json={"saving_cents": None}).status_code == 200
    assert db.one("SELECT saving_cents, saving_next FROM accounts WHERE id = ?", (depot["id"],)) == {"saving_cents": None, "saving_next": None}
    client.patch(f"/api/accounts/{depot['id']}", json={"saving_cents": 5000})
    assert client.patch(f"/api/accounts/{depot['id']}", json={"kind": "giro"}).status_code == 200            # andere Art: keine Rate
    assert db.scalar("SELECT saving_cents FROM accounts WHERE id = ?", (depot["id"],)) is None


def test_wrong_amounts_and_past_dates_are_refused(client):
    yesterday = (TODAY - timedelta(days=1)).isoformat()
    for body in ({"saving_cents": -5}, {"saving_cents": 1_000_001}, {"saving_cents": "40"},
                 {"saving_cents": 4000, "saving_next": yesterday}, {"saving_cents": 4000, "saving_next": "bald"}):
        r = client.post("/api/accounts", json={"name": "Test-VL", "kind": "vl", **body})
        assert r.status_code == 400, body


def test_rate_does_not_touch_balance_or_forecast(client, db):
    giro = client.post("/api/accounts", json={"name": "Testgiro", "kind": "giro"}).json()["id"]
    client.post(f"/api/accounts/{giro}/balance", json={"balance_cents": 150000, "date": TODAY.isoformat()})
    before = analytics.forecast(db)
    _vl(client, saving_cents=4000, saving_next=TODAY.isoformat())

    assert sparrate.apply(db, TODAY) == 1
    after = analytics.forecast(db)
    assert (after["balance_now"], after["free_cents"], after["month_end_cents"]) == (
        before["balance_now"], before["free_cents"], before["month_end_cents"])


def _cash(client, cents=430000, on=None, name="Test-Cash"):
    aid = client.post("/api/accounts", json={"name": name, "kind": "depot"}).json()["id"]
    client.post(f"/api/accounts/{aid}/balance", json={"balance_cents": cents, "date": (on or TODAY - timedelta(days=10)).isoformat()})
    return aid


def _state(db, aid):
    return db.one("SELECT balance_cents, balance_date FROM accounts WHERE id = ?", (aid,))


def test_rate_from_another_account_lowers_its_value_once(client, db):
    cash = _cash(client)
    aid = _vl(client, saving_cents=10000, saving_next=TODAY.isoformat(), saving_from=cash)["id"]
    client.post(f"/api/accounts/{aid}/balance", json={"balance_cents": 50000, "date": (TODAY - timedelta(days=10)).isoformat()})

    services.build_summary(db)
    services.build_summary(db)                                  # ein zweiter Lauf bucht nicht noch einmal ab

    assert _state(db, aid) == {"balance_cents": 60000, "balance_date": TODAY.isoformat()}
    assert _state(db, cash) == {"balance_cents": 420000, "balance_date": TODAY.isoformat()}
    assert ledger.valuations(db, cash)[-1] == {"on_date": TODAY.isoformat(), "value_cents": 420000}


def test_rate_that_buys_shares_also_comes_from_the_other_account(client, db):
    cash = _cash(client)
    aid = client.post("/api/accounts", json={"name": "Testdepot", "kind": "depot", "saving_cents": 10000,
                                             "saving_next": TODAY.isoformat(), "saving_from": cash}).json()["id"]
    hid = db.insert("holdings", {"account_id": aid, "source": "hand", "kind": "wertpapier", "symbol": "KS.DE", "name": "KS-ETF",
                                 "quantity": 10, "price": 50.0, "value_cents": 50000})
    services.build_summary(db)
    assert db.scalar("SELECT quantity FROM holdings WHERE id = ?", (hid,)) == 12
    assert (_state(db, aid)["balance_cents"], _state(db, cash)["balance_cents"]) == (60000, 420000)

    # Mit einer zweiten Position kauft die Sparrate nichts mehr, also geht auch nichts ab.
    db.insert("holdings", {"account_id": aid, "source": "hand", "kind": "wertpapier", "symbol": "KS2.DE", "name": "KS-2",
                           "quantity": 1, "price": 10.0, "value_cents": 1000})
    db.update("accounts", "id", aid, {"saving_next": TODAY.isoformat()})
    services.build_summary(db)
    assert _state(db, cash)["balance_cents"] == 420000


def test_two_rates_and_an_own_one_on_the_same_day_all_count(client, db):
    cash = _cash(client, 100000)
    db.update("accounts", "id", cash, {"saving_cents": 5000, "saving_next": TODAY.isoformat()})
    for cents in (10000, 2000):
        aid = _vl(client, saving_cents=cents, saving_next=TODAY.isoformat(), saving_from=cash)["id"]
        db.update("accounts", "id", aid, {"balance_cents": 0, "balance_date": (TODAY - timedelta(days=5)).isoformat()})
    services.build_summary(db)
    assert _state(db, cash)["balance_cents"] == 100000 + 5000 - 10000 - 2000


def test_a_later_entered_value_already_holds_the_withdrawal_and_it_stops_at_zero(client, db):
    cash = _cash(client, 15000, date(2026, 2, 15))
    aid = _vl(client, saving_cents=10000)["id"]
    db.update("accounts", "id", aid, {"saving_next": "2026-02-01", "saving_from": cash, "balance_cents": 0, "balance_date": "2026-01-15"})
    assert sparrate.apply(db, date(2026, 4, 10)) == 3
    # Der 1. Februar steckt schon im Wert vom 15.; im März gehen 100 € ab, im April nur noch der Rest.
    assert [(v["on_date"], v["value_cents"]) for v in ledger.valuations(db, cash)] == [
        ("2026-02-15", 15000), ("2026-03-01", 5000), ("2026-04-01", 0)]


def _plan(client, db, cash, cents, due):
    aid = _vl(client, saving_cents=cents)["id"]
    db.update("accounts", "id", aid, {"saving_next": due, "saving_from": cash, "balance_cents": 0, "balance_date": "2026-01-15"})
    return aid


def test_several_rates_catch_up_on_every_date(client, db):
    cash = _cash(client, 100000, date(2026, 1, 15))
    plans = [_plan(client, db, cash, cents, due) for cents, due in ((10000, "2026-02-01"), (2000, "2026-02-10"))]
    assert sparrate.apply(db, date(2026, 3, 20)) == 4
    assert [_state(db, p)["balance_cents"] for p in plans] == [20000, 4000]
    assert [(v["on_date"], v["value_cents"]) for v in ledger.valuations(db, cash)] == [
        ("2026-01-15", 100000), ("2026-02-01", 90000), ("2026-02-10", 88000), ("2026-03-01", 78000), ("2026-03-10", 76000)]
    assert _state(db, cash) == {"balance_cents": 76000, "balance_date": "2026-03-10"}
    assert sparrate.apply(db, date(2026, 3, 20)) == 0


def test_own_rate_of_the_source_is_not_lost(client, db):
    plan_first = _vl(client, saving_cents=10000)["id"]          # kleinere Nummer als das Herkunftskonto
    cash = _cash(client, 5000, date(2026, 1, 15))
    db.update("accounts", "id", cash, {"saving_cents": 20000, "saving_next": "2026-02-01"})
    db.update("accounts", "id", plan_first, {"saving_next": "2026-02-01", "saving_from": cash, "balance_cents": 0, "balance_date": "2026-01-15"})
    sparrate.apply(db, date(2026, 3, 20))
    assert _state(db, cash) == {"balance_cents": 5000 + 2 * 20000 - 2 * 10000, "balance_date": "2026-03-01"}


def test_rates_with_and_without_shares_catch_up_together(client, db):
    cash = _cash(client, 100000, TODAY - timedelta(days=70))
    first = TODAY - timedelta(days=65)
    _plan(client, db, cash, 10000, first.isoformat())
    db.update("accounts", "id", db.scalar("SELECT MAX(id) FROM accounts"), {"balance_date": (TODAY - timedelta(days=70)).isoformat()})
    depot = client.post("/api/accounts", json={"name": "Testdepot", "kind": "depot", "saving_cents": 2000, "saving_from": cash}).json()["id"]
    db.update("accounts", "id", depot, {"saving_next": first.isoformat()})
    db.insert("holdings", {"account_id": depot, "source": "hand", "kind": "wertpapier", "symbol": "KS.DE", "name": "KS-ETF",
                           "quantity": 10, "price": 50.0, "value_cents": 50000})
    services.build_summary(db)
    bought = round((db.scalar("SELECT quantity FROM holdings") - 10) * 50 / 20)
    assert bought >= 2
    assert _state(db, cash)["balance_cents"] == 100000 - bought * 12000


def test_late_withdrawal_never_pushes_a_later_value_below_zero(client, db):
    cash = _cash(client, 25000, date(2026, 1, 15))
    for cents, due in ((10000, "2026-02-01"), (10000, "2026-02-10")):
        _plan(client, db, cash, cents, due)
    sparrate.apply(db, date(2026, 3, 20))
    values = [v["value_cents"] for v in ledger.valuations(db, cash)]
    assert values[-1] == 0 and min(values) >= 0 and values == sorted(values, reverse=True)


def test_source_must_be_another_account_with_an_entered_value(client, db):
    cash = _cash(client)
    aid = _vl(client, saving_cents=4000, saving_from=cash)["id"]
    giro = client.post("/api/accounts", json={"name": "Testgiro", "kind": "giro"}).json()["id"]
    for wrong in (aid, giro, 99999, "1", True):
        assert client.patch(f"/api/accounts/{aid}", json={"saving_from": wrong}).status_code == 400
    assert db.scalar("SELECT saving_from FROM accounts WHERE id = ?", (aid,)) == cash
    client.patch(f"/api/accounts/{aid}", json={"saving_from": None})
    assert db.scalar("SELECT saving_from FROM accounts WHERE id = ?", (aid,)) is None
    # Ohne Sparrate und nach dem Löschen des Kontos bleibt kein Verweis übrig.
    client.patch(f"/api/accounts/{aid}", json={"saving_from": cash})
    client.patch(f"/api/accounts/{aid}", json={"saving_cents": None})
    assert db.scalar("SELECT saving_from FROM accounts WHERE id = ?", (aid,)) is None
    client.patch(f"/api/accounts/{aid}", json={"saving_cents": 4000, "saving_from": cash})
    client.delete(f"/api/accounts/{cash}")
    assert db.one("SELECT saving_cents, saving_from FROM accounts WHERE id = ?", (aid,)) == {"saving_cents": 4000, "saving_from": None}
