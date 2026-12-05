"""Wochenrückblick und „Warum mehr als sonst?“ – nur erfundene Daten."""
from datetime import date, datetime

from kassensturz import analytics, ha, ledger, services


def _acc(db):
    return db.insert("accounts", {"name": "Testkonto", "kind": "giro"})


def test_reasons_name_the_payees_behind_a_higher_category(db):
    acc = _acc(db)
    shop = db.insert("categories", {"name": "Testeinkauf", "kind": "expense"})
    for key in ("erster laden", "zweiter laden", "neuer laden"):
        db.execute("INSERT INTO learned_categories(key, sign, label, category_id) VALUES(?, 'out', 'x', ?)", (key, shop))
    rows = []
    for m in ("2026-07", "2026-08", "2026-09"):
        rows += [{"booking_date": f"{m}-05", "amount_cents": -10000, "counterparty": "Erster Laden", "purpose": m},
                 {"booking_date": f"{m}-06", "amount_cents": -5000, "counterparty": "Zweiter Laden", "purpose": m}]
    rows += [{"booking_date": "2026-10-05", "amount_cents": -12000, "counterparty": "Erster Laden GmbH", "purpose": "a"},
             {"booking_date": "2026-10-06", "amount_cents": -2000, "counterparty": "Zweiter Laden", "purpose": "b"},
             {"booking_date": "2026-10-07", "amount_cents": -6000, "counterparty": "Neuer Laden", "purpose": "c"},
             {"booking_date": "2026-10-08", "amount_cents": -3000, "counterparty": "Neuer Laden", "purpose": "d"}]
    ledger.import_rows(db, acc, rows, "datei")
    review = analytics.month_review(db, "2026-10")
    cat = next(c for c in review["categories"] if c["name"] == "Testeinkauf")
    assert cat["change_cents"] == 8000
    assert [(r["name"], r["change_cents"], r["new"], r["count"]) for r in cat["reasons"]] == [
        ("Neuer Laden", 9000, True, 2), ("Erster Laden GmbH", 2000, False, 1)]


def test_reasons_skip_payees_only_refunded_earlier(db):
    """Eine Erstattung in einem früheren Monat ohne Buchung in diesem ließ die Neuberechnung abstürzen."""
    acc = _acc(db)
    shop = db.insert("categories", {"name": "Testkleidung", "kind": "expense"})
    for key, sign in (("laden eins", "out"), ("versand zwei", "in"), ("versand zwei", "out")):
        db.execute("INSERT INTO learned_categories(key, sign, label, category_id) VALUES(?, ?, 'x', ?)", (key, sign, shop))
    rows = [{"booking_date": "2026-07-05", "amount_cents": -5000, "counterparty": "Laden Eins", "purpose": "a"},
            {"booking_date": "2026-08-05", "amount_cents": -5000, "counterparty": "Laden Eins", "purpose": "b"},
            {"booking_date": "2026-09-05", "amount_cents": -5000, "counterparty": "Laden Eins", "purpose": "c"},
            {"booking_date": "2026-09-10", "amount_cents": 4000, "counterparty": "Versand Zwei", "purpose": "Retoure"},
            {"booking_date": "2026-10-05", "amount_cents": -12000, "counterparty": "Laden Eins", "purpose": "d"}]
    ledger.import_rows(db, acc, rows, "datei")
    review = analytics.month_review(db, "2026-10")
    cat = next(c for c in review["categories"] if c["name"] == "Testkleidung")
    assert [r["name"] for r in cat["reasons"]] == ["Laden Eins"]


def test_week_review_compares_with_earlier_weeks(db):
    acc = _acc(db)
    rows = [{"booking_date": "2026-10-05", "amount_cents": -100, "counterparty": "Erster Eintrag", "purpose": "x"}]
    # Montag 2026-11-02 bis Sonntag 2026-11-08 ist die laufende Woche.
    for day in ("2026-10-12", "2026-10-19", "2026-10-26"):
        rows.append({"booking_date": day, "amount_cents": -20000, "counterparty": "Wochenmarkt", "purpose": day})
    rows += [{"booking_date": "2026-11-03", "amount_cents": -25000, "counterparty": "Wochenmarkt", "purpose": "jetzt"},
             {"booking_date": "2026-11-04", "amount_cents": -5000, "counterparty": "Kiosk", "purpose": "jetzt"},
             {"booking_date": "2026-11-04", "amount_cents": 99000, "counterparty": "Erfundene Firma", "purpose": "Lohn"}]
    ledger.import_rows(db, acc, rows, "datei")
    review = analytics.week_review(db, date(2026, 11, 8))
    assert review["start"] == "2026-11-02" and review["week"] == "2026-W45"
    assert review["spent_cents"] == 30000
    # Vier Wochen seit der ersten Buchung (Montag 05.10.): (100 + 3 × 20.000) / 4
    assert review["compared_weeks"] == 4 and review["usual_cents"] == 15025
    text = analytics.week_message(review, [{"name": "Testbudget", "budget_cents": 10000, "ratio": 0.85}])
    assert "Diese Woche 300,00 € ausgegeben" in text and "149,75 € über deinem Schnitt von 150,25 €" in text
    assert "Budget Testbudget bei 85 %." in text


def test_week_notice_only_on_sunday_evening(db, monkeypatch):
    acc = _acc(db)
    ledger.import_rows(db, acc, [{"booking_date": "2026-11-03", "amount_cents": -2500, "counterparty": "Kiosk",
                                  "purpose": "x"}], "datei")
    assert services.week_review_notice(db, {}, datetime(2026, 11, 8, 17, 59)) is None
    assert services.week_review_notice(db, {}, datetime(2026, 11, 7, 19, 0)) is None
    notice = services.week_review_notice(db, {"budgets": []}, datetime(2026, 11, 8, 18, 0))
    assert notice["key"] == "week:2026-W45" and notice["title"] == "Kassensturz: Deine Woche"
    assert "25,00 €" in notice["message"]
    sent = []
    monkeypatch.setattr(ha, "available", lambda: True)
    monkeypatch.setattr(ha, "_post", lambda path, data: sent.append(data) or True)
    assert ha.notify(db, notice["key"], notice["title"], notice["message"], None) is True
    assert ha.notify(db, notice["key"], notice["title"], notice["message"], None) is False
    assert len(sent) == 1
