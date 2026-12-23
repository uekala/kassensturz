"""Steuer-Vorschläge und Freistellungsaufträge – nur erfundene Daten."""
from datetime import date

import pytest
from test_household import home, pair  # noqa: F401
from test_mobile_write import https_client, paired_headers, reset_mobile_guards

from kassensturz import ledger, papers, steuer

YEAR = date.today().year
_COUNT = iter(range(1, 10_000))


def _account(db, name="Testgiro", kind="giro", **extra):
    return db.insert("accounts", {"name": name, "kind": kind, **extra})


def _tx(db, account, who, cents=-10000, purpose="Test", day=None, category=None, **extra):
    row = {"booking_date": day or f"{YEAR}-01-05", "amount_cents": cents, "counterparty": who,
           "purpose": f"{purpose} {next(_COUNT)}", "booking_text": extra.pop("booking_text", None)}
    ledger.import_rows(db, account, [row], "datei")
    tx = db.scalar("SELECT MAX(id) FROM transactions")
    data = dict(extra)
    if category:
        data["category_id"] = db.scalar("SELECT id FROM categories WHERE builtin_key = ?", (category,))
    if data:
        db.update("transactions", "id", tx, data)
    return tx


@pytest.mark.parametrize(("who", "purpose", "kind"), [
    ("Erfundener Schornsteinfeger", "Rechnung", "handwerker"),
    ("Sanitär Muster GmbH", "Rechnung", "handwerker"),
    ("Minijob-Zentrale", "Beitrag", "haushaltsnah"),
    ("Stadtkasse Musterstadt", "Kita Beitrag März", "kinder"),
    ("ver.di", "Mitgliedsbeitrag", "arbeitsmittel"),
    ("Erfundener Verein", "Spende", "spende"),
    ("Muster Versicherung AG", "Privathaftpflicht 123", "versicherung"),
    ("Muster Versicherung AG", "Hausrat und Haftpflicht", "versicherung"),
    ("Muster Apotheke", "Einkauf", "gesundheit"),
])
def test_a_likely_expense_is_suggested(db, who, purpose, kind):
    _tx(db, _account(db), who, purpose=purpose, category="gesundheit" if kind == "gesundheit" else "sonstiges")
    items = steuer.suggestions(db, YEAR)["items"]
    assert [(i["kind"], i["payee"], i["count"]) for i in items] == [(kind, who, 1)]


@pytest.mark.parametrize(("who", "purpose", "category"), [
    ("Supermarkt Muster", "Einkauf", "supermarkt"),
    ("Muster Versicherung AG", "Hausratversicherung", "versicherungen"),
    ("Rechtsschutz Muster", "Beitrag", "versicherungen"),
    ("Pizzeria Verdi", "Danke", "restaurant"),
])
def test_other_expenses_are_not_suggested(db, who, purpose, category):
    _tx(db, _account(db), who, purpose=purpose, category=category)
    assert steuer.suggestions(db, YEAR)["items"] == []


def test_income_transfers_marked_archived_and_cash_are_left_out(db):
    acc = _account(db)
    _tx(db, acc, "Elektriker Muster", 5000)
    _tx(db, acc, "Elektriker Muster", is_transfer=1)
    _tx(db, _account(db, "Alt", archived=1), "Elektriker Muster")
    _tx(db, _account(db, "Bar", "bargeld"), "Elektriker Muster")
    _tx(db, acc, "Elektriker Muster", day=f"{YEAR - 1}-05-05")
    assert steuer.suggestions(db, YEAR)["count"] == 0
    assert steuer.suggestions(db, YEAR - 1)["count"] == 1


def test_a_payee_marked_before_is_suggested_with_the_same_kind(db):
    acc = _account(db)
    _tx(db, acc, "Erfundener Laden", tax_kind="arbeitsmittel", day=f"{YEAR - 1}-05-05")
    new = _tx(db, acc, "Erfundener Laden")
    [item] = steuer.suggestions(db, YEAR)["items"]
    assert (item["kind"], item["ids"]) == ("arbeitsmittel", [new])


def test_accept_marks_only_free_expenses_and_dismiss_can_be_undone(client, db):
    acc = _account(db)
    a = _tx(db, acc, "Elektriker Muster", -10000)
    b = _tx(db, acc, "Elektriker Muster", -5000)
    fixed = _tx(db, acc, "Anderer Fall", -2500, tax_kind="spende")
    earned = _tx(db, acc, "Anderer Eingang", 700)
    got = client.get(f"/api/tax/suggestions?year={YEAR}").json()
    assert got["items"][0]["total_cents"] == 15000 and set(got["items"][0]["ids"]) == {a, b}
    assert YEAR in got["years"]

    url = "/api/tax/suggestions/dismiss"
    assert client.post(url, json={"payee": "Elektriker Muster", "dismissed": True}).status_code == 200
    assert client.get("/api/tax/suggestions").json()["count"] == 0
    assert client.post(url, json={"payee": "Elektriker Muster", "dismissed": False}).status_code == 200
    assert client.get("/api/tax/suggestions").json()["count"] == 2
    assert client.post(url, json={"payee": "Gibt es nicht", "dismissed": True}).status_code == 404
    assert client.post(url, json={"payee": 5, "dismissed": True}).status_code == 400

    url = "/api/tax/suggestions/accept"
    res = client.post(url, json={"ids": [a, b, fixed, earned, 99999], "kind": "handwerker"})
    assert res.json() == {"updated": 2}
    assert papers.tax_year(db, YEAR)["total_cents"] == 17500
    assert db.scalar("SELECT tax_kind FROM transactions WHERE id = ?", (fixed,)) == "spende"
    for bad in ({"ids": [a], "kind": "erfunden"}, {"ids": [], "kind": "spende"}, {"ids": ["1"], "kind": "spende"},
                {"ids": [True], "kind": "spende"}, {"ids": [a], "kind": ["spende"]}, {}):
        assert client.post(url, json=bad).status_code == 400, bad
    assert client.get("/api/tax/suggestions?year=abc").status_code == 400
    assert db.scalar("SELECT COUNT(*) FROM audit_log WHERE text LIKE '%2 Buchungen als „Handwerkerleistung“%'") == 1


@pytest.mark.parametrize(("booking_text", "purpose", "expected"), [
    ("Zinsen", "", True), ("Dividende", "", True), ("Ausschüttung", "", True), (None, "HABENZINSEN 01.01.", True),
    (None, "Tagesgeldzinsen", True), (None, "Zinsgutschrift", True), (None, "Zinsabschluss", True),
    (None, "Erstattung Sollzinsen", False), ("Sollzinsen", "", False), (None, "Finanzamt Erstattungszinsen", False),
    (None, "Gehalt", False), (None, "Zinswucher Buch", False),
])
def test_capital_income_is_recognised(booking_text, purpose, expected):
    assert steuer.is_capital_income({"booking_text": booking_text, "purpose": purpose}) is expected


def test_exemption_orders_show_what_is_assigned_and_used(client, db):
    save = _account(db, "Tagesgeld", "tagesgeld")
    depot = _account(db, "Depot", "depot")
    _tx(db, save, "Bank", 12000, "Habenzinsen")
    _tx(db, depot, "Fonds", 3000, booking_text="Ausschüttung")
    _tx(db, save, "Bank", 9900, "Habenzinsen", day=f"{YEAR - 1}-12-30")
    _tx(db, save, "Bank", 9900, "Habenzinsen", is_transfer=1)

    empty = client.get("/api/exemption").json()
    assert (empty["limit_cents"], empty["free_cents"], empty["income_cents"]) == (100000, 100000, 15000)
    assert [u["name"] for u in empty["uncovered"]] == ["Tagesgeld", "Depot"]

    got = client.post("/api/exemption/orders", json={"bank": " Muster  Bank ", "cents": 10000, "account_ids": [save]}).json()
    [order] = got["orders"]
    assert (order["bank"], order["used_cents"], order["over_cents"], order["accounts"]) == ("Muster Bank", 10000, 2000, ["Tagesgeld"])
    assert [u["name"] for u in got["uncovered"]] == ["Depot"]
    assert client.get(f"/api/exemption?year={YEAR - 1}").json()["orders"][0]["used_cents"] == 9900

    clash = {"bank": "Zweite", "cents": 100, "account_ids": [save]}
    assert client.post("/api/exemption/orders", json=clash).status_code == 409
    changed = {"bank": "Muster Bank", "cents": 120000, "account_ids": [save, depot]}
    got = client.put(f"/api/exemption/orders/{order['id']}", json=changed).json()
    assert (got["free_cents"], got["used_cents"], got["uncovered"]) == (-20000, 15000, [])
    assert client.put("/api/exemption/joint", json={"joint": True}).json()["free_cents"] == 80000
    assert client.put("/api/exemption/joint", json={"joint": 1}).status_code == 400

    for bad in ({"bank": "", "cents": 1, "account_ids": []}, {"bank": "A", "cents": 0, "account_ids": []},
                {"bank": "A", "cents": 200001, "account_ids": []}, {"bank": "A", "cents": True, "account_ids": []},
                {"bank": "A", "cents": 1, "account_ids": ["1"]}, {"bank": "A", "cents": 1}):
        assert client.post("/api/exemption/orders", json=bad).status_code == 400, bad

    db.execute("DELETE FROM accounts WHERE id = ?", (depot,))
    assert client.get("/api/exemption").json()["orders"][0]["account_ids"] == [save]
    assert client.delete(f"/api/exemption/orders/{order['id']}").json()["orders"] == []
    assert client.delete(f"/api/exemption/orders/{order['id']}").status_code == 404


def test_the_app_has_the_same_functions(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    tx = _tx(db, _account(db), "Elektriker Muster")
    with https_client() as client:
        assert client.get("/api/v1/tax/suggestions").status_code == 401
        assert client.get("/api/v1/exemption").status_code == 401
        headers = paired_headers(client)
        assert client.get(f"/api/v1/tax/suggestions?year={YEAR}", headers=headers).json()["items"][0]["ids"] == [tx]
        assert client.get("/api/v1/tax/suggestions?year=x", headers=headers).status_code == 400
        accepted = client.post("/api/v1/tax/suggestions/accept", json={"ids": [tx], "kind": "handwerker"}, headers=headers)
        assert accepted.json() == {"updated": 1}
        assert client.post("/api/v1/tax/suggestions/accept", json={}, headers=headers).status_code == 400
        order = {"bank": "Muster", "cents": 500, "account_ids": []}
        oid = client.post("/api/v1/exemption/orders", json=order, headers=headers).json()["orders"][0]["id"]
        order["cents"] = 700
        assert client.put(f"/api/v1/exemption/orders/{oid}", json=order, headers=headers).json()["assigned_cents"] == 700
        assert client.put("/api/v1/exemption/joint", json={"joint": True}, headers=headers).json()["limit_cents"] == 200000
        assert client.delete(f"/api/v1/exemption/orders/{oid}", headers=headers).json()["orders"] == []


def test_private_accounts_of_others_stay_private(home):  # noqa: F811
    db, accounts = home["db"], home["accounts"]
    hidden = _tx(db, accounts["ben"], "Spende KS-BEN", purpose="Spende")
    order = steuer.save_order(db, db, {"bank": "KS-BEN Bank", "cents": 5000, "account_ids": [accounts["ben"]]})
    with https_client() as client:
        headers = pair(client, home["anna"])
        assert "KS-BEN" not in client.get(f"/api/v1/tax/suggestions?year={YEAR}", headers=headers).text
        res = client.post("/api/v1/tax/suggestions/accept", json={"ids": [hidden], "kind": "spende"}, headers=headers)
        assert res.json() == {"updated": 0}
        dismiss = {"payee": "Spende KS-BEN", "dismissed": True}
        assert client.post("/api/v1/tax/suggestions/dismiss", json=dismiss, headers=headers).status_code == 404
        seen = client.get("/api/v1/exemption", headers=headers)
        assert "KS-BEN" not in seen.text and seen.json()["assigned_cents"] == 0
        body = {"bank": "X", "cents": 1, "account_ids": [accounts["ben"]]}
        assert client.post("/api/v1/exemption/orders", json=body, headers=headers).status_code == 404
        body["account_ids"] = []
        assert client.put(f"/api/v1/exemption/orders/{order['id']}", json=body, headers=headers).status_code == 404
        assert client.delete(f"/api/v1/exemption/orders/{order['id']}", headers=headers).status_code == 404
