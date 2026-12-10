"""Flache Einträge für Auswertungen, mit Aufteilungen. Nur erfundene Daten."""
from kassensturz import ledger


def _tx(db, *, is_transfer=0, category_kind="expense"):
    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    category = db.scalar("SELECT id FROM categories WHERE kind = ? ORDER BY id LIMIT 1", (category_kind,))
    tx = db.insert("transactions", {"account_id": acc, "booking_date": "2026-06-01", "amount_cents": -10_000,
                                    "counterparty": "Erfunden", "category_id": category, "is_transfer": is_transfer,
                                    "created": "2026-06-01T00:00:00"})
    expense = db.scalar("SELECT id FROM categories WHERE kind = 'expense' ORDER BY id DESC LIMIT 1")
    db.insert("splits", {"tx_id": tx, "amount_cents": -4_000, "category_id": expense})
    return tx


def test_parts_of_a_manually_marked_transfer_stay_transfers(db):
    """Von Hand als Umbuchung markiert: Auch die aufgeteilten Teile zählen nicht als Ausgabe."""
    _tx(db, is_transfer=1, category_kind="expense")
    parts = ledger.entries(db)
    assert [(e["amount_cents"], e["is_transfer"]) for e in parts] == [(-4_000, 1), (-6_000, 1)]


def test_parts_of_a_transfer_category_follow_their_own_category(db):
    """Über die Kategorie Umbuchung: Ein Teil in einer Ausgabenkategorie ist eine Ausgabe, der Rest bleibt Umbuchung."""
    _tx(db, is_transfer=1, category_kind="transfer")
    parts = ledger.entries(db)
    assert [(e["amount_cents"], e["is_transfer"]) for e in parts] == [(-4_000, 0), (-6_000, 1)]


def test_parts_of_an_expense_are_expenses(db):
    _tx(db)
    assert [e["is_transfer"] for e in ledger.entries(db)] == [0, 0]
