"""Einkommensregeln. Ohne Regeln ändert sich an der Auswertung nichts."""
from __future__ import annotations

import re
import sqlite3
from datetime import date

from .db import Database, now_iso

MAX_CENTS = 1_000_000_000
MAX_RULES = 30
_IBAN = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$")
_MERKMALE = ("account_id", "payer", "keyword")


class SalaryRuleError(ValueError):
    """Die Angaben zu einer Einkommensregel passen nicht."""


def list_rules(db: Database) -> list[dict]:
    return db.query("SELECT * FROM salary_rules ORDER BY id")


def _words(value, limit: int) -> str | None:
    text = " ".join(str(value or "").split())[:limit]
    return text or None


def _iban(value) -> str | None:
    compact = re.sub(r"\s+", "", str(value or "")).upper()
    return compact if _IBAN.fullmatch(compact) else None


def _flag(value, default: int) -> int:
    if value is None:
        return default
    if isinstance(value, bool) or value in (0, 1):
        return 1 if value else 0
    raise SalaryRuleError("Bitte ja oder nein angeben.")


def _cents(value, zero_ok: bool):
    if value is None or value == "":
        return 0 if zero_ok else None
    low = 0 if zero_ok else 1
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= MAX_CENTS:
        raise SalaryRuleError("Der Betrag ist ungültig.")
    return value


def _day(value):
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 31:
        raise SalaryRuleError("Der erwartete Tag muss zwischen 1 und 31 liegen.")
    return value


def _account(db: Database, value):
    account = value or None
    if account is None:
        return None
    if isinstance(account, bool) or not isinstance(account, int) \
            or not db.one("SELECT id FROM accounts WHERE id = ?", (account,)):
        raise SalaryRuleError("Das Konto gibt es nicht.")
    return account


def _clean(db: Database, body: dict, existing: dict | None) -> dict:
    new = existing is None
    data: dict = {}
    if new or "name" in body:
        name = _words(body.get("name"), 60)
        if not name:
            raise SalaryRuleError("Name fehlt.")
        data["name"] = name
    if new or "account_id" in body:
        data["account_id"] = _account(db, body.get("account_id"))
    if new or "payer" in body:
        payer = _words(body.get("payer"), 80)
        data["payer"] = _iban(payer) or payer
    if new or "keyword" in body:
        data["keyword"] = _words(body.get("keyword"), 80)
    if new or "min_cents" in body:
        data["min_cents"] = _cents(body.get("min_cents", 0), True)
    if new or "expected_day" in body:
        data["expected_day"] = _day(body.get("expected_day"))
    if new or "expected_cents" in body:
        data["expected_cents"] = _cents(body.get("expected_cents"), False)
    if new or "is_primary" in body:
        data["is_primary"] = _flag(body.get("is_primary"), 0)
    if new or "active" in body:
        data["active"] = _flag(body.get("active"), 1)
    merged = {**(existing or {}), **data}
    if not any(merged.get(k) for k in _MERKMALE):
        raise SalaryRuleError("Mindestens Konto, Auftraggeber, IBAN oder Stichwort angeben.")
    own = 0 if existing is None else existing["id"]
    if data.get("is_primary") and db.scalar(
            "SELECT id FROM salary_rules WHERE is_primary = 1 AND id != ?", (own,)):
        raise SalaryRuleError("Es gibt schon ein Hauptgehalt.")
    return data


def _save(fn):
    try:
        return fn()
    except sqlite3.IntegrityError as error:
        raise SalaryRuleError("Es gibt schon ein Hauptgehalt.") from error


def create_rule(db: Database, body: dict) -> int:
    if int(db.scalar("SELECT COUNT(*) FROM salary_rules") or 0) >= MAX_RULES:
        raise SalaryRuleError("Mehr Einkommensregeln gehen nicht.")
    data = _clean(db, body, None)
    data["created"] = now_iso()
    return _save(lambda: db.insert("salary_rules", data))


def update_rule(db: Database, rule_id: int, body: dict) -> bool:
    existing = db.one("SELECT * FROM salary_rules WHERE id = ?", (rule_id,))
    if not existing:
        return False
    data = _clean(db, body, existing)
    if data:
        _save(lambda: db.update("salary_rules", "id", rule_id, data))
    return True


def delete_rule(db: Database, rule_id: int) -> bool:
    return db.execute_count("DELETE FROM salary_rules WHERE id = ?", (rule_id,)) > 0


def _has(hay, needle: str) -> bool:
    return needle.casefold() in " ".join(str(hay or "").split()).casefold()


def rule_matches(rule: dict, tx: dict) -> bool:
    amount = int(tx.get("amount_cents") or 0)
    if not rule.get("active") or amount <= 0 or tx.get("is_transfer"):
        return False
    if amount < int(rule.get("min_cents") or 0):
        return False
    if rule.get("account_id") and int(rule["account_id"]) != int(tx.get("account_id") or 0):
        return False
    payer = rule.get("payer") or ""
    if _iban(payer):
        if _iban(tx.get("counterparty_iban")) != _iban(payer):
            return False
    elif payer and not _has(tx.get("counterparty"), payer):
        return False
    return not rule.get("keyword") or _has(tx.get("purpose"), rule["keyword"])


def match_rule(db: Database, tx: dict, rules: list[dict] | None = None) -> dict | None:
    """Die genaueste aktive Regel zu dieser Buchung, sonst keine."""
    rules = list_rules(db) if rules is None else rules
    hits = [rule for rule in rules if rule_matches(rule, tx)]
    hits.sort(key=lambda rule: (-sum(bool(rule.get(k)) for k in _MERKMALE), rule["id"]))
    return hits[0] if hits else None


def _iso_day(value) -> str:
    if isinstance(value, date):
        return value.isoformat()
    return date.fromisoformat(str(value)[:10]).isoformat()


def income_by_rule(db: Database, start, end) -> list[dict]:
    """Summe je Regel von start bis end. Ohne Eingang gilt der erwartete Betrag."""
    rules = list_rules(db)
    totals = {rule["id"]: 0 for rule in rules}
    rows = db.query(
        "SELECT account_id, amount_cents, counterparty, counterparty_iban, purpose, is_transfer "
        "FROM transactions WHERE substr(booking_date, 1, 10) BETWEEN ? AND ? "
        "AND amount_cents > 0 AND COALESCE(is_transfer, 0) = 0",
        (_iso_day(start), _iso_day(end)))
    for tx in rows:
        hit = match_rule(db, tx, rules)
        if hit:
            totals[hit["id"]] += int(tx["amount_cents"])
    out = []
    for rule in rules:
        cents, fallback = totals[rule["id"]], False
        if cents == 0 and rule.get("active") and rule.get("expected_cents"):
            cents, fallback = int(rule["expected_cents"]), True
        out.append({"rule_id": rule["id"], "name": rule["name"], "cents": cents,
                    "is_primary": int(rule["is_primary"] or 0), "fallback": fallback})
    return out
