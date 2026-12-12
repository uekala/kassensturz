"""Abgleich mit dem Finanzguru-Export vor dem Kündigen. Nur erfundene Daten; ändert nichts."""
from datetime import date

import pytest

from kassensturz import finanzguru, ledger

TODAY = date(2026, 11, 20)
IBAN = "DE02120300000000202051"


def fg(day, cents, who, balance=None, ref=IBAN, name="Erfundenes Girokonto"):
    return {"ref": ref, "account_name": name, "booking_date": day, "value_date": day, "amount_cents": cents,
            "counterparty": who, "purpose": f"Zweck {who}", "balance_cents": balance, "main": "", "sub": "",
            "transfer": False, "note": None, "id": "", "original": "", "split": "", "parts": [], "rest": None}


def setup(db, automatic=True):
    acc = db.insert("accounts", {"name": "Testgiro", "kind": "giro", "iban": IBAN,
                                 "eb_uid": "erfunden-uid" if automatic else None})
    ledger.import_rows(db, acc, [
        {"booking_date": "2026-11-02", "amount_cents": -1999, "counterparty": "Erfundener Laden", "purpose": "a"},
        {"booking_date": "2026-11-06", "amount_cents": 250000, "counterparty": "Erfundene Firma", "purpose": "b"},
        {"booking_date": "2026-11-12", "amount_cents": -5000, "counterparty": "Erfundenes Kino", "purpose": "c"},
        {"booking_date": "2026-11-18", "amount_cents": -700, "counterparty": "Erfundener Bäcker", "purpose": "d"},
    ], "openbanking")
    return acc


def rows_matching():
    # Finanzguru bucht teils einen Tag später; der Stand läuft mit (vorwärts sortiert)
    return [fg("2026-10-28", -300, "Vorher", 100000), fg("2026-11-03", -1999, "Erfundener Laden", 98001),
            fg("2026-11-06", 250000, "Erfundene Firma", 348001), fg("2026-11-12", -5000, "Erfundenes Kino", 343001),
            fg("2026-11-18", -700, "Erfundener Bäcker", 342301)]


def test_everything_there_means_ready(db):
    acc = setup(db)
    db.execute("UPDATE accounts SET balance_cents = 342301, balance_date = '2026-11-18' WHERE id = ?", (acc,))
    before = db.scalar("SELECT COUNT(*) FROM transactions")
    r = finanzguru.compare(db, {"rows": rows_matching()}, today=TODAY)
    a = r["accounts"][0]
    assert a["target"] == acc and a["automatic"] and a["missing_count"] == 0 and a["extra_count"] == 0
    assert a["window"] == {"from": "2026-11-02", "to": "2026-11-18"}
    assert a["balance"]["finanzguru_cents"] == 342301 and a["balance"]["difference_cents"] == 0
    assert r["ready"] is True and a["problems"] == []
    assert db.scalar("SELECT COUNT(*) FROM transactions") == before


def test_missing_bookings_and_no_own_fetch_are_named(db):
    setup(db, automatic=False)
    rows = [*rows_matching(), fg("2026-11-15", -4242, "Nur in Finanzguru")]
    rows += [fg("2026-11-10", -900, "Zweite Karte", ref="DE89370400440532013000", name="Erfundene Kreditkarte")]
    r = finanzguru.compare(db, {"rows": rows}, today=TODAY)
    giro, card = r["accounts"]
    assert r["ready"] is False and r["open"] == 2
    assert giro["missing_count"] == 1 and giro["missing"][0]["amount_cents"] == -4242
    assert any("nicht selbst" in p for p in giro["problems"]) and any("fehlt" in p for p in giro["problems"])
    assert card["target"] is None and "noch nicht" in card["problems"][0]
    skipped = finanzguru.compare(db, {"rows": rows}, {"DE89370400440532013000": "skip"}, today=TODAY)
    assert skipped["open"] == 1 and skipped["accounts"][1]["problems"] == []


def test_hanging_fetch_future_rows_paypal_and_manual_accounts(db, client):
    setup(db)
    db.insert("accounts", {"name": "Mein PayPal", "kind": "paypal", "eb_uid": "erfunden-pp"})
    rows = [
        *rows_matching(),
        # nach der letzten Buchung in Kassensturz, aber schon einige Tage alt: Abruf hängt
        fg("2026-11-25", -1234, "Später Laden"),
        # erwartete Buchung in der Zukunft
        fg("2026-12-24", -9999, "Erwartet"),
        fg("2026-11-20", -500, "Kiosk", ref="person@example.org", name="person@example.org"),
        fg("2026-11-01", -2000, "Bar", ref="ef5e7cc0-e423-4d99-8acb-c56a1b2c3d4e", name="Bargeld"),
    ]
    r = finanzguru.compare(db, {"rows": rows}, today=date(2026, 12, 1))
    giro, paypal, cash = r["accounts"]
    assert r["future"] == 1 and r["count"] == len(rows) - 1
    assert giro["missing_count"] == 1 and giro["missing"][0]["amount_cents"] == -1234
    assert any("nichts Neues" in p for p in giro["problems"])
    assert paypal["account"] == "Mein PayPal"
    assert cash["manual"] and cash["label"] == "" and "von Hand" in cash["problems"][0]
    # frische Buchungen der letzten zwei Tage dürfen noch fehlen; ein ruhiges Konto ist kein Problem
    calm = finanzguru.compare(db, {"rows": [*rows_matching(), fg("2026-11-30", -1, "Frisch")]}, today=date(2026, 12, 1))
    assert calm["accounts"][0]["problems"] == [] and calm["ready"]
    assert client.post("/api/import/finanzguru/compare", json={"token": "gibtsnicht"}).status_code == 400


def test_account_kept_by_file_is_no_obstacle_but_gaps_still_count(db):
    card = db.insert("accounts", {"name": "Advanzia Mastercard", "kind": "kreditkarte"})
    ledger.import_rows(db, card, [{"booking_date": "2026-11-03", "amount_cents": -1234, "counterparty": "Laden",
                                   "purpose": "x"}], "datei")
    rows = [fg("2026-11-03", -1234, "Laden", ref="f773a799d2129edc", name="Master-Card")]
    r = finanzguru.compare(db, {"rows": rows}, {"f773a799d2129edc": card}, today=TODAY)
    a = r["accounts"][0]
    assert a["file"] and a["problems"] == [] and r["ready"]
    # nach dem Stichtag der letzten Abrechnung: zählt noch nicht
    later = [*rows, fg("2026-11-10", -500, "Später", ref="f773a799d2129edc", name="Master-Card")]
    assert finanzguru.compare(db, {"rows": later}, {"f773a799d2129edc": card}, today=TODAY)["ready"]
    # davor: fehlt
    gap = [*rows, fg("2026-11-04", -500, "Fehlt", ref="f773a799d2129edc", name="Master-Card"), fg("2026-11-05", -700, "Auch da", ref="f773a799d2129edc", name="Master-Card")]
    ledger.import_rows(db, card, [{"booking_date": "2026-11-05", "amount_cents": -700, "counterparty": "Auch da",
                                   "purpose": "y"}], "datei")
    assert finanzguru.compare(db, {"rows": gap}, {"f773a799d2129edc": card}, today=TODAY)["accounts"][0]["missing_count"] == 1


def test_card_without_iban_finds_the_only_credit_card(db):
    setup(db)
    card = db.insert("accounts", {"name": "Erfundene Kartenbank", "kind": "kreditkarte"})
    rows = [*rows_matching(), fg("2026-11-10", -900, "Laden", ref="f773a799d2129edc", name="Master-Card")]
    r = finanzguru.compare(db, {"rows": rows}, today=TODAY)
    assert r["accounts"][1]["target"] == card
    assert finanzguru.preview(db, {"rows": rows, "skipped": 0})["accounts"][1]["target"] == card
    db.insert("accounts", {"name": "Zweite Karte", "kind": "kreditkarte"})
    assert finanzguru.compare(db, {"rows": rows}, today=TODAY)["accounts"][1]["target"] is None


def test_balance_is_compared_where_the_window_ends(db):
    acc = setup(db)
    db.execute("UPDATE accounts SET balance_cents = 342301, balance_date = '2026-11-18' WHERE id = ?", (acc,))
    # Finanzguru hat heute schon eine Buchung, die die Bank Kassensturz noch nicht geliefert hat
    rows = [*rows_matching(), fg("2026-11-20", -8623, "Ganz frisch", 333678)]
    a = finanzguru.compare(db, {"rows": rows}, today=TODAY)["accounts"][0]
    assert a["balance"] == {"date": "2026-11-18", "finanzguru_cents": 342301, "kassensturz_cents": 342301,
                            "difference_cents": 0}
    assert a["problems"] == []


def test_paypal_funding_and_rows_once_taken_from_finanzguru(db):
    pp = db.insert("accounts", {"name": "Mein PayPal", "kind": "paypal", "eb_uid": "erfunden-pp"})
    ref = "person@example.org"
    ledger.import_rows(db, pp, [
        {"booking_date": "2026-11-02", "amount_cents": -1000, "counterparty": "Laden A", "purpose": "a"},
        {"booking_date": "2026-11-10", "amount_cents": -3248, "counterparty": "Lieferdienst", "purpose": "b"},
    ], "openbanking")
    # früher aus Finanzguru übernommen: zählt als vorhanden, aber nicht als „nur in Kassensturz“
    ledger.import_rows(db, pp, [{"booking_date": "2026-11-05", "amount_cents": -79900, "counterparty": "Drucker",
                                 "purpose": "c"}], finanzguru.SOURCE)
    rows = [fg("2026-11-02", -1000, "Laden A", ref=ref, name=ref),
            fg("2026-11-05", -79900, "Drucker", ref=ref, name=ref),
            fg("2026-11-10", -3248, "Lieferdienst", ref=ref, name=ref),
            fg("2026-11-10", 3248, "Lieferdienst", ref=ref, name=ref),  # Abbuchung vom Girokonto
            fg("2026-11-12", 1500, "Erstattung", ref=ref, name=ref)]  # echte Gutschrift, fehlt
    a = finanzguru.compare(db, {"rows": rows}, today=TODAY)["accounts"][0]
    assert a["funding_count"] == 1 and a["extra_count"] == 0
    assert a["missing_count"] == 1 and a["missing"][0]["amount_cents"] == 1500


def test_booking_twice_in_finanzguru_is_not_missing(db):
    setup(db)
    rows = [*rows_matching(), fg("2026-11-12", -5000, "Erfundenes Kino")]  # Finanzguru hat den Kinobesuch doppelt
    a = finanzguru.compare(db, {"rows": rows}, today=TODAY)["accounts"][0]
    assert a["double_count"] == 1 and a["missing_count"] == 0 and a["problems"] == []
    # anderer Empfänger: zählt als fehlend
    other = [*rows_matching(), fg("2026-11-12", -5000, "Anderes Kino")]
    assert finanzguru.compare(db, {"rows": other}, today=TODAY)["accounts"][0]["missing_count"] == 1


def test_paypal_money_received_net_of_fee(db):
    pp = db.insert("accounts", {"name": "Mein PayPal", "kind": "paypal", "eb_uid": "erfunden-pp"})
    ref = "person@example.org"
    ledger.import_rows(db, pp, [
        {"booking_date": "2026-11-02", "amount_cents": -1000, "counterparty": "Laden A", "purpose": "a"},
        {"booking_date": "2026-11-03", "amount_cents": 41212, "counterparty": "erfundene person", "purpose": "b"},
        {"booking_date": "2026-11-05", "amount_cents": 2400, "counterparty": "Zweite Person", "purpose": "c"},
    ], "openbanking")
    rows = [fg("2026-11-02", -1000, "Laden A", ref=ref, name=ref),
            fg("2026-11-03", 42300, "Erfundene Person", ref=ref, name=ref),
            fg("2026-11-03", -1088, "PayPal", ref=ref, name=ref),  # Gebühr als eigene Zeile
            fg("2026-11-05", 2500, "Zweite Person", ref=ref, name=ref)]  # ohne Gebührenzeile
    a = finanzguru.compare(db, {"rows": rows}, today=TODAY)["accounts"][0]
    assert a["fee_count"] == 2 and a["missing_count"] == 0 and a["extra_count"] == 0


def test_paypal_installment_with_other_sign(db):
    pp = db.insert("accounts", {"name": "Mein PayPal", "kind": "paypal", "eb_uid": "erfunden-pp"})
    ref = "person@example.org"
    ledger.import_rows(db, pp, [
        {"booking_date": "2026-11-02", "amount_cents": -1000, "counterparty": "Laden A", "purpose": "a"},
        {"booking_date": "2026-11-06", "amount_cents": -5601, "counterparty": "PayPal (Europe) S.a r.l. et Cie",
         "purpose": "Rate"},
    ], "openbanking")
    rows = [fg("2026-11-02", -1000, "Laden A", ref=ref, name=ref),
            fg("2026-11-08", 5601, "PayPal", ref=ref, name=ref)]
    a = finanzguru.compare(db, {"rows": rows}, today=TODAY)["accounts"][0]
    assert a["installment_count"] == 1 and a["missing_count"] == 0 and a["extra_count"] == 0


def test_balance_off_by_one_booking_after_the_date_is_a_shift(db):
    card = db.insert("accounts", {"name": "Erfundene Karte", "kind": "kreditkarte"})
    ledger.import_rows(db, card, [
        {"booking_date": f"2026-11-0{d}", "amount_cents": -1000, "counterparty": f"Laden {d}", "purpose": "x"}
        for d in (1, 2, 3)] + [
        {"booking_date": "2026-11-10", "amount_cents": -10729, "counterparty": "Sollzinsen", "purpose": "z"}], "datei")
    ref, name = "f773a799d2129edc", "Master-Card"
    # Finanzguru bucht die Zinsen schon Ende Oktober, Kassensturz erst mit der Abrechnung am 10.11.
    rows = [fg("2026-10-30", -10729, "Sollzinsen", -10729, ref=ref, name=name)] + [
        fg(f"2026-11-0{d}", -1000, f"Laden {d}", -10729 - 1000 * d, ref=ref, name=name) for d in (1, 2, 3)]
    a = finanzguru.compare(db, {"rows": rows}, {ref: card}, today=TODAY)["accounts"][0]
    assert a["balance"]["difference_cents"] == 10729 and a["balance"]["shift"]["amount_cents"] == -10729
    assert a["problems"] == []


def test_take_only_the_missing_bookings(db):
    acc = setup(db)
    cat = db.scalar("SELECT id FROM categories WHERE builtin_key IS NULL ORDER BY id LIMIT 1")
    name = db.scalar("SELECT name FROM categories WHERE id = ?", (cat,))
    rows = [*rows_matching(), fg("2026-11-15", -38800, "Erfundenes Möbelhaus"), fg("2026-11-16", 2500, "Erfundene Person")]
    rows[-2]["main"] = name
    before = db.scalar("SELECT COUNT(*) FROM transactions")
    r = finanzguru.compare(db, {"rows": rows}, today=TODAY)
    assert r["accounts"][0]["missing_count"] == 2 and r["accounts"][0]["missing_sum_cents"] == -36300
    done = finanzguru.take_missing(db, {"rows": rows}, None, [IBAN], filename="fg.xlsx", today=TODAY)
    assert done["added"] == 2 and done["accounts"][0]["account_id"] == acc
    assert db.scalar("SELECT COUNT(*) FROM transactions") == before + 2
    assert db.scalar("SELECT source FROM transactions WHERE amount_cents = -38800") == "finanzguru"
    assert finanzguru.compare(db, {"rows": rows}, today=TODAY)["accounts"][0]["missing_count"] == 0
    # Ein zweites Mal fehlt nichts mehr
    with pytest.raises(ValueError):
        finanzguru.take_missing(db, {"rows": rows}, None, [IBAN], today=TODAY)
    assert db.scalar("SELECT COUNT(*) FROM transactions") == before + 2


def test_balance_right_today_but_off_back_then_because_of_paypal_card_legs(db):
    # PayPal über Open Banking: Käufe, die die Karte bezahlt, kommen ohne Gegenbuchung. Rückwärts gerechnet liegt der
    # Stand vor ihnen daneben; heute stimmt er.
    from datetime import timedelta
    today = date.today()

    def d(n):
        return (today - timedelta(days=n)).isoformat()

    acc = db.insert("accounts", {"name": "Erfundenes PayPal", "kind": "paypal", "eb_uid": "erfunden-pp"})
    ledger.import_rows(db, acc, [
        {"booking_date": d(5), "amount_cents": 16300, "counterparty": "Erfundene Person", "purpose": "a"},
        {"booking_date": d(3), "amount_cents": -100, "counterparty": "Erfundener Kiosk", "purpose": "b"},
        {"booking_date": d(1), "amount_cents": -1916, "counterparty": "Erfundener Shop", "purpose": "c"},
        {"booking_date": d(1), "amount_cents": -2369, "counterparty": "Erfundener Versand", "purpose": "d"},
        {"booking_date": d(0), "amount_cents": -16200, "counterparty": None, "purpose": "Abbuchung"},
    ], "openbanking")
    ledger.set_balance_anchor(db, acc, 0, d(0))
    ref = "pp@example.org"
    rows = [fg(d(5), 16300, "Erfundene Person", 16300, ref=ref, name=ref),
            fg(d(3), -100, "Erfundener Kiosk", 16200, ref=ref, name=ref),
            fg(d(1), -1916, "Erfundener Shop", 14284, ref=ref, name=ref),
            fg(d(1), 1916, "PayPal", 16200, ref=ref, name=ref),
            fg(d(1), -2369, "Erfundener Versand", 13831, ref=ref, name=ref),
            fg(d(1), 2369, "PayPal", 16200, ref=ref, name=ref),
            fg(d(0), -16200, "Abbuchung", 0, ref=ref, name=ref)]
    a = finanzguru.compare(db, {"rows": rows}, {ref: acc}, today=today)["accounts"][0]
    assert a["balance"]["difference_cents"] == 1916 + 2369
    assert a["balance"]["later"] == {"date": d(0), "cents": 0}
    assert not any("Kontostand" in p for p in a["problems"])
