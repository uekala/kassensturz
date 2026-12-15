"""Dispokredit am Girokonto – nur erfundene Konten und Zahlen."""
from datetime import date, timedelta

from kassensturz.util import add_months, month_start

from kassensturz import dispo, ledger, loans, mobile_write, services


def giro(db, name="KS-Girokonto", balance=10_000, **extra):
    acc = db.insert("accounts", {"name": name, "kind": "giro", "in_forecast": 1, **extra})
    ledger.set_balance_anchor(db, acc, balance, date.today().isoformat())
    return acc


def plan(db, acc, cents, days):
    today = date.today()
    db.insert("planned_expenses", {"label": "KS-Waschmaschine", "cents": cents, "account_id": acc, "since": today.isoformat(),
                                   "due_date": (today + timedelta(days=days)).isoformat()})


def dispo_alerts(db):
    return [a for a in services.alerts(db, services.build_summary(db)) if a.get("dispo")]


def test_status_counts_used_available_and_interest():
    acc = {"kind": "giro", "balance_now": -50_000, "balance_known": True, "overdraft_cents": 200_000,
           "overdraft_rate_milli": 12_000}
    assert dispo.status(acc) == {"limit_cents": 200_000, "rate_milli": 12_000, "used_cents": 50_000,
                                 "available_cents": 150_000, "over_cents": 0, "interest_month_cents": 500,
                                 "warn": True, "everyday_override_cents": None, "limit_source": "hand"}
    plus = dispo.status({**acc, "balance_now": 30_000})
    assert (plus["used_cents"], plus["available_cents"], plus["interest_month_cents"]) == (0, 230_000, 0)
    no_rate = dispo.status({**acc, "overdraft_cents": None, "overdraft_rate_milli": None})
    assert (no_rate["available_cents"], no_rate["interest_month_cents"]) == (None, None)
    assert dispo.status({"kind": "tagesgeld", "balance_now": -1, "balance_known": True}) is None


def test_limit_and_rate_are_saved_and_checked(client, db):
    made = client.post("/api/accounts", json={"name": "KS-Giro", "kind": "giro", "overdraft_cents": 150_000,
                                              "overdraft_rate_milli": 11_900})
    assert made.status_code == 200, made.text
    aid = made.json()["id"]
    acc = next(a for a in client.get("/api/accounts").json() if a["id"] == aid)
    assert (acc["overdraft_cents"], acc["overdraft_rate_milli"], acc["dispo"]["limit_cents"]) == (150_000, 11_900, 150_000)
    for bad in ({"overdraft_cents": -1}, {"overdraft_cents": 10_000_001}, {"overdraft_cents": 1.5},
                {"overdraft_rate_milli": 30_001}, {"overdraft_rate_milli": True}):
        assert client.patch(f"/api/accounts/{aid}", json=bad).status_code == 400, bad
    tg = client.post("/api/accounts", json={"name": "KS-Tagesgeld", "kind": "tagesgeld"}).json()["id"]
    assert client.patch(f"/api/accounts/{tg}", json={"overdraft_cents": 100}).status_code == 400
    # Wird aus dem Girokonto etwas anderes, gilt der Dispo nicht mehr.
    db.update("accounts", "id", aid, {"overdraft_checked": "2020-01-01"})
    assert client.patch(f"/api/accounts/{aid}", json={"kind": "sonstiges"}).status_code == 200
    row = db.one("SELECT overdraft_cents, overdraft_rate_milli, overdraft_source, overdraft_checked "
                 "FROM accounts WHERE id = ?", (aid,))
    assert (row["overdraft_cents"], row["overdraft_rate_milli"], row["overdraft_source"],
            row["overdraft_checked"]) == (None, None, None, None)


def test_phone_can_set_overdraft_on_giro_only(db):
    acc = giro(db, balance=-20_000)
    item, note = mobile_write.update_account(db, acc, {"overdraft_cents": 100_000, "overdraft_rate_milli": 9_500})
    assert item["overdraft"]["available_cents"] == 80_000 and "Dispo" in note
    item, _ = mobile_write.update_account(db, acc, {"forecast_warn": False})
    assert item["overdraft"]["warn"] is False
    loan = db.insert("accounts", {"name": "KS-Kredit", "kind": "kredit"})
    try:
        mobile_write.update_account(db, loan, {"overdraft_cents": 100_000})
    except mobile_write.MobileWriteError as error:
        assert error.status == 400
    else:
        raise AssertionError("Dispo am Kredit darf nicht gehen")


def test_account_in_minus_warns_with_cost(db):
    giro(db, balance=-50_000, overdraft_cents=200_000, overdraft_rate_milli=12_000)
    (alert,) = dispo_alerts(db)
    assert alert["level"] == "warning" and alert["title"] == "KS-Girokonto ist im Dispo"
    assert "noch 1.500,00 €" in alert["text"] and "12 % Dispozins kostet das etwa 5,00 €" in alert["text"]


def test_without_rate_it_asks_for_it(db):
    giro(db, balance=-50_000)
    (alert,) = dispo_alerts(db)
    assert alert["title"] == "KS-Girokonto ist im Minus"
    assert "Dispo-Rahmen und Dispozins ein" in alert["text"]


def test_beyond_the_limit_is_critical(db):
    giro(db, balance=-250_000, overdraft_cents=200_000)
    (alert,) = dispo_alerts(db)
    assert alert["level"] == "critical" and "über den Dispo hinaus" in alert["title"]


def test_forecast_per_account_even_if_the_total_is_fine(db):
    acc = giro(db, balance=10_000, overdraft_cents=50_000, overdraft_rate_milli=12_000)
    giro(db, name="KS-Zweitkonto", balance=500_000)
    plan(db, acc, 30_000, 5)
    (alert,) = dispo_alerts(db)
    assert alert["level"] == "warning" and alert["title"] == "KS-Girokonto: Überziehung droht"
    assert "am tiefsten am" in alert["text"] and "mit −200,00 €." in alert["text"]
    assert ".." not in alert["text"]
    plan(db, acc, 100_000, 7)
    (alert,) = dispo_alerts(db)
    assert alert["level"] == "critical" and "über den Dispo hinaus" in alert["title"]


def test_no_alert_when_the_account_stays_in_plus(db):
    acc = giro(db, balance=100_000)
    plan(db, acc, 30_000, 5)
    assert dispo_alerts(db) == []


def test_regular_transfer_between_own_accounts_counts_per_account(db):
    today = date.today()
    a = giro(db, name="KS-Alltag", balance=0)
    b = db.insert("accounts", {"name": "KS-Gehalt", "kind": "giro", "in_forecast": 1, "iban": "DE00TEST"})
    db.execute("UPDATE accounts SET iban = 'DE11KSALLTAG' WHERE id = ?", (a,))
    for i in (1, 2, 3):
        day = month_start(add_months(today, -i)) + timedelta(days=1)
        db.insert("transactions", {"account_id": b, "booking_date": day.isoformat(), "amount_cents": -50_000,
                                   "counterparty_iban": "DE11KSALLTAG", "is_transfer": 1, "counterparty": "KS-Alltag"})
    ledger.set_balance_anchor(db, b, 300_000, today.isoformat())
    summary = services.build_summary(db)
    plans = dispo.projections(db, summary["accounts"], summary["forecast"], today)
    gained = plans[a]["series"][-1][1] - 0
    assert gained > 0 and plans[b]["series"][-1][1] - 300_000 == -gained
    assert any(i["name"] == "Übertrag von KS-Gehalt" and i["amount_cents"] == 50_000 for i in plans[a]["items"])


def test_loan_summary_lists_overdrafts(db):
    giro(db, balance=-40_000, overdraft_cents=100_000, overdraft_rate_milli=12_000)
    giro(db, name="KS-Plus", balance=40_000)
    data = loans.summary(db, db)["overdrafts"]
    assert [i["name"] for i in data["items"]] == ["KS-Girokonto"]
    assert (data["used_cents"], data["limit_cents"], data["interest_month_cents"]) == (40_000, 100_000, 400)


def everyday(db, acc, cents_per_month):
    """Alltagsausgaben in den letzten drei vollen Monaten, ohne Vertrag und je Monat anders verteilt."""
    today = date.today()
    for i in (1, 2, 3):
        m = month_start(add_months(today, -i))
        for k in range(4):
            db.insert("transactions", {"account_id": acc, "booking_date": (m + timedelta(days=3 + 6 * k + i)).isoformat(),
                                       "amount_cents": -(cents_per_month // 4), "counterparty": f"KS-Laden {i}{k}"})
    ledger.set_balance_anchor(db, acc, int(db.scalar("SELECT balance_cents FROM accounts WHERE id = ?", (acc,))),
                              today.isoformat())


def test_fixed_payments_alone_warn_without_a_limit(db):
    acc = giro(db, balance=10_000)
    plan(db, acc, 30_000, 5)
    (alert,) = dispo_alerts(db)
    assert alert["level"] == "warning" and "Überziehung droht" in alert["title"]
    assert "Schon die festen Zahlungen" in alert["text"] and "Dispozinsen" not in alert["text"]


def test_everyday_spending_alone_is_only_a_note(db):
    # Ein Verrechnungskonto mit wenig Geld und Käufen ohne festen Rhythmus: rechnerisch knapp, keine Warnung.
    acc = giro(db, name="KS-Verrechnung", balance=23)
    everyday(db, acc, 60_000)
    (alert,) = dispo_alerts(db)
    assert alert["level"] == "info" and alert["title"] == "KS-Verrechnung ist rechnerisch knapp"
    assert "am Tag" in alert["text"] and "abschalten" in alert["text"]


def test_warnings_can_be_switched_off_per_account(client, db):
    acc = giro(db, balance=10_000, overdraft_cents=50_000)
    plan(db, acc, 30_000, 5)
    assert client.patch(f"/api/accounts/{acc}", json={"forecast_warn": 0}).status_code == 200
    assert dispo_alerts(db) == []
    assert client.patch(f"/api/accounts/{acc}", json={"forecast_warn": "ja"}).status_code == 400
    # Ein Minus heute meldet es trotzdem.
    ledger.set_balance_anchor(db, acc, -1_000, date.today().isoformat())
    assert [a["title"] for a in dispo_alerts(db)] == ["KS-Girokonto ist im Dispo"]


def test_savings_kind_leaves_the_forecast(client, db):
    aid = client.post("/api/accounts", json={"name": "KS-Sparen", "kind": "giro"}).json()["id"]
    assert client.patch(f"/api/accounts/{aid}", json={"kind": "sparkonto", "in_forecast": 1}).status_code == 200
    assert db.scalar("SELECT in_forecast FROM accounts WHERE id = ?", (aid,)) == 0
    # Ausdrücklich wieder hinein geht.
    assert client.patch(f"/api/accounts/{aid}", json={"in_forecast": 1}).status_code == 200
    assert db.scalar("SELECT in_forecast FROM accounts WHERE id = ?", (aid,)) == 1


def test_extra_konto_is_savings():
    from kassensturz import openbanking

    assert openbanking._kind_for({"cash_account_type": "CACC", "name": "Extra-Konto"}, "KS-Bank")[0] == "tagesgeld"


def test_forecast_warning_stops_at_the_next_income(db):
    acc = giro(db, balance=10_000, overdraft_cents=50_000)
    # Weit hinter dem Monatsende und der Woche Mindestzeitraum: zählt nicht.
    plan(db, acc, 30_000, 40)
    assert dispo_alerts(db) == []


def test_breakdown_explains_the_forecast(client, db):
    acc = giro(db, balance=10_000, overdraft_cents=50_000)
    plan(db, acc, 30_000, 5)
    everyday(db, acc, 30_000)
    data = client.get(f"/api/accounts/{acc}/forecast").json()
    assert data["ready"] and data["account"]["balance_cents"] == 10_000
    assert data["fixed_out_cents"] == -30_000 and data["income_cents"] == 0
    assert data["daily_rate_cents"] > 0 and data["everyday"]["basis"] == "months"
    assert data["everyday_cents"] == -data["daily_rate_cents"] * len([d for d in data["days"] if d["date"] <= data["until"]])
    assert data["end_cents"] == 10_000 - 30_000 + data["everyday_cents"]
    assert data["first_minus"] and data["low"]["cents"] == data["end_cents"]
    day = next(d for d in data["days"] if d["payments"])
    assert day["payments"][0]["name"] == "KS-Waschmaschine"
    tg = db.insert("accounts", {"name": "KS-Tagesgeld", "kind": "tagesgeld"})
    assert client.get(f"/api/accounts/{tg}/forecast").status_code == 404
    off = giro(db, name="KS-Nebenbei", in_forecast=0)
    assert client.get(f"/api/accounts/{off}/forecast").json()["ready"] is False


def test_saving_and_loan_payments_are_their_own_part(db):
    from kassensturz import analytics

    acc = giro(db, name="KS-Verrechnung", balance=23)
    sparen = db.scalar("SELECT id FROM categories WHERE builtin_key = 'sparen'")
    today = date.today()
    for i in (1, 2, 3):
        m = month_start(add_months(today, -i))
        db.insert("transactions", {"account_id": acc, "booking_date": (m + timedelta(days=4 + i)).isoformat(),
                                   "amount_cents": -30_000 - i * 1_000, "category_id": sparen, "counterparty": f"KS-Broker {i}"})
    everyday(db, acc, 12_000)
    parts = analytics.daily_parts(db, [acc])
    assert parts["saving"] > 0 and parts["everyday"] > 0
    assert parts["total"] == parts["everyday"] + parts["saving"] == analytics.variable_daily_rate(db, [acc])
    fc = services.build_summary(db)["forecast"]
    assert fc["saving_daily_cents"] == parts["saving"] and fc["variable_daily_cents"] == parts["total"]


def test_monthly_amount_by_hand_replaces_the_automatic_rate(client, db):
    from kassensturz import analytics

    acc = giro(db, name="KS-Verrechnung", balance=23)
    other = giro(db, name="KS-Haupt", balance=500_000)
    everyday(db, acc, 60_000)
    everyday(db, other, 30_000)
    before = analytics.variable_daily_rate(db, [acc, other])
    assert client.patch(f"/api/accounts/{acc}", json={"everyday_override_cents": 0}).status_code == 200
    assert analytics.daily_parts(db, [acc]) == {"everyday": 0, "saving": 0, "total": 0, "override_cents": 0}
    assert analytics.variable_daily_rate(db, [acc, other]) == analytics.variable_daily_rate(db, [other]) < before
    # Ohne Alltag reicht das Geld: kein Hinweis mehr.
    assert dispo_alerts(db) == []
    data = client.get(f"/api/accounts/{acc}/forecast").json()
    assert (data["override_cents"], data["daily_rate_cents"]) == (0, 0)
    assert client.patch(f"/api/accounts/{acc}", json={"everyday_override_cents": 36_500}).status_code == 200
    assert analytics.daily_parts(db, [acc])["everyday"] == 1_200
    assert client.patch(f"/api/accounts/{acc}", json={"everyday_override_cents": -1}).status_code == 400
    assert client.patch(f"/api/accounts/{acc}", json={"everyday_override_cents": None}).status_code == 200
    assert analytics.daily_parts(db, [acc])["override_cents"] is None


def test_account_topped_up_by_hand_has_no_everyday_rate(client, db):
    """Ein Konto, das nur ab und zu von Hand Geld bekommt, läuft nicht rechnerisch ins Minus."""
    acc = giro(db, name="KS-Auffüllkonto", balance=0)
    everyday(db, acc, 60_000)
    today = date.today()
    for back, day, cents in ((1, 4, 25_000), (3, 19, 40_000)):
        m = month_start(add_months(today, -back))
        db.insert("transactions", {"account_id": acc, "booking_date": (m + timedelta(days=day)).isoformat(),
                                   "amount_cents": cents, "counterparty": "KS-Hauptkonto", "is_transfer": 1})
    ledger.set_balance_anchor(db, acc, 0, today.isoformat())

    assert dispo_alerts(db) == []
    body = client.get(f"/api/accounts/{acc}/forecast").json()
    assert body["topup"] is True and body["daily_rate_cents"] == 0 and body["everyday_cents"] == 0
    assert body["everyday"]["month_cents"] > 0 and body["everyday"]["explain"]

    # Ein eigener Betrag beim Konto geht vor.
    client.patch(f"/api/accounts/{acc}", json={"everyday_override_cents": 30_000})
    body = client.get(f"/api/accounts/{acc}/forecast").json()
    assert body["topup"] is False and body["daily_rate_cents"] == round(30_000 * 12 / 365)


def test_account_with_income_is_not_topped_up_by_hand(db):
    acc = giro(db, name="KS-Gehaltskonto", balance=0)
    db.insert("transactions", {"account_id": acc, "booking_date": (date.today() - timedelta(days=20)).isoformat(),
                               "amount_cents": 250_000, "counterparty": "KS-Arbeitgeber"})
    db.insert("transactions", {"account_id": acc, "booking_date": (date.today() - timedelta(days=10)).isoformat(),
                               "amount_cents": 10_000, "counterparty": "KS-Hauptkonto", "is_transfer": 1})
    assert dispo.topped_up_by_hand(db, acc, [], date.today()) is False


def test_own_everyday_amount_replaces_the_automatic_rate_everywhere(client, db):
    from kassensturz import analytics

    acc = giro(db, name="KS-Haupt", balance=500_000)
    everyday(db, acc, 250_000)
    auto = analytics.daily_parts(db, [acc])["total"]
    assert auto > 0
    data = client.post("/api/forecast/everyday/fixed", json={"cents": 100_000}).json()
    assert data["fixed_cents"] == 100_000 and data["month_cents"] == 100_000
    assert data["auto_month_cents"] > 100_000 and "festgelegt" in data["explain"]
    assert analytics.daily_parts(db, [acc])["total"] == analytics._to_daily(100_000) < auto
    assert services.build_summary(db)["forecast"]["variable_daily_cents"] == analytics._to_daily(100_000)
    assert client.post("/api/forecast/everyday/fixed", json={"cents": -5}).status_code == 400
    assert client.post("/api/forecast/everyday/fixed", json={"cents": "viel"}).status_code == 400
    off = client.post("/api/forecast/everyday/fixed", json={"cents": 0}).json()
    assert off["month_cents"] == 0 and "Alltag ist aus" in off["explain"] and analytics.daily_parts(db, [acc])["total"] == 0
    back = client.post("/api/forecast/everyday/fixed", json={"cents": None}).json()
    assert back["fixed_cents"] is None and analytics.daily_parts(db, [acc])["total"] == auto


def test_limit_source_and_hand_beats_the_bank(client, db):
    """Quelle bank, hand oder leer. Gleicher Rahmen ändert die Quelle nicht. Die Bank überschreibt hand nicht."""
    assert dispo.source({}) is None
    assert dispo.source({"overdraft_cents": 10}) == "hand"
    assert dispo.source({"overdraft_source": "bank", "overdraft_cents": 10}) == "bank"
    assert dispo.source({"overdraft_source": "hand"}) == "hand"
    bank = {"kind": "giro", "balance_now": 0, "balance_known": True,
            "overdraft_cents": 10, "overdraft_source": "bank"}
    assert dispo.status(bank)["limit_source"] == "bank"

    made = client.post("/api/accounts", json={"name": "KS-Quelle", "kind": "giro", "overdraft_cents": 80_000})
    assert made.status_code == 200, made.text
    aid = made.json()["id"]
    assert db.scalar("SELECT overdraft_source FROM accounts WHERE id = ?", (aid,)) == "hand"
    # Das Formular schickt den Rahmen bei jedem Speichern mit. Eine mitgeschickte Quelle zählt nicht.
    same = client.patch(f"/api/accounts/{aid}", json={"overdraft_cents": 80_000, "overdraft_source": "bank"})
    assert same.status_code == 200
    assert db.scalar("SELECT overdraft_source FROM accounts WHERE id = ?", (aid,)) == "hand"
    db.update("accounts", "id", aid, {"overdraft_checked": "2020-01-01"})
    assert client.patch(f"/api/accounts/{aid}", json={"overdraft_cents": 0}).status_code == 200
    row = db.one("SELECT overdraft_cents, overdraft_source, overdraft_checked FROM accounts WHERE id = ?", (aid,))
    assert (row["overdraft_cents"], row["overdraft_source"], row["overdraft_checked"]) == (None, None, None)

    assert dispo.from_bank(db, aid, 50_000) is True
    assert dispo.from_bank(db, aid, 50_000) is False
    assert db.scalar("SELECT overdraft_source FROM accounts WHERE id = ?", (aid,)) == "bank"
    assert client.patch(f"/api/accounts/{aid}", json={"overdraft_cents": 50_000}).status_code == 200
    assert db.scalar("SELECT overdraft_source FROM accounts WHERE id = ?", (aid,)) == "bank"
    assert dispo.from_bank(db, aid, 0) is True
    cleared = db.one("SELECT overdraft_cents, overdraft_source FROM accounts WHERE id = ?", (aid,))
    assert (cleared["overdraft_cents"], cleared["overdraft_source"]) == (None, None)

    db.update("accounts", "id", aid, {"overdraft_cents": 40_000, "overdraft_source": None})
    assert dispo.from_bank(db, aid, 90_000) is False
    assert dispo.from_bank(db, aid, 0) is False
    assert db.scalar("SELECT overdraft_cents FROM accounts WHERE id = ?", (aid,)) == 40_000

    tg = db.insert("accounts", {"name": "KS-TG-Dispo", "kind": "tagesgeld"})
    assert dispo.from_bank(db, tg, 10_000) is False
    assert db.scalar("SELECT overdraft_cents FROM accounts WHERE id = ?", (tg,)) is None
    assert dispo.from_bank(db, aid, None) is False
    assert dispo.from_bank(db, aid, -1) is False
    assert dispo.from_bank(db, aid, dispo.MAX_LIMIT_CENTS + 1) is False
    assert dispo.from_bank(db, aid, True) is False
    assert db.scalar("SELECT overdraft_cents FROM accounts WHERE id = ?", (aid,)) == 40_000


def test_phone_sets_hand_and_cannot_send_the_source(db):
    acc = giro(db)
    item, _note = mobile_write.update_account(db, acc, {"overdraft_cents": 20_000})
    assert item["overdraft"]["limit_source"] == "hand"
    mobile_write.update_account(db, acc, {"overdraft_cents": 20_000})
    assert db.scalar("SELECT overdraft_source FROM accounts WHERE id = ?", (acc,)) == "hand"
    try:
        mobile_write.update_account(db, acc, {"overdraft_source": "bank"})
    except mobile_write.MobileWriteError as error:
        assert error.status == 400
    else:
        raise AssertionError("Die Quelle darf das Handy nicht setzen")
    mobile_write.update_account(db, acc, {"overdraft_cents": None})
    row = db.one("SELECT overdraft_cents, overdraft_source FROM accounts WHERE id = ?", (acc,))
    assert (row["overdraft_cents"], row["overdraft_source"]) == (None, None)


def test_hisal_keeps_the_credit_line_and_ignores_other_currencies():
    """HISAL hängt die Kreditlinie an den Saldo. Ohne das Feld und bei anderer Währung passiert nichts."""
    from decimal import Decimal
    from types import SimpleNamespace

    from fints.client import FinTS3Client

    from kassensturz import fints_sync

    original = FinTS3Client._get_balance
    try:
        fints_sync._patch_credit_line()

        class _Booked:
            def __init__(self, balance):
                self.balance = balance

            def as_mt940_Balance(self):
                return self.balance

        class _Response:
            def __init__(self, segment):
                self.segment = segment

            def response_segments(self, command_seg, kind):
                assert kind == "HISAL"
                return [self.segment] if self.segment is not None else []

        credit = SimpleNamespace(amount=Decimal("1500.00"), currency="EUR")
        balance = SimpleNamespace()
        got = FinTS3Client._get_balance(None, "cmd", _Response(SimpleNamespace(
            balance_booked=_Booked(balance), line_of_credit=credit)))
        assert got.line_of_credit is credit
        assert fints_sync._line_of_credit_cents(got) == 150_000
        assert FinTS3Client._get_balance.__name__ == "_get_balance"

        bare = FinTS3Client._get_balance(None, "cmd", _Response(SimpleNamespace(
            balance_booked=_Booked(SimpleNamespace()))))
        assert fints_sync._line_of_credit_cents(bare) is None
        usd = SimpleNamespace(line_of_credit=SimpleNamespace(amount=Decimal("9.00"), currency="USD"))
        assert fints_sync._line_of_credit_cents(usd) is None
        zero = SimpleNamespace(line_of_credit=SimpleNamespace(amount=Decimal("0"), currency="EUR"))
        assert fints_sync._line_of_credit_cents(zero) == 0
        missing = FinTS3Client._get_balance(None, "cmd", _Response(None))
        assert missing is None
    finally:
        FinTS3Client._get_balance = original
