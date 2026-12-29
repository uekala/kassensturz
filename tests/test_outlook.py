"""Jahresvorschau – nur erfundene Daten."""
from datetime import date, timedelta

import pytest
from kassensturz.util import add_months, month_end
from test_household import home, pair  # noqa: F401
from test_mobile_write import https_client

from kassensturz import analytics, outlook

TODAY = date.today()


def _contract(db, account, key, cents, due, interval="monatlich", kind="contract", **extra):
    db.insert("contracts", {"key": key, "name": key.title(), "counterparty": key.title(), "interval": interval, "amount_cents": cents,
                            "account_id": account, "manual": 1, "active": 1, "status": "confirmed", "kind": kind,
                            "next_due": due.isoformat(), **extra})


@pytest.fixture
def giro(db):
    acc = db.insert("accounts", {"name": "Testgiro", "kind": "giro", "balance_cents": 100_000, "balance_date": TODAY.isoformat()})
    soon = TODAY + timedelta(days=5)
    _contract(db, acc, "gehalt", 300_000, soon, kind="income")
    _contract(db, acc, "miete", -100_000, soon)
    return acc


def _save(db, *items):
    outlook.save(db, db, {"changes": [{"on": True, "date": TODAY.isoformat(), **i} for i in items]})


def _run(db):
    o = outlook.overview(db, db)
    return o, o["base"], o["changed"]


def test_twelve_months_follow_the_contracts(db, giro):
    o, base, changed = _run(db)
    assert changed is None and o["until"] == month_end(add_months(TODAY, 12)).isoformat()
    assert len(base["curve"]) == (date.fromisoformat(o["until"]) - TODAY).days + 1
    assert base["curve"][-1] == base["end_cents"] == base["months"][-1]["end_cents"]
    paid = sum(m["in_cents"] for m in base["months"]) // 300_000
    assert paid in (12, 13)
    assert base["end_cents"] == 100_000 + paid * 200_000
    # Die kurze Prognose rechnet genauso.
    short = analytics.forecast(db)["future"]
    assert [v for _, v in short] == base["curve"][1:len(short) + 1]


def test_changes_only_touch_the_second_curve(db, giro):
    _, base, _ = _run(db)
    later = add_months(TODAY, 6).isoformat()
    _save(db, {"type": "once", "label": "Reise", "cents": -50_000, "date": later},
          {"type": "monthly", "label": "Neues Abo", "cents": -1_000, "until": add_months(TODAY, 2).isoformat()},
          {"type": "contract", "key": "miete", "cents": 0, "date": later},
          {"type": "contract", "key": "gehalt", "cents": 320_000, "date": later})
    o, again, changed = _run(db)
    assert again == base
    left = sum(1 for n in range(14) if later <= add_months(TODAY + timedelta(days=5), n).isoformat() <= o["until"])
    booked = sum(1 for n in range(3) if n)  # heute zählt nicht, ab morgen zwei Monate
    assert changed["end_cents"] - base["end_cents"] == -50_000 - 1_000 * booked + left * 120_000
    assert [e["name"] for m in changed["months"] for e in m["events"]] == ["Reise"]
    assert [c.get("name") for c in o["changes"]][2:] == ["Miete", "Gehalt"]
    outlook.save(db, db, {"changes": [{k: v for k, v in c.items() if k != "name"} | {"on": False} for c in o["changes"]]})
    assert _run(db)[2] is None


def test_everyday_rate_can_change(db, giro):
    analytics.set_everyday_fixed(db, 36_500)
    _, base, _ = _run(db)
    _save(db, {"type": "everyday", "cents": 0, "date": add_months(TODAY, 1).isoformat()})
    _, _, changed = _run(db)
    days = (month_end(add_months(TODAY, 12)) - add_months(TODAY, 1)).days + 1
    assert changed["end_cents"] - base["end_cents"] == days * analytics._to_daily(36_500)


def test_a_linked_loan_stops_after_its_last_rate(db, giro):
    loan = db.insert("accounts", {"name": "Testkredit", "kind": "kredit", "loan_rate_milli": 0, "loan_payment_cents": 20_000,
                                  "loan_payee": "Rate"})
    db.insert("valuations", {"account_id": loan, "on_date": TODAY.isoformat(), "value_cents": -60_000})
    _contract(db, giro, "rate", -20_000, add_months(TODAY, 1))
    o, base, _ = _run(db)
    assert [e["name"] for e in o["loans"]] == ["Testkredit"]
    fixed = sum(m["fixed_cents"] for m in base["months"])
    rents = sum(m["in_cents"] for m in base["months"]) // 300_000
    assert fixed - rents * 100_000 == 60_000


def _loan(db, stand, rest, **extra):
    loan = db.insert("accounts", {"name": "Testkredit", "kind": "kredit", "loan_rate_milli": 0, "loan_payment_cents": 20_000,
                                  "loan_payee": "Rate", **extra})
    db.insert("valuations", {"account_id": loan, "on_date": stand.isoformat(), "value_cents": -rest})


def _rates(db, day):
    base = outlook._base(db, db, day)
    return [i["date"] for i in base["items"] if i["key"] == "rate"], base


@pytest.mark.parametrize("stand, due", [
    (date(2026, 12, 15), date(2027, 1, 28)),   # Rate lange nach dem Tag der Restschuld
    (date(2026, 12, 28), date(2027, 1, 28)),   # am selben Tag
    (date(2026, 11, 30), date(2027, 1, 2)),    # Rate kurz nach dem Monatswechsel
])
def test_every_open_rate_counts_whatever_day_the_balance_was_entered(db, freeze, stand, due):
    day = date(2026, 12, 29)
    freeze(day)
    acc = db.insert("accounts", {"name": "Testgiro", "kind": "giro", "balance_cents": 100_000, "balance_date": day.isoformat()})
    _loan(db, stand, 60_000)
    _contract(db, acc, "rate", -20_000, due)
    dates, base = _rates(db, day)
    assert dates == [add_months(due, n).isoformat() for n in range(3)]
    assert [e["date"] for e in base["loans"]] == [dates[-1]]


def test_balloon_loan_pays_its_rates_until_the_final_one(db, freeze):
    day = date(2026, 12, 29)
    freeze(day)
    acc = db.insert("accounts", {"name": "Testgiro", "kind": "giro", "balance_cents": 100_000, "balance_date": day.isoformat()})
    _loan(db, date(2026, 12, 15), 500_000, loan_balloon_cents=440_000, matures_on="2027-04-01")
    _contract(db, acc, "rate", -20_000, date(2027, 1, 28))
    dates, base = _rates(db, day)
    assert dates == ["2027-01-28", "2027-02-28", "2027-03-28"]
    assert [(i["date"], i["amount_cents"]) for i in base["items"] if i["name"].startswith("Schlussrate")] == [("2027-04-01", -440_000)]


def test_yearly_costs_are_named(db, giro):
    _contract(db, giro, "versicherung", -45_000, TODAY + timedelta(days=90), interval="jährlich")
    events = [e for m in _run(db)[1]["months"] for e in m["events"]]
    assert [(e["name"], e["cents"]) for e in events] == [("Versicherung", -45_000)]


@pytest.mark.parametrize("bad", [
    {"type": "once", "label": "", "cents": -1}, {"type": "once", "label": "X", "cents": 0}, {"type": "once", "label": "X", "cents": 1.5},
    {"type": "once", "label": "X", "cents": -1, "date": "2020-01-01"}, {"type": "once", "label": "X", "cents": -1, "date": "morgen"},
    {"type": "everyday", "cents": -1}, {"type": "unbekannt", "cents": 1}, {"type": "contract", "cents": 1},
    {"type": "monthly", "label": "X", "cents": 1, "until": (TODAY - timedelta(days=9)).isoformat()},
])
def test_bad_changes_are_refused(client, giro, bad):
    body = {"changes": [{"on": True, "date": TODAY.isoformat(), **bad}]}
    assert client.put("/api/outlook/changes", json=body).status_code == 400


def test_each_person_has_its_own_changes(client, db, home):  # noqa: F811
    phone = https_client()
    anna, ben = pair(phone, home["anna"]), pair(phone, home["ben"])
    change = {"type": "once", "on": True, "label": "Annas Plan", "cents": -5_000, "date": TODAY.isoformat()}
    got = phone.put("/api/v1/outlook/changes", json={"changes": [change]}, headers=anna)
    assert got.status_code == 200 and got.json()["changed"]["end_cents"] < got.json()["base"]["end_cents"]
    assert phone.get("/api/v1/outlook", headers=ben).json()["changes"] == []
    assert client.get("/api/outlook").json()["changes"] == []
    foreign = {"type": "contract", "on": True, "key": "ks-ben-vertrag", "cents": 0, "date": TODAY.isoformat()}
    assert phone.put("/api/v1/outlook/changes", json={"changes": [foreign]}, headers=anna).status_code == 404
    assert "KS-BEN" not in phone.get("/api/v1/outlook", headers=anna).text
