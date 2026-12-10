"""Alltagsrate ohne große Einzelausgaben, Überträge aus der Prognose heraus, Kreditkarte in Raten – nur erfundene Daten."""
import calendar
from datetime import date, timedelta

import pytest
from kassensturz.util import add_months, month_start

from kassensturz import analytics, categorize, ha, ledger, services

TODAY = date.today()
THIS = month_start(TODAY)


def in_month(back: int, day_of_month: int) -> str:
    """Ein Tag im Monat ``back`` Monate vor diesem."""
    first = add_months(THIS, -back)
    return date(first.year, first.month, day_of_month).isoformat()


def book(db, acc, on, cents, who, **extra):
    ledger.import_rows(db, acc, [{"booking_date": on, "amount_cents": cents, "counterparty": who,
                                  "purpose": f"Beleg {on} {cents}", **extra}], "csv")
    return db.scalar("SELECT MAX(id) FROM transactions")


@pytest.fixture()
def giro(db):
    acc = db.insert("accounts", {"name": "KS-Girokonto", "kind": "giro", "iban": "DE02120300000000202051", "in_forecast": 1})
    ledger.set_balance_anchor(db, acc, 300000, TODAY.isoformat())
    return acc


def groceries(db, giro, months=(1, 2, 3, 4), cents=-3000):
    """Jeden Monat zehn Einkäufe: 300 € Alltag."""
    for back in months:
        for d in range(2, 22, 2):
            book(db, giro, in_month(back, d), cents, "Erfundener Supermarkt")


def test_large_single_expenses_do_not_raise_the_everyday_rate(db, giro):
    groceries(db, giro)
    usual = analytics.variable_daily_rate(db, [giro])
    assert 900 <= usual <= 1100                                    # rund 300 € im Monat
    kitchen = book(db, giro, in_month(1, 14), -280000, "Erfundenes Möbelhaus")
    car = book(db, giro, in_month(3, 9), -450000, "Erfundenes Autohaus")
    assert analytics.variable_daily_rate(db, [giro]) == usual
    info = analytics.forecast(db)["everyday"]
    assert (info["one_off_count"], info["one_off_cents"], info["one_off_min_cents"]) == (2, 730000, 50000)
    assert [(i["id"], i["name"], i["amount_cents"], i["account"]) for i in info["one_offs"]] == [
        (car, "Erfundenes Autohaus", -450000, "KS-Girokonto"), (kitchen, "Erfundenes Möbelhaus", -280000, "KS-Girokonto")]


def test_what_repeats_stays_everyday_and_small_amounts_are_never_left_out(db, giro):
    groceries(db, giro)
    usual = analytics.variable_daily_rate(db, [giro])
    for back in (1, 2, 3):
        book(db, giro, in_month(back, 5), -60000, "Erfundene Werkstatt")     # jeden Monat 600 €: Alltag
        book(db, giro, in_month(back, 6), -49900, "Erfundener Baumarkt")      # unter der Grenze
    assert analytics.one_offs(db) == {}
    assert analytics.variable_daily_rate(db, [giro]) > usual + 3000
    assert analytics.forecast(db)["everyday"]["one_off_count"] == 0


def test_contracts_transfers_and_other_accounts_are_not_single_expenses(db, giro):
    other = db.insert("accounts", {"name": "KS-Zweitkonto", "kind": "giro", "iban": "DE02500105170137075030", "in_forecast": 0})
    book(db, giro, in_month(1, 3), -90000, "Eigenes Konto", counterparty_iban="DE02500105170137075030")
    rent = book(db, giro, in_month(1, 2), -80000, "Erfundene Hausverwaltung")
    db.execute("UPDATE transactions SET contract_key = 'name:erfunden:-' WHERE id = ?", (rent,))
    elsewhere = book(db, other, in_month(1, 9), -70000, "Erfundener Händler")
    categorize.recategorize(db)
    assert set(analytics.one_offs(db)) == {elsewhere}
    assert analytics.forecast(db)["everyday"]["one_off_count"] == 0           # das Zweitkonto zählt nicht in der Prognose


def test_budget_suggestions_leave_single_expenses_out_and_say_so(client, db, giro):
    groceries(db, giro, months=(1, 2, 3))
    cat = db.scalar("SELECT id FROM categories WHERE builtin_key = 'lebensmittel'")
    db.execute("UPDATE transactions SET category_id = ?, category_locked = 1", (cat,))
    before = analytics.budget_suggestions(db)
    assert before["one_off_count"] == 0
    food = next(i for i in before["items"] if i["category_id"] == cat)
    big = book(db, giro, in_month(2, 9), -240000, "Erfundener Großeinkauf")
    db.execute("UPDATE transactions SET category_id = ?, category_locked = 1 WHERE id = ?", (cat, big))
    after = analytics.budget_suggestions(db)
    assert next(i for i in after["items"] if i["category_id"] == cat) == food
    assert (after["one_off_count"], after["one_off_min_cents"]) == (1, 50000)


def card_in_instalments(db, giro, in_forecast=1):
    card = db.insert("accounts", {"name": "KS-Ratenkarte", "kind": "kreditkarte", "settlement_pattern": "ratenkarte",
                                  "in_forecast": in_forecast})
    ledger.set_balance_anchor(db, card, -590000, TODAY.isoformat())
    for back in (1, 2, 3):
        book(db, giro, in_month(back, 10), -20000, "Erfundene Kartenbank", purpose=f"Ratenkarte Zahlung {back}")
        book(db, card, in_month(back, 11), 20000, "ZAHLUNG ERHALTEN", purpose=f"Danke {back}")
        book(db, card, in_month(back, 15), -4000, "Erfundene Tankstelle")
    categorize.recategorize(db)
    return card


def test_card_paid_in_instalments_gets_a_hint_that_can_be_declined(client, db, giro):
    card = card_in_instalments(db, giro)
    seen = client.get("/api/overview").json()
    hint = next(a for a in seen["alerts"] if a.get("card_debt") == card)
    assert hint["level"] == "info" and hint["key"] == f"card-debt:{card}"
    assert hint["title"] == "KS-Ratenkarte zählt ganz gegen „frei verfügbar“" and "−5.900,00 €" in hint["text"]
    assert client.post("/api/hints/dismiss", json={"key": "card-debt:x"}).status_code == 400
    assert client.post("/api/hints/dismiss", json={"key": "budget:1"}).status_code == 400
    assert client.post("/api/hints/dismiss", json={"key": hint["key"]}).json() == {"ok": True}
    assert not [a for a in client.get("/api/overview").json()["alerts"] if a.get("card_debt")]


def test_card_that_is_settled_every_month_gets_no_hint(db, giro):
    card = db.insert("accounts", {"name": "KS-Karte", "kind": "kreditkarte", "in_forecast": 1})
    for offset in range(1, 30, 3):
        book(db, card, (TODAY - timedelta(days=offset)).isoformat(), -9000, "Erfundener Händler")
    ledger.set_balance_anchor(db, card, -90000, TODAY.isoformat())           # genau die Einkäufe des Monats
    summary = services.build_summary(db)
    assert services.card_debt_hints(db, summary) == []


def test_card_outside_the_forecast_counts_as_debt_and_its_instalment_as_fixed_payment(client, db, giro):
    card = card_in_instalments(db, giro)
    before = analytics.forecast(db)
    assert before["balance_now"] == 300000 - 590000
    assert not [u for u in before["upcoming"] if u["kind"] == "transfer"]    # Karte in der Prognose: bleibt Umbuchung
    assert services.build_summary(db)["worth"]["groups"]["kredite"] == 0

    assert client.patch(f"/api/accounts/{card}", json={"in_forecast": 0}).status_code == 200
    after = analytics.forecast(db)
    assert after["balance_now"] == 300000
    moves = [u for u in after["upcoming"] if u["kind"] == "transfer"]
    assert moves and all((u["name"], u["amount_cents"], u["account_id"], u["key"]) == (
        "Übertrag an KS-Ratenkarte", -20000, giro, f"transfer:{giro}:{card}") for u in moves)
    assert all(u["date"][8:10] == "10" or u["overdue"] for u in moves)
    in_period = [u for u in moves if u["date"] <= after["period_end"]]
    assert after["fixed_out_cents"] == sum(u["amount_cents"] for u in in_period)
    assert after["free_cents"] == 300000 + after["fixed_out_cents"]
    worth = services.build_summary(db)["worth"]
    assert worth["groups"]["kredite"] == -590000 and worth["groups"]["ruecklagen"] == 0
    assert worth["total_cents"] == 300000 - 590000
    assert not [a for a in client.get("/api/overview").json()["alerts"] if a.get("card_debt")]


def test_savings_rate_to_an_own_account_counts_until_it_is_booked_this_month(db, giro):
    spar = db.insert("accounts", {"name": "KS-Tagesgeld", "kind": "tagesgeld", "iban": "DE02500105170137075030", "in_forecast": 0})
    for back in (1, 2, 3):
        book(db, giro, in_month(back, 1), -15000, "Eigenes Konto", counterparty_iban="DE02 5001 0517 0137 0750 30")
    categorize.recategorize(db)
    start, end = TODAY + timedelta(days=1), TODAY + timedelta(days=45)
    moves = analytics.standing_transfers(db, [giro], start, end, TODAY)
    assert moves and {u["name"] for u in moves} == {"Übertrag an KS-Tagesgeld"}
    assert all(u["amount_cents"] == -15000 and u["interval"] == "monatlich" for u in moves)
    booked_months = {u["date"][:7] for u in moves}
    # Ist die Rate dieses Monats schon gebucht, steht sie nicht noch einmal aus.
    book(db, giro, TODAY.isoformat(), -15000, "Eigenes Konto", counterparty_iban="DE02500105170137075030")
    categorize.recategorize(db)
    later = analytics.standing_transfers(db, [giro], start, end, TODAY)
    assert TODAY.strftime("%Y-%m") not in {u["date"][:7] for u in later}
    assert {u["date"][:7] for u in later} == booked_months - {TODAY.strftime("%Y-%m")}
    # Zählt das Tagesgeld selbst in der Prognose, bleibt es eine Umbuchung.
    assert analytics.standing_transfers(db, [giro, spar], start, end, TODAY) == []


def test_irregular_or_ended_transfers_are_not_projected(db, giro):
    db.insert("accounts", {"name": "KS-Tagesgeld", "kind": "tagesgeld", "iban": "DE02500105170137075030", "in_forecast": 0})
    start, end = TODAY + timedelta(days=1), TODAY + timedelta(days=45)

    def move(back, day_of_month, cents):
        book(db, giro, in_month(back, day_of_month), cents, "Eigenes Konto", counterparty_iban="DE02500105170137075030")
        categorize.recategorize(db)

    move(1, 3, -15000)
    assert analytics.standing_transfers(db, [giro], start, end, TODAY) == []     # einmal ist noch keine Regel
    move(2, 3, -90000)
    assert analytics.standing_transfers(db, [giro], start, end, TODAY) == []     # ganz andere Höhe
    db.execute("DELETE FROM transactions")
    move(2, 3, -15000)
    move(3, 3, -15000)
    assert analytics.standing_transfers(db, [giro], start, end, TODAY) == []     # im Vormonat ausgeblieben: beendet
    move(1, 3, -15000)
    move(1, 20, -15000)
    assert analytics.standing_transfers(db, [giro], start, end, TODAY) != []     # zwei glatte Monate tragen die Regel


# --- Kartenzahlungen erkennen, auch wenn das Kartenkonto keinen Abrechnungstext hat ---------------------------

def test_known_card_names_get_their_settlement_text():
    assert categorize.known_settlement("Advanzia") == ("advanzia", True)
    assert categorize.known_settlement("Gebührenfrei Mastercard Gold") == ("advanzia", True)
    assert categorize.known_settlement("PayPal Erika Musterfrau", "paypal") == ("paypal", False)
    assert categorize.known_settlement("Amex Gold", "kreditkarte") == ("american express,amex", True)
    assert categorize.known_settlement("Advanzia Tagesgeld") is None          # dieselbe Bank, aber keine Karte
    assert categorize.known_settlement("Barclays", "tagesgeld") is None
    assert categorize.known_settlement("KS-Girokonto") is None
    assert categorize.known_settlement("Paypalast Reisen") is None            # nur als ganzes Wort


def test_upgrade_fills_missing_settlement_once_and_card_payments_stop_counting_twice(db, giro):
    """Ein Kartenkonto aus dem Finanzguru-Export oder der Handy-App hatte keinen Abrechnungstext."""
    card = db.insert("accounts", {"name": "Advanzia", "kind": "giro", "in_forecast": 1})
    paypal = db.insert("accounts", {"name": "PayPal Erika Musterfrau", "kind": "paypal", "in_forecast": 1})
    spar = db.insert("accounts", {"name": "Advanzia Tagesgeld", "kind": "tagesgeld", "in_forecast": 0})
    own = db.insert("accounts", {"name": "Klarna", "kind": "sonstiges", "settlement_pattern": "eigener text", "in_forecast": 1})
    groceries(db, giro, months=(1, 2, 3))
    usual = analytics.variable_daily_rate(db, [giro, card])
    for back in (1, 2, 3):
        book(db, giro, in_month(back, 10), -30000, "Advanzia Bank S.A.", purpose=f"Kartenzahlung {back}")
        book(db, card, in_month(back, 11), 30000, "ZAHLUNG ERHALTEN - BESTEN DANK", purpose=f"Danke {back}")
        book(db, giro, in_month(back, 12), -4500, "PayPal Europe S.a.r.l. et Cie S.C.A", purpose=f"Ihr Einkauf {back}")
    categorize.recategorize(db)
    assert analytics.variable_daily_rate(db, [giro, card]) > usual + 900      # vorher: Kartenzahlung zählt als Ausgabe

    db.set_setting(categorize.RULES_VERSION_KEY, categorize.RULES_VERSION - 1)
    assert categorize.upgrade(db) > 0
    rows = {a["id"]: a for a in db.query("SELECT id, kind, settlement_pattern FROM accounts")}
    assert (rows[card]["kind"], rows[card]["settlement_pattern"]) == ("kreditkarte", "advanzia")
    assert (rows[paypal]["kind"], rows[paypal]["settlement_pattern"]) == ("paypal", "paypal")
    assert rows[spar]["settlement_pattern"] is None and rows[own]["settlement_pattern"] == "eigener text"
    assert rows[giro]["settlement_pattern"] is None
    refs = {r["rule_ref"] for r in db.query("SELECT rule_ref FROM transactions WHERE account_id = ? AND is_transfer = 1", (giro,))}
    assert refs == {f"settlement:{card}", f"settlement:{paypal}"}
    assert analytics.variable_daily_rate(db, [giro, card]) == usual

    # Nur einmal: Wer den Text danach leert, behält seine Entscheidung.
    db.update("accounts", "id", card, {"settlement_pattern": None})
    db.set_setting(categorize.RULES_VERSION_KEY, categorize.RULES_VERSION - 1)
    categorize.upgrade(db)
    assert db.scalar("SELECT settlement_pattern FROM accounts WHERE id = ?", (card,)) is None


def test_new_accounts_named_after_a_card_get_the_text_right_away(client, db):
    made = client.post("/api/accounts", json={"name": "Advanzia", "kind": "kreditkarte"}).json()
    assert made["settlement_pattern"] == "advanzia"
    kept = client.post("/api/accounts", json={"name": "Amex", "kind": "kreditkarte", "settlement_pattern": "mein text"}).json()
    assert kept["settlement_pattern"] == "mein text"
    plain = client.post("/api/accounts", json={"name": "KS-Zweitkonto", "kind": "giro"}).json()
    assert not plain["settlement_pattern"]


# --- Woraus sich der Alltag zusammensetzt, und Empfänger herausnehmen ------------------------------------------

def test_breakdown_explains_the_rate_by_month_category_and_payee(client, db, giro):
    groceries(db, giro, months=(1, 2, 3))                                    # 300 € je Monat
    for back, cents in ((1, -20000), (2, -90000), (3, -40000)):
        book(db, giro, in_month(back, 7), cents // 2, "Erfundener Broker")   # je unter 500 €: keine Einzelausgabe
        book(db, giro, in_month(back, 17), cents // 2, "Erfundener Broker")
    food = db.scalar("SELECT id FROM categories WHERE builtin_key = 'lebensmittel'")
    db.execute("UPDATE transactions SET category_id = ?, category_locked = 1 WHERE counterparty = 'Erfundener Supermarkt'", (food,))
    parts = client.get("/api/forecast/everyday").json()
    months = [add_months(THIS, -i).strftime("%Y-%m") for i in (3, 2, 1)]
    assert [(m["month"], m["cents"], m["used"]) for m in parts["months"]] == [
        (months[0], 70000, True), (months[1], 120000, False), (months[2], 50000, False)]
    assert parts["basis"] == "months" and parts["month_cents"] == analytics.variable_daily_rate(db, [giro]) * 30
    # Kategorien und Empfänger stammen aus dem Monat, mit dem gerechnet wird, auf 30 Tage gerechnet.
    days = calendar.monthrange(int(months[0][:4]), int(months[0][5:]))[1]
    assert [(c["name"], c["month_cents"]) for c in parts["categories"]] == [
        ("Sonstiges", round(40000 * 30 / days)), ("Lebensmittel & Drogerie", round(30000 * 30 / days))]
    assert parts["categories"][1]["id"] == food
    broker = parts["payees"][0]
    assert (broker["name"], broker["cents"], broker["count"], broker["month_cents"], broker["can_exclude"]) == (
        "Erfundener Broker", 40000, 2, round(40000 * 30 / days), True)
    assert parts["excluded"] == []
    # Die Übersicht trägt Monate und Kategorien, aber keine Empfänger.
    seen = client.get("/api/overview").json()["forecast"]["everyday"]
    assert seen["months"] == parts["months"] and seen["categories"] == parts["categories"] and "payees" not in seen


def test_payee_taken_out_no_longer_counts_in_the_forecast_but_stays_in_budgets(client, db, giro):
    groceries(db, giro, months=(1, 2, 3))
    for back in (1, 2, 3):
        book(db, giro, in_month(back, 7), -45000, "Erfundener Broker")
    with_broker = analytics.variable_daily_rate(db, [giro])
    low_before = analytics.forecast(db)["low_point"]["cents"]
    spent_before = analytics.month_stats(db, add_months(THIS, -1).strftime("%Y-%m"))["expense_cents"]

    assert client.post("/api/forecast/everyday/payee", json={"name": "", "excluded": True}).status_code == 400
    after = client.post("/api/forecast/everyday/payee", json={"name": "Erfundener  Broker", "excluded": True}).json()
    used = [m["month"] for m in after["months"] if m["used"]]
    days = calendar.monthrange(int(used[0][:4]), int(used[0][5:]))[1]
    assert [(i["name"], i["month_cents"]) for i in after["excluded"]] == [("Erfundener Broker", round(45000 * 30 / days))]
    assert "Erfundener Broker" not in [i["name"] for i in after["payees"]]
    without = analytics.variable_daily_rate(db, [giro])
    assert 900 <= without <= 1100 and with_broker > without + 1300
    fc = analytics.forecast(db)
    assert fc["low_point"]["cents"] > low_before and fc["everyday"]["excluded_count"] == 1
    assert analytics.month_stats(db, add_months(THIS, -1).strftime("%Y-%m"))["expense_cents"] == spent_before

    # Zweimal herausnehmen ändert nichts; wieder mitzählen stellt die alte Rate her.
    client.post("/api/forecast/everyday/payee", json={"name": "Erfundener Broker", "excluded": True})
    assert len(analytics.excluded_payees(db)) == 1
    back = client.post("/api/forecast/everyday/payee", json={"name": "Erfundener Broker", "excluded": False}).json()
    assert back["excluded"] == [] and analytics.variable_daily_rate(db, [giro]) == with_broker


def test_breakdown_without_a_full_month_and_without_accounts(db):
    assert analytics.everyday_breakdown(db)["basis"] == "none"
    acc = db.insert("accounts", {"name": "KS-Neues-Konto", "kind": "giro", "in_forecast": 1})
    ledger.set_balance_anchor(db, acc, 100000, TODAY.isoformat())
    for offset in range(0, 10):
        book(db, acc, (TODAY - timedelta(days=offset)).isoformat(), -2000, "Erfundener Supermarkt")
    parts = analytics.everyday_breakdown(db)
    if parts["basis"] == "days":                                             # am Monatsanfang reicht das Fenster in den Vormonat
        assert parts["months"] == [] and parts["month_cents"] == analytics.variable_daily_rate(db, [acc]) * 30
        assert parts["payees"][0]["name"] == "Erfundener Supermarkt"


def test_month_end_sensor_carries_the_everyday_parts_without_payees(db, giro, monkeypatch):
    groceries(db, giro, months=(1, 2, 3))
    posted = {}
    monkeypatch.setattr(ha, "available", lambda: True)
    monkeypatch.setattr(ha, "_post", lambda path, body: posted.update({path: body}) or True)
    ha.push_sensors(services.build_summary(db))
    attrs = posted["/states/sensor.kassensturz_prognose_monatsende"]["attributes"]
    assert attrs["alltag_pro_monat"] == pytest.approx(analytics.variable_daily_rate(db, [giro]) * 30 / 100)
    assert len(attrs["alltag_monate"]) == 3 and set(attrs["alltag_monate"].values()) == {300.0}
    assert attrs["alltag_kategorien"] and sum(attrs["alltag_kategorien"].values()) == pytest.approx(attrs["alltag_pro_monat"], abs=0.02)
    assert (attrs["einzelausgaben"], attrs["ausgenommene_empfaenger"]) == (0, 0)
    assert "Supermarkt" not in str(attrs)


def test_a_savings_plan_with_two_funds_is_two_monthly_transfers(db, giro):
    """Zwei Käufe am selben Tag, 250 € und 25 €: Beide bleiben als Zahlung in der Prognose."""
    depot = db.insert("accounts", {"name": "KS-Depot", "kind": "depot", "in_forecast": 0, "settlement_pattern": "wertp.abrechn"})
    start, end = TODAY + timedelta(days=1), TODAY + timedelta(days=45)
    for back in (1, 2, 3):
        book(db, giro, in_month(back, 2), -25150, "Testbank AG", purpose=f"Depot Wertp.Abrechn. Fonds A {back}")
    for back in (1, 2):
        book(db, giro, in_month(back, 2), -2500, "Testbank AG", purpose=f"Depot Wertp.Abrechn. Fonds B {back}")
    categorize.recategorize(db)

    moves = analytics.standing_transfers(db, [giro], start, end, TODAY)

    assert {(u["key"], u["amount_cents"]) for u in moves} == {
        (f"transfer:{giro}:{depot}", -25150), (f"transfer:{giro}:{depot}:2500", -2500)}
    assert {u["name"] for u in moves} == {"Übertrag an KS-Depot"}
    per_key = {key: [u["date"][:7] for u in moves if u["key"] == key] for key in {u["key"] for u in moves}}
    assert all(len(months) == len(set(months)) for months in per_key.values())      # je Reihe einmal im Monat


def test_categories_and_payees_add_up_to_the_month_the_forecast_uses(db, giro):
    """Ein teurer Monat zählt nicht in der Rate, also auch nicht in Kategorien und Empfängern darunter."""
    for d in range(2, 12, 2):
        book(db, giro, in_month(3, d), -2000, "Erfundenes Kino")
    for d in range(2, 14, 2):
        book(db, giro, in_month(2, d), -3000, "Erfundener Supermarkt")
    for i, d in enumerate(range(2, 18, 2)):
        book(db, giro, in_month(1, d), -15000, f"Erfundene Versicherung {i}")

    parts = analytics.everyday_breakdown(db, [giro])

    middle = add_months(THIS, -2).strftime("%Y-%m")
    assert [m["month"] for m in parts["months"] if m["used"]] == [middle]
    assert parts["month_cents"] == analytics.variable_daily_rate(db, [giro]) * 30
    assert abs(sum(c["month_cents"] for c in parts["categories"]) - parts["month_cents"]) <= 30
    assert [p["name"] for p in parts["payees"]] == ["Erfundener Supermarkt"]
    assert analytics.MONTH_NAMES[int(middle[5:]) - 1] in parts["explain"]
    assert "zählen nicht" in parts["explain"] and "180,00 €" in parts["explain"]
