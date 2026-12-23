"""Kassenbon lesen: Betrag, Datum und Geschäft aus einem Foto oder PDF, dazu passende Buchungen.

Die Texterkennung läuft lokal mit Tesseract; nichts verlässt den Server. Das Foto wird dabei nicht gespeichert:
Erst wenn man es an eine Buchung hängt, wird es ein Beleg wie jeder andere.
"""
from __future__ import annotations

import io
import logging
import re
import shutil
import subprocess
from datetime import date, timedelta

from . import papers
from .db import Database
from .util import norm

log = logging.getLogger("kassensturz.receipt_scan")

OCR_TIMEOUT = 45
MATCH_LIMIT = 5
# Kartenzahlungen bucht die Bank oft ein paar Tage später.
MATCH_DAYS_BEFORE = 2
MATCH_DAYS_AFTER = 6
MATCH_DAYS_WITHOUT_DATE = 30


class ScanError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def available() -> bool:
    return shutil.which("tesseract") is not None


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages[:3])


def _image_text(data: bytes, layout: str = "4") -> str:
    if not available():
        raise ScanError("Die Texterkennung fehlt auf dem Server. Bitte den Kassensturz-Server aktualisieren.", 503)
    try:
        done = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "deu", "--psm", layout],
            input=data, capture_output=True, timeout=OCR_TIMEOUT, check=False,
        )
    except subprocess.TimeoutExpired:
        raise ScanError("Das Lesen des Fotos hat zu lange gedauert.", 504) from None
    if done.returncode != 0:
        log.info("Tesseract: Code %s", done.returncode)
        raise ScanError("Das Foto ließ sich nicht lesen.")
    return done.stdout.decode("utf-8", "replace")


def extract_text(data: bytes, layout: str = "4") -> str:
    """``layout`` ist die Seitenaufteilung für Tesseract: 4 liest Spalten für sich, 6 jede Zeile über die ganze Breite."""
    kind = papers._sniff(data)
    if not kind:
        raise ScanError("Lesen lassen sich Fotos (JPEG, PNG, WebP) und PDF.")
    if kind[1] == "pdf":
        try:
            return _pdf_text(data)
        except Exception:
            raise ScanError("Das PDF ließ sich nicht lesen.") from None
    return _image_text(data, layout)


_AMOUNT = re.compile(r"(?<![\d,.])(\d{1,3}(?:[.\s]\d{3})+|\d+)\s?[,.]\s?(\d{2})(?!\d)")
_DATE = re.compile(r"(?<!\d)(\d{1,2})\s?[./-]\s?(\d{1,2})\s?[./-]\s?(\d{4}|\d{2})(?!\d)")
# Woran die Endsumme steht, das Wichtigste zuerst.
_TOTAL_WORDS = ("zu zahlen", "zuzahlen", "endbetrag", "gesamtbetrag", "summe", "gesamt", "total", "betrag",
                "kartenzahlung", "ec-karte", "girocard", "bar")
# Zeilen, deren Betrag nie die Endsumme ist.
_NOT_TOTAL = ("mwst", "ust", "netto", "steuer", "rueckgeld", "gegeben", "zurueck", "rabatt", "pfand", "brutto %")
_SKIP_NAME = ("willkommen", "kassenbon", "beleg", "rechnung", "quittung", "kundenbeleg", "danke", "filiale", "tel",
              "www", "uid", "st-nr", "steuer")


def _cents(match: re.Match) -> int:
    whole = re.sub(r"[.\s]", "", match.group(1))
    return int(whole) * 100 + int(match.group(2))


def _amounts(line: str) -> list[int]:
    # Ein Datum wie 01.05.2027 ist kein Betrag von 1,05 €; Uhrzeiten wie 14:52 trifft das Muster nicht.
    return [_cents(m) for m in _AMOUNT.finditer(_DATE.sub(" ", line))]


def _has_word(line: str, word: str) -> bool:
    return re.search(r"(?<![a-z])" + re.escape(word) + r"(?![a-z])", line) is not None


def parse_total(text: str) -> int | None:
    lines = [norm(line) for line in text.splitlines() if line.strip()]
    for word in _TOTAL_WORDS:
        for i, line in enumerate(lines):
            if not _has_word(line, word) or any(bad in line for bad in _NOT_TOTAL):
                continue
            found = _amounts(line)
            # Steht der Betrag in der nächsten Zeile, etwa bei zweispaltigen Bons.
            if not found and i + 1 < len(lines):
                found = _amounts(lines[i + 1])
            found = [c for c in found if 0 < c < 10_000_000]
            if found:
                return max(found)
    rest = [c for line in lines if not any(bad in line for bad in _NOT_TOTAL)
            for c in _amounts(line) if 0 < c < 10_000_000]
    return max(rest) if rest else None


def parse_date(text: str, today: date | None = None) -> str | None:
    today = today or date.today()
    best = None
    for m in _DATE.finditer(text):
        day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if year < 100:
            year += 2000
        try:
            found = date(year, month, day)
        except ValueError:
            continue
        if found > today + timedelta(days=1) or found < today - timedelta(days=400):
            continue
        # Der jüngste plausible Tag; ein Bon nennt manchmal auch ein Ablaufdatum oder Ähnliches.
        if best is None or found > best:
            best = found
    return best.isoformat() if best else None


def parse_merchant(text: str) -> str | None:
    for raw in text.splitlines()[:8]:
        line = " ".join(raw.split()).strip(" *-=_|")
        letters = sum(ch.isalpha() for ch in line)
        if letters < 3 or letters < len(line) * 0.5:
            continue
        if any(word in norm(line) for word in _SKIP_NAME):
            continue
        return line[:60]
    return None


def parse(text: str, today: date | None = None) -> dict:
    return {"amount_cents": parse_total(text), "date": parse_date(text, today), "merchant": parse_merchant(text)}


def matches(db: Database, amount_cents: int | None, day: str | None, today: date | None = None) -> list[int]:
    """Buchungen über genau diesen Betrag (als Ausgabe) nahe dem Tag des Bons, die nächste zuerst."""
    if not amount_cents:
        return []
    today = today or date.today()
    if day:
        center = date.fromisoformat(day)
        lo, hi = center - timedelta(days=MATCH_DAYS_BEFORE), center + timedelta(days=MATCH_DAYS_AFTER)
    else:
        center, lo, hi = today, today - timedelta(days=MATCH_DAYS_WITHOUT_DATE), today
    rows = db.query(
        "SELECT t.id, t.booking_date, (SELECT COUNT(*) FROM receipts AS r WHERE r.tx_id = t.id) AS receipts "
        "FROM transactions AS t JOIN accounts AS a ON a.id = t.account_id "
        "WHERE a.archived = 0 AND t.amount_cents = ? AND t.booking_date BETWEEN ? AND ?",
        (-int(amount_cents), lo.isoformat(), hi.isoformat()),
    )
    # Ohne Beleg vor mit Beleg, dann nach Abstand zum Tag des Bons.
    rows.sort(key=lambda r: (r["receipts"] > 0, abs((date.fromisoformat(r["booking_date"][:10]) - center).days)))
    return [int(r["id"]) for r in rows[:MATCH_LIMIT]]


def read_text(data: bytes, layout: str = "4") -> str:
    if not data:
        raise ScanError("Die Datei ist leer.")
    if len(data) > papers.MAX_RECEIPT_BYTES:
        raise ScanError("Die Datei ist größer als 10 MB.", 413)
    return extract_text(data, layout)


def result(db: Database, text: str, today: date | None = None) -> dict:
    found = parse(text, today)
    return {**found, "text_found": bool(text.strip()),
            "match_ids": matches(db, found["amount_cents"], found["date"], today)}
