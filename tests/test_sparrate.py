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
