"""Wertverlust: ein Fahrzeug oder ein anderer Sachwert, dessen Wert jeden Monat ein Stück sinkt (oder steigt).

Bei einer Immobilie ist ein negativer Wert eine Wertsteigerung: −2 % heißt, sie gewinnt 2 % im Jahr.

Ein Fahrzeug ist ein Konto der Art „Fahrzeug“ mit einem von Hand eingetragenen Wert. Steht am Konto ein
Wertverlust pro Jahr (etwa 15 %), senkt Kassensturz den Wert jeden Monat um ein Zwölftel davon, gerechnet
vom zuletzt eingetragenen Wert, und hält ihn im Verlauf fest: nach einem Jahr ist er um genau den Prozentsatz
gesunken. Ein neu eingetragener Wert gilt; ab dann geht es von ihm aus weiter.

Das ist eine Faustregel, kein Gutachten. Wer den echten Wert kennt (Ankaufangebot, Schätzung), trägt ihn ein.
"""
from __future__ import annotations

from datetime import date

from . import ledger
from .db import Database
from .util import add_months

KINDS = ("fahrzeug", "immobilie")
# Wertverlust in Tausendstel Prozent pro Jahr: 15 % sind 15000. Höchstens 50 % im Jahr. Negativ ist eine
# Wertsteigerung (etwa −2000 für 2 % im Jahr bei einer Immobilie), höchstens 20 % im Jahr.
MAX_MILLI = 50_000
MIN_MILLI = -20_000
# So viele ausgefallene Monate werden höchstens nachgeholt, etwa nach einer langen Pause des Servers.
MAX_CATCH_UP = 24


class DepreciationError(ValueError):
    """Die Angabe zum Wertverlust passt nicht."""


def clean(value) -> int | None:
    """Prüft den Wertverlust; leer oder 0 heißt „keiner“."""
    if value in (None, "", 0):
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not MIN_MILLI <= value <= MAX_MILLI:
        raise DepreciationError("Erlaubt sind 20 % Wertsteigerung bis 50 % Wertverlust im Jahr.")
    return value


def rules(existing: dict | None, data: dict) -> dict:
    """Ergänzt und prüft den Wertverlust eines Kontos. Andere Kontoarten haben keinen."""
    existing = existing or {}
    kind = data.get("kind", existing.get("kind"))
    if kind not in KINDS:
        if "depreciation_milli" in data or existing.get("depreciation_milli"):
            data["depreciation_milli"] = None
        return data
    if "depreciation_milli" in data:
        data["depreciation_milli"] = clean(data["depreciation_milli"])
    return data


def monthly_factor(milli: int) -> float:
    """Was von einem Wert nach einem Monat bleibt, damit nach zwölf Monaten genau ``milli`` fehlen."""
    return (1 - milli / 100_000) ** (1 / 12)


def apply(db: Database, today: date | None = None) -> int:
    """Senkt fällige Werte um den Wertverlust eines Monats. Gibt die Zahl der Schritte zurück."""
    today = today or date.today()
    marks = ",".join("?" * len(KINDS))
    found = db.query(
        f"SELECT id FROM accounts WHERE kind IN ({marks}) AND archived = 0 AND depreciation_milli != 0 "
        "AND balance_date IS NOT NULL AND balance_cents > 0", KINDS)
    steps = 0
    for row in found:
        # Sperrt zuerst und liest dann neu, damit zwei Läufe denselben Monat nicht doppelt abziehen.
        with db.tx(immediate=True):
            account = db.one("SELECT depreciation_milli, balance_cents, balance_date FROM accounts WHERE id = ?", (row["id"],))
            if not account or not account["depreciation_milli"] or not account["balance_date"]:
                continue
            try:
                anchor = date.fromisoformat(account["balance_date"])
            except ValueError:
                continue
            factor = monthly_factor(account["depreciation_milli"])
            value, done = account["balance_cents"], 0
            day = add_months(anchor, 1)
            while day <= today and done < MAX_CATCH_UP and value > 0:
                value = round(value * factor)
                anchor, done = day, done + 1
                ledger.record_valuation(db, row["id"], value, anchor.isoformat())
                day = add_months(anchor, 1)
            if done:
                db.update("accounts", "id", row["id"], {"balance_cents": value, "balance_date": anchor.isoformat()})
                steps += done
    return steps
