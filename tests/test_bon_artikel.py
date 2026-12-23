"""Kassenbon nach Artikeln aufteilen – erfundene Bons."""
from datetime import date

import pytest
from test_household import home, pair  # noqa: F401
from test_mobile_write import https_client
from test_receipt_scan import BON, _png

from kassensturz import bon_artikel, categorize, kategorien, papers, receipt_scan

BON_2 = """ERFUNDENER MARKT
Musterstrasse 1
Tel. 0123 456789
                       EUR
4711123 VOLLMILCH 1,5%      1,19 A
WASSER STILL                2,94 A
   6 Stk x      0,49
PFAND                       1,50 A
SHAMPOO MILD                2,49 B
RABATT                     -0,50 B
BANANEN                     1,06 A
  0,532 kg x    1,99 EUR/kg
LEERGUT                    -0,25 A
Zahnpasta Minze
2 x 0,95                    1,90 B
Zwischensumme              10,33
SUMME                EUR   10,33
Geg. VISA            EUR   10,33
"""


def _names(text):
    return [(i["name"], i["cents"]) for i in bon_artikel.parse_items(text)]


def test_reads_items_with_deposit_discount_and_quantities():
    items = _names(BON_2)
    assert items == [("VOLLMILCH 1,5%", 119), ("WASSER STILL", 444), ("SHAMPOO MILD", 199), ("BANANEN", 106),
                     ("LEERGUT", -25), ("Zahnpasta Minze", 190)]
    assert sum(c for _, c in items) == 1033
    assert _names(BON) == [("Bananen", 199), ("Milch 1,5%", 119), ("Kaffee", 1249)]


def test_layouts_with_unit_price_in_the_same_line_and_trailing_minus():
    assert _names("Joghurt Natur 0,45 x 4   1,80 A\n2 x Brot 3,98\nPreisvorteil 0,30-\nTOTAL 5,48\nIrgendwas 9,99") == [
        ("Joghurt Natur", 180), ("Brot", 368)]
    assert _names("nur Text\nohne Preise\n03.12.2026 14:52") == []


def test_the_same_article_has_one_key():
    assert bon_artikel.item_key("Milch 1,5% 1L") == bon_artikel.item_key("MILCH 3,5%") == "milch"
    assert bon_artikel.item_key("4 x 100g") == ""


@pytest.fixture
def shop(db, tmp_path, monkeypatch):
    categorize.ensure_categories(db)
    cats = {r["builtin_key"]: r["id"] for r in db.query("SELECT id, builtin_key FROM categories")}
    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    tx = db.insert("transactions", {"account_id": acc, "booking_date": date.today().isoformat(), "amount_cents": -1033,
                                    "counterparty": "Erfundener Markt", "category_id": cats["supermarkt"], "category_locked": 1})
    papers.add_receipt(db, tx, "bon.png", b"\x89PNG\r\n\x1a\n" + b"0" * 40)
    monkeypatch.setattr(receipt_scan, "extract_text", lambda data, layout="4": BON_2)
    return {"tx": tx, "acc": acc, "cats": cats}


def _payload(read, **changes):
    return {"items": [{"name": i["name"], "cents": i["cents"], "category_id": changes.get(i["name"].split()[0], i["category_id"])}
                      for i in read["items"]]}


def test_suggests_splits_and_remembers(db, shop):
    cats = shop["cats"]
    found = bon_artikel.read(db, db, shop["tx"])
    assert found["sum_cents"] == 1033 and found["has_splits"] is False and found["category"]["id"] == cats["supermarkt"]
    assert [i["category_id"] for i in found["items"]] == [cats["supermarkt"], cats["supermarkt"], cats["drogerie"], cats["supermarkt"],
                                                          None, cats["drogerie"]]
    result = bon_artikel.apply(db, db, shop["tx"], _payload(found, BANANEN=cats["hobby"], Zahnpasta=None))
    parts = {s["category"]["id"]: (s["amount_cents"], s["note"]) for s in result["splits"]}
    assert parts == {cats["drogerie"]: (-199, "SHAMPOO MILD"), cats["hobby"]: (-106, "BANANEN")}
    assert result["rest_cents"] == -1033 + 199 + 106
    again = {i["name"]: i for i in bon_artikel.read(db, db, shop["tx"])["items"]}
    assert again["BANANEN"]["category_id"] == cats["hobby"] and again["BANANEN"]["learned"]
    # Bewusst bei der Buchung gelassen: Die Wortliste schlägt nicht noch einmal Drogerie vor.
    assert again["Zahnpasta Minze"]["category_id"] is None


def test_everything_in_the_own_category_removes_the_split(db, shop):
    found = bon_artikel.read(db, db, shop["tx"])
    assert bon_artikel.apply(db, db, shop["tx"], _payload(found))["splits"]
    assert bon_artikel.apply(db, db, shop["tx"], _payload(found, SHAMPOO=None, Zahnpasta=None))["splits"] == []


def test_a_deleted_category_is_forgotten(db, shop):
    own = db.insert("categories", {"name": "Obst", "kind": "expense", "parent_id": shop["cats"]["lebensmittel"]})
    bon_artikel.apply(db, db, shop["tx"], _payload(bon_artikel.read(db, db, shop["tx"]), BANANEN=own))
    kategorien.delete(db, own)
    assert db.scalar("SELECT COUNT(*) FROM receipt_items WHERE category_id = ?", (own,)) == 0


@pytest.mark.parametrize("items", [
    [], [{"name": "X", "cents": 0, "category_id": None}], [{"name": "X", "cents": 1}], [{"name": 1, "cents": 1, "category_id": None}],
    [{"name": "X", "cents": 1, "category_id": 99_999}], [{"name": "X", "cents": True, "category_id": None}],
])
def test_bad_items_are_refused(client, shop, items):
    assert client.put(f"/api/transactions/{shop['tx']}/receipt-items", json={"items": items}).status_code == 400


def test_more_than_the_booking_and_wrong_bookings_are_refused(db, shop):
    drug = shop["cats"]["drogerie"]
    with pytest.raises(bon_artikel.BonError, match="mehr als die Buchung"):
        bon_artikel.apply(db, db, shop["tx"], {"items": [{"name": "X", "cents": 1034, "category_id": drug}]})
    income = db.insert("transactions", {"account_id": shop["acc"], "booking_date": date.today().isoformat(), "amount_cents": 500})
    bare = db.insert("transactions", {"account_id": shop["acc"], "booking_date": date.today().isoformat(), "amount_cents": -500})
    for tx, status in ((income, 409), (bare, 409), (99_999, 404)):
        with pytest.raises(bon_artikel.BonError) as error:
            bon_artikel.read(db, db, tx)
        assert error.value.status == status


def test_the_app_only_reaches_visible_bookings(client, db, home, shop):  # noqa: F811
    phone = https_client()
    anna, ben = pair(phone, home["anna"]), pair(phone, home["ben"])
    db.update("accounts", "id", shop["acc"], {"owner_person_id": home["anna"]})
    path = f"/api/v1/transactions/{shop['tx']}/receipt-items"
    found = phone.get(path, headers=anna)
    assert found.status_code == 200 and len(found.json()["items"]) == 6
    assert phone.get(path, headers=ben).status_code == 404
    assert phone.put(path, json=_payload(found.json()), headers=ben).status_code == 404
    done = phone.put(path, json=_payload(found.json()), headers=anna)
    assert done.status_code == 200 and len(done.json()["splits"]) == 1
    assert "nach Artikeln aufgeteilt" in db.scalar("SELECT text FROM audit_log ORDER BY id DESC LIMIT 1")


def test_reads_by_columns_when_the_rows_do_not_add_up(monkeypatch):
    seen = []
    monkeypatch.setattr(receipt_scan, "extract_text", lambda data, layout: seen.append(layout) or (BON if layout == "4" else "Brot 1,00"))
    assert len(bon_artikel.read_items(b"x", 1567)) == 3 and seen == ["6", "4"]
    seen.clear()
    assert bon_artikel.read_items(b"x", 100) == [{"name": "Brot", "cents": 100}] and seen == ["6"]


@pytest.mark.skipif(not receipt_scan.available(), reason="Tesseract fehlt")
def test_reads_items_from_a_photo():
    items = bon_artikel.read_items(_png(BON_2), 1033)
    assert sum(i["cents"] for i in items) == 1033 and len(items) == 6
