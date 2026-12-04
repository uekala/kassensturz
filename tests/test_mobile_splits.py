"""Eine Buchung vom Handy aus auf Kategorien aufteilen. Nur erfundene Daten."""
from kassensturz import analytics, ledger


def _setup(db):
    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    ledger.import_rows(db, acc, [
        {"booking_date": "2026-06-05", "amount_cents": -5000, "counterparty": "Erfundener Supermarkt", "purpose": "Einkauf"},
    ], "datei")
    tx = db.scalar("SELECT id FROM transactions")
    food, drug = [r["id"] for r in db.query(
        "SELECT id FROM categories WHERE kind = 'expense' AND parent_id IS NULL ORDER BY id LIMIT 2")]
    db.execute("UPDATE transactions SET category_id = ? WHERE id = ?", (food, tx))
    return tx, food, drug


def test_split_from_the_phone(client, db, monkeypatch):
    from test_mobile_write import https_client, paired_headers, reset_mobile_guards

    tx, food, drug = _setup(db)
    reset_mobile_guards(monkeypatch)
    with https_client() as mobile:
        headers = paired_headers(mobile)
        url = f"/api/v1/transactions/{tx}/splits"
        assert mobile.get(url).status_code == 401
        empty = mobile.get(url, headers=headers).json()
        assert empty["splits"] == [] and empty["rest_cents"] == -5000 and empty["category"]["id"] == food

        for bad in ({}, {"splits": "x"}, {"splits": [{"amount_cents": 1200, "category_id": drug}]},
                    {"splits": [{"amount_cents": -6000, "category_id": drug}]},
                    {"splits": [{"amount_cents": -1200, "category_id": 999999}]},
                    {"splits": [{"amount_cents": -1200, "category_id": drug, "extra": 1}]},
                    {"splits": [{"amount_cents": -100, "category_id": drug}] * 11},
                    {"splits": [], "other": 1}):
            assert mobile.put(url, json=bad, headers=headers).status_code == 400, bad
        assert mobile.put("/api/v1/transactions/99999/splits", json={"splits": []}, headers=headers).status_code == 404

        done = mobile.put(url, json={"splits": [{"amount_cents": -1200, "category_id": drug, "note": " Zahnpasta "}]},
                          headers=headers)
        assert done.status_code == 200
        body = done.json()
        assert body["rest_cents"] == -3800
        assert body["splits"][0]["category"]["id"] == drug and body["splits"][0]["note"] == "Zahnpasta"

        stats = analytics.month_stats(db, "2026-06")
        by_cat = {c["category_id"]: c["cents"] for item in stats["breakdown"] for c in item["children"]}
        assert by_cat[drug] == 1200 and by_cat[food] == 3800

        cleared = mobile.put(url, json={"splits": []}, headers=headers).json()
        assert cleared["splits"] == [] and cleared["rest_cents"] == -5000
        assert db.scalar("SELECT COUNT(*) FROM splits") == 0
