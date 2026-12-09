"""Marktwert von Sachwerten (Fahrzeug, Immobilie) von außen schätzen lassen.

Kassensturz liest selbst keine Portale aus. Eine geplante Aufgabe außerhalb (etwa Claude mit Zugriff auf Home
Assistant) liest den Sensor ``sensor.kassensturz_sachwerte``: Er nennt jeden Sachwert mit Beschreibung (Modell,
Baujahr, Kilometer oder Lage und Wohnfläche), heutigem Wert und dem Kredit dahinter. Die Aufgabe recherchiert
Vergleichsangebote und schreibt ihre Schätzung in ``input_text.kassensturz_marktwerte``:

    12:1850000:1400000:12000;15:32000000::-2000

je Sachwert die Konto-ID, der Wert heute in Cent, auf Wunsch der Wert am Ende des Kredits in Cent und auf Wunsch der
recherchierte Wertverlust pro Jahr in Tausendstel Prozent (12000 = 12 %, bei Immobilien negativ für eine
Wertsteigerung). Beim nächsten Abruf trägt Kassensturz den Wert von heute wie einen von Hand eingetragenen Wert ein,
merkt sich den Wert am Kreditende und übernimmt den Wertverlust; ab dann rechnet er von der Schätzung aus weiter.
"""
from __future__ import annotations

import logging
from datetime import date

from . import ledger, wertverlust
from .db import Database

log = logging.getLogger(__name__)

KINDS = ("fahrzeug", "immobilie")
ENTITY = "input_text.kassensturz_marktwerte"
SETTING = "marktwert_last"
MAX_DETAILS = 300
MAX_CENTS = 10_000_000_000


class AssetError(ValueError):
    """Die Angaben zum Sachwert passen nicht."""


def clean_details(value) -> str | None:
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise AssetError("Die Beschreibung ist ungültig.")
    text = " ".join(value.split())[:MAX_DETAILS]
    return text or None


def check_asset(db: Database, asset_id) -> int | None:
    """Prüft den Sachwert, an dem ein Kredit hängt; None löst die Verknüpfung."""
    if asset_id in (None, "", 0):
        return None
    if isinstance(asset_id, bool) or not isinstance(asset_id, int):
        raise AssetError("Der Sachwert ist ungültig.")
    row = db.one("SELECT kind FROM accounts WHERE id = ? AND archived = 0", (asset_id,))
    if not row or row["kind"] not in KINDS:
        raise AssetError("Verknüpfen lässt sich nur ein Fahrzeug oder eine Immobilie.")
    return asset_id


def _loss(text: str) -> int | None:
    """Wertverlust pro Jahr in Tausendstel Prozent; None, wenn leer oder außerhalb des Erlaubten."""
    digits = text[1:] if text.startswith("-") else text
    if not digits.isdigit():
        return None
    value = int(text)
    return value if wertverlust.MIN_MILLI <= value <= wertverlust.MAX_MILLI else None


def parse(raw: str | None) -> list[tuple[int, int, int | None, int | None]]:
    """Liest ``id:heute[:kreditende[:wertverlust]]`` getrennt durch Semikolon; Unlesbares wird übersprungen."""
    out = []
    for part in (raw or "").replace(",", ";").split(";"):
        bits = [b.strip() for b in part.split(":")]
        if len(bits) not in (2, 3, 4) or not all(b.isdigit() for b in bits[:3] if b) or not bits[0] or not bits[1]:
            continue
        account, today = int(bits[0]), int(bits[1])
        end = int(bits[2]) if len(bits) >= 3 and bits[2] else None
        loss = _loss(bits[3]) if len(bits) == 4 and bits[3] else None
        if 0 < today <= MAX_CENTS and (end is None or 0 <= end <= MAX_CENTS):
            out.append((account, today, end, loss))
    return out


def apply(db: Database, raw: str | None, today: date | None = None) -> int:
    """Trägt die Schätzungen aus ``raw`` ein. Gibt die Zahl der eingetragenen Werte zurück."""
    today = today or date.today()
    marks = ",".join("?" * len(KINDS))
    done = 0
    for account_id, cents, end, loss in parse(raw):
        with db.tx(immediate=True):
            row = db.one(f"SELECT id, kind FROM accounts WHERE id = ? AND archived = 0 AND kind IN ({marks})",
                         (account_id, *KINDS))
            if not row:
                continue
            ledger.set_balance_anchor(db, account_id, cents, today.isoformat())
            ledger.record_valuation(db, account_id, cents, today.isoformat())
            changes = {"estimate_on": today.isoformat()}
            if end is not None:
                changes["asset_end_cents"] = end
            # Ein Fahrzeug gewinnt nicht an Wert: eine Wertsteigerung gilt nur bei Immobilien.
            if loss is not None and (loss >= 0 or row["kind"] == "immobilie"):
                changes["depreciation_milli"] = loss or None
            db.update("accounts", "id", account_id, changes)
        done += 1
    return done


def pull(db: Database, state: dict | None) -> int:
    """Übernimmt eine neue Schätzung aus Home Assistant genau einmal."""
    if not state:
        return 0
    raw = str(state.get("state") or "").strip()
    if not raw or raw in ("unknown", "unavailable") or raw == db.get_setting(SETTING):
        return 0
    added = apply(db, raw)
    db.set_setting(SETTING, raw)
    if added:
        log.info("Marktwert-Schätzung für %s Sachwerte übernommen", added)
    return added


def describe(db: Database) -> list[dict]:
    """Was eine Schätzung von außen braucht: Sachwerte mit Beschreibung, Wert und Kredit dahinter."""
    marks = ",".join("?" * len(KINDS))
    out = []
    for a in db.query(f"SELECT id, name, kind, asset_details, balance_cents, balance_date, estimate_on, asset_end_cents, "
                      f"depreciation_milli "
                      f"FROM accounts WHERE archived = 0 AND kind IN ({marks}) ORDER BY sort, id", KINDS):
        loan = db.one("SELECT name, matures_on FROM accounts WHERE loan_asset_id = ? AND archived = 0 AND kind = 'kredit'",
                      (a["id"],))
        out.append({"id": a["id"], "name": a["name"], "art": a["kind"], "angaben": a["asset_details"] or "",
                    "wert": None if a["balance_cents"] is None else round(a["balance_cents"] / 100, 2),
                    "stand": a["balance_date"], "geschaetzt_am": a["estimate_on"],
                    "kredit": loan["name"] if loan else None, "kreditende": loan["matures_on"] if loan else None,
                    "wert_kreditende": None if a["asset_end_cents"] is None else round(a["asset_end_cents"] / 100, 2),
                    # Wertverlust pro Jahr in Prozent; negativ ist eine Wertsteigerung.
                    "wertverlust_prozent": None if a["depreciation_milli"] is None else a["depreciation_milli"] / 1000})
    return out


def for_loan(db: Database, loan: dict) -> dict | None:
    """Der Sachwert hinter einem Kredit mit Wert heute und geschätztem Wert am Kreditende."""
    if not loan.get("loan_asset_id"):
        return None
    a = db.one("SELECT id, name, kind, balance_cents, balance_date, asset_end_cents, estimate_on FROM accounts "
               "WHERE id = ? AND archived = 0", (loan["loan_asset_id"],))
    if not a:
        return None
    return {"id": a["id"], "name": a["name"], "kind": a["kind"], "value_cents": a["balance_cents"],
            "value_on": a["balance_date"], "end_value_cents": a["asset_end_cents"], "estimate_on": a["estimate_on"]}
