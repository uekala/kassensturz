"""Selbsttest des Kontostands – nur erfundene Daten."""
from datetime import date, timedelta

from kassensturz import ledger, services


def _account(db, name="Testkonto"):
    return db.insert("accounts", {"name": name, "kind": "giro"})


def _add(db, acc, day, cents, who="Erfundener Laden", purpose=None):
    ledger.import_rows(db, acc, [{"booking_date": day, "amount_cents": cents, "counterparty": who,
                                  "purpose": purpose if purpose is not None else f"Test {day} {cents}"}],
                       "openbanking")


def test_first_check_only_sets_the_starting_point(db):
    acc = _account(db)
    _add(db, acc, "2026-11-01", -5000)
    assert ledger.check_balance(db, acc, 100000, date(2026, 11, 1)) == 0
    assert ledger.balance_drift(db, acc, date(2026, 11, 20)) is None


def test_matching_transactions_explain_the_change(db):
    acc = _account(db)
    ledger.check_balance(db, acc, 100000, date(2026, 11, 1))
    _add(db, acc, "2026-11-01", -2500)   # am selben Tag nach dem ersten Abruf gebucht
    _add(db, acc, "2026-11-02", 30000)
    assert ledger.check_balance(db, acc, 127500, date(2026, 11, 2)) == 0
    assert ledger.check_balance(db, acc, 127500, date(2026, 11, 3)) == 0
    assert ledger.balance_drift(db, acc, date(2026, 11, 10)) is None


def test_missing_transaction_is_reported_after_three_days(db):
    acc = _account(db)
    ledger.check_balance(db, acc, 100000, date(2026, 11, 1))
    _add(db, acc, "2026-11-02", -1000)
    # Die Bank hat 49,99 € mehr abgezogen, als an Buchungen ankam.
    assert ledger.check_balance(db, acc, 94001, date(2026, 11, 2)) == -4999
    assert ledger.balance_drift(db, acc, date(2026, 11, 4)) is None
    ledger.check_balance(db, acc, 94001, date(2026, 11, 4))
    assert ledger.balance_drift(db, acc, date(2026, 11, 5)) == {"cents": -4999, "since": "2026-11-02"}


def test_pending_transaction_cancels_out_when_it_is_booked(db):
    acc = _account(db)
    ledger.check_balance(db, acc, 100000, date(2026, 11, 1))
    # Vorgemerkt: Der Bankstand ist schon niedriger, die Buchung fehlt noch.
    assert ledger.check_balance(db, acc, 98000, date(2026, 11, 2)) == -2000
    _add(db, acc, "2026-11-03", -2000)
    assert ledger.check_balance(db, acc, 98000, date(2026, 11, 3)) == 2000
    assert ledger.balance_drift(db, acc, date(2026, 11, 30)) is None


def test_drift_raises_an_alert_and_can_be_dismissed(client, db):
    acc = _account(db, "Testgiro")
    ledger.check_balance(db, acc, 100000, date(2026, 1, 1))
    ledger.check_balance(db, acc, 110000, date(2026, 1, 2))

    found = [a for a in services.alerts(db, services.build_summary(db)) if a["key"].startswith("drift:")]
    assert len(found) == 1
    assert found[0]["key"] == f"drift:{acc}:10000"
    assert found[0]["title"] == "Kontostand Testgiro passt nicht"
    assert "100,00 € mehr" in found[0]["text"]

    listed = next(a for a in client.get("/api/accounts").json() if a["id"] == acc)
    assert listed["drift_cents"] == 10000 and listed["drift_since"] == "2026-01-02"

    assert client.post(f"/api/accounts/{acc}/balance-check/reset").status_code == 200
    assert ledger.balance_drift(db, acc) is None
    assert not [a for a in services.alerts(db, services.build_summary(db)) if a["key"].startswith("drift:")]


def test_checks_are_trimmed_and_removed_with_the_account(db):
    acc = _account(db)
    for day in range(1, 29):
        for _ in range(3):
            ledger.check_balance(db, acc, 100000, date(2026, 10, day))
    assert db.scalar("SELECT COUNT(*) FROM balance_checks") == ledger.DRIFT_KEEP
    ledger.delete_account(db, acc)
    assert db.scalar("SELECT COUNT(*) FROM balance_checks") == 0


def test_paypal_pay_later_does_not_count_as_drift(db):
    """PayPal-Raten zieht PayPal direkt vom Girokonto ein; der PayPal-Kontostand bleibt bei 0."""
    pp = db.insert("accounts", {"name": "Test-PayPal", "kind": "paypal"})
    ledger.check_balance(db, pp, 0, date(2026, 12, 1))
    _add(db, pp, "2026-12-01", -15872, "PayPal (Europe) S.à r.l. et Cie, S.C.A.")
    _add(db, pp, "2026-12-02", -31976, "Bezahlung nach 30 Tagen")
    _add(db, pp, "2026-12-02", 9000, "Erfundene Person")
    _add(db, pp, "2026-12-02", -6277, "Erfundener Marktplatz")
    _add(db, pp, "2026-12-02", -2723, "Erfundene Bank")              # Rest aufs Bankkonto
    assert ledger.check_balance(db, pp, 0, date(2026, 12, 2)) == 0
    assert ledger.balance_drift(db, pp, date(2026, 12, 10)) is None


def test_pay_later_words_still_count_on_other_accounts(db):
    acc = _account(db)
    ledger.check_balance(db, acc, 100000, date(2026, 12, 1))
    _add(db, acc, "2026-12-02", -15872, "PayPal Ratenzahlung")
    assert ledger.check_balance(db, acc, 84128, date(2026, 12, 2)) == 0


def test_paypal_installment_is_a_transfer(db):
    """Die Rate tilgt einen Kauf, der schon als Ausgabe zählt – sie selbst ist keine zweite Ausgabe."""
    pp = db.insert("accounts", {"name": "Test-PayPal", "kind": "paypal"})
    _add(db, pp, "2026-12-01", -15872, "PayPal (Europe) S.à r.l. et Cie, S.C.A.")
    _add(db, pp, "2026-12-01", -6277, "Erfundener Marktplatz")
    rows = {r["counterparty"]: r for r in db.query("SELECT counterparty, is_transfer FROM transactions")}
    assert rows["PayPal (Europe) S.à r.l. et Cie, S.C.A."]["is_transfer"] == 1
    assert rows["Erfundener Marktplatz"]["is_transfer"] == 0


def test_paypal_merchant_pay_later_is_expense_and_counts_in_balance(db):
    """Händlerkauf mit „Pay later“ im Verwendungszweck ist Ausgabe, keine Umbuchung."""
    pp = db.insert("accounts", {"name": "Test-PayPal", "kind": "paypal"})
    ledger.check_balance(db, pp, 10000, date(2026, 12, 1))
    _add(db, pp, "2026-12-02", -4999, "Erfundener Händler", purpose="Kauf Pay later")
    row = db.one("SELECT is_transfer, rule_ref FROM transactions WHERE counterparty = ?",
                 ("Erfundener Händler",))
    assert row["is_transfer"] == 0
    assert row["rule_ref"] != "paypal-credit"
    assert ledger.check_balance(db, pp, 5001, date(2026, 12, 2)) == 0
    assert ledger.balance_drift(db, pp, date(2026, 12, 10)) is None


# --- Buchungen, die die Bank erst für einen späteren Tag ausweist -----------------------------------------

def _shown(db, acc):
    return ledger.current_balance(db, db.one("SELECT * FROM accounts WHERE id = ?", (acc,)))


def test_holiday_bookings_are_not_counted_twice(db):
    """Am Feiertag: Die Bank nennt den nächsten Bankarbeitstag, der Kontostand ist aber schon der neue."""
    acc, holiday = _account(db), date(2027, 1, 1)
    ledger.set_bank_balance(db, acc, 100000, "2026-12-31", date(2026, 12, 31))
    _add(db, acc, "2027-01-04", 80000)
    _add(db, acc, "2027-01-04", -130000)
    ledger.set_bank_balance(db, acc, 50000, "2027-01-01", holiday)
    assert _shown(db, acc) == 50000
    # Eine weitere Überweisung am selben Tag, und danach ein Abruf ohne etwas Neues.
    _add(db, acc, "2027-01-04", -3000)
    for _ in range(2):
        ledger.set_bank_balance(db, acc, 47000, "2027-01-01", holiday)
        assert _shown(db, acc) == 47000
    # Am Buchungstag selbst ändert sich nichts mehr.
    ledger.set_bank_balance(db, acc, 47000, "2027-01-04", date(2027, 1, 4))
    assert _shown(db, acc) == 47000
    assert ledger.balance_drift(db, acc, date(2027, 1, 20)) is None


def test_later_bookings_still_count_when_the_bank_has_not_included_them(db):
    acc, today = _account(db), date(2027, 1, 1)
    ledger.set_bank_balance(db, acc, 100000, "2026-12-31", date(2026, 12, 31))
    _add(db, acc, "2027-01-04", -20000)
    for _ in range(2):   # auch der zweite Abruf ohne neue Buchung bleibt dabei
        ledger.set_bank_balance(db, acc, 100000, "2027-01-01", today)
        assert _shown(db, acc) == 80000
    ledger.set_bank_balance(db, acc, 80000, "2027-01-04", date(2027, 1, 4))
    assert _shown(db, acc) == 80000


def test_later_bookings_that_fall_due_one_after_the_other(db):
    acc = _account(db)
    ledger.set_bank_balance(db, acc, 100000, "2027-01-01", date(2027, 1, 1))
    _add(db, acc, "2027-01-04", -20000)
    ledger.set_bank_balance(db, acc, 100000, "2027-01-02", date(2027, 1, 2))
    _add(db, acc, "2027-01-06", -30000)
    ledger.set_bank_balance(db, acc, 100000, "2027-01-03", date(2027, 1, 3))
    assert _shown(db, acc) == 50000
    ledger.set_bank_balance(db, acc, 80000, "2027-01-04", date(2027, 1, 4))
    assert _shown(db, acc) == 50000
    ledger.set_bank_balance(db, acc, 50000, "2027-01-06", date(2027, 1, 6))
    assert _shown(db, acc) == 50000


def test_pending_payment_booked_for_a_later_day_counts_once(db):
    acc = _account(db)
    ledger.set_bank_balance(db, acc, 100000, "2026-12-31", date(2026, 12, 31))
    ledger.set_bank_balance(db, acc, 98000, "2027-01-01", date(2027, 1, 1))   # vorgemerkt, die Buchung fehlt noch
    _add(db, acc, "2027-01-04", -2000)
    for _ in range(2):
        ledger.set_bank_balance(db, acc, 98000, "2027-01-02", date(2027, 1, 2))
        assert _shown(db, acc) == 98000


def test_an_old_drift_of_the_same_size_does_not_matter(db):
    acc = _account(db)
    ledger.set_bank_balance(db, acc, 100000, "2026-12-01", date(2026, 12, 1))
    ledger.set_bank_balance(db, acc, 102000, "2026-12-10", date(2026, 12, 10))   # 20 € ungeklärt
    _add(db, acc, "2027-01-04", -2000)
    ledger.set_bank_balance(db, acc, 100000, "2027-01-01", date(2027, 1, 1))     # im Stand schon enthalten
    assert _shown(db, acc) == 100000


def test_balance_of_an_earlier_day_gets_later_bookings_added(db):
    """Manche Banken melden den Schlussstand von gestern. Was heute gebucht ist, kommt dann wie bisher dazu."""
    acc, today = _account(db), date(2026, 11, 3)
    ledger.set_bank_balance(db, acc, 100000, "2026-11-01", date(2026, 11, 2))
    _add(db, acc, "2026-11-03", -4000)
    ledger.set_bank_balance(db, acc, 100000, "2026-11-02", today)
    assert _shown(db, acc) == 96000


def test_first_fetch_on_a_holiday_shows_the_bank_balance(db):
    acc = _account(db)
    _add(db, acc, "2027-01-04", -5000)
    ledger.set_bank_balance(db, acc, 95000, "2027-01-01", date(2027, 1, 1))
    assert _shown(db, acc) == 95000


def test_bookings_added_by_hand_do_not_touch_the_bank_balance(db):
    acc, today = _account(db), date(2027, 1, 1)
    ledger.set_bank_balance(db, acc, 100000, "2026-12-31", date(2026, 12, 31))
    ledger.import_rows(db, acc, [{"booking_date": "2027-01-10", "amount_cents": -1500, "counterparty": "Von Hand"}], "hand")
    ledger.set_bank_balance(db, acc, 100000, "2027-01-01", today)
    assert _shown(db, acc) == 98500


def test_history_ends_with_the_balance_shown_on_a_holiday(db):
    acc, today = _account(db), date.today()

    def day(n):
        return (today + timedelta(days=n)).isoformat()

    _add(db, acc, day(-40), 100)
    ledger.set_bank_balance(db, acc, 100000, day(-1), today - timedelta(days=1))
    _add(db, acc, day(3), -50000)
    ledger.set_bank_balance(db, acc, 50000, day(0), today)
    assert _shown(db, acc) == 50000
    assert ledger.balance_series(db, [acc], today - timedelta(days=1), today) == [(day(-1), 100000), (day(0), 50000)]
    assert ledger.net_worth_history(db, 1, today)[-1] == {"date": day(0), "cents": 50000}
