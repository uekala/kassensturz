"""Erinnerung an die Advanzia-Rechnung: erfundene Abrechnung, erfundene Umsätze."""
from datetime import date

from test_advanzia_pdf import LINES, statement

from kassensturz import advanzia_pdf, card_bills, ledger


def _parse(extra=""):
    text = ("Advanzia Bank S.A.\nRechnungsdatum: 15.11.2026\nSaldo der letzten Rechnung 100,00\n"
            + "\n".join(LINES) + "\nNeuer Saldo 40,31\n" + extra)
    return advanzia_pdf.parse(text, today=date(2026, 11, 20))


def test_bill_with_due_date_from_the_statement():
    bill = advanzia_pdf.bill_from(_parse("Bitte überweisen Sie den Betrag bis zum 06.12.2026."))
    assert bill == {"statement_date": "2026-11-15", "cents": 4031, "due_date": "2026-12-06", "due_estimated": False}
    bill = advanzia_pdf.bill_from(_parse("Zahlungsziel: 03.12.2026"))
    assert bill["due_date"] == "2026-12-03"


def test_bill_without_due_date_is_estimated_and_nothing_without_debt():
    bill = advanzia_pdf.bill_from(_parse())
    assert bill["due_date"] == "2026-12-06" and bill["due_estimated"] is True
    # Eine Frist vor dem Rechnungsdatum ist keine.
    assert advanzia_pdf.bill_from(_parse("fällig am 01.11.2026"))["due_estimated"] is True
    credit = advanzia_pdf.parse("Advanzia\nRechnungsdatum: 15.11.2026\nNeuer Saldo 0,00\n")
    assert advanzia_pdf.bill_from(credit) is None
    undated = advanzia_pdf.parse("Advanzia\nNeuer Saldo 40,31\n")
    assert advanzia_pdf.bill_from(undated) is None


def _card(db):
    return db.insert("accounts", {"name": "Erfundene Kreditkarte", "kind": "kreditkarte"})


BILL = {"statement_date": "2026-11-15", "cents": 4031, "due_date": "2026-12-06", "due_estimated": False}


def test_reminders_before_the_due_date_and_overdue(db):
    card = _card(db)
    bill_id = card_bills.record(db, card, BILL)
    assert card_bills.record(db, card, BILL) == bill_id
    assert card_bills.alerts(db, date(2026, 11, 30)) == []
    five = card_bills.alerts(db, date(2026, 12, 1))
    assert [a["key"] for a in five] == [f"card-bill:{bill_id}:5"]
    assert "40,31" in five[0]["text"] and "06.12." in five[0]["text"]
    assert card_bills.alerts(db, date(2026, 12, 3))[0]["key"] == f"card-bill:{bill_id}:5"
    assert card_bills.alerts(db, date(2026, 12, 5))[0]["key"] == f"card-bill:{bill_id}:1"
    assert "heute" in card_bills.alerts(db, date(2026, 12, 6))[0]["text"]
    late = card_bills.alerts(db, date(2026, 12, 7))
    assert late[0]["key"] == f"card-bill:{bill_id}:overdue" and "überfällig" in late[0]["title"]


def test_transfer_from_the_bank_settles_the_bill(db):
    card = _card(db)
    bank = db.insert("accounts", {"name": "Erfundenes Girokonto", "kind": "giro"})
    card_bills.record(db, card, BILL)
    ledger.import_rows(db, bank, [{"booking_date": "2026-11-20", "amount_cents": -2000,
                                   "counterparty": "Advanzia Bank S.A.", "purpose": "Kartenrechnung"}], "datei")
    alert = card_bills.alerts(db, date(2026, 12, 5))[0]
    assert "20,31" in alert["text"] and "20,00" in alert["text"]
    ledger.import_rows(db, bank, [{"booking_date": "2026-11-25", "amount_cents": -2031,
                                   "counterparty": "Erfundener Name", "purpose": "gebührenfrei.de Rest"}], "datei")
    assert card_bills.alerts(db, date(2026, 12, 5)) == []
    assert db.scalar("SELECT status FROM card_bills") == "paid"


def test_credit_on_the_card_settles_and_a_new_statement_replaces_the_old(db):
    card = _card(db)
    card_bills.record(db, card, BILL)
    card_bills.record(db, card, {**BILL, "statement_date": "2026-12-15", "due_date": "2027-01-05", "cents": 9000})
    assert [r["status"] for r in db.query("SELECT status FROM card_bills ORDER BY statement_date")] == [
        "replaced", "open"]
    ledger.import_rows(db, card, [{"booking_date": "2026-12-20", "amount_cents": 9000,
                                   "counterparty": "Zahlung erhalten - Danke", "purpose": None}], "datei")
    assert card_bills.alerts(db, date(2027, 1, 4)) == []


def test_import_records_the_bill_and_alerts_show_up(client, db):
    pdf = statement([*LINES, "Bitte überweisen bis zum 06.12.2026"])
    token = client.post("/api/import/analyze", files={"file": ("r.pdf", pdf, "application/pdf")}).json()["token"]
    done = client.post("/api/import/commit", json={"token": token})
    assert done.status_code == 200, done.text
    row = db.one("SELECT * FROM card_bills")
    assert row["cents"] == 4031 and row["due_date"] == "2026-12-06" and row["status"] == "open"
