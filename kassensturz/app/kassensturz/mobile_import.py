"""Kontoauszug-Datei vom Handy: erkennen, dem Konto zuordnen, importieren.

Am Handy gibt es keine Spaltenzuordnung. Importiert wird deshalb nur, was Kassensturz ohne
Rückfrage lesen kann: CAMT, MT940, die Advanzia-Abrechnung als PDF, CSV-Exporte bekannter
Banken und jedes Format, das in der Weboberfläche schon einmal zugeordnet wurde.
"""
from __future__ import annotations

import json
import logging

from . import (
    card_bills,
    charging,
    contracts,
    household,
    importers,
    inbox,
    ledger,
    paypal_credit,
    traderepublic,
)
from .db import Database, now_iso

log = logging.getLogger("kassensturz")

UNKNOWN_FORMAT = ("Dieses Format kennt Kassensturz noch nicht. Importiere die Datei einmal in der Weboberfläche und "
                  "ordne dort die Spalten zu; danach geht es auch vom Handy.")


# Die App erkennt an „Finanzguru“, dass sie die Datei für die Zuordnung öffnen soll.
FINANZGURU = ("Das ist ein Export aus Finanzguru. Er wird mit Zuordnung von Konten und Kategorien übernommen: "
              "in der App unter Verwaltung → Konten & Import → Von Finanzguru umziehen, oder in der Weboberfläche.")


class MobileImportError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def _analyze(db: Database, data: bytes, filename: str) -> tuple[dict, bool]:
    """Liest die Datei; der zweite Wert sagt, ob eine gespeicherte Spaltenzuordnung benutzt wurde."""
    try:
        res = importers.analyze(data, filename)
        if res.get("signature"):
            prof = db.one("SELECT mapping FROM csv_profiles WHERE signature = ?", (res["signature"],))
            if prof:
                return importers.analyze(data, filename, json.loads(prof["mapping"])), True
        return res, False
    except Exception as exc:
        log.info("Import vom Handy: Datei nicht lesbar (%s)", type(exc).__name__)
        raise MobileImportError(f"Die Datei ließ sich nicht lesen: {exc}") from None


def _account(db: Database, person_id: int | None, account_id: int) -> dict | None:
    """Ein Konto, auf das diese Person importieren darf – oder None."""
    acc = db.one("SELECT * FROM accounts WHERE id = ? AND archived = 0", (account_id,))
    if acc is None or acc["kind"] == "taschengeld" or not household.sees_account(db, person_id, account_id):
        return None
    return acc


def import_file(db: Database, person_id: int | None, data: bytes, filename: str, account_id: int | None) -> dict:
    """Importiert die Datei oder sagt, dass noch ein Konto gewählt werden muss."""
    if not data:
        raise MobileImportError("Die Datei ist leer.")
    head = data[:200].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if head.startswith((b"<!doctype", b"<html", b"{\"detail\"", b"{\"error\"")):
        raise MobileImportError("Das ist keine Exportdatei, sondern eine Webseite oder Fehlermeldung. Lade den "
                                "Kontoauszug noch einmal bei der Bank herunter.")
    if charging.looks_like_export(data):
        try:
            res = charging.import_csv(db, data)
        except charging.ImportError_ as exc:
            raise MobileImportError(str(exc)) from None
        return {"status": "charging", "added": res["added"], "linked": res.get("linked", 0)}

    res, profile_used = _analyze(db, data, filename)
    if res.get("kind") == "finanzguru":
        raise MobileImportError(FINANZGURU)
    if not res.get("rows"):
        raise MobileImportError(res.get("error") or "Keine Buchungen in der Datei gefunden.")
    if res["kind"] == "csv" and res["format"] == "CSV" and not profile_used:
        raise MobileImportError(UNKNOWN_FORMAT)

    summary = {"format": res["format"], "count": res["count"], "first": res["first"], "last": res["last"]}
    if account_id is None:
        account_id = inbox.match_account(db, res, filename)
    acc = _account(db, person_id, account_id) if account_id is not None else None
    if acc is None:
        return {"status": "choose_account", **summary, "suggest": res["suggest"]["name"]}

    result = ledger.import_rows(db, acc["id"], res["rows"], "datei", filename or None, res.get("meta"))
    if res.get("signature"):
        db.execute("INSERT INTO csv_profiles(signature, mapping, account_id, updated) VALUES(?, ?, ?, ?) "
                   "ON CONFLICT(signature) DO UPDATE SET account_id = excluded.account_id, updated = excluded.updated",
                   (res["signature"], json.dumps(res["mapping"]), acc["id"], now_iso()))
    card_bills.record(db, acc["id"], res.get("card_bill"))
    paypal_credit.record(db, acc["id"], res.get("paypal_credits"))
    depot = traderepublic.record(db, acc["id"], res.get("tr_trades"))
    contracts.detect(db)
    check = res.get("pdf_check") or {}
    return {"status": "imported", **summary, "added": result["added"], "skipped": result["skipped"],
            "account": {"id": acc["id"], "name": acc["name"]},
            # True: Summe passt zu den Salden der Abrechnung; False: weicht ab; None: nicht prüfbar
            "sum_matches": check.get("matches"),
            # Wertpapierbewegungen aus dem Trade-Republic-Export, die ins Depot gingen; None bei anderen Dateien
            "trades_added": depot["added"] if depot else None}
