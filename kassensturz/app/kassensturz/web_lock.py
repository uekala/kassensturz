"""PIN-Sperre der Weboberfläche.

Home Assistant meldet an, Kassensturz sperrt zusätzlich: Ist eine PIN eingerichtet, zeigt die Oberfläche
erst nach der PIN Daten. Das schützt die Finanzen auf einem Rechner oder Tablet, an dem Home Assistant
angemeldet bleibt und andere mitbenutzen.

- Die PIN liegt nur als scrypt-Hash mit Salz in den Einstellungen, nie im Klartext.
- Nach dem Entsperren gilt ein zufälliges Sitzungszeichen als Cookie (HttpOnly, SameSite=Strict). Es lebt
  nur im Speicher des Servers: Ein Neustart sperrt wieder.
- Nach der eingestellten Zeit ohne Bedienung sperrt die Oberfläche von selbst. Der Server verwirft ein
  Zeichen, das so lange nicht benutzt wurde.
- Nach fünf falschen PINs ist die Eingabe fünf Minuten gesperrt.
- Die Handy-API (``/api/v1``) hat eigene Geräte-Tokens und die Sperre des Handys; für sie gilt das hier nicht.
- PIN vergessen: Option ``web_pin_reset`` einschalten und die App neu starten. Solange die Option an ist,
  lässt sich keine neue PIN setzen.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import time

from .db import Database

log = logging.getLogger("kassensturz.lock")

PIN_KEY = "web_pin"
IDLE_KEY = "web_pin_idle_minutes"
COOKIE = "kassensturz_unlock"
DEFAULT_IDLE_MINUTES = 5
IDLE_CHOICES = (1, 2, 5, 10, 15, 30, 60)
PIN_PATTERN = re.compile(r"^\d{4,12}$")
FAIL_LIMIT = 5
FAIL_WINDOW = 300.0
MAX_SESSIONS = 50
# scrypt mit den Werten aus der Python-Dokumentation: rund 16 MiB Speicher, unter 100 ms.
_N, _R, _P = 2**14, 8, 1

# Sitzungszeichen -> letzte Bedienung (monotone Zeit). Nur im Speicher.
_sessions: dict[str, float] = {}
_failures: list[float] = []


class LockError(ValueError):
    """Eine Eingabe, die abgelehnt wird; der Text geht an die Oberfläche."""

    def __init__(self, text: str, status: int = 400, retry_after: int | None = None):
        super().__init__(text)
        self.status = status
        self.retry_after = retry_after


def _hash(pin: str, salt: bytes) -> bytes:
    return hashlib.scrypt(pin.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)


def _record(db: Database) -> dict | None:
    value = db.get_setting(PIN_KEY)
    return value if isinstance(value, dict) and value.get("hash") and value.get("salt") else None


def enabled(db: Database) -> bool:
    return _record(db) is not None


def idle_minutes(db: Database) -> int:
    value = db.get_setting(IDLE_KEY, DEFAULT_IDLE_MINUTES)
    return value if value in IDLE_CHOICES else DEFAULT_IDLE_MINUTES


def check_pin(db: Database, pin: str) -> bool:
    record = _record(db)
    if record is None or not isinstance(pin, str):
        return False
    try:
        expected = bytes.fromhex(record["hash"])
        salt = bytes.fromhex(record["salt"])
    except (TypeError, ValueError):
        return False
    return hmac.compare_digest(_hash(pin, salt), expected)


def _throttle() -> None:
    now = time.monotonic()
    _failures[:] = [stamp for stamp in _failures if now - stamp < FAIL_WINDOW]
    if len(_failures) >= FAIL_LIMIT:
        wait = int(FAIL_WINDOW - (now - _failures[0])) + 1
        raise LockError("Zu viele falsche PINs. Bitte fünf Minuten warten.", status=429, retry_after=wait)


def _fail() -> None:
    _failures.append(time.monotonic())
    log.warning("Falsche PIN an der Weboberfläche")


def _new_session() -> str:
    if len(_sessions) >= MAX_SESSIONS:
        # Die am längsten unbenutzten fallen weg.
        for token, _ in sorted(_sessions.items(), key=lambda item: item[1])[: len(_sessions) - MAX_SESSIONS + 1]:
            _sessions.pop(token, None)
    token = secrets.token_urlsafe(32)
    _sessions[token] = time.monotonic()
    return token


def session_valid(db: Database, token: str | None, *, touch: bool = True) -> bool:
    if not token:
        return False
    seen = _sessions.get(token)
    if seen is None:
        return False
    now = time.monotonic()
    if now - seen > idle_minutes(db) * 60:
        _sessions.pop(token, None)
        return False
    if touch:
        _sessions[token] = now
    return True


def unlock(db: Database, pin: str) -> str:
    """Prüft die PIN und gibt ein neues Sitzungszeichen zurück."""
    if not enabled(db):
        raise LockError("Es ist keine PIN eingerichtet.", status=409)
    _throttle()
    if not check_pin(db, pin):
        _fail()
        raise LockError("PIN stimmt nicht.", status=403)
    _failures.clear()
    return _new_session()


def lock(token: str | None) -> None:
    if token:
        _sessions.pop(token, None)


def lock_all() -> None:
    _sessions.clear()


def change(db: Database, *, current: str | None, new: str | None, reset_active: bool) -> str | None:
    """Setzt, ändert oder entfernt die PIN. Gibt bei einer neuen PIN ein frisches Sitzungszeichen zurück.

    Eine bestehende PIN lässt sich nur mit ihr selbst ändern oder entfernen.
    """
    if enabled(db):
        _throttle()
        if not check_pin(db, current or ""):
            _fail()
            raise LockError("Die bisherige PIN stimmt nicht.", status=403)
        _failures.clear()
    if new is None:
        db.set_setting(PIN_KEY, None)
        lock_all()
        return None
    if reset_active:
        raise LockError("Die Option „PIN zurücksetzen“ ist noch eingeschaltet. Bitte erst in den Einstellungen "
                        "der App in Home Assistant ausschalten und neu starten.", status=409)
    if not isinstance(new, str) or not PIN_PATTERN.match(new):
        raise LockError("Die PIN besteht aus 4 bis 12 Ziffern.")
    salt = secrets.token_bytes(16)
    db.set_setting(PIN_KEY, {"hash": _hash(new, salt).hex(), "salt": salt.hex(), "algo": "scrypt",
                             "n": _N, "r": _R, "p": _P})
    # Wer mit der alten PIN entsperrt hatte, muss die neue eingeben.
    lock_all()
    return _new_session()


def set_idle_minutes(db: Database, minutes) -> None:
    if minutes not in IDLE_CHOICES:
        raise LockError("Diese Zeit gibt es nicht zur Auswahl.")
    db.set_setting(IDLE_KEY, minutes)


def reset(db: Database) -> bool:
    """Entfernt die PIN (Option ``web_pin_reset``). Gibt zurück, ob eine eingerichtet war."""
    was = enabled(db)
    db.set_setting(PIN_KEY, None)
    lock_all()
    return was


def needs_unlock(path: str) -> bool:
    """Welche Pfade die Sperre abdeckt: alle Daten der Weboberfläche, nicht die Handy-API."""
    if not path.startswith("/api/"):
        return False
    if path == "/api/lock" or path.startswith("/api/lock/"):
        return False
    return not (path == "/api/v1" or path.startswith("/api/v1/"))
