"""Überträge an sich selbst ohne Gegen-IBAN – nur erfundene Daten."""
from kassensturz import categorize, ledger


def _cat(db, name, kind="expense"):
    return db.insert("categories", {"name": name, "kind": kind})


def _tx(db, account, cents):
    return db.one("SELECT is_transfer, rule_ref, category_id FROM transactions WHERE account_id = ? AND amount_cents = ?",
                  (account, cents))


def _learn_loan(db):
    loan = _cat(db, "Testkredit")
    db.insert("learned_categories", {"key": "erika beispiel", "sign": "out", "category_id": loan})
    return loan


def test_transfer_between_own_accounts_found_by_counter_booking(client, db):
    """CSV der einen Bank ohne IBAN, Open Banking der anderen: der Übertrag zählt nicht als Ausgabe."""
    _learn_loan(db)
    giro = db.insert("accounts", {"name": "Gehaltskonto", "kind": "giro"})
    second = db.insert("accounts", {"name": "Zweitkonto", "kind": "giro"})
    ledger.import_rows(db, giro, [{"booking_date": "2026-12-08", "amount_cents": -200000,
                                   "counterparty": "ERIKA BEISPIEL", "purpose": "Übertrag"}], "datei")
    assert _tx(db, giro, -200000)["is_transfer"] == 0      # Gegenbuchung noch nicht da
    ledger.import_rows(db, second, [{"booking_date": "2026-12-09", "amount_cents": 200000,
                                     "counterparty": "Erika Beispiel", "purpose": "Übertrag"}], "openbanking")

    assert tuple(_tx(db, giro, -200000).values())[:2] == (1, "own-pair")
    assert tuple(_tx(db, second, 200000).values())[:2] == (1, "own-pair")


def test_no_pair_for_other_names_far_dates_or_small_nameless(client, db):
    a = db.insert("accounts", {"name": "A", "kind": "giro"})
    b = db.insert("accounts", {"name": "B", "kind": "giro"})
    ledger.import_rows(db, a, [
        {"booking_date": "2026-12-01", "amount_cents": -4999, "counterparty": "Erfundener Laden", "purpose": "Kauf"},
        {"booking_date": "2026-12-01", "amount_cents": -7000, "counterparty": "Max Muster", "purpose": "x"},
        {"booking_date": "2026-12-01", "amount_cents": -30000, "counterparty": "Erika Beispiel", "purpose": "x"},
    ], "datei")
    ledger.import_rows(db, b, [
        {"booking_date": "2026-12-02", "amount_cents": 4999, "counterparty": "", "purpose": "Erstattung"},
        {"booking_date": "2026-12-02", "amount_cents": 7000, "counterparty": "Erika Beispiel", "purpose": "x"},
        {"booking_date": "2026-12-20", "amount_cents": 30000, "counterparty": "Erika Beispiel", "purpose": "x"},
    ], "datei")
    categorize.recategorize(db)
    assert db.scalar("SELECT COUNT(*) FROM transactions WHERE rule_ref = 'own-pair'") == 0


def test_card_payoff_to_own_name_is_a_transfer(client, db):
    """Ausgleich der Kartenabrechnung an die Karten-IBAN auf den eigenen Namen, die Karte nur als PDF-Import."""
    loan = _learn_loan(db)
    giro = db.insert("accounts", {"name": "Giro", "kind": "giro"})
    second = db.insert("accounts", {"name": "Tagesgeld", "kind": "giro"})
    card = db.insert("accounts", {"name": "Testkarte", "kind": "kreditkarte", "balance_cents": -601920,
                                  "balance_date": "2026-12-03"})
    ledger.import_rows(db, second, [{"booking_date": "2026-12-08", "amount_cents": -200000,
                                     "counterparty": "Erika Beispiel", "purpose": "x"}], "datei")
    ledger.import_rows(db, giro, [
        {"booking_date": "2026-12-08", "amount_cents": 200000, "counterparty": "Erika Beispiel", "purpose": "x"},
        {"booking_date": "2026-12-09", "amount_cents": -601920, "counterparty": "UEMIT BEISPIEL", "purpose": "Karte"},
        {"booking_date": "2026-12-09", "amount_cents": -601920, "counterparty": "Erika Beispiel", "purpose": "Karte"},
        {"booking_date": "2026-12-10", "amount_cents": -18000, "counterparty": "Erika Beispiel", "purpose": "Rate"},
    ], "datei")
    categorize.recategorize(db)

    rows = db.query("SELECT counterparty, amount_cents, is_transfer, rule_ref, category_id FROM transactions "
                    "WHERE account_id = ? AND amount_cents < 0 ORDER BY id", (giro,))
    by = {(r["counterparty"], r["amount_cents"]): r for r in rows}
    assert by[("Erika Beispiel", -601920)]["rule_ref"] == f"settlement:{card}"
    assert by[("UEMIT BEISPIEL", -601920)]["is_transfer"] == 0      # fremder Name: kein Kartenausgleich
    assert by[("Erika Beispiel", -18000)]["category_id"] == loan    # andere Beträge an sich selbst wie gelernt


def test_locked_category_is_kept(client, db):
    hobby = _cat(db, "Testhobby")
    a = db.insert("accounts", {"name": "A", "kind": "giro"})
    b = db.insert("accounts", {"name": "B", "kind": "giro"})
    ledger.import_rows(db, a, [{"booking_date": "2026-12-01", "amount_cents": -100000, "counterparty": "Erika Beispiel",
                                "purpose": "x"}], "datei")
    db.execute("UPDATE transactions SET category_id = ?, category_locked = 1", (hobby,))
    ledger.import_rows(db, b, [{"booking_date": "2026-12-01", "amount_cents": 100000, "counterparty": "Erika Beispiel",
                                "purpose": "x"}], "datei")
    assert _tx(db, a, -100000)["category_id"] == hobby
    assert _tx(db, b, 100000)["is_transfer"] == 1


def test_card_payment_pairs_with_card_side_whatever_the_names(client, db):
    """Ausgleich vom Girokonto an die Karten-IBAN, auf der Karte als „Einzahlung“ aus dem Umsatzexport."""
    loan = _learn_loan(db)
    giro = db.insert("accounts", {"name": "Giro", "kind": "giro"})
    card = db.insert("accounts", {"name": "Testkarte", "kind": "kreditkarte"})
    ledger.import_rows(db, giro, [{"booking_date": "2026-12-09", "amount_cents": -601920,
                                   "counterparty": "Erika Beispiel", "purpose": "Karte"}], "openbanking")
    assert _tx(db, giro, -601920)["category_id"] == loan
    ledger.import_rows(db, card, [{"booking_date": "2026-12-10", "amount_cents": 601920, "counterparty": "Einzahlung",
                                   "booking_text": "payment"}], "datei")

    assert _tx(db, card, 601920)["is_transfer"] == 1
    assert tuple(_tx(db, giro, -601920).values())[:2] == (1, f"settlement:{card}")
