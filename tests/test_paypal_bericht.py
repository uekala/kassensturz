"""PayPal-Aktivitätsbericht (CSV): Finanzierungszeilen und Konten, die selbst abrufen. Nur erfundene Daten."""
from kassensturz import importers, ledger

HEAD = ('"Datum","Uhrzeit","Zeitzone","Beschreibung","Währung","Brutto","Entgelt","Netto","Guthaben","Transaktionscode",'
        '"Absender E-Mail-Adresse","Name","Name der Bank","Bankkonto","Versand- und Bearbeitungsgebühr","Umsatzsteuer",'
        '"Rechnungsnummer","Zugehöriger Transaktionscode"')


def line(day, what, cents, name="", code="A", rel=""):
    amount = f"{cents / 100:.2f}".replace(".", ",")
    return f'"{day}","10:00:00","Europe/Berlin","{what}","EUR","{amount}","0,00","{amount}","0,00","{code}","","{name}","","","0,00","0,00","","{rel}"'


REPORT = "\n".join([
    HEAD,
    # Kauf mit „Später bezahlen“: Der Bankabruf liefert ihn nicht
    line("06.07.2026", "PayPal Express-Zahlung", -38800, "Erfundenes Möbelhaus", "K1"),
    line("06.07.2026", "Zahlung per PayPal-Käuferkredit", 38800, code="K2", rel="K1"),
    # Kauf vom Bankkonto: Den Kauf hat der Abruf, einen Tag später gebucht
    line("10.07.2026", "PayPal Express-Zahlung", -1999, "Erfundener Laden", "B1"),
    line("10.07.2026", "Bankgutschrift auf PayPal-Konto", 1999, code="B2", rel="B1"),
    # Rate an PayPal, vom Bankkonto eingezogen
    line("15.07.2026", "Allgemeine Zahlung", -5000, "PayPal (Europe) S.à r.l. et Cie, SCA", "R1"),
    line("15.07.2026", "Bankgutschrift auf PayPal-Konto", 5000, code="R2", rel="R1"),
    line("20.07.2026", "Allgemeine Währungsumrechnung", -372, code="W1", rel="X"),
]).encode("utf-8-sig")


def test_report_marks_the_funding_rows():
    res = importers.analyze(REPORT, "Download.CSV")
    assert res["format"] == "PayPal" and res["count"] == 7
    legs = [r["purpose"] for r in res["rows"] if r["paypal_leg"]]
    assert len(legs) == 4 and all("PayPal-Konto" in p or "Käuferkredit" in p or "Währung" in p for p in legs)


def test_report_on_an_account_that_fetches_itself_adds_only_what_is_missing(db):
    acc = db.insert("accounts", {"name": "Erfundenes PayPal", "kind": "paypal", "eb_uid": "erfunden",
                                 "settlement_pattern": "paypal"})
    ledger.import_rows(db, acc, [
        {"booking_date": "2026-07-11", "amount_cents": -1999, "counterparty": "Erfundener Laden", "purpose": "x"},
        {"booking_date": "2026-07-15", "amount_cents": -5000, "counterparty": "PayPal (Europe) S.a r.l.", "purpose": "y"},
    ], "openbanking")
    done = ledger.import_rows(db, acc, importers.analyze(REPORT, "Download.CSV")["rows"], "datei")
    assert done["added"] == 1 and done["skipped"] == 6
    tx = db.one("SELECT amount_cents, counterparty, is_transfer FROM transactions WHERE id = ?", (done["ids"][0],))
    assert tx["amount_cents"] == -38800 and tx["counterparty"] == "Erfundenes Möbelhaus" and tx["is_transfer"] == 0


def test_report_on_an_account_without_fetch_keeps_everything_and_funding_is_a_transfer(db):
    acc = db.insert("accounts", {"name": "Erfundenes PayPal", "kind": "paypal", "settlement_pattern": "paypal"})
    done = ledger.import_rows(db, acc, importers.analyze(REPORT, "Download.CSV")["rows"], "datei")
    assert done["added"] == 7
    rows = db.query("SELECT amount_cents, is_transfer FROM transactions WHERE account_id = ? AND counterparty IS NULL",
                    (acc,))
    assert len(rows) == 4 and all(r["is_transfer"] == 1 for r in rows)
    spent = db.scalar("SELECT SUM(amount_cents) FROM transactions WHERE account_id = ? AND is_transfer = 0", (acc,))
    assert spent == -38800 - 1999


def test_payment_in_foreign_currency_gets_the_euro_amount():
    def row(what, cur, cents, name, code, rel):
        amount = f"{cents / 100:.2f}".replace(".", ",")
        return (f'"23.11.2026","02:43:28","Europe/Berlin","{what}","{cur}","{amount}","0,00","{amount}","0,00","{code}",'
                f'"","{name}","","","0,00","0,00","","{rel}"')

    report = "\n".join([
        HEAD,
        row("Zahlung per PayPal-Käuferkredit", "EUR", 17237, "", "E1", "U1"),
        row("Allgemeine Währungsumrechnung", "EUR", -17237, "", "E2", "U1"),
        row("PayPal Express-Zahlung", "USD", -18130, "Erfundener Shop", "U1", ""),
        row("Allgemeine Währungsumrechnung", "USD", 18130, "", "U2", "U1"),
    ]).encode("utf-8-sig")
    res = importers.analyze(report, "Download.CSV")
    assert res["skipped"] == {"Fremdwährung": 1}
    shop = [r for r in res["rows"] if r["counterparty"] == "Erfundener Shop"]
    assert len(shop) == 1 and shop[0]["amount_cents"] == -17237 and not shop[0]["paypal_leg"]
    assert all(r["paypal_leg"] for r in res["rows"] if not r["counterparty"])
