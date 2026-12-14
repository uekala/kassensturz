from datetime import date, timedelta

from kassensturz.contracts import deadline_for, detect, next_after, paid_at_month_end, upcoming
from kassensturz.db import now_iso
from kassensturz.util import add_months, at_month_end, is_bank_day, last_bank_day


def _add_account(db):
    return db.insert(
        "accounts",
        {"name": "Girokonto", "kind": "giro", "created": now_iso()},
    )


def _add_monthly_payments(db, account_id, amounts):
    dates = [date.today() - timedelta(days=120 - 30 * i) for i in range(4)]
    for booking_date in dates:
        for amount in amounts:
            db.insert(
                "transactions",
                {
                    "account_id": account_id,
                    "booking_date": booking_date.isoformat(),
                    "amount_cents": -amount,
                    "counterparty": "Beispiel Anbieter",
                    "purpose": "Monatliche Zahlung",
                    "created": now_iso(),
                },
            )


def test_same_day_payments_are_not_summed_into_one_contract(db):
    account_id = _add_account(db)
    _add_monthly_payments(db, account_id, [3000, 7000])

    result = detect(db)

    contracts = db.query(
        "SELECT amount_cents, count, interval FROM contracts ORDER BY amount_cents"
    )
    assert result["found"] == 2
    assert [row["amount_cents"] for row in contracts] == [-7000, -3000]
    assert [row["count"] for row in contracts] == [4, 4]
    assert {row["interval"] for row in contracts} == {"monatlich"}
    assert db.scalar(
        "SELECT COUNT(*) FROM transactions WHERE contract_key IS NOT NULL"
    ) == 8


def test_identical_same_day_payments_count_once_per_due_date(db):
    account_id = _add_account(db)
    _add_monthly_payments(db, account_id, [5000, 5000])

    result = detect(db)

    contract = db.one("SELECT amount_cents, count, interval FROM contracts")
    assert result["found"] == 1
    assert contract == {
        "amount_cents": -5000,
        "count": 4,
        "interval": "monatlich",
    }
    assert db.scalar(
        "SELECT COUNT(*) FROM transactions WHERE contract_key IS NOT NULL"
    ) == 8



def test_cancellation_deadline_is_calculated_from_contract_end_and_notice_period():
    assert deadline_for({"contract_end": "2027-01-31", "notice_months": 1}) == "2026-12-31"


def test_cancellation_deadline_is_missing_without_complete_contract_data():
    assert deadline_for({"contract_end": "2027-01-31", "notice_months": None}) is None
    assert deadline_for({"contract_end": None, "notice_months": 1}) is None


def test_confirmed_contracts_disappear_with_their_deleted_account(db):
    from kassensturz import demo, ledger

    demo.load_demo(db)
    detect(db)
    detected = db.query("SELECT key, account_id FROM contracts WHERE manual = 0")
    assert detected
    db.execute("UPDATE contracts SET status = 'confirmed', notes = 'Testnotiz' WHERE manual = 0")

    for account in db.query("SELECT id FROM accounts"):
        ledger.delete_account(db, account["id"])
    detect(db)

    assert db.scalar("SELECT COUNT(*) FROM contracts WHERE manual = 0") == 0


def test_a_small_payment_from_the_employer_does_not_become_the_salary(db):
    """Gehalt und eine Erstattung über 30 € vom selben Absender: erwartet wird weiter das Gehalt."""
    account_id = _add_account(db)
    today = date.today()
    for back in range(6, 0, -1):
        db.insert("transactions", {"account_id": account_id, "booking_date": (today - timedelta(days=30 * back)).isoformat(),
                                   "amount_cents": 245000, "counterparty": "Musterstadt Verwaltung",
                                   "purpose": f"Lohn/Gehalt {back}", "created": now_iso()})
    db.insert("transactions", {"account_id": account_id, "booking_date": (today - timedelta(days=24)).isoformat(),
                               "amount_cents": 3000, "counterparty": "Musterstadt Verwaltung", "purpose": "Erstattung",
                               "created": now_iso()})

    detect(db)

    salary = db.one("SELECT * FROM contracts WHERE key = 'name:musterstadt verwaltung:in'")
    assert (salary["kind"], salary["interval"], salary["amount_cents"]) == ("income", "monatlich", 245000)
    assert salary["count"] == 6 and salary["prev_amount_cents"] is None
    assert salary["last_date"] == (today - timedelta(days=30)).isoformat()
    # Die Erstattung gehört zu keinem Vertrag; eine höhere Sonderzahlung bliebe in der Reihe.
    assert db.scalar("SELECT contract_key FROM transactions WHERE amount_cents = 3000") is None


def _salaries(db, account_id, amounts):
    today = date.today()
    for back, amount in zip(range(len(amounts), 0, -1), amounts, strict=True):
        db.insert("transactions", {"account_id": account_id, "booking_date": (today - timedelta(days=30 * back - 20)).isoformat(),
                                   "amount_cents": amount, "counterparty": "Musterstadt Verwaltung",
                                   "purpose": f"Lohn/Gehalt {back}", "created": now_iso()})


def test_a_bonus_month_is_not_the_new_salary(db):
    """Nach dem Monat mit Weihnachtsgeld erwartet die Prognose wieder das übliche Gehalt."""
    account_id = _add_account(db)
    _salaries(db, account_id, [245000] * 5 + [430000])

    detect(db)

    salary = db.one("SELECT * FROM contracts WHERE key = 'name:musterstadt verwaltung:in'")
    assert (salary["amount_cents"], salary["prev_amount_cents"], salary["count"]) == (245000, None, 6)


def test_a_raise_becomes_the_salary_once_it_stays(db):
    account_id = _add_account(db)
    _salaries(db, account_id, [245000] * 5 + [251000])       # kleine Erhöhung: gilt sofort
    detect(db)
    assert db.scalar("SELECT amount_cents FROM contracts WHERE key = 'name:musterstadt verwaltung:in'") == 251000

    db.execute("DELETE FROM transactions")
    _salaries(db, account_id, [245000] * 4 + [330000, 330000])   # großer Sprung, der bleibt
    detect(db)
    assert db.scalar("SELECT amount_cents FROM contracts WHERE key = 'name:musterstadt verwaltung:in'") == 330000


def test_month_end_salary_is_expected_on_the_last_bank_day():
    """Gehalt zum Monatsende: Der Termin rückt nicht von Monat zu Monat vor."""
    monthly = "monatlich"
    assert next_after(date(2026, 2, 27), monthly, True) == date(2026, 3, 31)      # Freitag vor dem 28.: wieder Monatsende
    assert next_after(date(2026, 11, 30), monthly, True) == date(2026, 12, 30)    # Silvester buchen die Banken nicht
    assert next_after(date(2026, 12, 30), monthly, True) == date(2027, 1, 29)     # 31.01.2027 ist ein Sonntag
    assert next_after(date(2027, 2, 26), monthly, True) == date(2027, 3, 31)
    assert next_after(date(2027, 12, 23), monthly, True) == date(2028, 1, 31)     # einmal früher: weiter Monatsende
    assert next_after(date(2026, 2, 27), monthly) == date(2026, 3, 27)            # ohne Monatsende wie bisher

    assert paid_at_month_end([date(2026, 9, 30), date(2026, 10, 30), date(2026, 11, 30)])
    assert paid_at_month_end([date(2026, 10, 30), date(2026, 11, 30), date(2026, 12, 18)])
    assert not paid_at_month_end([date(2026, 9, 15), date(2026, 10, 15), date(2026, 11, 16)])
    assert not paid_at_month_end([date(2026, 9, 1), date(2026, 10, 1), date(2026, 11, 2)])
    # Fester Zahltag 27./28.: liegt oft ≤4 Kalendertage vor Monatsende, ist aber kein Monatsende-Gehalt.
    assert not paid_at_month_end([date(2026, m, 27) for m in range(1, 7)])
    assert not paid_at_month_end([date(2026, m, 28) for m in (1, 3, 4, 5, 6, 7)])


def test_ascension_and_whit_monday_are_not_bank_days():
    """Christi Himmelfahrt und Pfingstmontag: kein Bankarbeitstag; letzter Banktag rückt vor."""
    assert not is_bank_day(date(2025, 5, 29))   # Himmelfahrt 2025
    assert not is_bank_day(date(2026, 5, 14))   # Himmelfahrt 2026
    assert not is_bank_day(date(2004, 5, 31))   # Pfingstmontag = Monatsletzter
    assert last_bank_day(date(2004, 5, 1)) == date(2004, 5, 28)
    assert paid_at_month_end([date(2004, 3, 31), date(2004, 4, 30), date(2004, 5, 28)])
    assert next_after(date(2004, 4, 30), "monatlich", True) == date(2004, 5, 28)


def test_german_unity_day_is_not_a_bank_day():
    """3. Oktober (Tag der Deutschen Einheit): bundesweit bankfrei, auch an einem Werktag."""
    assert not is_bank_day(date(2025, 10, 3))   # Freitag
    assert not is_bank_day(date(2023, 10, 3))   # Dienstag
    assert is_bank_day(date(2025, 10, 2))
    assert is_bank_day(date(2025, 10, 6))


def test_pay_day_27_or_28_counts_as_month_end_only_on_the_last_bank_day():
    """paid_at_month_end nutzt at_month_end: Der 27./28. zählt nur, wenn danach kein Bankarbeitstag mehr kommt."""
    assert at_month_end(date(2026, 2, 27))      # 28.02.2026 ist ein Samstag
    assert at_month_end(date(2025, 11, 28))     # 29./30.11.2025 Wochenende
    assert not at_month_end(date(2026, 8, 28))  # 31.08.2026 ist ein Montag
    for days in (
        [date(2025, 11, 28), date(2026, 2, 27), date(2026, 3, 31)],
        [date(2026, 2, 27), date(2026, 8, 28), date(2026, 10, 28)],
        [date(2026, m, 27) for m in range(1, 7)],
    ):
        expected = sum(map(at_month_end, days)) * 3 >= len(days) * 2
        assert paid_at_month_end(days) is expected
    assert paid_at_month_end([date(2025, 11, 28), date(2026, 2, 27), date(2026, 3, 31)])
    assert not paid_at_month_end([date(2026, 2, 27), date(2026, 8, 28), date(2026, 10, 28)])


def test_detected_month_end_salary_is_forecast_at_month_end(db):
    """Gehalt kommt am Monatsletzten oder am Werktag davor; erwartet wird es zum nächsten Monatsende, nie am 1."""
    account_id = _add_account(db)
    today = date.today()
    first = date(today.year, today.month, 1)
    for day in (last_bank_day(add_months(first, -back)) for back in range(6, 0, -1)):
        db.insert("transactions", {"account_id": account_id, "booking_date": day.isoformat(), "amount_cents": 358633,
                                   "counterparty": "Musterstadt Verwaltung", "purpose": "Bezuege", "created": now_iso()})

    detect(db)

    salary = db.one("SELECT * FROM contracts WHERE key = 'name:musterstadt verwaltung:in'")
    assert salary["next_due"] == last_bank_day(first).isoformat()
    coming = [u["date"] for u in upcoming(db, today, today + timedelta(days=95)) if u["key"] == salary["key"] and not u["overdue"]]
    assert coming and all(date.fromisoformat(d) == last_bank_day(date.fromisoformat(d)) for d in coming)
    assert not any(d.endswith("-01") for d in coming)


def test_fixed_pay_day_27_is_not_forecast_as_month_end(db):
    """Gehalt immer am 27.: nächster Termin bleibt der 27., nicht der letzte Bankarbeitstag."""
    account_id = _add_account(db)
    # Sechs feste 27.: relative zum Testtag, damit die Erkennung im Lookback bleibt.
    anchor = date.today().replace(day=1)
    days = [add_months(anchor, -back).replace(day=27) for back in range(6, 0, -1)]
    for day in days:
        db.insert("transactions", {"account_id": account_id, "booking_date": day.isoformat(),
                                   "amount_cents": 280000, "counterparty": "Musterstadt Verwaltung",
                                   "purpose": "Bezuege", "created": now_iso()})

    detect(db)

    salary = db.one("SELECT * FROM contracts WHERE key = 'name:musterstadt verwaltung:in'")
    expected = add_months(days[-1], 1)
    month_end_due = last_bank_day(add_months(days[-1].replace(day=1), 1))
    assert salary["next_due"] == expected.isoformat()
    if expected != month_end_due:
        assert salary["next_due"] != month_end_due.isoformat()


def test_a_side_job_mid_month_does_not_end_the_period_until_the_salary(db, monkeypatch):
    """Hauptgehalt zum Monatsende, Nebenjob am 15.: „bis zum nächsten Gehalt“ reicht bis zum Hauptgehalt."""
    from kassensturz.contracts import list_contracts, main_income_key

    from kassensturz import analytics

    account_id = _add_account(db)
    today = date.today()
    soon = today + timedelta(days=5)
    later = today + timedelta(days=20)
    for key, name, cents, due in (("manual:haupt", "Stadt Beispielstadt", 285000, later),
                                  ("manual:neben", "Nebenjob", 45000, soon)):
        db.insert("contracts", {"key": key, "name": name, "counterparty": name, "kind": "income", "interval": "monatlich",
                                "amount_cents": cents, "next_due": due.isoformat(), "account_id": account_id,
                                "status": "confirmed", "active": 1, "manual": 1, "count": 0, "updated": now_iso()})
    assert main_income_key(db, [c for c in list_contracts(db)]) == "manual:haupt"
    result = analytics.forecast(db)
    assert result["period_end"] == (later - timedelta(days=1)).isoformat()
    assert result["fixed_in_cents"] == 45000

    db.set_setting("main_income", "manual:neben")
    assert analytics.forecast(db)["period_end"] == (soon - timedelta(days=1)).isoformat()


def test_a_varying_salary_is_found_after_two_months(db):
    account_id = _add_account(db)
    gehalt = db.scalar("SELECT id FROM categories WHERE builtin_key = 'gehalt'")
    first = date.today().replace(day=1)
    for back, cents in ((2, 61000), (1, 74500)):
        db.insert("transactions", {"account_id": account_id, "amount_cents": cents, "counterparty": "Stadt Musterhausen",
                                   "booking_date": last_bank_day(add_months(first, -back)).isoformat(),
                                   "purpose": "Entgelt", "category_id": gehalt, "created": now_iso()})
    # Ohne Kategorie Gehalt wären zwei Eingänge zu wenig.
    db.insert("transactions", {"account_id": account_id, "amount_cents": 5000, "counterparty": "Freund",
                               "booking_date": last_bank_day(add_months(first, -1)).isoformat(), "created": now_iso()})
    db.insert("transactions", {"account_id": account_id, "amount_cents": 5000, "counterparty": "Freund",
                               "booking_date": last_bank_day(add_months(first, -2)).isoformat(), "created": now_iso()})

    detect(db)

    salary = db.one("SELECT * FROM contracts WHERE key = 'name:stadt musterhausen:in'")
    assert salary and salary["interval"] == "monatlich" and salary["active"] == 1
    assert salary["next_due"] == last_bank_day(first).isoformat()
    assert db.one("SELECT * FROM contracts WHERE key = 'name:freund:in'") is None


def test_main_income_can_be_chosen_in_the_web(client, db):
    """Wie in der App: Im Web zeigt die Vertragsliste das Hauptgehalt und lässt ein anderes wählen."""
    account_id = _add_account(db)
    today = date.today()
    for key, name, cents in (("manual:haupt", "Stadt Beispielstadt", 285000), ("manual:zweit", "Stadt Musterdorf", 120000)):
        db.insert("contracts", {"key": key, "name": name, "counterparty": name, "kind": "income", "interval": "monatlich",
                                "amount_cents": cents, "next_due": (today + timedelta(days=10)).isoformat(),
                                "account_id": account_id, "status": "confirmed", "active": 1, "manual": 1, "count": 0,
                                "updated": now_iso()})
    listing = client.get("/api/contracts").json()
    assert listing["main_income"] == "manual:haupt"
    assert {c["key"]: c["main_income"] for c in listing["items"]} == {"manual:haupt": True, "manual:zweit": False}

    assert client.patch("/api/contracts/manual:zweit", json={"main_income": True}).status_code == 200
    assert client.get("/api/contracts").json()["main_income"] == "manual:zweit"
    assert client.patch("/api/contracts/manual:zweit", json={"main_income": False}).status_code == 400


def _contract(next_due, interval="monatlich", kind="expense"):
    return {"key": "k", "name": "Miete", "amount_cents": -50000, "kind": kind, "account_id": 1, "interval": interval,
            "next_due": next_due, "status": "confirmed", "active": True, "manual": False}


def test_a_contract_on_the_31st_returns_to_the_31st_after_february():
    """31.01. → 28.02. → 31.03., nicht dauerhaft auf den 28. gerutscht."""
    got = [u["date"] for u in upcoming(None, date(2027, 1, 1), date(2027, 5, 31), [_contract("2027-01-31")])]
    assert got == ["2027-01-31", "2027-02-28", "2027-03-31", "2027-04-30", "2027-05-31"]


def test_a_contract_on_the_30th_and_a_quarterly_on_the_29th_keep_their_day():
    got = [u["date"] for u in upcoming(None, date(2027, 1, 1), date(2027, 4, 30), [_contract("2027-01-30")])]
    assert got == ["2027-01-30", "2027-02-28", "2027-03-30", "2027-04-30"]
    got = [u["date"] for u in upcoming(None, date(2027, 1, 1), date(2027, 12, 31),
                                       [_contract("2027-11-29", "vierteljährlich")])]
    assert got == ["2027-11-29"]
    got = [u["date"] for u in upcoming(None, date(2027, 1, 1), date(2028, 12, 31),
                                       [_contract("2027-11-29", "vierteljährlich")])]
    assert got == ["2027-11-29", "2028-02-29", "2028-05-29", "2028-08-29", "2028-11-29"]


def test_an_overdue_contract_on_the_31st_keeps_its_day_after_the_catch_up():
    got = [u["date"] for u in upcoming(None, date(2027, 3, 1), date(2027, 4, 30), [_contract("2027-01-31")])]
    assert got == ["2027-03-31", "2027-04-30"]


def test_ordinary_days_stay_as_before():
    got = [u["date"] for u in upcoming(None, date(2027, 1, 1), date(2027, 3, 31), [_contract("2027-01-15")])]
    assert got == ["2027-01-15", "2027-02-15", "2027-03-15"]
    got = [u["date"] for u in upcoming(None, date(2027, 1, 1), date(2027, 1, 31), [_contract("2027-01-05", "wöchentlich")])]
    assert got == ["2027-01-05", "2027-01-12", "2027-01-19", "2027-01-26"]
