"""Verschlüsselte Gesamtsicherung an einen zweiten Ort.

Die Tageskopien in /data/backups liegen neben der Datenbank und enthalten keine Belege. Geht die Platte
kaputt, sind sie mit weg. Diese Sicherung schreibt einmal am Tag Datenbank und Belege in eine Datei in einem
anderen Ordner, etwa auf einer anderen Platte oder in einem Ordner, der in die Cloud wandert. Weil sie das
Gerät verlassen kann, gibt es sie nur mit Passwort und nur verschlüsselt.

Aufbau der Datei: Kennung (8 Byte), Salz (16 Byte), danach Blöcke. Aus Passwort und Salz entsteht mit scrypt
der Schlüssel dieser Datei. Jeder Block ist für sich mit AES-256-GCM verschlüsselt: vier Byte Länge, dann der
Block. Nummer des Blocks und „letzter Block“ gehen in die Prüfung ein, damit fehlende, vertauschte oder
abgeschnittene Blöcke auffallen.

Von Hand entschlüsseln: ``python -m kassensturz.sicherung DATEI.ksb ZIEL.zip`` (fragt nach dem Passwort).
"""
from __future__ import annotations

import contextlib
import logging
import os
import re
import shutil
import sqlite3
import struct
import tempfile
import threading
import time
from datetime import date, timedelta
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from . import backup, options
from . import db as dbmod
from .db import Database
from .umzug import ENCRYPTED_NAME, write_archive

log = logging.getLogger("kassensturz.sicherung")

MAGIC = b"KSTURZ01"
SALT_BYTES = 16
CHUNK = 1024 * 1024
MIN_PASSWORD = 10
# Die letzten 14 Tage, dazu die jeweils letzte Sicherung der letzten sechs Monate.
KEEP_DAILY = 14
KEEP_MONTHS = 6
MAX_AGE_DAYS = 2
RETRY_SECONDS = 3600
# Eingebundener Ordner im eigenständigen Betrieb (Docker, Unraid)
MOUNT = Path("/sicherung")
_NAME = re.compile(ENCRYPTED_NAME)
_ERROR_KEY = "external_backup_error"

_lock = threading.Lock()
_retry_at = 0.0


class BackupError(ValueError):
    """Die Sicherung geht so nicht; der Text ist für die Person bestimmt."""


def _key(password: str, salt: bytes) -> bytes:
    return Scrypt(salt=salt, length=32, n=2**15, r=8, p=1).derive(password.encode("utf-8"))


def _nonce(index: int) -> bytes:
    return index.to_bytes(12, "big")


def encrypt(source: Path, target: Path, password: str) -> None:
    """Verschlüsselt ``source`` nach ``target``; die Zieldatei erscheint erst, wenn sie vollständig ist."""
    salt = os.urandom(SALT_BYTES)
    box = AESGCM(_key(password, salt))
    tmp = target.with_name(target.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as out, open(source, "rb") as raw:
            out.write(MAGIC + salt)
            block, index = raw.read(CHUNK), 0
            while True:
                following = raw.read(CHUNK)
                sealed = box.encrypt(_nonce(index), block, MAGIC + (b"." if following else b"!"))
                out.write(struct.pack(">I", len(sealed)) + sealed)
                if not following:
                    break
                block, index = following, index + 1
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, target)
    except BaseException:
        with contextlib.suppress(OSError):
            tmp.unlink()
        raise


def decrypt(source: Path, target: Path | None, password: str) -> None:
    """Entschlüsselt nach ``target``; ohne Ziel wird die Datei nur vollständig geprüft."""
    out = None
    try:
        with open(source, "rb") as raw:
            head = raw.read(len(MAGIC) + SALT_BYTES)
            if len(head) != len(MAGIC) + SALT_BYTES or not head.startswith(MAGIC):
                raise BackupError("Die Datei ist keine verschlüsselte Kassensturz-Sicherung.")
            box = AESGCM(_key(password, head[len(MAGIC):]))
            if target is not None:
                fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
                out = os.fdopen(fd, "wb")
            index, size = 0, raw.read(4)
            while True:
                length = struct.unpack(">I", size)[0] if len(size) == 4 else 0
                if not 16 <= length <= CHUNK + 16:
                    raise BackupError("Die Sicherung ist unvollständig oder beschädigt.")
                sealed = raw.read(length)
                size = raw.read(4)
                try:
                    block = box.decrypt(_nonce(index), sealed, MAGIC + (b"." if size else b"!"))
                except InvalidTag:
                    raise BackupError("Das Passwort der Sicherung passt nicht." if index == 0 else
                                      "Die Sicherung ist unvollständig oder beschädigt.") from None
                if out:
                    out.write(block)
                if not size:
                    return
                index += 1
    except BaseException:
        if out:
            out.close()
            with contextlib.suppress(OSError):
                target.unlink()
        raise
    finally:
        if out:
            out.close()


def folder(opts: dict | None = None) -> Path | None:
    """Der eingestellte Ordner oder, im eigenständigen Betrieb, der eingebundene."""
    value = str((opts or options.load()).get("backup_folder") or "").strip()
    if value:
        return Path(value)
    return MOUNT if MOUNT.is_dir() else None


def _checked(opts: dict) -> tuple[Path, str]:
    target, password = folder(opts), str(opts.get("backup_password") or "")
    if target is None:
        raise BackupError("Es ist kein Ordner für die zweite Sicherung eingestellt.")
    if not password:
        raise BackupError("Für die zweite Sicherung fehlt das Passwort.")
    if len(password) < MIN_PASSWORD:
        raise BackupError(f"Das Passwort der zweiten Sicherung braucht mindestens {MIN_PASSWORD} Zeichen.")
    if not target.is_dir():
        raise BackupError("Der Ordner für die zweite Sicherung ist nicht erreichbar.")
    data = dbmod.DATA_DIR.resolve()
    if target.resolve() == data or data in target.resolve().parents:
        raise BackupError("Der Ordner für die zweite Sicherung liegt im Datenordner. Nimm einen anderen Ort.")
    return target, password


def _files(target: Path) -> list[tuple[date, Path]]:
    out = []
    with contextlib.suppress(OSError):
        for path in target.iterdir():
            if (found := _NAME.fullmatch(path.name)) and not path.is_symlink() and path.is_file():
                with contextlib.suppress(ValueError):
                    out.append((date.fromisoformat(found[1]), path))
    return sorted(out)


def _prune(target: Path) -> None:
    files = _files(target)
    keep = {path for _, path in files[-KEEP_DAILY:]}
    months = {day.isoformat()[:7]: path for day, path in files}  # die letzte je Monat gewinnt
    keep |= {months[m] for m in sorted(months)[-KEEP_MONTHS:]}
    for _, path in files:
        if path not in keep:
            try:
                path.unlink()
            except OSError:
                log.warning("Alte Sicherung ließ sich nicht löschen: %s", path.name)


def create(db: Database, today: date | None = None, opts: dict | None = None) -> Path:
    """Schreibt die Sicherung von heute, prüft sie durch Entschlüsseln und räumt ältere auf."""
    opts = opts or options.load()
    with _lock:
        try:
            target, password = _checked(opts)
            # Quelle ist die frische Tageskopie. So blockiert das Packen der Belege die laufende App nicht.
            copy = backup.snapshot(db, today)
            final = target / f"kassensturz-sicherung-{(today or date.today()).isoformat()}.ksb"
            # Unverschlüsselt nur im Datenordner, der ohnehin alles enthält. Reste eines Abbruchs zuerst weg.
            for rest in dbmod.DATA_DIR.glob("sicherung-*"):
                shutil.rmtree(rest, ignore_errors=True)
            with tempfile.TemporaryDirectory(prefix="sicherung-", dir=dbmod.DATA_DIR) as work:
                archive = Path(work) / "sicherung.zip"
                source = sqlite3.connect(f"file:{copy}?mode=ro", uri=True)
                try:
                    write_archive(source, dbmod.DATA_DIR, archive, options.VERSION)
                finally:
                    source.close()
                encrypt(archive, final, password)
            decrypt(final, None, password)
            _prune(target)
        except (OSError, sqlite3.Error, BackupError, RuntimeError) as error:
            text = str(error) if isinstance(error, BackupError) else \
                "Die zweite Sicherung ließ sich nicht schreiben. Der Grund steht im Protokoll."
            db.set_setting(_ERROR_KEY, text)
            if isinstance(error, BackupError):
                raise
            log.exception("Zweite Sicherung fehlgeschlagen")
            raise BackupError(text) from error
        db.set_setting(_ERROR_KEY, "")
    log.info("Verschlüsselte Sicherung geschrieben und geprüft: %s", final.name)
    return final


def configured(opts: dict) -> bool:
    return folder(opts) is not None and bool(opts.get("backup_password"))


def run_if_due(db: Database, today: date | None = None, opts: dict | None = None) -> Path | None:
    """Einmal am Tag, nach einem Fehler frühestens nach einer Stunde wieder."""
    global _retry_at
    opts = opts or options.load()
    if not configured(opts) or time.monotonic() < _retry_at:
        return None
    day = today or date.today()
    if any(d == day for d, _ in _files(folder(opts))):
        return None
    try:
        return create(db, day, opts)
    except BackupError as error:
        _retry_at = time.monotonic() + RETRY_SECONDS
        log.warning("Zweite Sicherung: %s", error)
        return None


def status(db: Database, today: date | None = None, opts: dict | None = None) -> dict:
    """Für „Zustand“: ob es die zweite Sicherung gibt, wie alt sie ist und was fehlt."""
    opts = opts or options.load()
    target = folder(opts)
    files = _files(target) if target else []
    age = ((today or date.today()) - files[-1][0]).days if files else None
    ready = configured(opts)
    error = str(db.get_setting(_ERROR_KEY) or "") if ready else ""
    return {"configured": ready, "folder_set": target is not None, "password_set": bool(opts.get("backup_password")),
            "count": len(files), "newest": files[-1][1].name if files else None, "age_days": age,
            "stale": ready and (age is None or age > MAX_AGE_DAYS), "error": error or None}


def alerts(db: Database) -> list[dict]:
    state = status(db)
    if not state["stale"] or not (state["error"] or state["newest"]):
        return []
    since = f"Die letzte ist {state['age_days']} Tage alt." if state["newest"] else "Bisher gibt es keine."
    return [{"key": f"backup:external:{date.today() - timedelta(days=date.today().weekday())}", "level": "warning",
             "title": "Zweite Sicherung klappt nicht", "text": f"{since} {state['error'] or ''}".strip()}]


def _main() -> int:
    import argparse
    import getpass

    parser = argparse.ArgumentParser(prog="python -m kassensturz.sicherung",
                                     description="Eine verschlüsselte Sicherung in eine ZIP-Datei entschlüsseln.")
    parser.add_argument("datei", type=Path)
    parser.add_argument("ziel", type=Path)
    args = parser.parse_args()
    if args.ziel.exists():
        print("Die Zieldatei gibt es schon.")
        return 1
    try:
        decrypt(args.datei, args.ziel, getpass.getpass("Passwort: "))
    except (BackupError, OSError) as error:
        print(error)
        return 1
    print(f"Entschlüsselt: {args.ziel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
