"""Kassenbon lesen: Betrag, Datum, Geschäft und passende Buchungen. Erfundene Bons."""
import io
from datetime import date

import pytest
from test_mobile_write import https_client, paired_headers, reset_mobile_guards

from kassensturz import ledger, receipt_scan

TODAY = date(2026, 12, 4)

BON = """ERFUNDENER MARKT
Musterstrasse 1, 12345 Musterstadt
Tel. 0123 456789
Bananen            1,99 A
Milch 1,5%         1.19 A
Kaffee            12,49 A
SUMME EUR         15,67
Gegeben BAR       20,00
Rueckgeld          4,33
MwSt 7%  Netto 14,64  1,03
03.12.26  14:52  Bon 4711
"""


def test_total_date_and_merchant_from_a_typical_bon():
    found = receipt_scan.parse(BON, TODAY)
    assert found == {"amount_cents": 1567, "date": "2026-12-03", "merchant": "ERFUNDENER MARKT"}


def test_total_on_next_line_and_thousands():
    text = "Erfundener Moebelmarkt\nZu zahlen\n1.249,00 EUR\nDatum 28.11.2026\n"
    assert receipt_scan.parse(text, TODAY) == {"amount_cents": 124900, "date": "2026-11-28",
                                               "merchant": "Erfundener Moebelmarkt"}


def test_without_keyword_the_largest_amount_counts_and_future_dates_are_ignored():
    text = "Kiosk am Eck\nZeitung 3,20\nKaugummi 1,50\nHaltbar bis 01.05.2027\n02.12.2026\n"
    found = receipt_scan.parse(text, TODAY)
    assert found["amount_cents"] == 320 and found["date"] == "2026-12-02" and found["merchant"] == "Kiosk am Eck"
    assert receipt_scan.parse("", TODAY) == {"amount_cents": None, "date": None, "merchant": None}


def test_matches_prefer_without_receipt_and_close_days(db):
    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    ledger.import_rows(db, acc, [
        {"booking_date": "2026-12-05", "amount_cents": -1567, "counterparty": "Erfundener Markt", "purpose": "a"},
        {"booking_date": "2026-12-03", "amount_cents": -1567, "counterparty": "Erfundener Markt", "purpose": "b"},
        {"booking_date": "2026-11-20", "amount_cents": -1567, "counterparty": "Erfundener Markt", "purpose": "alt"},
        {"booking_date": "2026-12-03", "amount_cents": -1568, "counterparty": "Erfundener Markt", "purpose": "c"},
    ], "datei")
    ids = receipt_scan.matches(db, 1567, "2026-12-03", TODAY)
    purposes = [db.one("SELECT purpose FROM transactions WHERE id = ?", (i,))["purpose"] for i in ids]
    assert purposes == ["b", "a"]
    assert receipt_scan.matches(db, None, None, TODAY) == []
    # Ohne Datum: die letzten 30 Tage bis heute.
    assert len(receipt_scan.matches(db, 1567, None, TODAY)) == 2


def test_unknown_files_are_refused():
    with pytest.raises(receipt_scan.ScanError):
        receipt_scan.read_text(b"")
    with pytest.raises(receipt_scan.ScanError):
        receipt_scan.read_text(b"hallo")


def _png(text: str) -> bytes:
    image_mod = pytest.importorskip("PIL.Image")
    draw_mod = pytest.importorskip("PIL.ImageDraw")
    font_mod = pytest.importorskip("PIL.ImageFont")
    try:
        font = font_mod.truetype("DejaVuSansMono.ttf", 28)
    except OSError:
        pytest.skip("Keine Schrift zum Zeichnen")
    lines = text.splitlines()
    img = image_mod.new("RGB", (900, 40 * len(lines) + 40), "white")
    draw = draw_mod.Draw(img)
    for i, line in enumerate(lines):
        draw.text((20, 20 + 40 * i), line, fill="black", font=font)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


@pytest.mark.skipif(not receipt_scan.available(), reason="Tesseract fehlt")
def test_photo_is_read_through_the_app_route(client, db, monkeypatch):
    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    ledger.import_rows(db, acc, [{"booking_date": "2026-12-03", "amount_cents": -1567,
                                  "counterparty": "Erfundener Markt", "purpose": "b"}], "datei")
    monkeypatch.setattr(receipt_scan, "date", type("D", (date,), {"today": staticmethod(lambda: TODAY)}))
    reset_mobile_guards(monkeypatch)
    with https_client() as mobile:
        headers = paired_headers(mobile)
        assert mobile.post("/api/v1/receipts/scan", content=b"x").status_code == 401
        bad = mobile.post("/api/v1/receipts/scan", content=b"kein bild", headers=headers)
        assert bad.status_code == 400 and bad.json()["error"]["code"] == "scan_failed"
        r = mobile.post("/api/v1/receipts/scan", content=_png(BON), headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["amount_cents"] == 1567 and body["date"] == "2026-12-03" and body["text_found"] is True
        assert [m["purpose"] for m in body["matches"]] == ["b"]
        # Das Foto wird nicht als Beleg gespeichert.
        assert db.scalar("SELECT COUNT(*) FROM receipts") == 0
        assert db.scalar("SELECT COUNT(*) FROM audit_log WHERE route LIKE '%scan%'") == 0


def test_web_reads_a_bon_and_books_it_as_cash_with_the_photo(client, db, monkeypatch):
    giro = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    cash = db.insert("accounts", {"name": "Geldbörse", "kind": "bargeld"})
    db.insert("accounts", {"name": "Erfundener Kredit", "kind": "kredit"})
    ledger.import_rows(db, giro, [{"booking_date": "2026-12-03", "amount_cents": -1567,
                                   "counterparty": "Erfundener Markt", "purpose": "b"}], "datei")
    monkeypatch.setattr(receipt_scan, "date", type("D", (date,), {"today": staticmethod(lambda: TODAY)}))
    monkeypatch.setattr(receipt_scan, "extract_text", lambda data, layout="4": BON if data == b"bon" else "")
    bad = client.post("/api/receipts/scan", files={"file": ("leer.png", b"", "image/png")})
    assert bad.status_code == 400
    r = client.post("/api/receipts/scan", files={"file": ("bon.png", b"bon", "image/png")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["amount_cents"] == 1567 and body["date"] == "2026-12-03"
    assert [m["purpose"] for m in body["matches"]] == ["b"]
    # Zum Buchen nur Konten ohne Bankabruf und ohne Wertkonten; Bargeld zuerst.
    assert [a["name"] for a in body["accounts"]] == ["Geldbörse", "Testkonto"]
    assert db.scalar("SELECT COUNT(*) FROM receipts") == 0

    made = client.post("/api/transactions", json={"account_id": cash, "booking_date": "2026-12-03",
                                                  "amount_cents": -1567, "counterparty": "Erfundener Markt"})
    assert made.status_code == 200, made.text
    tx = db.one("SELECT * FROM transactions WHERE id = ?", (made.json()["id"],))
    assert tx["account_id"] == cash and tx["amount_cents"] == -1567 and tx["source"] == "manual"
    assert db.scalar("SELECT COUNT(*) FROM audit_log WHERE text LIKE 'Buchung angelegt%'") == 1
    # Auf ein Konto mit Bankabruf geht das nicht.
    conn = db.insert("connections", {"name": "Bank", "blz": "1", "login": "x", "server": "https://bank.invalid"})
    db.execute("UPDATE accounts SET connection_id = ? WHERE id = ?", (conn, giro))
    refused = client.post("/api/transactions", json={"account_id": giro, "booking_date": "2026-12-03",
                                                     "amount_cents": -100, "counterparty": "X"})
    assert refused.status_code == 409
