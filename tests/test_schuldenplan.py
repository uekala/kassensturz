"""Schulden gemeinsam planen – nur erfundene Daten."""
from datetime import date

import pytest
from kassensturz.util import add_months
from test_household import home, pair  # noqa: F401
from test_mobile_write import https_client

from kassensturz import loans, schuldenplan

TODAY = date.today()


def _loan(db, name, rest, rate, payment, **extra):
    acc = db.insert("accounts", {"name": name, "kind": "kredit", "loan_rate_milli": rate, "loan_payment_cents": payment, **extra})
    db.insert("valuations", {"account_id": acc, "on_date": TODAY.isoformat(), "value_cents": -rest})
    return acc


def _account(db, name, kind, cents, **extra):
    return db.insert("accounts", {"name": name, "kind": kind, "balance_cents": cents, "balance_date": TODAY.isoformat(), **extra})


def _save(db, **values):
    schuldenplan.save(db, db, {"extra_cents": 0, "once_cents": 0, "strategy": "rate", "items": {}, **values})
    return schuldenplan.overview(db, db)


def test_without_extra_money_it_matches_the_loan_plan(db):
    _loan(db, "Kredit A", 500_000, 5_000, 20_000)
    base = schuldenplan.overview(db, db)["base"]
    loan = loans.summary(db, db)["items"][0]
    assert (base["months"], base["end_date"], base["interest_cents"]) == (loan["months"], loan["end_date"], loan["interest_cents"])


def test_a_balloon_loan_ends_on_its_day(db):
    _loan(db, "Ballon", 1_000_000, 4_000, 10_000, loan_balloon_cents=800_000, matures_on=add_months(TODAY, 24).isoformat())
    base = schuldenplan.overview(db, db)["base"]
    loan = loans.summary(db, db)["items"][0]
    assert (base["months"], base["end_date"], base["interest_cents"]) == (loan["months"], loan["end_date"], loan["interest_cents"])


def test_freed_rates_and_extra_money_go_to_the_next_debt(db):
    big = _loan(db, "Teuer und groß", 1_000_000, 9_000, 20_000)
    small = _loan(db, "Billig und klein", 100_000, 1_000, 10_000)
    o = _save(db, extra_cents=10_000)
    rate, tiny = o["plans"]["rate"], o["plans"]["small"]
    assert rate["order"] == [f"loan:{big}", f"loan:{small}"] and tiny["order"] == [f"loan:{small}", f"loan:{big}"]
    assert rate["interest_saved_cents"] >= tiny["interest_saved_cents"] > 0 and rate["months_saved"] > 0
    assert tiny["steps"][0]["name"] == "Billig und klein" and tiny["steps"][0]["months"] < rate["steps"][0]["months"]
    # Auch ohne Zusatzbetrag ist man früher fertig, weil die Rate des kleinen Kredits weiterfließt.
    assert _save(db)["plans"]["rate"]["months_saved"] > 0


def test_one_time_payment_can_clear_a_debt_today(db):
    _loan(db, "Kredit A", 50_000, 5_000, 5_000)
    plan = _save(db, once_cents=60_000)["plans"]["rate"]
    assert (plan["done"], plan["months"], plan["interest_cents"], plan["end_date"]) == (True, 0, 0, TODAY.isoformat())


def test_an_overdraft_needs_a_payment(db):
    acc = _account(db, "Testgiro", "giro", -100_000, overdraft_cents=200_000, overdraft_rate_milli=12_000)
    _account(db, "Testtagesgeld", "tagesgeld", 300_000)
    o = schuldenplan.overview(db, db)
    assert o["base"]["done"] is False and o["base"]["open"] == ["Testgiro"] and o["interest_month_cents"] == 1_000
    assert o["savings_cents"] == 300_000 and o["highest_rate_milli"] == 12_000
    plan = _save(db, extra_cents=50_000)["plans"]["rate"]
    assert plan["months"] == 3 and plan["interest_saved_cents"] is None
    o = _save(db, items={f"overdraft:{acc}": {"extra": True, "payment_cents": 50_000}})
    assert o["base"]["months"] == 3 and o["payment_cents"] == 50_000


def test_a_card_counts_only_with_a_rate(db):
    acc = _account(db, "Testkarte", "kreditkarte", -80_000)
    o = schuldenplan.overview(db, db)
    assert o["rest_cents"] == 0 and o["items"][0]["paid_in_full"] and not o["items"][0]["planned"]
    o = _save(db, items={f"card:{acc}": {"rate_milli": 20_000, "payment_cents": 10_000, "extra": True}})
    assert o["rest_cents"] == 80_000 and o["base"]["months"] == 9
    # Ist die Karte ausgeglichen, bleiben ihre Angaben erhalten.
    db.update("accounts", "id", acc, {"balance_cents": 0})
    _save(db, extra_cents=1)
    assert schuldenplan.settings(db, db)["items"][f"card:{acc}"]["rate_milli"] == 20_000


def test_paypal_runs_along_and_is_never_paid_early(db):
    pp = _account(db, "PayPal", "paypal", 0)
    db.insert("paypal_credits", {"account_id": pp, "payee": "Testshop", "bought_on": TODAY.isoformat(), "amount_cents": 30_000,
                                 "months": 3, "rate_cents": 10_000})
    _loan(db, "Kredit A", 500_000, 5_000, 20_000)
    o = _save(db, once_cents=20_000)
    item = next(d for d in o["items"] if d["kind"] == "paypal")
    assert item["rest_cents"] == 30_000 and item["id"] not in o["plans"]["rate"]["order"]
    assert next(s["months"] for s in o["plans"]["rate"]["steps"] if s["id"] == item["id"]) == 3


def test_a_loan_can_be_left_out_of_extra_payments(db):
    acc = _loan(db, "Baukredit", 500_000, 5_000, 20_000)
    o = _save(db, extra_cents=10_000, items={f"loan:{acc}": {"extra": False}})
    assert o["plans"]["rate"]["order"] == [] and o["plans"]["rate"]["months_saved"] == 0


def test_missing_terms_and_rates_below_the_interest(db):
    db.insert("accounts", {"name": "Ohne Angaben", "kind": "kredit"})
    _loan(db, "Wächst", 1_000_000, 12_000, 5_000)
    o = schuldenplan.overview(db, db)
    assert [d["planned"] for d in o["items"]] == [False, True] and o["base"]["done"] is False


@pytest.mark.parametrize("bad", [
    {"extra_cents": -1}, {"extra_cents": 1.5}, {"extra_cents": True}, {"once_cents": 10**12}, {"strategy": "egal"}, {"items": []},
    {"items": {"loan:1": {"extra": 1}}}, {"items": {"loan:1": {"rate_milli": 1}}}, {"mehr": 1},
])
def test_bad_values_are_refused(client, db, bad):
    assert _loan(db, "Kredit A", 1_000, 0, 100) == 1
    body = {"extra_cents": 0, "once_cents": 0, "strategy": "rate", "items": {}, **bad}
    assert client.put("/api/debt-plan", json=body).status_code == 400


def test_each_person_has_an_own_plan(client, db, home):  # noqa: F811
    phone = https_client()
    anna, ben = pair(phone, home["anna"]), pair(phone, home["ben"])
    body = {"extra_cents": 5_000, "once_cents": 0, "strategy": "small", "items": {}}
    assert phone.put("/api/v1/debt-plan", json=body, headers=anna).json()["extra_cents"] == 5_000
    assert phone.get("/api/v1/debt-plan", headers=ben).json()["extra_cents"] == 0
    assert client.get("/api/debt-plan").json()["strategy"] == "rate"
    assert phone.put("/api/v1/debt-plan", json={**body, "items": {"loan:999": {"extra": True}}}, headers=anna).status_code == 404
