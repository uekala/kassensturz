"""Wert einer Immobilie im Ausland zusätzlich in der Landeswährung zeigen.

Nur eine Anzeige: Gespeichert und gerechnet wird in Euro. Summen, Prognose und Sensoren kennen den umgerechneten Wert
nicht. Den Wechselkurs holt Kassensturz beim selben Dienst wie die Kurse der Wertpapiere (Yahoo Finance); hinaus geht
nur das Währungskürzel aus der festen Liste. Klappt der Abruf nicht, bleibt der letzte Kurs mit seinem Tag stehen.
"""
from __future__ import annotations

import logging
import math
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal

from .db import Database, now_iso

log = logging.getLogger(__name__)

KIND = "immobilie"
# Dieselbe Liste steht im Web (core.js) und in der App (local_currency.dart); ein Test hält sie gleich.
CURRENCIES = ("AED", "ALL", "AUD", "BAM", "CAD", "CHF", "CZK", "DKK", "EGP", "GBP", "HUF", "ISK", "MAD", "MKD", "NOK",
              "PLN", "RON", "RSD", "SEK", "THB", "TND", "TRY", "USD")
REFRESH_SECONDS = 6 * 3600
# Nach einem Fehler früher noch einmal, aber nicht bei jedem Takt.
RETRY_SECONDS = 3600


class CurrencyError(ValueError):
    """Die Landeswährung passt nicht."""


def clean(value) -> str | None:
    if value in (None, ""):
        return None
    if not isinstance(value, str) or value not in CURRENCIES:
        raise CurrencyError("Diese Landeswährung kennt Kassensturz nicht.")
    return value


def rules(existing: dict | None, data: dict) -> dict:
    """Prüft die Landeswährung eines Kontos. Andere Kontoarten haben keine."""
    existing = existing or {}
    if data.get("kind", existing.get("kind")) != KIND:
        if "local_currency" in data or existing.get("local_currency"):
            data["local_currency"] = None
    elif "local_currency" in data:
        data["local_currency"] = clean(data["local_currency"])
    return data


def convert(cents: int, per_euro: float) -> int:
    """Betrag in ganzen Einheiten der Landeswährung, kaufmännisch gerundet."""
    return int((Decimal(cents) / 100 * Decimal(str(per_euro))).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def value(db, account: dict) -> dict | None:
    """Umgerechneter Wert eines Kontos mit ``balance_now``. Ohne Kurs oder Wert ist ``amount`` leer."""
    currency = account.get("local_currency")
    if not currency or account.get("kind") != KIND:
        return None
    row = db.one("SELECT per_euro, rate_on FROM fx_rates WHERE currency = ? AND per_euro IS NOT NULL", (currency,))
    known = row is not None and account.get("balance_known")
    return {"currency": currency, "amount": convert(account["balance_now"], row["per_euro"]) if known else None,
            "rate": row["per_euro"] if row else None, "rate_on": row["rate_on"] if row else None}


def fetch(currency: str) -> tuple[float, str]:
    """Einheiten der Währung je Euro und Tag des Kurses."""
    from . import holdings  # erst hier: holdings zieht ledger nach, und ledger braucht dieses Modul

    meta = holdings._chart_meta(holdings._get_json(holdings.YAHOO_CHART.format(symbol=f"EUR{currency}=X"),
                                                   {"range": "5d", "interval": "1d"}))
    rate = meta.get("regularMarketPrice")
    if isinstance(rate, bool) or not isinstance(rate, (int, float)) or not math.isfinite(rate) or rate <= 0:
        raise holdings.PriceError(f"Kein Wechselkurs für {currency}.")
    stamp = meta.get("regularMarketTime")
    day = datetime.fromtimestamp(stamp, tz=UTC).date() if isinstance(stamp, (int, float)) else date.today()
    return float(rate), day.isoformat()


def due(db: Database, now: datetime | None = None) -> list[str]:
    """Benutzte Währungen, deren Kurs fehlt oder älter als ein paar Stunden ist."""
    now = now or datetime.now()
    out = []
    for row in db.query("SELECT DISTINCT a.local_currency AS currency, f.tried_at, f.failed FROM accounts a "
                        "LEFT JOIN fx_rates f ON f.currency = a.local_currency "
                        "WHERE a.archived = 0 AND a.kind = ? AND a.local_currency IS NOT NULL", (KIND,)):
        try:
            age = (now - datetime.fromisoformat(row["tried_at"])).total_seconds() if row["tried_at"] else None
        except ValueError:
            age = None
        if age is None or age >= (RETRY_SECONDS if row["failed"] else REFRESH_SECONDS):
            out.append(row["currency"])
    return out


def refresh(db: Database, currencies: list[str]) -> int:
    """Holt die Kurse und merkt sich je Währung den Versuch. Gibt die Zahl der geholten Kurse zurück."""
    from . import holdings

    done = 0
    for currency in currencies:
        try:
            rate, day = fetch(currency)
        except holdings.PriceError as error:
            log.info("Wechselkurs für %s nicht geholt: %s", currency, error)
            db.execute("INSERT INTO fx_rates(currency, tried_at, failed) VALUES(?, ?, 1) ON CONFLICT(currency) "
                       "DO UPDATE SET tried_at = excluded.tried_at, failed = 1", (currency, now_iso()))
            continue
        db.execute("INSERT INTO fx_rates(currency, per_euro, rate_on, tried_at, failed) VALUES(?, ?, ?, ?, 0) "
                   "ON CONFLICT(currency) DO UPDATE SET per_euro = excluded.per_euro, rate_on = excluded.rate_on, "
                   "tried_at = excluded.tried_at, failed = 0", (currency, rate, day, now_iso()))
        done += 1
    return done


def ensure(db: Database, currency: str | None) -> None:
    """Direkt nach dem Speichern: holt den Kurs, wenn es für die Währung noch keinen gibt."""
    if currency and not db.scalar("SELECT 1 FROM fx_rates WHERE currency = ? AND per_euro IS NOT NULL", (currency,)):
        refresh(db, [currency])
