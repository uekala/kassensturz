"""Suche nach Betrag in App und Weboberfläche. Nur erfundene Daten."""
from kassensturz.util import search_amount

from kassensturz import ledger, mobile_read


def test_search_amount_reads_german_and_plain_amounts():
    assert search_amount("12,99") == (1299, 1299)
    assert search_amount("12.99") == (1299, 1299)
    assert search_amount("12,9") == (1290, 1290)
    assert search_amount("12") == (1200, 1299)
    assert search_amount("-12,99 €") == (1299, 1299)
    assert search_amount("1.299,00") == (129900, 129900)
    assert search_amount("1.299") == (129900, 129999)
    assert search_amount("Rewe") is None
    assert search_amount("12,999") is None
    assert search_amount("") is None


def _setup(db):
    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    ledger.import_rows(db, acc, [
        {"booking_date": "2026-06-01", "amount_cents": -1299, "counterparty": "Erfundenes Abo", "purpose": "a"},
        {"booking_date": "2026-06-02", "amount_cents": -1250, "counterparty": "Erfundener Bäcker", "purpose": "b"},
        {"booking_date": "2026-06-03", "amount_cents": 1299, "counterparty": "Erfundene Erstattung", "purpose": "c"},
        {"booking_date": "2026-06-04", "amount_cents": -21299, "counterparty": "Erfundener Laden", "purpose": "d"},
        {"booking_date": "2026-06-05", "amount_cents": -500, "counterparty": "Kiosk 12", "purpose": "e"},
    ], "datei")


def _names(result):
    return sorted(item["counterparty"] for item in result["items"])


def test_app_search_finds_exact_amount_in_both_directions(db):
    _setup(db)
    assert _names(mobile_read.list_transactions(db, q="12,99")) == ["Erfundene Erstattung", "Erfundenes Abo"]


def test_app_search_with_whole_euros_finds_the_range_and_text(db):
    _setup(db)
    assert _names(mobile_read.list_transactions(db, q="12")) == [
        "Erfundene Erstattung", "Erfundener Bäcker", "Erfundenes Abo", "Kiosk 12"]


def test_app_text_search_is_unchanged(db):
    _setup(db)
    assert _names(mobile_read.list_transactions(db, q="Bäcker")) == ["Erfundener Bäcker"]


def test_web_search_uses_the_amount(client, db):
    _setup(db)
    rows = client.get("/api/transactions", params={"q": "12,99"}).json()
    items = rows["items"] if isinstance(rows, dict) else rows
    assert sorted(i["counterparty"] for i in items) == ["Erfundene Erstattung", "Erfundenes Abo"]
