"""Händler-Ansicht in der App: alle Buchungen bei einem Empfänger mit Summen. Nur erfundene Daten."""
from datetime import date

from kassensturz import ledger, mobile_read


def _setup(db):
    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    rows = [
        {"booking_date": "2025-11-03", "amount_cents": -2000, "counterparty": "Erfundener Markt GmbH", "purpose": "a"},
        {"booking_date": "2026-05-04", "amount_cents": -3000, "counterparty": "ERFUNDENER MARKT", "purpose": "b"},
        {"booking_date": "2026-06-02", "amount_cents": -4500, "counterparty": "Erfundener Markt 1234", "purpose": "c"},
        {"booking_date": "2026-06-10", "amount_cents": 500, "counterparty": "Erfundener Markt", "purpose": "Erstattung"},
        {"booking_date": "2026-06-11", "amount_cents": -9900, "counterparty": "Anderer Laden", "purpose": "d"},
    ]
    ledger.import_rows(db, acc, rows, "datei")
    return acc


def test_payee_sums_variants_of_the_same_name(db):
    _setup(db)
    r = mobile_read.get_payee(db, "Erfundener Markt", today=date(2026, 6, 20))
    assert r["count"] == 4 and r["first_date"] == "2025-11-03"
    assert r["month_cents"] == 4000 and r["year_cents"] == 7000 and r["last_year_cents"] == 2000
    assert r["last_year_same_cents"] == 0
    assert len(r["months"]) == 12 and r["months"][-1] == {"month": "2026-06", "cents": 4000}
    assert r["months"][0]["month"] == "2025-07"
    assert r["average_ticket_cents"] == 3166 and r["count_12"] == 3
    assert [t["booking_date"] for t in r["recent"]] == ["2026-06-10", "2026-06-02", "2026-05-04", "2025-11-03"]
    assert {"id", "amount_cents", "category", "account_name"} <= set(r["recent"][0])


def test_payee_for_the_app(client, db, monkeypatch):
    from test_mobile_write import https_client, paired_headers, reset_mobile_guards

    _setup(db)
    reset_mobile_guards(monkeypatch)
    with https_client() as mobile:
        headers = paired_headers(mobile)
        assert mobile.get("/api/v1/payee?name=Erfundener%20Markt").status_code == 401
        for bad in ("", "%20", "x", "a" * 101):
            assert mobile.get(f"/api/v1/payee?name={bad}", headers=headers).status_code == 400
        assert mobile.get("/api/v1/payee", headers=headers).status_code == 400
        assert mobile.get("/api/v1/payee?name=Markt&part=quatsch", headers=headers).status_code == 400
        r = mobile.get("/api/v1/payee?name=erfundener%20markt", headers=headers).json()
        assert r["count"] == 4 and r["name"] in {"Erfundener Markt GmbH", "ERFUNDENER MARKT", "Erfundener Markt 1234",
                                                 "Erfundener Markt"}
        assert "hash" not in str(r) and len(r["recent"]) == 4
        none = mobile.get("/api/v1/payee?name=Niemand%20Bekanntes", headers=headers).json()
        assert none["count"] == 0 and none["recent"] == [] and none["average_cents"] == 0
