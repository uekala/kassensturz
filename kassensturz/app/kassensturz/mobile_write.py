"""Schreibvorgänge und Referenzlisten für die per Gerät angemeldete API der Handy-App.

Die Serverdatenbank bleibt die einzige maßgebliche Quelle. Handy-Clients dürfen

* manuelle Umsätze auf Konten ohne automatische Bankanbindung anlegen,
* Kategorie und Notiz jedes Umsatzes ändern,
* von ihnen manuell angelegte Umsätze ändern oder löschen.

Von der Bank importierte Umsätze werden hier nie gelöscht oder umgeschrieben: Der nächste
Bankabgleich brächte sie zurück, und die Dublettenerkennung beruht auf ihrem Hash.
Jede Anlage-Anfrage trägt eine vom Client erzeugte Anfrage-ID; dieselbe ID erneut zu
senden gibt den schon gespeicherten Umsatz zurück, statt einen zweiten anzulegen.
"""
from __future__ import annotations

import re
import sqlite3
import uuid
from datetime import date, timedelta
from typing import Any

from . import account_details, categorize, contracts, ledger, letters, papers
from .db import Database, now_iso
from .util import euro, tx_hash

MANUAL_SOURCE = "manual"
MAX_AMOUNT_CENTS = 10**11
MAX_COUNTERPARTY_LENGTH = 100
MAX_PURPOSE_LENGTH = 140
MAX_NOTE_LENGTH = 300
_REQUEST_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{15,63}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

CREATE_FIELDS = frozenset(
    {
        "client_request_id",
        "account_id",
        "booking_date",
        "amount_cents",
        "counterparty",
        "purpose",
        "category_id",
        "note",
    }
)
UPDATE_FIELDS = frozenset(
    {"booking_date", "amount_cents", "counterparty", "purpose", "category_id", "note", "learn", "tax_kind", "warranty_until"}
)
MANUAL_ONLY_FIELDS = frozenset({"booking_date", "amount_cents", "counterparty", "purpose"})


class MobileWriteError(Exception):
    """A mobile write request was rejected; carries a stable API error code."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _invalid(message: str) -> MobileWriteError:
    return MobileWriteError(400, "invalid_request", message)


def unknown_account() -> MobileWriteError:
    return _invalid("Das Konto ist unbekannt.")


def _clean_text(value: Any, maximum: int, field: str, *, required: bool = False) -> str | None:
    if value is None:
        if required:
            raise _invalid(f"{field} fehlt.")
        return None
    if not isinstance(value, str):
        raise _invalid(f"{field} muss Text sein.")
    normalized = " ".join(value.split())
    if not normalized:
        if required:
            raise _invalid(f"{field} fehlt.")
        return None
    if len(normalized) > maximum:
        raise _invalid(f"{field} ist zu lang.")
    return normalized


def _positive_id(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 < value < 2**63:
        raise _invalid(f"{field} ist ungültig.")
    return value


def _amount(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise _invalid("Der Betrag muss in ganzen Cent angegeben werden.")
    if value == 0 or abs(value) > MAX_AMOUNT_CENTS:
        raise _invalid("Der Betrag ist ungültig.")
    return value


def _booking_date(value: Any, *, today: date | None = None) -> str:
    if not isinstance(value, str) or not _DATE.fullmatch(value):
        raise _invalid("Das Buchungsdatum ist ungültig.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise _invalid("Das Buchungsdatum ist ungültig.") from exc
    reference = today or date.today()
    if parsed < date(2000, 1, 1) or parsed > reference + timedelta(days=366):
        raise _invalid("Das Buchungsdatum liegt außerhalb des erlaubten Bereichs.")
    return parsed.isoformat()


def _request_id(value: Any) -> str:
    if not isinstance(value, str) or not _REQUEST_ID.fullmatch(value):
        raise _invalid("Die Anfragekennung ist ungültig.")
    return value


def _category(db: Database, value: Any) -> dict:
    category_id = _positive_id(value, "category_id")
    row = db.one("SELECT id, kind FROM categories WHERE id = ?", (category_id,))
    if row is None:
        raise _invalid("Die Kategorie ist unbekannt.")
    return row


def ownership(account: dict, viewer: int | None) -> str:
    """Wem das Konto aus Sicht des Betrachters gehört: shared, mine oder child.

    child ist das Taschengeld-Konto eines Kindes, das ein Erwachsener sieht."""
    owner = account.get("owner_person_id")
    if owner is None:
        return "shared"
    return "child" if account.get("kind") == "taschengeld" and owner != viewer else "mine"


def account_accepts_manual_entries(account: dict) -> bool:
    """Nur Konten ohne FinTS- oder Open-Banking-Anbindung nehmen manuelle Einträge an."""
    return (
        not account.get("archived")
        and account.get("connection_id") is None
        and account.get("eb_session_id") is None
    )


def serialize_transaction(row: dict) -> dict:
    """Umsatz-DTO mit erlaubten Feldern, gemeinsam für Listen- und Schreibantworten."""
    return {
        "id": int(row["id"]),
        "account_id": int(row["account_id"]),
        "booking_date": row["booking_date"],
        "value_date": row.get("value_date"),
        "amount_cents": int(row["amount_cents"]),
        "currency": row.get("currency") or "EUR",
        "counterparty": row.get("counterparty"),
        "purpose": row.get("purpose"),
        "note": row.get("note"),
        "account_name": row.get("account_name"),
        "category": (
            {"id": int(row["category_id"]), "name": row.get("category_name")}
            if row.get("category_id") is not None
            else None
        ),
        "manual": row.get("source") == MANUAL_SOURCE,
        "tax_kind": row.get("tax_kind"),
        "warranty_until": row.get("warranty_until"),
        "receipt_count": int(row.get("receipt_count") or 0),
    }


def _load(db: Database, where: str, params: tuple) -> dict | None:
    return db.one(
        "SELECT t.id, t.account_id, t.booking_date, t.value_date, t.amount_cents, t.currency, "
        "t.counterparty, t.purpose, t.note, t.source, t.category_id, t.tax_kind, t.warranty_until, "
        "(SELECT COUNT(*) FROM receipts AS r WHERE r.tx_id = t.id) AS receipt_count, "
        "a.name AS account_name, c.name AS category_name "
        "FROM transactions AS t JOIN accounts AS a ON a.id = t.account_id "
        "LEFT JOIN categories AS c ON c.id = t.category_id "
        f"WHERE a.archived = 0 AND {where}",
        params,
    )


def _require_transaction(db: Database, tx_id: int) -> dict:
    if isinstance(tx_id, bool) or not isinstance(tx_id, int) or not 0 < tx_id < 2**63:
        raise MobileWriteError(404, "not_found", "Buchung nicht gefunden.")
    row = _load(db, "t.id = ?", (tx_id,))
    if row is None:
        raise MobileWriteError(404, "not_found", "Buchung nicht gefunden.")
    return row


def create_transaction(db: Database, payload: dict, *, today: date | None = None) -> tuple[dict, bool]:
    """Einen manuellen Umsatz einfügen. Gibt ``(dto, created)`` zurück.

    ``created`` ist False, wenn die Anfrage-ID schon benutzt wurde; der gespeicherte
    Umsatz kommt in diesem Fall unverändert zurück.
    """
    unknown = set(payload) - CREATE_FIELDS
    if unknown:
        raise _invalid("Die Anfrage enthält unbekannte Felder.")

    request_id = _request_id(payload.get("client_request_id"))
    account_id = _positive_id(payload.get("account_id"), "account_id")
    booking_date = _booking_date(payload.get("booking_date"), today=today)
    amount_cents = _amount(payload.get("amount_cents"))
    counterparty = _clean_text(
        payload.get("counterparty"), MAX_COUNTERPARTY_LENGTH, "Gegenüber", required=True
    )
    purpose = _clean_text(payload.get("purpose"), MAX_PURPOSE_LENGTH, "Verwendungszweck")
    note = _clean_text(payload.get("note"), MAX_NOTE_LENGTH, "Notiz")
    category = _category(db, payload["category_id"]) if payload.get("category_id") is not None else None

    with db.tx(immediate=True):
        existing = _load(db, "t.client_request_id = ?", (request_id,))
        if existing is not None:
            return serialize_transaction(existing), False

        account = db.one("SELECT * FROM accounts WHERE id = ?", (account_id,))
        if account is None or account.get("archived"):
            raise unknown_account()
        if not account_accepts_manual_entries(account):
            raise MobileWriteError(
                409,
                "account_not_manual",
                "Auf Konten mit Bankabruf können keine Umsätze von Hand angelegt werden.",
            )

        data = {
            "account_id": account_id,
            "booking_date": booking_date,
            "value_date": booking_date,
            "amount_cents": amount_cents,
            "currency": account.get("currency") or "EUR",
            "counterparty": counterparty,
            "purpose": purpose,
            "note": note,
            "source": MANUAL_SOURCE,
            "hash": tx_hash(account_id, booking_date, amount_cents, counterparty, purpose),
            "client_request_id": request_id,
            "created": now_iso(),
        }
        if category is not None:
            data.update(
                {
                    "category_id": category["id"],
                    "category_locked": 1,
                    "is_transfer": 1 if category["kind"] == "transfer" else 0,
                    "rule_ref": "manual",
                }
            )
        try:
            tx_id = db.insert("transactions", data)
        except sqlite3.IntegrityError:
            # Eine gleichzeitige Anfrage mit derselben ID war schneller.
            existing = _load(db, "t.client_request_id = ?", (request_id,))
            if existing is None:
                raise
            return serialize_transaction(existing), False

    if category is None:
        categorize.recategorize(db, [tx_id])
    return serialize_transaction(_require_transaction(db, tx_id)), True


def update_transaction(db: Database, tx_id: int, payload: dict, *, today: date | None = None) -> dict:
    """Einen Umsatz ändern. Bankumsätze nehmen nur Kategorie und Notiz an."""
    if not payload:
        raise _invalid("Die Anfrage enthält keine Änderungen.")
    unknown = set(payload) - UPDATE_FIELDS
    if unknown:
        raise _invalid("Die Anfrage enthält unbekannte Felder.")

    with db.tx(immediate=True):
        row = _require_transaction(db, tx_id)
        manual = row.get("source") == MANUAL_SOURCE
        if not manual and set(payload) & MANUAL_ONLY_FIELDS:
            raise MobileWriteError(
                409,
                "not_editable",
                "Bei Bankumsätzen lassen sich nur Kategorie, Notiz, Steuerart und Garantie ändern.",
            )

        data: dict[str, Any] = {}
        if "note" in payload:
            data["note"] = _clean_text(payload["note"], MAX_NOTE_LENGTH, "Notiz")
        if "tax_kind" in payload:
            try:
                data["tax_kind"] = papers.clean_tax_kind(payload["tax_kind"])
            except (papers.PaperError, TypeError):
                raise _invalid("Die Steuerart ist unbekannt.") from None
        if "warranty_until" in payload:
            try:
                data["warranty_until"] = papers.clean_warranty(payload["warranty_until"])
            except papers.PaperError as error:
                raise _invalid(str(error)) from None
        if payload.get("category_id") is not None:
            category = _category(db, payload["category_id"])
            data.update(
                {
                    "category_id": category["id"],
                    "category_locked": 1,
                    "is_transfer": 1 if category["kind"] == "transfer" else 0,
                    "rule_ref": "manual",
                }
            )
        elif "category_id" in payload:
            raise _invalid("Die Kategorie ist unbekannt.")

        if manual:
            if "booking_date" in payload:
                data["booking_date"] = _booking_date(payload["booking_date"], today=today)
                data["value_date"] = data["booking_date"]
            if "amount_cents" in payload:
                data["amount_cents"] = _amount(payload["amount_cents"])
            if "counterparty" in payload:
                data["counterparty"] = _clean_text(
                    payload["counterparty"], MAX_COUNTERPARTY_LENGTH, "Gegenüber", required=True
                )
            if "purpose" in payload:
                data["purpose"] = _clean_text(
                    payload["purpose"], MAX_PURPOSE_LENGTH, "Verwendungszweck"
                )
            if set(data) & MANUAL_ONLY_FIELDS:
                merged = {**row, **data}
                data["hash"] = tx_hash(
                    merged["account_id"],
                    merged["booking_date"],
                    merged["amount_cents"],
                    merged.get("counterparty"),
                    merged.get("purpose"),
                )
        learn = payload.get("learn", True)
        if not isinstance(learn, bool):
            raise _invalid("learn muss true oder false sein.")
        if "learn" in payload and len(payload) == 1:
            raise _invalid("Die Anfrage enthält keine Änderungen.")
        db.update("transactions", "id", tx_id, data)
        learned = None
        if "category_id" in data and learn:
            learned = categorize.learn(db, {**row, **data}, data["category_id"])
    result = serialize_transaction(_require_transaction(db, tx_id))
    # Ähnliche Buchungen folgen der Korrektur; die Zahl zeigt die App an.
    result["also_changed"] = categorize.recategorize(db) if learned else 0
    result["learned"] = bool(learned)
    return result


def assign_payee(db: Database, view, tx_id: int, payload: dict) -> dict:
    """Eine Kategorie für alle Buchungen der Gegenstelle setzen, auch künftige (lange auf die Kategorie drücken).

    ``payload`` nennt ``category_id`` und auf Wunsch ``overwrite``. Geändert wird nur, was die ``view`` zeigt, und
    nur in derselben Richtung: Wer eine Erstattung zuordnet, lässt die Einkäufe beim selben Händler in Ruhe.
    Was schon fest eine andere Kategorie hat (selbst gewählt oder aus Finanzguru), bleibt ohne ``overwrite``
    stehen und wird als ``kept`` gezählt, damit die Oberfläche einmal nachfragen kann.

    Gibt {"count": Buchungen mit dieser Kategorie, "changed": davon geändert, "kept", "payee", "category",
    "rule": eigene Regel, die künftige Buchungen weiter anders zuordnet} zurück. ``payee`` ist None, wenn sich die Gegenstelle nicht erkennen lässt; dann gilt die Wahl nur für
    diese eine Buchung."""
    if not {"category_id"} <= set(payload) <= {"category_id", "overwrite"}:
        raise _invalid("Erwartet werden category_id und auf Wunsch overwrite.")
    overwrite = payload.get("overwrite", False)
    if not isinstance(overwrite, bool):
        raise _invalid("overwrite muss true oder false sein.")
    category = _category(db, payload["category_id"])
    target = category["id"]
    _require_transaction(db, tx_id)
    manual = {"category_id": target, "category_locked": 1, "rule_ref": "manual",
              "is_transfer": 1 if category["kind"] == "transfer" else 0}
    with db.tx(immediate=True):
        anchor = db.one("SELECT * FROM transactions WHERE id = ?", (tx_id,))
        found = [r for r in categorize.same_payee(db, view, anchor) if r["id"] != tx_id]
        fixed = [r for r in found if r["category_locked"] and r["category_id"] != target]
        kept = [] if overwrite else fixed
        skip = {r["id"] for r in kept}
        rows = [r for r in found if r["id"] not in skip]
        db.update("transactions", "id", tx_id, manual)
        # Jede Schreibweise wird gemerkt, damit auch künftige Buchungen folgen; die gewählte zuletzt.
        variants = {categorize.learn_key(r): r for r in rows}
        for row in [*variants.values(), anchor]:
            categorize.learn(db, row, target)
        # Fest Gesetztes wird wieder frei, damit es späteren Änderungen folgt wie der Rest.
        db.executemany("UPDATE transactions SET category_locked = 0 WHERE id = ?",
                       [(r["id"],) for r in rows if r["category_locked"] and r["category_id"] != target])
    categorize.recategorize(db)
    # Wo eine eigene Regel vorgeht, gilt die Wahl trotzdem. Künftige Buchungen ordnet aber weiter die Regel zu;
    # das sagt die Oberfläche dazu.
    now = {r["id"]: r for r in db.query("SELECT id, category_id, rule_ref FROM transactions")}
    rule = None
    with db.tx(immediate=True):
        for row in rows:
            if now[row["id"]]["category_id"] != target:
                ref = now[row["id"]]["rule_ref"] or ""
                if ref.startswith("user:"):
                    rule = db.scalar("SELECT pattern FROM rules WHERE id = ?", (int(ref[5:]),)) or rule
                db.update("transactions", "id", row["id"], manual)
    return {
        "count": len(rows) + 1,
        "changed": sum(1 for r in [anchor, *rows] if r["category_id"] != target),
        "kept": len(kept),
        "payee": " ".join((anchor["counterparty"] or "").split())[:80] or None if categorize.learn_key(anchor) else None,
        "category": db.scalar("SELECT name FROM categories WHERE id = ?", (target,)),
        "rule": rule,
    }


def payee_note(result: dict) -> str:
    """Was „Für alle Buchungen“ geändert hat, als ein Satz fürs Protokoll."""
    what = f"Kategorie „{result['category']}“"
    if not result["payee"]:
        return what
    return f"{what} für alle Buchungen dieser Gegenstelle ({result['count']})"


MAX_ACCEPT_IDS = 100


def accept_suggestions(db: Database, view, ids: Any) -> dict:
    """Übernimmt die Vorschläge aus „Zuordnen“ für die genannten Buchungen auf einmal.

    Der Server rechnet die Vorschläge selbst neu aus und nimmt nur Buchungen, die die Person sieht und die
    noch ohne richtige Kategorie sind. Jede Übernahme zählt wie eine eigene Wahl: Sie wird gemerkt, und
    gleiche Empfänger folgen. Gibt {"changed": …, "also_changed": …} zurück."""
    if (not isinstance(ids, list) or not ids or len(ids) > MAX_ACCEPT_IDS
            or any(isinstance(i, bool) or not isinstance(i, int) or i <= 0 for i in ids)):
        raise _invalid(f"ids muss eine Liste von 1 bis {MAX_ACCEPT_IDS} Buchungen sein.")
    from . import mobile_read

    wanted = list(dict.fromkeys(ids))
    open_items = mobile_read.list_transactions(view, ids=wanted, limit=len(wanted), triage=True)["items"]
    hints = categorize.suggestions(db, [
        {"id": i["id"], "counterparty": i["counterparty"], "purpose": i["purpose"], "amount_cents": i["amount_cents"]}
        for i in open_items
    ])
    kinds = {r["id"]: r["kind"] for r in db.query("SELECT id, kind FROM categories")}
    changed = 0
    learned = False
    with db.tx():
        for tx_id, category_id in hints.items():
            if kinds.get(category_id) not in ("income", "expense"):
                continue
            db.update("transactions", "id", tx_id, {"category_id": category_id, "category_locked": 1,
                                                     "is_transfer": 0, "rule_ref": "manual"})
            row = db.one("SELECT * FROM transactions WHERE id = ?", (tx_id,))
            learned = bool(categorize.learn(db, row, category_id)) or learned
            changed += 1
    also = categorize.recategorize(db) if learned else 0
    return {"changed": changed, "also_changed": also}


def delete_transaction(db: Database, tx_id: int) -> None:
    """Einen von Hand angelegten Umsatz samt seinen Aufteilungen löschen."""
    with db.tx(immediate=True):
        row = _require_transaction(db, tx_id)
        if row.get("source") != MANUAL_SOURCE:
            raise MobileWriteError(
                409,
                "not_deletable",
                "Bankumsätze können nicht gelöscht werden.",
            )
        db.execute("DELETE FROM contract_links WHERE tx_id = ?", (tx_id,))
        db.execute("DELETE FROM splits WHERE tx_id = ?", (tx_id,))
        db.execute(
            "DELETE FROM transactions WHERE id = ? AND source = ?",
            (tx_id, MANUAL_SOURCE),
        )


MAX_SPLITS = 10
MAX_SPLIT_NOTE = 120


def get_splits(db: Database, tx_id: int) -> dict:
    """Wie eine Buchung auf Kategorien verteilt ist. Was keinem Teil gehört, bleibt bei der Kategorie der Buchung."""
    row = _require_transaction(db, tx_id)
    parts = db.query(
        "SELECT s.id, s.amount_cents, s.category_id, s.note, c.name AS category_name FROM splits AS s "
        "LEFT JOIN categories AS c ON c.id = s.category_id WHERE s.tx_id = ? ORDER BY s.id",
        (tx_id,),
    )
    items = [
        {
            "id": int(p["id"]),
            "amount_cents": int(p["amount_cents"]),
            "category": ({"id": int(p["category_id"]), "name": p["category_name"]}
                         if p["category_id"] is not None else None),
            "note": p["note"],
        }
        for p in parts
    ]
    amount = int(row["amount_cents"])
    return {
        "amount_cents": amount,
        "category": ({"id": int(row["category_id"]), "name": row.get("category_name")}
                     if row.get("category_id") is not None else None),
        "splits": items,
        "rest_cents": amount - sum(i["amount_cents"] for i in items),
    }


def set_splits(db: Database, tx_id: int, parts: Any) -> dict:
    """Verteilt eine Buchung auf Kategorien; eine leere Liste hebt die Aufteilung auf.

    Jeder Teil hat das Vorzeichen der Buchung, zusammen höchstens ihren Betrag. Den Rest behält die Kategorie der
    Buchung selbst."""
    if not isinstance(parts, list) or len(parts) > MAX_SPLITS:
        raise _invalid(f"Höchstens {MAX_SPLITS} Teile.")
    with db.tx(immediate=True):
        row = _require_transaction(db, tx_id)
        amount = int(row["amount_cents"])
        clean = []
        for part in parts:
            if not isinstance(part, dict) or set(part) - {"amount_cents", "category_id", "note"}:
                raise _invalid("Ein Teil ist ungültig.")
            cents = _amount(part.get("amount_cents"))
            if (cents > 0) != (amount > 0):
                raise _invalid("Ein Teil muss dasselbe Vorzeichen haben wie die Buchung.")
            category = _category(db, part.get("category_id"))
            note = _clean_text(part.get("note"), MAX_SPLIT_NOTE, "Die Notiz")
            clean.append((cents, int(category["id"]), note))
        if abs(sum(c for c, _, _ in clean)) > abs(amount):
            raise _invalid("Die Teile sind zusammen größer als die Buchung.")
        db.execute("DELETE FROM splits WHERE tx_id = ?", (tx_id,))
        for cents, category_id, note in clean:
            db.insert("splits", {"tx_id": tx_id, "amount_cents": cents, "category_id": category_id, "note": note})
    return get_splits(db, tx_id)


CASH_KIND = "bargeld"
MAX_MANUAL_ACCOUNTS = 20


def create_cash_account(db: Database, payload: dict, *, today: date | None = None,
                        owner_person_id: int | None = None) -> dict:
    """Ein Konto ohne Bankanbindung anlegen, damit die App Bargeld buchen kann.

    Nur diese eine Art lässt sich aus der App anlegen. Bankkonten, Geldanlagen
    und Kredite bleiben in der Oberfläche von Home Assistant. Das Konto gehört der
    Person des Geräts; ob es ein gemeinsames wird, wird ebenfalls dort entschieden.
    """
    if set(payload) - {"name", "balance_cents"}:
        raise _invalid("Die Anfrage enthält unbekannte Felder.")
    name = payload.get("name")
    if not isinstance(name, str) or not name.strip():
        raise _invalid("Bitte gib dem Konto einen Namen.")
    name = " ".join(name.split())[:60]
    balance = payload.get("balance_cents")
    if balance is not None and (isinstance(balance, bool) or not isinstance(balance, int) or not 0 <= balance <= 100_000_000):
        raise _invalid("Der Bestand ist ungültig.")
    with db.tx(immediate=True):
        if db.one("SELECT id FROM accounts WHERE lower(name) = lower(?) AND archived = 0", (name,)):
            raise MobileWriteError(409, "duplicate", "Ein Konto mit diesem Namen gibt es schon.")
        manual = db.scalar(
            "SELECT COUNT(*) FROM accounts WHERE archived = 0 AND connection_id IS NULL AND eb_session_id IS NULL")
        if int(manual or 0) >= MAX_MANUAL_ACCOUNTS:
            raise MobileWriteError(409, "limit", "Mehr Konten lassen sich aus der App nicht anlegen.")
        data = {"name": name, "kind": CASH_KIND, "in_forecast": 1, "created": now_iso(),
                "owner_person_id": owner_person_id,
                "sort": int(db.scalar("SELECT COALESCE(MAX(sort), 0) FROM accounts") or 0) + 1}
        if balance is not None:
            # Der Bestand gilt bis gestern, damit Umsätze von heute schon mitzählen.
            data["balance_cents"] = balance
            data["balance_date"] = ((today or date.today()) - timedelta(days=1)).isoformat()
        account_id = db.insert("accounts", data)
    return next(a for a in list_accounts(db)["items"] if a["id"] == account_id)


# Was sich aus der App anlegen lässt. Taschengeld bleibt in der Weboberfläche, weil dazu Betrag, Rhythmus und Kind gehören.
APP_ACCOUNT_KINDS = ("giro", "tagesgeld", "sparkonto", "kreditkarte", "paypal", CASH_KIND, "depot", "festgeld", "vl",
                     "immobilie", "fahrzeug", "kredit", "sonstiges")


def create_account(db: Database, payload: dict, *, today: date | None = None, owner_person_id: int | None = None) -> dict:
    """Ein Konto ohne Bankanbindung anlegen. Ohne ``kind`` wie bisher ein Bargeld-Konto.

    Das Konto gehört der Person des Geräts. Umsätze kommen danach von Hand oder aus einer Datei; eine Bank
    wird in der Weboberfläche verbunden.
    """
    if "kind" not in payload:
        return create_cash_account(db, payload, today=today, owner_person_id=owner_person_id)
    if set(payload) - ({"name", "kind"} | account_details.FIELDS):
        raise _invalid("Die Anfrage enthält unbekannte Felder.")
    kind = payload.get("kind")
    if kind not in APP_ACCOUNT_KINDS:
        raise _invalid("Diese Kontoart lässt sich in der App nicht anlegen.")
    name = payload.get("name")
    if not isinstance(name, str) or not name.strip():
        raise _invalid("Bitte gib dem Konto einen Namen.")
    name = " ".join(name.split())[:60]
    details, image = _account_details(db, payload)
    with db.tx(immediate=True):
        if db.one("SELECT id FROM accounts WHERE lower(name) = lower(?) AND archived = 0", (name,)):
            raise MobileWriteError(409, "duplicate", "Ein Konto mit diesem Namen gibt es schon.")
        manual = db.scalar(
            "SELECT COUNT(*) FROM accounts WHERE archived = 0 AND connection_id IS NULL AND eb_session_id IS NULL")
        if int(manual or 0) >= MAX_MANUAL_ACCOUNTS:
            raise MobileWriteError(409, "limit", "Mehr Konten lassen sich aus der App nicht anlegen.")
        known = categorize.known_settlement(name, kind)
        account_id = db.insert("accounts", {
            "name": name, "kind": kind, "created": now_iso(), "owner_person_id": owner_person_id,
            # Damit die Abbuchung der Karte auf dem Girokonto als Umbuchung gilt und nicht doppelt zählt.
            "settlement_pattern": known[0] if known else None,
            # Rücklagen, Anlagen und Kredite sind nicht für den Alltag da.
            "in_forecast": 0 if kind in ledger.SAVINGS_KINDS else 1,
            "sort": int(db.scalar("SELECT COALESCE(MAX(sort), 0) FROM accounts") or 0) + 1} | details)
        if image is not None:
            account_details.save_image(db, account_id, image)
    return next(a for a in list_accounts(db)["items"] if a["id"] == account_id)


def _account_details(db: Database, payload: dict) -> tuple[dict, tuple[str, bytes] | None]:
    try:
        return account_details.clean(db, payload), account_details.decode_image(payload.get("account_image"))
    except account_details.AccountDetailsError as error:
        raise _invalid(str(error)) from None


def update_account(db: Database, account_id: int, payload: dict) -> tuple[dict | None, str]:
    """Ein Konto umbenennen, ausblenden oder Zins und Rate eines Kredits setzen.

    Gibt das Konto (None, wenn es jetzt ausgeblendet ist) und den Satz für das Änderungsprotokoll zurück.
    """
    from . import loans

    allowed = {"name", "archived", "loan_rate_milli", "loan_payment_cents", "loan_balloon_cents", "matures_on",
               "loan_amount_cents", "loan_start", "loan_down_cents", "depreciation_milli", "loan_asset_id",
               "asset_details", "local_currency", "overdraft_cents", "overdraft_rate_milli", "forecast_warn",
               "everyday_override_cents", "in_forecast"}
    if not payload or set(payload) - (allowed | account_details.FIELDS):
        raise _invalid("Die Anfrage enthält unbekannte Felder.")
    account = db.one("SELECT * FROM accounts WHERE id = ? AND archived = 0", (account_id,))
    if account is None:
        raise MobileWriteError(404, "not_found", "Konto nicht gefunden.")
    data: dict = {}
    notes = []
    if "name" in payload:
        name = payload["name"]
        if not isinstance(name, str) or not name.strip():
            raise _invalid("Bitte gib dem Konto einen Namen.")
        name = " ".join(name.split())[:60]
        if name != account["name"]:
            if db.one("SELECT id FROM accounts WHERE lower(name) = lower(?) AND archived = 0 AND id != ?", (name, account_id)):
                raise MobileWriteError(409, "duplicate", "Ein Konto mit diesem Namen gibt es schon.")
            data["name"] = name
            notes.append(f"„{account['name']}“ heißt jetzt „{name}“")
    if {"loan_rate_milli", "loan_payment_cents", "loan_balloon_cents", "matures_on", "loan_amount_cents", "loan_start",
            "loan_down_cents"} & set(payload):
        if account["kind"] != "kredit":
            raise _invalid("Zins, Rate und Laufzeit gibt es nur bei einem Kredit.")
        try:
            data.update(loans.clean_terms(payload))
        except loans.LoanError as error:
            raise _invalid(error.message) from None
        if "matures_on" in payload:
            value = payload["matures_on"]
            if value in (None, ""):
                data["matures_on"] = None
            else:
                try:
                    data["matures_on"] = date.fromisoformat(value).isoformat() if isinstance(value, str) else None
                except ValueError:
                    data["matures_on"] = None
                if data["matures_on"] is None:
                    raise _invalid("Das Laufzeitende ist ungültig.")
        notes.append(f"Zins, Rate oder Laufzeit von „{account['name']}“ geändert")
    if {"loan_asset_id", "asset_details"} & set(payload):
        from . import marktwert

        try:
            if "loan_asset_id" in payload:
                if account["kind"] != "kredit":
                    raise marktwert.AssetError("Einen Sachwert dahinter gibt es nur bei einem Kredit.")
                data["loan_asset_id"] = marktwert.check_asset(db, payload["loan_asset_id"])
            if "asset_details" in payload:
                if account["kind"] not in marktwert.KINDS:
                    raise marktwert.AssetError("Eine Beschreibung gibt es nur bei Fahrzeug und Immobilie.")
                data["asset_details"] = marktwert.clean_details(payload["asset_details"])
        except marktwert.AssetError as error:
            raise _invalid(str(error)) from None
        notes.append(f"Sachwert-Angaben von „{account['name']}“ geändert")
    if "depreciation_milli" in payload:
        from . import wertverlust

        if account["kind"] not in wertverlust.KINDS:
            raise _invalid("Eine Wertentwicklung gibt es nur bei Fahrzeug und Immobilie.")
        try:
            data["depreciation_milli"] = wertverlust.clean(payload["depreciation_milli"])
        except wertverlust.DepreciationError as error:
            raise _invalid(str(error)) from None
        notes.append(f"Wertverlust von „{account['name']}“ geändert")
    if "local_currency" in payload:
        from . import landeswaehrung

        if account["kind"] != landeswaehrung.KIND:
            raise _invalid("Eine Landeswährung gibt es nur bei einer Immobilie.")
        try:
            data["local_currency"] = landeswaehrung.clean(payload["local_currency"])
        except landeswaehrung.CurrencyError as error:
            raise _invalid(str(error)) from None
        notes.append(f"Landeswährung von „{account['name']}“ geändert")
    if {"overdraft_cents", "overdraft_rate_milli", "forecast_warn", "everyday_override_cents"} & set(payload):
        from . import dispo

        try:
            data.update(dispo.with_source(account, dispo.clean(account["kind"], payload)))
        except dispo.DispoError as error:
            raise _invalid(str(error)) from None
        notes.append(f"Dispo von „{account['name']}“ geändert")
    if "in_forecast" in payload:
        if not isinstance(payload["in_forecast"], bool):
            raise _invalid("Ungültige Angabe zur Prognose.")
        data["in_forecast"] = 1 if payload["in_forecast"] else 0
        notes.append(f"„{account['name']}“ {'zählt wieder' if payload['in_forecast'] else 'zählt nicht mehr'} in der Prognose")
    if "archived" in payload:
        if payload["archived"] is not True:
            raise _invalid("Einblenden geht in der Weboberfläche.")
        if account["kind"] == "taschengeld":
            raise _invalid("Ein Taschengeld-Konto verwaltest du in der Weboberfläche.")
        data["archived"] = 1
        notes.append(f"„{data.get('name', account['name'])}“ ausgeblendet")
    details, image = _account_details(db, payload)
    if details or "account_image" in payload:
        notes.append(f"Kontodarstellung von „{account['name']}“ geändert")
    with db.tx():
        if db.one("SELECT id FROM accounts WHERE id = ? AND archived = 0", (account_id,)) is None:
            raise unknown_account()
        if data or details:
            db.update("accounts", "id", account_id, data | details)
        if "account_image" in payload:
            account_details.save_image(db, account_id, image)
    item = next((a for a in list_accounts(db)["items"] if a["id"] == account_id), None)
    return item, "; ".join(notes) or f"„{account['name']}“ unverändert"


MAX_VALUE_CENTS = 10_000_000_000  # 100 Mio. €


def value_editable(account: dict) -> bool:
    """Depot, Festgeld, VL, Immobilie und Kredit ohne Bankabruf: Ihr Wert wird von Hand eingetragen."""
    return (account.get("kind") in ledger.VALUE_KINDS and not account.get("archived")
            and account.get("connection_id") is None and account.get("eb_session_id") is None
            # Depot mit Positionen: Der Wert ist ihre Summe.
            and not account.get("holdings_count"))


def set_account_value(db: Database, account_id: int, payload: dict, *, today: date | None = None) -> tuple[dict, str]:
    """Trägt den heutigen Wert eines Depots oder die Restschuld eines Kredits ein.

    Gibt das Konto und den Satz fürs Änderungsprotokoll zurück. Ein Wert je Tag; der letzte gilt.
    """
    if set(payload) != {"value_cents"}:
        raise _invalid("Erwartet wird genau das Feld value_cents.")
    value = payload["value_cents"]
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_VALUE_CENTS:
        raise _invalid("Der Betrag ist ungültig.")
    on = (today or date.today()).isoformat()
    with db.tx(immediate=True):
        account = db.one("SELECT * FROM accounts WHERE id = ?", (account_id,))
        if account is None or account.get("archived"):
            raise unknown_account()
        if not value_editable(account) or db.scalar("SELECT 1 FROM holdings WHERE account_id = ? LIMIT 1", (account_id,)):
            raise MobileWriteError(409, "not_editable", "Für dieses Konto lässt sich kein Wert eintragen.")
        cents = ledger.signed_value(account["kind"], value)
        ledger.set_balance_anchor(db, account_id, cents, on)
        ledger.record_valuation(db, account_id, cents, on)
    word = "Restschuld" if account["kind"] == "kredit" else "Wert"
    return (next(a for a in list_accounts(db)["items"] if a["id"] == account_id),
            f"{word} von „{account['name']}“ eingetragen: {euro(value)}")


def list_accounts(db: Database) -> dict:
    """Aktive Konten mit aktuellem Saldo; keine IBAN und keine Bankreferenz."""
    items = []
    for account in ledger.accounts_with_balance(db):
        items.append(
            {
                "id": int(account["id"]),
                "name": account.get("name"),
                "type": account.get("kind"),
                "currency": account.get("currency") or "EUR",
                "balance_cents": int(account.get("balance_now") or 0),
                "balance_known": bool(account.get("balance_known")),
                "balance_date": account.get("balance_date"),
                "transaction_count": int(account.get("tx_count") or 0),
                "manual_entries": account_accepts_manual_entries(account),
                "value_editable": value_editable(account),
                # Depot: Zahl der Positionen; dann zeigt die App sie statt „Wert eintragen“
                "holdings_count": int(account.get("holdings_count") or 0),
                # "mine" oder "shared"; fremde private Konten kommen hier gar nicht an
                "ownership": ownership(account, getattr(db, "person_id", None)),
                # Girokonto: Dispo-Rahmen, Zinssatz, genutzt, noch verfügbar, Zinsen im Monat; sonst null
                "overdraft": account.get("dispo"),
                # Immobilie im Ausland: Wert in Landeswährung mit Kurs und Tag, sonst null
                "local_value": account.get("local_value"),
                **account_details.presentation(account),
            }
        )
    return {"items": items}


MAX_BUDGET_CENTS = 10_000_000  # 100.000 € im Monat
MAX_BUDGET_BP = 10_000  # 100 % vom Einkommen


def set_budget(db: Database, category_id: int, payload: dict) -> dict:
    """Setzt oder entfernt das Monatsbudget einer Ausgabenkategorie.

    limit_cents ist ein Festbetrag, share_bp ein Anteil am Einkommen der Periode in
    Hundertstel Prozent (0 bis 10000). Genau eines der beiden Felder; null entfernt.
    """
    if set(payload) not in ({"limit_cents"}, {"share_bp"}):
        raise _invalid("Erwartet wird genau das Feld limit_cents oder share_bp.")
    share = "share_bp" in payload
    value = payload["share_bp" if share else "limit_cents"]
    if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
        raise _invalid("Der Wert muss eine ganze Zahl oder null sein.")
    if share and value is not None and not 0 <= value <= MAX_BUDGET_BP:
        raise _invalid("Der Anteil muss zwischen 0 und 100 % liegen.")
    if not share and value is not None and not 0 < value <= MAX_BUDGET_CENTS:
        raise _invalid("Das Budget muss zwischen 0,01 € und 100.000 € liegen.")
    category = db.one("SELECT id, name, kind, budget_cents FROM categories WHERE id = ?", (category_id,))
    if not category:
        raise MobileWriteError(404, "not_found", "Kategorie nicht gefunden.")
    if category["kind"] != "expense":
        raise _invalid("Budgets gibt es nur für Ausgabenkategorien.")
    if share:
        if value:
            from . import budget_strategy  # erst hier: budget_strategy zieht die Auswertung nach
            problem = budget_strategy.share_error(db, category_id, value)
            if problem:
                raise _invalid(problem)
        db.update("categories", "id", category_id, {"budget_bp": value})
        return {"category_id": category_id, "name": category["name"],
                "limit_cents": category["budget_cents"], "share_bp": value}
    # Ein Festbetrag ersetzt einen Anteil, sonst bliebe der Anteil wirksam.
    if value:
        from . import budget_strategy
        problem = budget_strategy.fixed_error(db, category_id, value)
        if problem:
            raise _invalid(problem)
    db.update("categories", "id", category_id, {"budget_cents": value, "budget_bp": None})
    return {"category_id": category_id, "name": category["name"], "limit_cents": value}


def list_categories(db: Database) -> dict:
    rows = db.query(
        "SELECT id, name, parent_id, kind, color, budget_cents, builtin_key FROM categories ORDER BY sort, name"
    )
    return {
        "items": [
            {
                "id": int(row["id"]),
                "name": row.get("name"),
                "parent_id": row.get("parent_id"),
                "kind": row.get("kind"),
                "color": row.get("color"),
                "budget_cents": row.get("budget_cents"),
                # Selbst angelegt: lässt sich verschieben und löschen
                "custom": not row.get("builtin_key"),
            }
            for row in rows
        ]
    }


def _contract_item(contract: dict, reference: date, main_key: str | None = None) -> dict:
    return {
        "key": contract["key"],
        "name": contract.get("name"),
        "kind": contract.get("kind"),
        "interval": contract.get("interval"),
        "amount_cents": int(contract.get("amount_cents") or 0),
        "monthly_cents": int(contract.get("monthly_cents") or 0),
        "next_due": contract.get("next_due"),
        "status": contract.get("status"),
        "running": bool(contracts.is_running(contract, reference)),
        "category_name": contract.get("category_name"),
        "account_id": contract.get("account_id"),
        "account_name": contract.get("account_name"),
        "cancellation_deadline": contract.get("deadline"),
        "price_change_cents": contract.get("price_change_cents"),
        "manual": bool(contract.get("manual")),
        "match_pattern": contract.get("match_pattern"),
        # Nach dem Hauptgehalt richtet sich „bis zum nächsten Gehalt“; nur ein Eingang trägt es.
        "main_income": main_key is not None and contract["key"] == main_key,
    }


def list_contracts(db: Database, *, today: date | None = None, view=None) -> dict:
    """Erkannte und manuelle Verträge und Eingänge ohne Anbieterkontakt oder Kundendaten."""
    reference = today or date.today()
    contracts.detect(db)
    rows = contracts.list_contracts(view or db)
    main_key = contracts.main_income_key(db, rows, reference)
    items = [_contract_item(contract, reference, main_key) for contract in rows if contract.get("status") != "ignored"]
    return {"items": items, "main_income": main_key}


CONTRACT_STATUSES = ("detected", "confirmed", "ignored", "cancelled")
LETTER_MODES = ("ordentlich", "sonder", "termin")
MAX_CONTRACT_KEY = 200
MAX_CONTRACT_NAME = 60
MAX_CONTRACT_CENTS = 10_000_000
# Was nur ein selbst angelegter Eintrag ändern darf; ein erkannter folgt den Buchungen.
MANUAL_FIELDS = {"name", "amount_cents", "interval", "next_due", "match_pattern", "account_id"}


def _contract(db: Database, key: str) -> dict:
    if not key or len(key) > MAX_CONTRACT_KEY:
        raise MobileWriteError(404, "not_found", "Vertrag nicht gefunden.")
    row = db.one("SELECT * FROM contracts WHERE key = ?", (key,))
    if not row:
        raise MobileWriteError(404, "not_found", "Vertrag nicht gefunden.")
    return row


def _manual_fields(db: Database, payload: dict, kind: str | None) -> dict:
    """Prüft die Angaben eines selbst angelegten Eintrags. ``kind`` ist die Art eines vorhandenen Eintrags;
    der Betrag behält dann sein Vorzeichen."""
    data: dict = {}
    if "name" in payload:
        name = payload["name"]
        if not isinstance(name, str) or not " ".join(name.split()):
            raise _invalid("Der Name fehlt.")
        data["name"] = data["counterparty"] = " ".join(name.split())[:MAX_CONTRACT_NAME]
    if "amount_cents" in payload:
        cents = payload["amount_cents"]
        if isinstance(cents, bool) or not isinstance(cents, int) or cents == 0 or abs(cents) > MAX_CONTRACT_CENTS:
            raise _invalid("Der Betrag ist ungültig.")
        if kind and (cents > 0) != (kind == "income"):
            raise _invalid("Aus einer Einnahme wird keine Ausgabe.")
        data["amount_cents"] = cents
    if "interval" in payload:
        if payload["interval"] not in contracts.INTERVAL_BY_NAME:
            raise _invalid("Unbekannter Rhythmus.")
        data["interval"] = payload["interval"]
    if "next_due" in payload:
        try:
            data["next_due"] = date.fromisoformat(str(payload["next_due"])).isoformat()
        except ValueError:
            raise _invalid("Das Datum ist ungültig.") from None
    if "match_pattern" in payload:
        pattern = payload["match_pattern"]
        if pattern is not None and not isinstance(pattern, str):
            raise _invalid("Der Suchbegriff ist ungültig.")
        data["match_pattern"] = " ".join((pattern or "").split())[:MAX_CONTRACT_NAME] or None
    if "account_id" in payload:
        account_id = payload["account_id"]
        if account_id is not None and (isinstance(account_id, bool) or not isinstance(account_id, int)
                                       or not db.scalar("SELECT 1 FROM accounts WHERE id = ?", (account_id,))):
            raise _invalid("Das Konto gibt es nicht.")
        data["account_id"] = account_id
    return data


def create_contract(db: Database, payload: dict, *, today: date | None = None) -> dict:
    """Legt einen Eintrag von Hand an, etwa ein Einkommen, das Kassensturz noch nicht erkannt hat.

    Ein Suchbegriff (Absender oder Verwendungszweck) verknüpft ihn mit den passenden Buchungen."""
    if not isinstance(payload, dict) or set(payload) - MANUAL_FIELDS:
        raise _invalid("Unbekannte Angaben.")
    for field in ("name", "amount_cents"):
        if field not in payload:
            raise _invalid("Name und Betrag sind nötig.")
    reference = today or date.today()
    data = _manual_fields(db, {"interval": "monatlich", "next_due": reference.isoformat(), **payload}, None)
    kind = "income" if data["amount_cents"] > 0 else "expense"
    category = db.scalar("SELECT id FROM categories WHERE builtin_key = ?", ("gehalt",)) if kind == "income" else None
    key = "manual:" + uuid.uuid4().hex[:10]
    db.insert("contracts", {
        **data, "key": key, "kind": kind, "category_id": category, "status": "confirmed", "active": 1, "manual": 1,
        "count": 0, "updated": now_iso(),
    })
    contracts.detect(db)
    return _item(db, key, reference)


def _item(db: Database, key: str, reference: date) -> dict:
    rows = contracts.list_contracts(db)
    row = next((c for c in rows if c["key"] == key), None)
    return _contract_item(row, reference, contracts.main_income_key(db, rows, reference))


def update_contract(db: Database, key: str, payload: dict, *, today: date | None = None) -> dict:
    """Status ändern, eine Preiserhöhung als gesehen markieren, einen Eingang zum Hauptgehalt machen
    oder einen selbst angelegten Eintrag ändern."""
    contract = _contract(db, key)
    allowed = {"status", "price_change_ack", "main_income"} | (MANUAL_FIELDS if contract["manual"] else set())
    if not payload or set(payload) - allowed:
        raise _invalid("Erlaubt sind nur status, price_change_ack und main_income"
                       + (" sowie die Angaben des Eintrags." if contract["manual"] else "."))
    data: dict = _manual_fields(db, {k: v for k, v in payload.items() if k in MANUAL_FIELDS}, contract["kind"])
    if "status" in payload:
        status = payload["status"]
        if status not in CONTRACT_STATUSES:
            raise _invalid("Unbekannter Status.")
        data["status"] = status
        if status == "cancelled" and not contract["cancelled_on"]:
            data["cancelled_on"] = (today or date.today()).isoformat()
    if "price_change_ack" in payload:
        if payload["price_change_ack"] is not True:
            raise _invalid("price_change_ack muss true sein.")
        data["price_change_ack"] = contract["amount_cents"]
    if "main_income" in payload:
        if payload["main_income"] is not True or contract["kind"] != "income":
            raise _invalid("Nur ein Eingang kann das Hauptgehalt sein.")
        db.set_setting(contracts.MAIN_INCOME_SETTING, key)
    if data:
        data["updated"] = now_iso()
        db.update("contracts", "key", key, data)
    if "match_pattern" in data:
        contracts.detect(db)
    return _item(db, key, today or date.today())


CHANGE_FIELDS = {"key", "due", "amount_cents", "date", "skip", "category_id", "account_id", "reset"}
CHANGE_KEEP_DAYS = 60


def _iso_day(value) -> date:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise _invalid("Das Datum ist ungültig.") from None


def change_upcoming(db: Database, view, payload: dict, *, today: date | None = None) -> str:
    """Betrag, Tag und Ausfall gelten nur für die Zahlung vom ``due``, Kategorie und Konto dauerhaft für den Vertrag.

    Gibt zurück, was sich geändert hat, für das Änderungsprotokoll."""
    today = today or date.today()
    contract = _contract(db, payload["key"])
    key, due = contract["key"], _iso_day(payload.get("due"))
    fields = set(payload) - {"key", "due"}
    if not fields or fields - CHANGE_FIELDS:
        raise _invalid("Unbekannte Angaben.")
    if "reset" in fields and (payload["reset"] is not True or len(fields) > 1):
        raise _invalid("Zurücksetzen geht nur allein.")
    if "skip" in fields and not isinstance(payload["skip"], bool):
        raise _invalid("skip muss true oder false sein.")
    old = [r for r in db.query("SELECT * FROM planned_changes WHERE contract_key = ? ORDER BY due", (key,))]
    match = next((o for o in contracts.occurrences(contract, due, old) if o[0] == due), None)
    if match is None:
        raise MobileWriteError(409, "conflict", "Diese Zahlung wird so nicht mehr erwartet. Bitte lade die Umsätze neu.")
    before = match[1] or {}
    row = {"skip": before.get("skip") or 0, "amount_cents": before.get("amount_cents"), "moved_to": before.get("moved_to")}
    own: dict = {}
    said = []
    if "reset" in fields:
        row = {"skip": 0, "amount_cents": None, "moved_to": None}
        own = {"own_category_id": None, "own_account_id": None}
        said.append("zurückgesetzt")
    if "amount_cents" in fields:
        cents = _manual_fields(db, {"amount_cents": payload["amount_cents"]}, contract["kind"])["amount_cents"]
        row["amount_cents"] = cents if cents != contract["amount_cents"] else None
        said.append(f"am {due.strftime('%d.%m.%Y')} {euro(cents)}")
    if "date" in fields:
        day = _iso_day(payload["date"])
        if not today < day <= today + timedelta(days=366):
            raise _invalid("Der Tag muss zwischen morgen und in einem Jahr liegen.")
        row["moved_to"] = day.isoformat() if day != due else None
        said.append(f"kommt am {day.strftime('%d.%m.%Y')} statt am {due.strftime('%d.%m.%Y')}")
    if "skip" in fields:
        row["skip"] = int(payload["skip"])
        said.append(f"fällt am {due.strftime('%d.%m.%Y')} aus" if payload["skip"] else "fällt doch nicht aus")
    if "category_id" in fields:
        cid = payload["category_id"]
        category = db.one("SELECT id, name, kind FROM categories WHERE id = ?", (cid,)) if type(cid) is int else None
        if not category or category["kind"] == "transfer":
            raise _invalid("Die Kategorie gibt es nicht.")
        own["own_category_id"] = cid if cid != contract["category_id"] else None
        said.append(f"Kategorie {category['name']}")
    if "account_id" in fields:
        aid = payload["account_id"]
        account = view.one("SELECT id, name FROM accounts WHERE id = ? AND archived = 0", (aid,)) if type(aid) is int else None
        if not account:
            raise _invalid("Das Konto gibt es nicht.")
        own["own_account_id"] = aid if aid != contract["account_id"] else None
        said.append(f"Konto {account['name']}")
    with db.tx():
        db.execute("DELETE FROM planned_changes WHERE contract_key = ? AND due IN (?, ?)", (key, due.isoformat(), before.get("due")))
        db.execute("DELETE FROM planned_changes WHERE MAX(due, COALESCE(moved_to, due)) < ?",
                   ((today - timedelta(days=CHANGE_KEEP_DAYS)).isoformat(),))
        if any(row.values()):
            db.insert("planned_changes", {"contract_key": key, "due": due.isoformat(), **row, "updated": now_iso()})
        if own:
            db.update("contracts", "key", key, {**own, "updated": now_iso()})
    return ", ".join(said)


def delete_contract(db: Database, key: str) -> None:
    """Einen selbst angelegten Eintrag löschen. Ein erkannter wird nur ausgeblendet, sonst käme er
    mit dem nächsten Abruf wieder."""
    contract = _contract(db, key)
    with db.tx():
        if contract["manual"]:
            db.execute("UPDATE transactions SET contract_key = NULL WHERE contract_key = ?", (key,))
            db.execute("DELETE FROM contract_links WHERE contract_key = ?", (key,))
            db.execute("DELETE FROM planned_changes WHERE contract_key = ?", (key,))
            db.execute("DELETE FROM contracts WHERE key = ?", (key,))
        else:
            db.update("contracts", "key", key, {"status": "ignored", "updated": now_iso()})
    if db.get_setting(contracts.MAIN_INCOME_SETTING) == key:
        db.set_setting(contracts.MAIN_INCOME_SETTING, None)


def contract_letter(db: Database, key: str, payload: dict, *, today: date | None = None) -> dict:
    """Kündigungsschreiben wie in der Web-Oberfläche, für das eigene Gerät."""
    contract = _contract(db, key)
    if set(payload) - {"mode", "date"}:
        raise _invalid("Erlaubt sind nur mode und date.")
    mode = payload.get("mode", "ordentlich")
    if mode not in LETTER_MODES:
        raise _invalid("Unbekannte Kündigungsart.")
    on_date = payload.get("date")
    if mode == "termin":
        if not isinstance(on_date, str):
            raise _invalid("Für eine Kündigung zum Termin fehlt das Datum.")
        try:
            parsed = date.fromisoformat(on_date)
        except ValueError as error:
            raise _invalid("Das Datum ist ungültig.") from error
        if parsed < (today or date.today()):
            raise _invalid("Das Datum liegt in der Vergangenheit.")
    elif on_date is not None:
        raise _invalid("Ein Datum gibt es nur bei der Kündigung zum Termin.")
    letter = letters.build_letter(db, contract, mode, on_date)
    return {
        "subject": letter["subject"],
        "body": letter["body"],
        "letter": letter["letter"],
        "email": contract.get("provider_email") or None,
        "profile_complete": bool(letter["profile_complete"]),
    }


# --- Belege --------------------------------------------------------------------------

def _receipt_item(row: dict) -> dict:
    return {"id": int(row["id"]), "filename": row["filename"], "mime": row["mime"], "size": int(row["size"])}


def list_receipts(db: Database, tx_id: int) -> dict:
    _require_transaction(db, tx_id)
    return {"items": [_receipt_item(r) for r in papers.list_receipts(db, tx_id)], "max": papers.MAX_RECEIPTS_PER_TX,
            "max_bytes": papers.MAX_RECEIPT_BYTES}


def add_receipt(db: Database, tx_id: int, filename: str | None, data: bytes) -> dict:
    _require_transaction(db, tx_id)
    try:
        return _receipt_item(papers.add_receipt(db, tx_id, filename, data))
    except papers.PaperError as error:
        raise _invalid(str(error)) from None


def _require_receipt(db: Database, receipt_id: int) -> dict:
    """Ein Beleg zählt nur, wenn seine Buchung für die App sichtbar ist."""
    row = db.one("SELECT tx_id FROM receipts WHERE id = ?", (receipt_id,))
    if row is None:
        raise MobileWriteError(404, "not_found", "Beleg nicht gefunden.")
    try:
        _require_transaction(db, int(row["tx_id"]))
    except MobileWriteError:
        raise MobileWriteError(404, "not_found", "Beleg nicht gefunden.") from None
    return row


def receipt_file(db: Database, receipt_id: int):
    _require_receipt(db, receipt_id)
    found = papers.receipt_file(db, receipt_id)
    if not found:
        raise MobileWriteError(404, "not_found", "Beleg nicht gefunden.")
    return found


def delete_receipt(db: Database, receipt_id: int) -> None:
    _require_receipt(db, receipt_id)
    papers.delete_receipt(db, receipt_id)
