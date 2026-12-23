"""Steuer: Vorschläge, welche Buchungen für die Steuererklärung zählen könnten, und Freistellungsaufträge.

Vorschläge ändern nichts. Erst wenn jemand sie übernimmt, bekommen die Buchungen ihre Steuerart
(``papers.TAX_KINDS``). Was sich absetzen lässt, entscheidet Kassensturz nicht.

Freistellungsaufträge trägt der Mensch ein; die Banken melden sie nicht. Verbraucht ist, was an Zinsen und
Dividenden gebucht wurde. Kursgewinne und die Vorabpauschale stehen in keiner Buchung und fehlen deshalb.
"""
from __future__ import annotations

import re
import uuid
from datetime import date

from . import papers
from .categorize import _compile, _is_generic
from .db import Database
from .util import counterparty_key, norm

MAX_IDS = 1000
MAX_DISMISSED = 500
DISMISSED_KEY = "tax_suggestions_dismissed"

ORDERS_KEY = "exemption_orders"
JOINT_KEY = "exemption_joint"
# Sparer-Pauschbetrag nach § 20 Abs. 9 EStG, seit 2023
LIMIT_SINGLE = 100_000
LIMIT_JOINT = 200_000
MAX_ORDERS = 50
MAX_BANK_NAME = 60


class TaxError(ValueError):
    """Die Angabe passt nicht; der Text ist für die Oberfläche."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


# --- Vorschläge ------------------------------------------------------------------------

# Reihenfolge = Priorität. Sterne stehen für weitere Buchstaben, siehe categorize._compile.
_TERMS: list[tuple[str, list[str]]] = [
    ("haushaltsnah", ["minijob-zentrale", "minijob zentrale", "gebaeudereinigung", "haushaltshilfe", "putzhilfe",
                      "reinigungskraft", "fensterreinigung", "fensterputzer", "gartenpflege", "winterdienst", "helpling",
                      "pflegedienst", "ambulante pflege"]),
    ("handwerker", ["handwerker*", "sanitaer*", "heizungsbau*", "heizung sanitaer", "heizungswartung", "elektriker",
                    "elektroinstallation*", "elektrotechnik", "malerbetrieb", "malermeister", "malerarbeiten",
                    "dachdecker*", "schornsteinfeger*", "bezirksschornsteinfeger*", "kaminkehrer", "schreinerei",
                    "tischlerei", "klempner*", "rohrreinigung", "fliesenleger*", "bodenleger*", "schluesseldienst",
                    "rolladenbau", "fensterbau", "gartenbau", "galabau", "zimmerei"]),
    ("kinder", ["kita", "kindertagesstaette", "kindertageseinrichtung", "kindergarten", "kindergartenbeitrag",
                "kitabeitrag", "tagesmutter", "kindertagespflege", "tagespflege", "offene ganztagsschule",
                "ogs", "ogs-beitrag", "schulhort", "kinderhort", "babysitter"]),
    ("arbeitsmittel", ["gewerkschaft*", "ver.di", "vereinte dienstleistungsgewerkschaft", "ig metall", "igbce", "komba",
                       "dbb", "berufsverband", "fachbuch", "fachliteratur", "fortbildung*", "steuerberater*",
                       "lohnsteuerhilfe*"]),
    ("spende", ["spende", "spenden", "spendenkonto", "unicef", "wwf", "aerzte ohne grenzen", "caritas", "diakonie",
                "betterplace", "sos-kinderdorf", "sos kinderdorf", "greenpeace", "nabu", "drk",
                "deutsches rotes kreuz", "aktion deutschland hilft", "misereor", "brot fuer die welt", "tierschutzverein",
                "krebshilfe", "islamic relief", "plan international", "save the children", "world vision",
                "malteser hilfsdienst", "johanniter-unfall-hilfe", "welthungerhilfe", "zakat"]),
    ("versicherung", ["*haftpflicht*", "*krankenversicherung", "krankenkasse", "zahnzusatz*", "pflegeversicherung",
                      "unfallversicherung", "berufsunfaehigkeit*", "riester*", "ruerup*", "basisrente"]),
]
_COMPILED = [(kind, [(term.strip("*"), _compile(term)) for term in terms]) for kind, terms in _TERMS]
# Diese Versicherungen zählen in der Regel nicht zu den Vorsorgeaufwendungen.
_NO_INSURANCE = [_compile(t) for t in (
    "*hausrat*", "*rechtsschutz*", "*kasko*", "*gebaeude*", "*glasversicherung", "wertgarantie", "*handyversicherung",
    "*geraeteversicherung", "*reise*", "advocard", "roland", "agila")]
# Kategorie (builtin_key) → Steuerart, wenn kein Begriff passt
_BY_CATEGORY = {"gesundheit": "gesundheit", "versicherungen": "versicherung"}
_CASH_KINDS = ("bargeld", "cash", "taschengeld")
# Für Handwerker und Haushaltshilfen erkennt das Finanzamt Barzahlungen nicht an.
_NO_CASH = ("handwerker", "haushaltsnah")


def _guess(tx: dict) -> tuple[str, str] | None:
    """Steuerart und Grund nach Begriffen in Empfänger und Zweck, sonst nach der Kategorie."""
    text = norm(f"{tx['counterparty'] or ''} {tx['purpose'] or ''}")
    not_insured = any(rx.search(text) for rx in _NO_INSURANCE)
    for kind, terms in _COMPILED:
        if kind == "versicherung" and not_insured and "haftpflicht" not in text:
            continue
        if kind in _NO_CASH and tx["account_kind"] in _CASH_KINDS:
            continue
        if any(rx.search(text) for _, rx in terms):
            return kind, "Name oder Verwendungszweck passt"
    kind = _BY_CATEGORY.get(tx["category_key"] or tx["parent_key"] or "")
    if kind is None or (kind == "versicherung" and not_insured):
        return None
    return kind, f"Kategorie „{tx['category_name']}“"


def _dismissed(db: Database) -> set[str]:
    raw = db.get_setting(DISMISSED_KEY, [])
    return {k for k in raw if isinstance(k, str)} if isinstance(raw, list) else set()


def _payee_key(name: str | None) -> str:
    return counterparty_key(name) or norm(name)[:40]


def years(db: Database, today: date | None = None) -> list[int]:
    """Jahre zur Auswahl: alle mit markierten Buchungen, dazu das laufende und das vorige."""
    this = (today or date.today()).year
    return sorted({*papers.tax_years(db), this, this - 1}, reverse=True)


def suggestions(db: Database, year: int) -> dict:
    """Noch nicht markierte Ausgaben eines Jahres, die steuerlich zählen könnten, je Empfänger und Art."""
    marked: dict[str, str] = {}
    for r in db.query("SELECT counterparty, tax_kind FROM transactions WHERE tax_kind IS NOT NULL ORDER BY booking_date, id"):
        key = _payee_key(r["counterparty"])
        if key and not _is_generic(key) and r["tax_kind"] in papers.TAX_KINDS:
            marked[key] = r["tax_kind"]
    dismissed = _dismissed(db)
    rows = db.query(
        """SELECT t.id, t.booking_date, t.amount_cents, t.counterparty, t.purpose, a.kind AS account_kind,
                  c.name AS category_name, c.builtin_key AS category_key, p.builtin_key AS parent_key
           FROM transactions t JOIN accounts a ON a.id = t.account_id
           LEFT JOIN categories c ON c.id = t.category_id
           LEFT JOIN categories p ON p.id = c.parent_id
           WHERE t.tax_kind IS NULL AND t.amount_cents < 0 AND t.is_transfer = 0 AND a.archived = 0
             AND substr(t.booking_date, 1, 4) = ?
           ORDER BY t.booking_date DESC, t.id DESC""",
        (f"{int(year):04d}",))
    groups: dict[tuple[str, str], dict] = {}
    for r in rows:
        key = _payee_key(r["counterparty"])
        if not key or key in dismissed:
            continue
        found = (marked[key], "Hast du bei diesem Empfänger schon so markiert") if key in marked else _guess(r)
        if not found:
            continue
        kind, reason = found
        group = groups.setdefault((kind, key), {
            "kind": kind, "label": papers.TAX_KINDS[kind], "payee": r["counterparty"], "reason": reason,
            "last_date": r["booking_date"], "count": 0, "total_cents": 0, "ids": []})
        if len(group["ids"]) >= MAX_IDS:
            continue
        group["count"] += 1
        group["total_cents"] -= r["amount_cents"]
        group["ids"].append(r["id"])
    order = list(papers.TAX_KINDS)
    items = sorted(groups.values(), key=lambda g: (order.index(g["kind"]), -g["total_cents"], g["payee"]))
    return {"year": int(year), "count": sum(g["count"] for g in items), "items": items}


def accept(db: Database, view, ids, kind) -> int:
    """Buchungen eine Steuerart geben. Nur sichtbare Ausgaben, und nur wenn noch keine Art gesetzt ist."""
    if not isinstance(kind, str) or kind not in papers.TAX_KINDS:
        raise TaxError("Steuerart unbekannt.")
    if not isinstance(ids, list) or not 0 < len(ids) <= MAX_IDS or any(type(i) is not int for i in ids):
        raise TaxError("Buchungen fehlen.")
    done = 0
    with db.tx(immediate=True):
        for tx_id in dict.fromkeys(ids):
            seen = view.one("SELECT t.id FROM transactions t JOIN accounts a ON a.id = t.account_id "
                            "WHERE t.id = ? AND a.archived = 0", (tx_id,))
            row = seen and db.one("SELECT tax_kind, amount_cents FROM transactions WHERE id = ?", (tx_id,))
            if row and row["tax_kind"] is None and row["amount_cents"] < 0:
                db.update("transactions", "id", tx_id, {"tax_kind": kind})
                done += 1
    return done


def dismiss(db: Database, view, payee, dismissed: bool) -> None:
    """Für diesen Empfänger nichts mehr vorschlagen oder (``dismissed`` falsch) wieder vorschlagen."""
    if not isinstance(payee, str) or not isinstance(dismissed, bool) or not _payee_key(payee):
        raise TaxError("Empfänger fehlt.")
    if not view.scalar("SELECT 1 FROM transactions WHERE counterparty = ? LIMIT 1", (payee,)):
        raise TaxError("Empfänger nicht gefunden.", 404)
    key = _payee_key(payee)
    with db.tx(immediate=True):
        raw = db.get_setting(DISMISSED_KEY, [])
        keys = [k for k in raw if isinstance(k, str) and k != key] if isinstance(raw, list) else []
        if dismissed:
            keys.append(key)
        db.set_setting(DISMISSED_KEY, keys[-MAX_DISMISSED:])


# --- Freistellungsaufträge ---------------------------------------------------------------

_INCOME = re.compile(r"\b(?!soll|verzugs|dispo|kredit|darlehens|ueberziehungs)[a-z]*zins(en|ertrag|ertraege|gutschrift|zahlung|abschluss)?\b"
                     r"|\b[a-z]*dividenden?\b|\bdividend\b|\bausschuettung\b|\bertragsgutschrift\b|\bkupon\b|\binterest\b")
_NOT_INCOME = re.compile(r"\b(soll|verzugs|dispo|kredit|darlehens|ueberziehungs)zins|erstattung|storno|finanzamt|rueckzahlung")


def is_capital_income(tx: dict) -> bool:
    text = norm(f"{tx['booking_text'] or ''} {tx['purpose'] or ''}")
    return bool(_INCOME.search(text)) and not _NOT_INCOME.search(text)


def _orders(db: Database) -> list[dict]:
    raw = db.get_setting(ORDERS_KEY, [])
    if not isinstance(raw, list):
        return []
    return [o for o in raw if isinstance(o, dict) and isinstance(o.get("id"), str) and isinstance(o.get("bank"), str)
            and type(o.get("cents")) is int and isinstance(o.get("account_ids"), list)]


def _visible_orders(db: Database, view) -> list[dict]:
    """Aufträge, deren Konten diese Person alle sieht. Gelöschte Konten fallen still heraus."""
    existing = {r["id"] for r in db.query("SELECT id FROM accounts")}
    seen = {r["id"] for r in view.query("SELECT id FROM accounts")}
    out = []
    for order in _orders(db):
        ids = [i for i in order["account_ids"] if i in existing]
        if set(ids) <= seen:
            out.append({**order, "account_ids": ids})
    return out


def limit_cents(db: Database) -> int:
    return LIMIT_JOINT if db.get_setting(JOINT_KEY, False) is True else LIMIT_SINGLE


def exemption(db: Database, view, year: int | None = None, today: date | None = None) -> dict:
    """Aufträge, verteilter Betrag und die gebuchten Kapitalerträge eines Jahres."""
    this = (today or date.today()).year
    year = year or this
    accounts = view.query("SELECT id, name, bank, kind FROM accounts WHERE archived = 0 ORDER BY sort, name")
    names = {r["id"]: r["name"] for r in view.query("SELECT id, name FROM accounts")}
    income: dict[int, int] = {}
    for r in view.query("SELECT account_id, amount_cents, booking_text, purpose FROM transactions "
                        "WHERE amount_cents > 0 AND is_transfer = 0 AND substr(booking_date, 1, 4) = ?", (f"{year:04d}",)):
        if r["account_id"] in names and is_capital_income(r):
            income[r["account_id"]] = income.get(r["account_id"], 0) + r["amount_cents"]
    orders, covered = [], set()
    for order in _visible_orders(db, view):
        got = sum(income.get(i, 0) for i in order["account_ids"])
        covered.update(order["account_ids"])
        orders.append({"id": order["id"], "bank": order["bank"], "cents": order["cents"], "account_ids": order["account_ids"],
                       "accounts": [names[i] for i in order["account_ids"]], "income_cents": got,
                       "used_cents": min(got, order["cents"]), "over_cents": max(0, got - order["cents"])})
    limit = limit_cents(db)
    assigned = sum(o["cents"] for o in orders)
    return {
        "year": year, "years": [this, this - 1], "joint": limit == LIMIT_JOINT, "limit_cents": limit,
        "assigned_cents": assigned, "free_cents": limit - assigned,
        "income_cents": sum(income.values()), "used_cents": sum(o["used_cents"] for o in orders),
        "orders": orders,
        # Erträge auf Konten ohne Auftrag: Dort zieht die Bank die Steuer sofort ab.
        "uncovered": [{"account_id": i, "name": names[i], "income_cents": cents}
                      for i, cents in sorted(income.items(), key=lambda x: -x[1]) if i not in covered],
        "accounts": [{"id": a["id"], "name": a["name"], "bank": a["bank"]} for a in accounts
                     if a["kind"] not in (*_CASH_KINDS, "kredit", "immobilie", "fahrzeug")],
    }


def save_order(db: Database, view, payload, order_id: str | None = None) -> dict:
    """Einen Auftrag anlegen oder (mit ``order_id``) ersetzen."""
    if not isinstance(payload, dict) or set(payload) != {"bank", "cents", "account_ids"}:
        raise TaxError("Ungültige Anfrage.")
    bank = " ".join(payload["bank"].split()) if isinstance(payload["bank"], str) else ""
    if not 0 < len(bank) <= MAX_BANK_NAME:
        raise TaxError("Bitte gib den Namen der Bank ein.")
    cents, ids = payload["cents"], payload["account_ids"]
    if type(cents) is not int or not 0 < cents <= LIMIT_JOINT:
        raise TaxError("Der Betrag muss zwischen 1 Cent und 2.000 € liegen.")
    if not isinstance(ids, list) or any(type(i) is not int for i in ids):
        raise TaxError("Ungültige Anfrage.")
    ids = list(dict.fromkeys(ids))
    seen = {r["id"] for r in view.query("SELECT id FROM accounts")}
    if not set(ids) <= seen:
        raise TaxError("Konto nicht gefunden.", 404)
    with db.tx(immediate=True):
        orders = _orders(db)
        if order_id is not None and order_id not in {o["id"] for o in _visible_orders(db, view)}:
            raise TaxError("Freistellungsauftrag nicht gefunden.", 404)
        if order_id is None and len(orders) >= MAX_ORDERS:
            raise TaxError("Mehr Freistellungsaufträge gehen nicht.", 409)
        taken = {i for o in orders if o["id"] != order_id for i in o["account_ids"]}
        if taken & set(ids):
            raise TaxError("Eines der Konten gehört schon zu einem anderen Freistellungsauftrag.", 409)
        order = {"id": order_id or uuid.uuid4().hex, "bank": bank, "cents": cents, "account_ids": ids}
        db.set_setting(ORDERS_KEY, [order if o["id"] == order_id else o for o in orders] if order_id else [*orders, order])
    return order


def delete_order(db: Database, view, order_id: str) -> dict:
    with db.tx(immediate=True):
        order = next((o for o in _visible_orders(db, view) if o["id"] == order_id), None)
        if order is None:
            raise TaxError("Freistellungsauftrag nicht gefunden.", 404)
        db.set_setting(ORDERS_KEY, [o for o in _orders(db) if o["id"] != order_id])
    return order


def set_joint(db: Database, joint) -> None:
    if not isinstance(joint, bool):
        raise TaxError("Ungültige Anfrage.")
    db.set_setting(JOINT_KEY, joint)
