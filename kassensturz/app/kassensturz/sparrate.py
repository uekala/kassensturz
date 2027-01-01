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

Kommt das Geld aus einem anderen Konto mit eingetragenem Wert (``saving_from``, etwa dem Verrechnungskonto beim selben
Broker), sinkt dessen Wert am selben Termin um die Sparrate. Das Vermögen bleibt dann gleich. Für ein Konto mit
Buchungen braucht es das nicht: Dort kommt die Abbuchung mit dem Bankabruf.
"""
from __future__ import annotations

from datetime import date

from . import ledger
from .db import Database
from .util import add_months, month_end

KINDS = ("depot", "vl")
# Woraus eine Sparrate kommen kann: Konten, deren Wert von Hand eingetragen ist.
SOURCE_KINDS = ("depot", "festgeld", "vl")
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
    touched = any(k in data for k in ("saving_cents", "saving_next", "saving_from"))
    kind = data.get("kind", existing.get("kind"))
    if kind not in KINDS:
        if touched or existing.get("saving_cents"):
            data.update({"saving_cents": None, "saving_next": None, "saving_from": None})
        return data
    if not touched:
        return data
    cents = data.get("saving_cents", existing.get("saving_cents")) or None
    if cents is not None and (isinstance(cents, bool) or not isinstance(cents, int) or not 0 < cents <= MAX_CENTS):
        raise SavingError("Die Sparrate muss zwischen 0,01 € und 10.000 € im Monat liegen.")
    if not cents:
        data.update({"saving_cents": None, "saving_next": None, "saving_from": None})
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


def check_source(db: Database, source_id, account_id: int | None) -> int | None:
    """Prüft das Konto, aus dem die Sparrate kommt; None heißt, das Geld kommt von außen."""
    if source_id in (None, "", 0):
        return None
    if isinstance(source_id, bool) or not isinstance(source_id, int):
        raise SavingError("Das Konto, aus dem die Sparrate kommt, ist ungültig.")
    if source_id == account_id:
        raise SavingError("Die Sparrate kann nicht aus demselben Konto kommen.")
    row = db.one("SELECT kind FROM accounts WHERE id = ? AND archived = 0", (source_id,))
    if not row or row["kind"] not in SOURCE_KINDS or db.scalar("SELECT 1 FROM holdings WHERE account_id = ?", (source_id,)):
        raise SavingError("Die Sparrate kann nur aus einem Konto kommen, dessen Wert du von Hand einträgst.")
    return source_id


def starting_values(db: Database) -> dict[int, tuple[int, str | None]]:
    """Wert und Stichtag aller Konten vor einem Lauf.

    Nur daran ist zu sehen, welche Termine ein eingetragener Wert schon enthält: Der Stichtag danach kann auch von
    einer anderen Sparrate desselben Laufs stammen."""
    return {a["id"]: (a["balance_cents"] or 0, a["balance_date"]) for a in db.query("SELECT id, balance_cents, balance_date FROM accounts")}


def _book(db: Database, account_id: int, cents: int, day: date, start: tuple[int, str | None]) -> None:
    """Ändert den Wert eines Kontos am Termin und in allen späteren Schritten dieses Laufs.

    Ein Abzug fällt höchstens so groß aus, dass keiner dieser Werte unter null sinkt."""
    iso = day.isoformat()
    steps = {v["on_date"]: v["value_cents"] for v in
             db.query("SELECT on_date, value_cents FROM valuations WHERE account_id = ? AND on_date >= ?", (account_id, iso))}
    if iso not in steps:
        earlier = db.scalar("SELECT value_cents FROM valuations WHERE account_id = ? AND on_date < ? AND on_date > ? "
                            "ORDER BY on_date DESC LIMIT 1", (account_id, iso, start[1] or ""))
        steps[iso] = start[0] if earlier is None else earlier
    if cents < 0:
        cents = -min(-cents, max(min(steps.values()), 0))
    for on, value in steps.items():
        ledger.record_valuation(db, account_id, value + cents, on)
    last = max(steps)
    db.update("accounts", "id", account_id, {"balance_cents": steps[last] + cents, "balance_date": last})


def take(db: Database, source_id: int | None, cents: int, days: list[date], start: dict[int, tuple[int, str | None]]) -> None:
    """Zieht die Sparrate an diesen Terminen vom Wert des Kontos ab, aus dem sie kommt, höchstens bis null.

    Ein Wert, der nach dem Termin eingetragen wurde, enthält die Abbuchung schon (``start``, siehe ``starting_values``).
    Am Termin selbst gilt das nicht: Auch eine andere Sparrate kann an dem Tag schon etwas geändert haben."""
    if not source_id or not days:
        return
    marks = ",".join("?" * len(SOURCE_KINDS))
    source = db.one(f"SELECT id FROM accounts WHERE id = ? AND archived = 0 AND kind IN ({marks}) "
                    "AND id NOT IN (SELECT account_id FROM holdings)", (source_id, *SOURCE_KINDS))
    before = start.get(source_id)
    if not source or not before or not before[1]:
        return
    for day in days:
        if before[1] <= day.isoformat():
            _book(db, source_id, -cents, day, before)


def apply(db: Database, today: date | None = None, start: dict[int, tuple[int, str | None]] | None = None) -> int:
    """Schreibt fällige Sparraten auf den Wert. Gibt die Zahl der Einzahlungen zurück."""
    today = today or date.today()
    start = starting_values(db) if start is None else start
    marks = ",".join("?" * len(KINDS))
    due = db.query(
        f"SELECT id FROM accounts WHERE kind IN ({marks}) "
        "AND archived = 0 AND saving_cents > 0 AND saving_next IS NOT NULL AND saving_next <= ? "
        # Ein Depot mit Positionen bekommt seinen Wert aus Stückzahl und Kurs, nicht aus der Sparrate.
        "AND id NOT IN (SELECT account_id FROM holdings) "
        # Erst kommt Geld auf ein Konto, dann geht etwas davon ab.
        "ORDER BY id IN (SELECT saving_from FROM accounts WHERE saving_from IS NOT NULL) DESC, id", (*KINDS, today.isoformat()))
    added = 0
    for found in due:
        # Sperrt zuerst und liest dann neu, damit zwei Läufe dieselbe Einzahlung nicht doppelt aufschreiben.
        with db.tx(immediate=True):
            account = db.one("SELECT saving_cents, saving_next, saving_from FROM accounts WHERE id = ?", (found["id"],))
            if not account or not account["saving_cents"] or not account["saving_next"] or account["saving_next"] > today.isoformat():
                continue
            try:
                first = date.fromisoformat(account["saving_next"])
            except ValueError:
                first = today
            before = start.get(found["id"], (0, None))
            step, day, paid = 0, first, []
            while day <= today:
                # Ein Wert vom Termin oder danach enthält die Einzahlung schon.
                if step < MAX_CATCH_UP and (before[1] is None or before[1] < day.isoformat()):
                    _book(db, found["id"], account["saving_cents"], day, before)
                    added += 1
                    paid.append(day)
                step += 1
                day = _step(first, step)
            db.update("accounts", "id", found["id"], {"saving_next": day.isoformat()})
            take(db, account["saving_from"], account["saving_cents"], paid, start)
    return added
