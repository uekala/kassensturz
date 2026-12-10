"""Sparrate: ein Depot oder ein VL-Vertrag, dessen Wert jeden Monat um die Einzahlung wächst.

Depot und VL-Vertrag sind Konten mit einem von Hand eingetragenen Wert. Wer jeden Monat einzahlt (der
ETF-Sparplan, die vermögenswirksamen Leistungen vom Arbeitgeber), müsste den Wert sonst jeden Monat
nachtragen. Stehen Betrag und nächster Termin am Konto, schreibt Kassensturz die Einzahlung am Termin auf
den Wert und hält ihn im Verlauf fest.

Das zählt die Einzahlungen, nicht den Kurs. Gewinne, Verluste, Zinsen und Zulagen kennt Kassensturz nicht;
dafür trägst du ab und zu den echten Wert aus dem Depot oder vom Jahresauszug ein. Ein eingetragener Wert
gilt, die nächste Einzahlung kommt obendrauf. Liegt er am Termin oder danach, ist die Einzahlung dieses
Termins darin schon enthalten.

Mit dem Alltag hat das nichts zu tun: Die Abbuchung des Sparplans steht auf dem Girokonto, die VL zahlt der
Arbeitgeber direkt. Kontostand, Prognose und Budgets ändern sich durch die Sparrate nicht.
"""
from __future__ import annotations

from datetime import date

from . import ledger
from .db import Database
from .util import add_months, month_end

KINDS = ("depot", "vl")
MAX_CENTS = 1_000_000  # 10.000 € im Monat
# So viele ausgefallene Termine werden höchstens nachgeholt, etwa nach einer langen Pause des Servers.
MAX_CATCH_UP = 12


class SavingError(ValueError):
    """Die Angaben zur Sparrate passen nicht."""


def _default_next(kind: str, today: date) -> date:
    """Ohne Datum: VL zum Monatsende, denn der Arbeitgeber zieht sie vom Gehalt ab, das zum Monatsende kommt.
    Ein Depot-Sparplan zum Ersten des nächsten Monats."""
    if kind == "vl":
        end = month_end(today)
        return end if today < end else month_end(add_months(end.replace(day=1), 1))
    return add_months(today.replace(day=1), 1)


def _step(first: date, months: int) -> date:
    """Der Termin ``months`` Monate nach ``first``. Liegt ``first`` auf dem Monatsletzten, bleibt es beim
    Monatsletzten: auf den 30. November folgt der 31. Dezember, nicht der 30."""
    if first == month_end(first):
        return month_end(add_months(first.replace(day=1), months))
    return add_months(first, months)


def rules(existing: dict | None, data: dict, today: date | None = None) -> dict:
    """Ergänzt und prüft die Sparrate eines Kontos. Andere Kontoarten haben keine."""
    existing = existing or {}
    today = today or date.today()
    touched = "saving_cents" in data or "saving_next" in data
    kind = data.get("kind", existing.get("kind"))
    if kind not in KINDS:
        if touched or existing.get("saving_cents"):
            data.update({"saving_cents": None, "saving_next": None})
        return data
    if not touched:
        return data
    cents = data.get("saving_cents", existing.get("saving_cents")) or None
    if cents is not None and (isinstance(cents, bool) or not isinstance(cents, int) or not 0 < cents <= MAX_CENTS):
        raise SavingError("Die Sparrate muss zwischen 0,01 € und 10.000 € im Monat liegen.")
    if not cents:
        data.update({"saving_cents": None, "saving_next": None})
        return data
    wanted = (data["saving_next"] or "").strip() if "saving_next" in data else (existing.get("saving_next") or "")
    if not wanted:
        day = _default_next(kind, today)
    else:
        try:
            day = date.fromisoformat(wanted)
        except ValueError:
            raise SavingError("Das Datum der nächsten Einzahlung ist ungültig.") from None
        # Ein Termin in der Vergangenheit würde mehrere Einzahlungen auf einmal nachtragen.
        if day < today and wanted != existing.get("saving_next"):
            raise SavingError("Die nächste Einzahlung liegt in der Vergangenheit. Trag den heutigen Wert ein und "
                              "wähle den nächsten Termin.")
    data.update({"saving_cents": cents, "saving_next": day.isoformat()})
    return data


def apply(db: Database, today: date | None = None) -> int:
    """Schreibt fällige Sparraten auf den Wert. Gibt die Zahl der Einzahlungen zurück."""
    today = today or date.today()
    marks = ",".join("?" * len(KINDS))
    due = db.query(
        f"SELECT id FROM accounts WHERE kind IN ({marks}) "
        "AND archived = 0 AND saving_cents > 0 AND saving_next IS NOT NULL AND saving_next <= ? "
        # Ein Depot mit Positionen bekommt seinen Wert aus Stückzahl und Kurs, nicht aus der Sparrate.
        "AND id NOT IN (SELECT account_id FROM holdings)", (*KINDS, today.isoformat()))
    added = 0
    for found in due:
        # Sperrt zuerst und liest dann neu, damit zwei Läufe dieselbe Einzahlung nicht doppelt aufschreiben.
        with db.tx(immediate=True):
            account = db.one("SELECT saving_cents, saving_next, balance_cents, balance_date FROM accounts WHERE id = ?", (found["id"],))
            if not account or not account["saving_cents"] or not account["saving_next"] or account["saving_next"] > today.isoformat():
                continue
            try:
                first = date.fromisoformat(account["saving_next"])
            except ValueError:
                first = today
            value, anchor = account["balance_cents"] or 0, account["balance_date"]
            step, day = 0, first
            while day <= today:
                iso = day.isoformat()
                # Ein Wert vom Termin oder danach enthält die Einzahlung schon.
                if step < MAX_CATCH_UP and (anchor is None or anchor < iso):
                    value, anchor = value + account["saving_cents"], iso
                    ledger.record_valuation(db, found["id"], value, iso)
                    added += 1
                step += 1
                day = _step(first, step)
            db.update("accounts", "id", found["id"], {"balance_cents": value, "balance_date": anchor, "saving_next": day.isoformat()})
    return added
