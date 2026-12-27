"""PayPal „Später bezahlen“: Käufe merken, Raten zuordnen, Prognose. Nur erfundene Daten."""
from datetime import date, timedelta

import pytest
from kassensturz.util import add_months
from test_household import home, pair  # noqa: F401
from test_mobile_write import https_client, paired_headers, reset_mobile_guards
from test_paypal_bericht import HEAD, REPORT, line

from kassensturz import analytics, calendar_feed, importers, ledger, paypal_credit

EUROPE = "PayPal (Europe) S.à r.l. et Cie, SCA"
TODAY = date(2026, 12, 23)


def _paypal(db, **extra):
    return db.insert("accounts", {"name": "Erfundenes PayPal", "kind": "paypal", "settlement_pattern": "paypal",
                                  "in_forecast": 1, **extra})


def _buy(db, acc, payee, on, cents, refunded=0, code=None):
    code = code or f"K-{payee}-{on}"
    paypal_credit.record(db, acc, {
        "purchases": [{"code": code, "bought_on": on, "payee": payee, "amount_cents": cents}],
        "refunds": [{"purchase": code, "code": f"R-{code}", "cents": refunded}] if refunded else []})


def _pay(db, acc, *payments, payee=EUROPE):
    for on, cents in payments:
        db.insert("transactions", {"account_id": acc, "booking_date": on, "amount_cents": -cents, "counterparty": payee,
                                   "purpose": "Allgemeine Zahlung", "is_transfer": 1, "source": "datei"})


def _find(db, payee, today=TODAY):
    data = paypal_credit.overview(db, today)
    [item] = [i for key in ("open", "unclear", "done") for i in data[key] if i["payee"] == payee]
    return item


def test_the_report_remembers_purchases_and_refunds_once(db):
    acc = _paypal(db, eb_uid="erfunden")
    report = "\n".join([
        REPORT.decode("utf-8-sig"),
        line("08.07.2026", "Allgemeine Zahlung per Käuferkredit", -8800, code="K3", rel="K1"),
        line("09.07.2026", "Allgemeine Zahlung per Käuferkredit", -100, code="K9", rel="unbekannt"),
    ]).encode("utf-8-sig")
    found = importers.analyze(report, "Download.CSV")["paypal_credits"]
    assert found["purchases"] == [{"code": "K1", "bought_on": "2026-07-06", "amount_cents": 38800, "payee": "Erfundenes Möbelhaus"}]
    assert paypal_credit.record(db, acc, found) == 1
    assert paypal_credit.record(db, acc, found) == 0
    row = _find(db, "Erfundenes Möbelhaus")
    assert (row["amount_cents"], row["refunded_cents"]) == (38800, 8800)
    assert "paypal_credits" not in importers.analyze(HEAD.encode() + b"\n" + line("06.07.2026", "Handyzahlung", -5, "X").encode(), "a.csv")


def test_the_web_import_fills_the_overview(client, db):
    acc = _paypal(db, eb_uid="erfunden")
    token = client.post("/api/import/analyze", files={"file": ("Download.CSV", REPORT, "text/csv")}).json()["token"]
    assert client.post("/api/import/commit", json={"token": token, "account_id": acc}).status_code == 200
    data = client.get("/api/paypal-credit").json()
    assert [i["payee"] for i in data["open"] + data["unclear"] + data["done"]] == ["Erfundenes Möbelhaus"]


def test_a_single_payment_settles_a_purchase_even_with_a_fee(db):
    acc = _paypal(db)
    _buy(db, acc, "Genau", "2026-09-01", 10000)
    _buy(db, acc, "Gebühr", "2026-09-10", 40000)
    _buy(db, acc, "Teilweise zurück", "2026-11-16", 50000, refunded=35000)
    _pay(db, acc, ("2026-10-01", 10000), ("2026-10-08", 40400), ("2026-12-02", 15500))
    assert {i["status"] for i in (_find(db, p) for p in ("Genau", "Gebühr", "Teilweise zurück"))} == {"done"}
    assert _find(db, "Gebühr")["paid_cents"] == 40400


def test_monthly_instalments_are_recognised_with_what_is_left(db):
    acc = _paypal(db)
    _buy(db, acc, "Drucker", "2026-06-18", 84000)
    # Eine Rate mit Mahngebühr, eine zurückgebucht und neu eingezogen
    _pay(db, acc, ("2026-07-18", 7420), ("2026-08-18", 7420), ("2026-08-28", 7420), ("2026-09-18", 7700),
         ("2026-10-18", 7420), ("2026-11-18", 7420))
    db.insert("transactions", {"account_id": acc, "booking_date": "2026-08-27", "amount_cents": 7420, "counterparty": EUROPE,
                               "purpose": "Rückbuchung", "source": "datei"})
    item = _find(db, "Drucker")
    assert (item["status"], item["months"], item["rate_cents"], item["paid_count"]) == ("open", 12, 7420, 5)
    assert (item["open_count"], item["open_cents"]) == (7, 7 * 7420)
    assert item["due"][0] == {"date": "2026-12-18", "cents": 7420} and item["due"][-1]["date"] == "2027-06-18"


def test_the_rest_paid_at_once_ends_the_plan(db):
    acc = _paypal(db)
    _buy(db, acc, "Küchengerät", "2026-04-05", 24000)
    _pay(db, acc, *((f"2026-0{m}-05", 2000) for m in range(5, 10)), ("2026-10-02", 14000), ("2026-12-01", 999))
    item = _find(db, "Küchengerät")
    assert (item["status"], item["paid_cents"], item["open_cents"]) == ("done", 24000, 0)


def test_of_two_equal_purchases_the_instalments_belong_to_the_one_that_was_kept(db):
    acc = _paypal(db)
    _buy(db, acc, "Drucker", "2026-06-17", 84000, refunded=84000, code="A")
    _buy(db, acc, "Drucker", "2026-06-18", 84000, code="B")
    _pay(db, acc, *((f"2026-{m:02d}-18", 7420) for m in range(7, 12)))
    data = paypal_credit.overview(db, TODAY)
    assert [(i["bought_on"], i["months"]) for i in data["open"]] == [("2026-06-18", 12)]
    assert [i["paid_count"] for i in data["done"]] == [0]


def test_new_purchases_are_due_after_30_days_and_old_ones_without_payment_are_unclear(db):
    acc = _paypal(db)
    _buy(db, acc, "Neu", "2026-12-05", 12000)
    _buy(db, acc, "Alt", "2026-10-16", 37000)
    data = paypal_credit.overview(db, TODAY)
    assert data["open"][0]["due"] == [{"date": "2027-01-04", "cents": 12000}]
    assert [i["payee"] for i in data["unclear"]] == ["Alt"]
    assert (data["open_cents"], data["next"]) == (12000, {"date": "2027-01-04", "cents": 12000})
    assert [u["amount_cents"] for u in paypal_credit.upcoming(db, [acc], date(2026, 12, 24), date(2027, 2, 1), TODAY)] == [-12000]


def test_a_series_without_a_known_purchase_goes_on_until_a_payment_is_missing(db):
    acc = _paypal(db)
    _pay(db, acc, *((f"2026-{m:02d}-06", 15000) for m in range(8, 13)), *((f"2026-{m:02d}-28", 5000) for m in range(6, 11)))
    # Die zweite Reihe blieb im November aus. Dass das so ist, zeigt erst eine spätere Buchung.
    _pay(db, acc, ("2026-12-20", 777))
    data = paypal_credit.overview(db, TODAY)
    assert [(s["rate_cents"], s["next_on"], s["count"]) for s in data["loose"]] == [(15000, "2027-01-06", 5)]


def _series(db, acc, giro=None):
    """Ein Kauf auf Raten mit vier gezahlten Raten, bezogen auf heute."""
    today = date.today()
    bought = add_months(today, -5) + timedelta(days=15)
    _buy(db, acc, "Drucker", bought.isoformat(), 60000)
    days = [add_months(bought, k).isoformat() for k in range(1, 5)]
    _pay(db, acc, *((d, 10000) for d in days))
    for d in days if giro else ():
        db.insert("transactions", {"account_id": giro, "booking_date": d, "amount_cents": -10000, "counterparty": EUROPE,
                                   "purpose": "Lastschrift", "is_transfer": 1, "rule_ref": f"settlement:{acc}", "source": "fints"})
    return add_months(bought, 5).isoformat()


@pytest.mark.parametrize("paypal_in_forecast", [1, 0])
def test_the_forecast_counts_each_instalment_once_on_the_bank_account(db, paypal_in_forecast):
    giro = db.insert("accounts", {"name": "Giro", "kind": "giro", "in_forecast": 1, "balance_cents": 100000,
                                  "balance_date": date.today().isoformat()})
    acc = _paypal(db, in_forecast=paypal_in_forecast, balance_cents=0, balance_date=date.today().isoformat())
    due = _series(db, acc, giro)
    upcoming = [u for u in analytics.forecast(db)["upcoming"] if u["amount_cents"] == -10000]
    assert [u["date"] for u in upcoming if u["date"][:7] == due[:7]] == [due]
    assert {u["account_id"] for u in upcoming} == {giro}
    from kassensturz import dispo
    accounts = ledger.accounts_with_balance(db)
    items = dispo.projections(db, accounts, analytics.forecast(db))[giro]["items"]
    assert len([i for i in items if i["amount_cents"] == -10000 and i["date"][:7] == due[:7]]) == 1
    assert any("PayPal-Rate Drucker" in e["summary"] for e in calendar_feed.events(db))


def test_plan_and_done_can_be_set_by_hand(client, db):
    acc = _paypal(db)
    today = date.today()
    body = {"account_id": acc, "payee": " Erfundener  Shop ", "bought_on": (today - timedelta(days=3)).isoformat(),
            "amount_cents": 60000, "months": 6, "rate_cents": 10200}
    data = client.post("/api/paypal-credit", json=body).json()
    [item] = data["open"]
    assert (item["payee"], item["open_cents"], item["planned"], item["manual"]) == ("Erfundener Shop", 61200, True, True)
    url = f"/api/paypal-credit/{item['id']}"
    assert client.patch(url, json={"months": None, "rate_cents": None}).json()["open"][0]["open_cents"] == 60000
    assert client.patch(url, json={"closed": True}).json()["open"] == []
    assert len(client.patch(url, json={"closed": False}).json()["open"]) == 1
    for bad in ({}, {"months": 3}, {"months": 0, "rate_cents": 5}, {"months": 3, "rate_cents": None}, {"closed": 1}, {"payee": ""}):
        assert client.patch(url, json=bad).status_code == 400, bad
    for change in ({"account_id": 999}, {"payee": ""}, {"bought_on": "2999-01-01"}, {"amount_cents": 0}, {"amount_cents": True}):
        assert client.post("/api/paypal-credit", json={**body, **change}).status_code in (400, 404), change
    assert client.delete(url).json()["open"] == [] and client.delete(url).status_code == 404
    _buy(db, acc, "Aus dem Bericht", today.isoformat(), 5000)
    known = client.get("/api/paypal-credit").json()["open"][0]["id"]
    assert client.delete(f"/api/paypal-credit/{known}").status_code == 409


def test_a_purchase_entered_by_hand_can_be_corrected(client, db):
    """Mit falschem Kaufdatum stehen die gezahlten Raten daneben und zählen doppelt; mit dem richtigen gehören sie dazu."""
    acc = _paypal(db)
    today = date.today()
    bought = add_months(today, -4) - timedelta(days=5)
    _pay(db, acc, *((add_months(bought, k).isoformat(), 5000) for k in range(1, 5)))
    data = client.post("/api/paypal-credit", json={"account_id": acc, "payee": "Shop", "bought_on": today.isoformat(),
                                                   "amount_cents": 30000, "months": 12, "rate_cents": 5000}).json()
    assert (data["monthly_cents"], len(data["loose"]), data["open"][0]["editable"]) == (10000, 1, True)
    url = f"/api/paypal-credit/{data['open'][0]['id']}"
    data = client.patch(url, json={"bought_on": bought.isoformat(), "amount_cents": 57000, "payee": " Neuer  Shop "}).json()
    [item] = data["open"]
    assert (item["payee"], item["paid_count"], item["open_cents"], item["extra_cents"]) == ("Neuer Shop", 4, 40000, 3000)
    assert (data["monthly_cents"], data["loose"]) == (5000, [])
    for bad in ({"bought_on": "2999-01-01"}, {"bought_on": None}, {"amount_cents": 0}, {"payee": " "}, {"account_id": 1}):
        assert client.patch(url, json=bad).status_code == 400, bad
    _buy(db, acc, "Aus dem Bericht", today.isoformat(), 7000)
    data = client.get("/api/paypal-credit").json()
    [known] = [i for i in data["open"] if not i["editable"]]
    for change in ({"payee": "X"}, {"bought_on": today.isoformat()}, {"amount_cents": 5}):
        assert client.patch(f"/api/paypal-credit/{known['id']}", json=change).status_code == 409


def test_interest_is_shown_only_while_it_is_certain(db):
    acc = _paypal(db)
    plan = {"account_id": acc, "bought_on": "2026-12-01", "months": 6, "rate_cents": 10200}
    paypal_credit.create(db, db, {**plan, "payee": "Mit Zinsen", "amount_cents": 60000}, TODAY)
    paypal_credit.create(db, db, {**plan, "payee": "Summe eingetragen", "amount_cents": 61500}, TODAY)
    _buy(db, acc, "Teilweise zurück", "2026-12-02", 50000, refunded=10000)
    db.execute("UPDATE paypal_credits SET months = 6, rate_cents = 9000 WHERE payee = 'Teilweise zurück'")
    _buy(db, acc, "Ganz zurück", "2026-12-02", 50000, refunded=50000)
    db.execute("UPDATE paypal_credits SET months = 6, rate_cents = 9000 WHERE payee = 'Ganz zurück'")
    _buy(db, acc, "Ohne Raten", "2026-12-03", 5000)
    paypal_credit.create(db, db, {**plan, "payee": "Abgehakt", "amount_cents": 60000}, TODAY)
    db.execute("UPDATE paypal_credits SET closed_on = '2026-12-20' WHERE payee = 'Abgehakt'")
    paypal_credit.create(db, db, {**plan, "payee": "Zu Ende gezahlt", "bought_on": "2026-08-15", "amount_cents": 9000,
                                  "months": 3, "rate_cents": 3100}, TODAY)
    _pay(db, acc, ("2026-09-15", 3100), ("2026-10-15", 3100), ("2026-11-15", 3100))
    assert _find(db, "Zu Ende gezahlt")["status"] == "done"
    assert [_find(db, p)["extra_cents"] for p in ("Mit Zinsen", "Zu Ende gezahlt", "Teilweise zurück", "Summe eingetragen",
                                                      "Ganz zurück", "Abgehakt", "Ohne Raten")] == [1200, 300, 4000, 0, 0, 0, 0]


def test_the_report_takes_over_a_purchase_entered_by_hand(db):
    acc = _paypal(db)
    paypal_credit.create(db, db, {"account_id": acc, "payee": "Shop", "bought_on": "2026-12-04", "amount_cents": 60000,
                                  "months": 6, "rate_cents": 10200}, TODAY)
    _buy(db, acc, "Erfundener Shop GmbH", "2026-12-05", 60000)
    [item] = paypal_credit.overview(db, TODAY)["open"]
    assert (item["payee"], item["bought_on"], item["months"], item["manual"]) == ("Erfundener Shop GmbH", "2026-12-05", 6, False)


def test_a_deleted_account_takes_its_purchases_along(db):
    acc = _paypal(db)
    _buy(db, acc, "Weg", "2026-12-05", 100)
    ledger.delete_account(db, acc)
    assert db.scalar("SELECT COUNT(*) FROM paypal_credits") == 0


def test_the_app_sees_and_changes_only_visible_accounts(home, monkeypatch):  # noqa: F811
    db = home["db"]
    hidden = _paypal(db, owner_person_id=home["ben"])
    _buy(db, hidden, "KS-BEN Shop", date.today().isoformat(), 5000)
    credit = db.scalar("SELECT id FROM paypal_credits")
    with https_client() as client:
        assert client.get("/api/v1/paypal-credit").status_code == 401
        anna, ben = pair(client, home["anna"]), pair(client, home["ben"])
        seen = client.get("/api/v1/paypal-credit", headers=anna)
        assert seen.status_code == 200 and "KS-BEN" not in seen.text and seen.json()["accounts"] == []
        url = f"/api/v1/paypal-credit/{credit}"
        assert client.patch(url, json={"closed": True}, headers=anna).status_code == 404
        assert client.delete(url, headers=anna).status_code == 404
        body = {"account_id": hidden, "payee": "X", "bought_on": date.today().isoformat(), "amount_cents": 5}
        assert client.post("/api/v1/paypal-credit", json=body, headers=anna).status_code == 404
        assert client.patch(url, json={"closed": True}, headers=ben).json()["done"][0]["payee"] == "KS-BEN Shop"


def test_the_app_can_add_a_purchase(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    acc = _paypal(db)
    with https_client() as client:
        headers = paired_headers(client)
        body = {"account_id": acc, "payee": "Shop", "bought_on": date.today().isoformat(), "amount_cents": 500}
        assert client.post("/api/v1/paypal-credit", json=body, headers=headers).json()["open_cents"] == 500
