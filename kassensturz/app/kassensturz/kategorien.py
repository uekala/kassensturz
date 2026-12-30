"""Eigene Kategorien verschieben und löschen, für Web und App gleich.

Eingebaute Kategorien bleiben, wo sie sind: Regeln, Budget-Gruppen und Auswertungen hängen an ihnen. Es gibt genau
zwei Ebenen, Oberkategorien und Unterkategorien.
"""
from __future__ import annotations

from .db import Database


class CategoryError(ValueError):
    """Der Satz dazu ist für die Oberfläche gedacht."""


def _own(db: Database, category_id: int) -> dict:
    cat = db.one("SELECT * FROM categories WHERE id = ?", (category_id,))
    if cat is None:
        raise CategoryError("Kategorie nicht gefunden.")
    if cat["builtin_key"]:
        raise CategoryError("Eingebaute Kategorien lassen sich nur umbenennen.")
    return cat


def check_parent(db: Database, category_id: int, parent_id) -> int | None:
    """Prüft das neue Zuhause einer eigenen Kategorie; None macht sie zur Oberkategorie."""
    cat = _own(db, category_id)
    if parent_id is None:
        return None
    parent = None
    if isinstance(parent_id, int) and not isinstance(parent_id, bool):
        parent = db.one("SELECT id, kind, parent_id FROM categories WHERE id = ?", (parent_id,))
    if (parent is None or parent["id"] == cat["id"] or parent["parent_id"] is not None
            or parent["kind"] != cat["kind"] or parent["kind"] == "transfer"):
        raise CategoryError("Die übergeordnete Kategorie passt nicht.")
    if db.one("SELECT 1 FROM categories WHERE parent_id = ?", (cat["id"],)):
        raise CategoryError("Diese Kategorie hat selbst Unterkategorien. Verschiebe oder lösche die zuerst.")
    return parent["id"]


def moved_text(db: Database, name: str, parent_id: int | None) -> str:
    if parent_id is None:
        return f"Kategorie „{name}“ ist jetzt eine Oberkategorie"
    parent = db.scalar("SELECT name FROM categories WHERE id = ?", (parent_id,))
    return f"Kategorie „{name}“ gehört jetzt zu „{parent}“"


def delete(db: Database, category_id: int) -> dict:
    """Löscht eine eigene Kategorie. Buchungen, Teile, Regeln und Verträge gehen an die Oberkategorie oder „Sonstiges“."""
    cat = _own(db, category_id)
    rest = "sonstige_einnahmen" if cat["kind"] == "income" else "sonstiges"
    fallback = cat["parent_id"] or db.scalar("SELECT id FROM categories WHERE builtin_key = ?", (rest,))
    with db.tx():
        for table in ("transactions", "splits", "rules", "contracts", "challenges", "wishes"):
            db.execute(f"UPDATE {table} SET category_id = ? WHERE category_id = ?", (fallback, category_id))
        db.execute("UPDATE contracts SET own_category_id = ? WHERE own_category_id = ?", (fallback, category_id))
        db.execute("DELETE FROM learned_categories WHERE category_id = ?", (category_id,))
        db.execute("DELETE FROM receipt_items WHERE category_id = ?", (category_id,))
        db.execute("DELETE FROM person_budgets WHERE category_id = ?", (category_id,))
        db.execute("UPDATE categories SET parent_id = ? WHERE parent_id = ?", (cat["parent_id"], category_id))
        db.execute("DELETE FROM categories WHERE id = ?", (category_id,))
    return cat
