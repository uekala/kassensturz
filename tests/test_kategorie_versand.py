"""Die Kategorie „Versandkosten“: Sie kommt auch in vorhandene Datenbanken, und Paketdienste landen von selbst dort."""
import itertools

import pytest

from kassensturz import categorize, ledger

_cents = itertools.count(499, 7)


def _versand(db):
    return db.query("SELECT * FROM categories WHERE lower(name) = 'versandkosten' ORDER BY id")


def _without(db):
    """Eine Datenbank von vor der Ergänzung."""
    db.execute("DELETE FROM categories WHERE builtin_key = 'versand'")


def _book(db, payee, purpose=""):
    acc = db.scalar("SELECT id FROM accounts WHERE name = 'KS-Girokonto'") or db.insert(
        "accounts", {"name": "KS-Girokonto", "kind": "giro", "in_forecast": 1})
    ledger.import_rows(db, acc, [{"booking_date": "2026-11-05", "amount_cents": -next(_cents), "counterparty": payee,
                                  "purpose": purpose}], "csv")
    return db.scalar("SELECT MAX(id) FROM transactions")


def _key(db, tx):
    return db.scalar("SELECT c.builtin_key FROM transactions t JOIN categories c ON c.id = t.category_id WHERE t.id = ?", (tx,))


def test_existing_database_gets_the_category_below_shopping(db):
    _without(db)
    before = db.query("SELECT * FROM categories ORDER BY id")
    categorize.ensure_categories(db)
    categorize.ensure_categories(db)
    [cat] = _versand(db)
    shopping = db.scalar("SELECT id FROM categories WHERE builtin_key = 'shopping'")
    assert (cat["name"], cat["builtin_key"], cat["parent_id"], cat["kind"]) == ("Versandkosten", "versand", shopping, "expense")
    assert db.query("SELECT * FROM categories WHERE id != ? ORDER BY id", (cat["id"],)) == before


def test_own_category_with_children_is_adopted_in_place(db):
    _without(db)
    own = db.insert("categories", {"name": "versandkosten", "kind": "expense", "sort": 990})
    child = db.insert("categories", {"name": "Erfundene Retouren", "kind": "expense", "parent_id": own, "sort": 1000})
    categorize.ensure_categories(db)
    [cat] = _versand(db)
    assert (cat["id"], cat["name"], cat["builtin_key"], cat["parent_id"], cat["sort"]) == (own, "versandkosten", "versand", None, 990)
    assert db.scalar("SELECT parent_id FROM categories WHERE id = ?", (child,)) == own


def test_renamed_builtin_or_two_own_ones_stay_untouched(db):
    _without(db)
    db.execute("UPDATE categories SET name = 'Versandkosten' WHERE builtin_key = 'online'")
    categorize.ensure_categories(db)
    assert [c["builtin_key"] for c in _versand(db)] == ["online"]

    db.execute("UPDATE categories SET name = 'Online-Shopping' WHERE builtin_key = 'online'")
    for _ in range(2):
        db.insert("categories", {"name": "Versandkosten", "kind": "expense"})
    categorize.ensure_categories(db)
    assert [c["builtin_key"] for c in _versand(db)] == [None, None]


@pytest.mark.parametrize(("payee", "purpose", "key"), [
    ("DHL Paket GmbH", "Paketmarke", "versand"), ("VISA DHL", "", "versand"), ("Hermes Germany GmbH", "", "versand"),
    ("myHermes", "", "versand"), ("DPD Deutschland GmbH", "", "versand"),
    ("Erfundener Laden", "Versand mit DHL", "sonstiges"),            # nur im Verwendungszweck
    ("Erfundener Laden DHL", "", "sonstiges"),                       # nicht am Anfang
    ("DHLA Erfunden", "", "sonstiges"),                              # nur ein Wortanfang
    ("eBay", "Artikel 1, Versand mit Hermes", "online"),
])
def test_parcel_services_go_to_shipping_by_payee_only(db, payee, purpose, key):
    assert _key(db, _book(db, payee, purpose)) == key


def test_upgrade_moves_earlier_payments_but_keeps_manual_choices(db):
    auto, manual = _book(db, "DHL Paket GmbH"), _book(db, "DHL Paket GmbH")
    other = db.scalar("SELECT id FROM categories WHERE builtin_key = 'sonstiges'")
    db.execute("UPDATE transactions SET category_id = ? WHERE id IN (?, ?)", (other, auto, manual))
    db.execute("UPDATE transactions SET category_locked = 1 WHERE id = ?", (manual,))
    db.set_setting(categorize.RULES_VERSION_KEY, categorize.RULES_VERSION - 1)
    categorize.upgrade(db)
    assert (_key(db, auto), _key(db, manual)) == ("versand", "sonstiges")
