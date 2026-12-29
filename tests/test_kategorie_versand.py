"""Die Kategorie „Versandkosten“ kommt auch in vorhandene Datenbanken, ohne eine gleichnamige zu verdoppeln."""
from kassensturz import categorize


def _versand(db):
    return db.query("SELECT * FROM categories WHERE lower(name) = 'versandkosten' ORDER BY id")


def _without(db):
    """Eine Datenbank von vor der Ergänzung."""
    db.execute("DELETE FROM categories WHERE builtin_key = 'versand'")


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
