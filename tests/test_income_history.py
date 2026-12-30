"""Einkommen der letzten zwölf Monate für die App. Nur erfundene Daten."""
from datetime import date

from kassensturz import household, mobile_read

TODAY = date(2026, 12, 15)


def _tx(db, account, day, cents, **extra):
    return db.insert("transactions", {"account_id": account, "booking_date": day, "amount_cents": cents,
                                      "hash": f"{account}-{day}-{cents}", **extra})


def _contract(db, key, status="detected", kind="income", active=1):
    db.insert("contracts", {"key": key, "name": key, "kind": kind, "status": status, "active": active,
                            "interval": "monatlich", "amount_cents": 100000 if kind == "income" else -1000})


def _months(result):
    return {m["month"]: m["cents"] for m in result["months"] if m["cents"]}


def test_history_counts_incomes_once_and_leaves_hidden_ones_out(db):
    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    salary = db.scalar("SELECT id FROM categories WHERE builtin_key = 'gehalt'")
    other = db.scalar("SELECT id FROM categories WHERE builtin_key = 'sonstige_einnahmen'")
    _contract(db, "job")
    _contract(db, "beendet", active=0)
    _contract(db, "weg", status="ignored")
    _tx(db, acc, "2025-12-30", 999900, contract_key="job", category_id=salary)  # vor dem Zeitraum
    _tx(db, acc, "2026-01-30", 200000, contract_key="job", category_id=salary)
    _tx(db, acc, "2026-02-27", 210000, contract_key="job", category_id=other)
    _tx(db, acc, "2026-02-10", 30000, contract_key="beendet", category_id=other)
    _tx(db, acc, "2026-03-05", 50000, category_id=salary)  # Nachzahlung ohne Reihe
    _tx(db, acc, "2026-03-06", 70000, contract_key="weg", category_id=salary)
    _tx(db, acc, "2026-03-07", 80000, category_id=other)
    _tx(db, acc, "2026-03-08", 90000, contract_key="job", category_id=salary, is_transfer=1)
    _tx(db, acc, "2026-03-09", -4000, category_id=salary)
    split = _tx(db, acc, "2026-04-30", 220000, contract_key="job", category_id=salary)
    db.insert("splits", {"tx_id": split, "amount_cents": 20000, "category_id": other})

    result = mobile_read.get_income_history(db, today=TODAY)
    assert len(result["months"]) == 12
    assert result["months"][0]["month"] == "2026-01" and result["months"][-1]["month"] == "2026-12"
    assert _months(result) == {"2026-01": 200000, "2026-02": 240000, "2026-03": 50000, "2026-04": 220000}
    # Januar bis November; der leere laufende Monat zählt noch nicht.
    assert result["average_cents"] == round(710000 / 11)

    _tx(db, acc, "2026-12-14", 220000, contract_key="job")
    assert mobile_read.get_income_history(db, today=TODAY)["average_cents"] == round(930000 / 12)


def test_average_starts_with_the_first_income(db):
    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    assert mobile_read.get_income_history(db, today=TODAY)["average_cents"] == 0
    _contract(db, "job")
    _tx(db, acc, "2026-10-30", 200000, contract_key="job")
    _tx(db, acc, "2026-11-30", 300000, contract_key="job")
    assert mobile_read.get_income_history(db, today=TODAY)["average_cents"] == 250000


def test_history_for_the_app_respects_private_accounts_and_children(db, monkeypatch):
    from test_mobile_plans import home
    from test_mobile_write import https_client, paired_headers

    h = home(db, monkeypatch)
    _contract(db, "job")
    day = date.today().replace(day=1).isoformat()
    _tx(db, h["shared"], day, 200000, contract_key="job")
    _tx(db, h["bens"], day, 50000, contract_key="job")
    with https_client() as client:
        assert client.get("/api/v1/incomes/history").status_code == 401
        headers = paired_headers(client)
        assert "incomes.history" in client.get("/api/v1/me", headers=headers).json()["capabilities"]

        def cents(person):
            db.execute("UPDATE mobile_devices SET person_id = ?", (person,))
            return client.get("/api/v1/incomes/history", headers=headers)

        assert cents(h["anna"]).json()["months"][-1]["cents"] == 200000
        assert cents(h["ben"]).json()["months"][-1]["cents"] == 250000
        assert household.is_child(db, h["mia"])
        assert cents(h["mia"]).status_code == 403
