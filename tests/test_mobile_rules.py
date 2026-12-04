"""Eigene Regeln vom Handy aus. Nur erfundene Daten."""
from kassensturz import ledger


def _setup(db):
    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    ledger.import_rows(db, acc, [
        {"booking_date": "2026-06-01", "amount_cents": -1000, "counterparty": "Erfundener Sportverein", "purpose": "a"},
        {"booking_date": "2026-06-02", "amount_cents": -2000, "counterparty": "Erfundener Sportverein", "purpose": "b"},
        {"booking_date": "2026-06-03", "amount_cents": 3000, "counterparty": "Erfundener Sportverein", "purpose": "c"},
    ], "datei")
    expense = db.scalar("SELECT id FROM categories WHERE kind = 'expense' ORDER BY id DESC LIMIT 1")
    transfer = db.scalar("SELECT id FROM categories WHERE kind = 'transfer' ORDER BY id LIMIT 1")
    return expense, transfer


def _categories(db):
    return [r["category_id"] for r in db.query("SELECT category_id FROM transactions ORDER BY booking_date")]


def test_rules_from_the_phone(client, db, monkeypatch):
    from test_mobile_write import https_client, paired_headers, reset_mobile_guards

    expense, transfer = _setup(db)
    reset_mobile_guards(monkeypatch)
    with https_client() as mobile:
        headers = paired_headers(mobile)
        assert mobile.get("/api/v1/rules").status_code == 401
        assert mobile.get("/api/v1/rules", headers=headers).json() == {"items": []}
        for bad in ({"pattern": "", "category_id": expense}, {"pattern": "x" * 81, "category_id": expense},
                    {"pattern": "Sport", "category_id": expense, "field": "iban"},
                    {"pattern": "Sport", "category_id": expense, "sign": "both"},
                    {"pattern": "Sport", "category_id": expense, "priority": 1}, {"pattern": "Sport"}):
            assert mobile.post("/api/v1/rules", json=bad, headers=headers).status_code == 400, bad

        made = mobile.post("/api/v1/rules", json={"pattern": " Erfundener  Sportverein ", "category_id": expense,
                                                  "sign": "out"}, headers=headers)
        assert made.status_code == 201
        rule = made.json()["rule"]
        assert rule["pattern"] == "Erfundener Sportverein" and rule["sign"] == "out" and rule["enabled"] is True
        assert rule["category"]["id"] == expense and rule["transfer"] is False
        assert made.json()["recategorized"] == 2
        cats = _categories(db)
        assert cats[0] == expense and cats[1] == expense and cats[2] != expense

        listed = mobile.get("/api/v1/rules", headers=headers).json()["items"]
        assert [r["id"] for r in listed] == [rule["id"]]

        off = mobile.patch(f"/api/v1/rules/{rule['id']}", json={"enabled": False}, headers=headers)
        assert off.status_code == 200 and off.json()["rule"]["enabled"] is False
        assert _categories(db)[0] != expense
        assert mobile.patch(f"/api/v1/rules/{rule['id']}", json={"enabled": "ja"}, headers=headers).status_code == 400
        assert mobile.patch("/api/v1/rules/99999", json={"enabled": True}, headers=headers).status_code == 404

        moved = mobile.post("/api/v1/rules", json={"pattern": "Sportverein", "category_id": transfer},
                            headers=headers).json()["rule"]
        assert moved["transfer"] is True
        assert db.scalar("SELECT SUM(is_transfer) FROM transactions") == 3

        assert mobile.delete(f"/api/v1/rules/{moved['id']}", headers=headers).status_code == 200
        assert db.scalar("SELECT SUM(is_transfer) FROM transactions") == 0
        assert mobile.delete(f"/api/v1/rules/{moved['id']}", headers=headers).status_code == 404

        texts = [c["text"] for c in mobile.get("/api/v1/changes", headers=headers).json()["items"]]
        assert any("Regel angelegt" in t and "Sportverein" in t for t in texts)
        assert any("ausgeschaltet" in t for t in texts)
