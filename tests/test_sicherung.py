"""Zweite, verschlüsselte Sicherung: schreiben, prüfen, aufräumen, zurückholen."""
import sqlite3
import zipfile
from datetime import date, timedelta

import pytest

from kassensturz import db as dbmod
from kassensturz import health, options, sicherung, umzug

PASSWORD = "ein-erfundenes-passwort"
DAY = date(2026, 12, 23)


@pytest.fixture
def target(tmp_path, monkeypatch):
    folder = tmp_path / "andere-platte"
    folder.mkdir()
    monkeypatch.setattr(dbmod, "DATA_DIR", tmp_path / "data")
    dbmod.DATA_DIR.mkdir()
    monkeypatch.setattr(sicherung, "_retry_at", 0.0)
    return folder


def _opts(folder, password=PASSWORD):
    return dict(options.DEFAULTS, backup_folder=str(folder), backup_password=password)


def _fill(db, target):
    acc = db.insert("accounts", {"name": "KS-Testgiro", "kind": "giro"})
    tx = db.insert("transactions", {"account_id": acc, "booking_date": "2026-12-01", "amount_cents": -1250,
                                    "counterparty": "Erfunden", "hash": "ks-sicherung"})
    stored = "a" * 32 + ".pdf"
    (dbmod.DATA_DIR / "belege").mkdir()
    (dbmod.DATA_DIR / "belege" / stored).write_bytes(b"%PDF-erfunden")
    db.insert("receipts", {"tx_id": tx, "filename": "bon.pdf", "stored": stored, "mime": "application/pdf", "size": 13,
                           "created": "2026-12-01T10:00:00"})
    return stored


@pytest.mark.parametrize("size", [0, 5, sicherung.CHUNK, sicherung.CHUNK + 1, 2 * sicherung.CHUNK])
def test_round_trip_at_block_borders(tmp_path, size):
    plain = tmp_path / "a"
    plain.write_bytes(bytes(i % 251 for i in range(1000)) * (size // 1000 + 1))
    data = plain.read_bytes()[:size]
    plain.write_bytes(data)
    sicherung.encrypt(plain, tmp_path / "b", PASSWORD)
    sicherung.decrypt(tmp_path / "b", tmp_path / "c", PASSWORD)
    assert (tmp_path / "c").read_bytes() == data


def test_wrong_password_and_damage_are_noticed(tmp_path):
    plain, sealed, out = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    plain.write_bytes(b"x" * (2 * sicherung.CHUNK + 7))
    sicherung.encrypt(plain, sealed, PASSWORD)
    with pytest.raises(sicherung.BackupError, match="Passwort"):
        sicherung.decrypt(sealed, out, "ein-anderes-passwort")
    raw = sealed.read_bytes()
    block = 4 + sicherung.CHUNK + 16
    for broken in (raw[:24 + 2 * block], raw[:-3], raw[:24 + block] + raw[24 + 2 * block:], raw[:-1] + bytes([raw[-1] ^ 1])):
        sealed.write_bytes(broken)
        with pytest.raises(sicherung.BackupError):
            sicherung.decrypt(sealed, out, PASSWORD)
        assert not out.exists()


def test_writes_once_a_day_encrypted_with_receipts(db, target):
    stored = _fill(db, target)
    path = sicherung.run_if_due(db, DAY, _opts(target))
    assert path.name == "kassensturz-sicherung-2026-12-23.ksb"
    assert path.stat().st_mode & 0o077 == 0
    assert b"KS-Testgiro" not in path.read_bytes() and b"PDF-erfunden" not in path.read_bytes()
    assert sicherung.run_if_due(db, DAY, _opts(target)) is None
    out = target / "klartext.zip"
    sicherung.decrypt(path, out, PASSWORD)
    assert f"belege/{stored}" in zipfile.ZipFile(out).namelist()
    # Unverschlüsselt bleibt nichts liegen.
    assert not list(dbmod.DATA_DIR.glob("sicherung-*"))


def test_keeps_days_and_months_and_foreign_files(db, target):
    days = [DAY - timedelta(days=n) for n in range(300)]
    for day in days:
        (target / f"kassensturz-sicherung-{day}.ksb").write_bytes(b"x")
    (target / "urlaub.jpg").write_bytes(b"x")
    sicherung._prune(target)
    left = [day for day, _ in sicherung._files(target)]
    assert left[-14:] == sorted(days[:14])
    assert [d.isoformat() for d in left[:-14]] == ["2026-07-31", "2026-08-31", "2026-09-30", "2026-10-31", "2026-11-30"]
    assert (target / "urlaub.jpg").exists()


@pytest.mark.parametrize(("folder", "password", "text"), [
    ("andere-platte", "kurz", "mindestens"),
    ("gibt-es-nicht", PASSWORD, "nicht erreichbar"),
    ("data", PASSWORD, "Datenordner"),
])
def test_refuses_unsafe_setups_and_reports_them(db, target, folder, password, text):
    opts = _opts(target.parent / folder, password)
    assert sicherung.run_if_due(db, DAY, opts) is None
    state = sicherung.status(db, DAY, opts)
    assert state["stale"] and text in state["error"]


def test_off_without_password_and_no_alert(db, target, monkeypatch):
    opts = _opts(target, "")
    monkeypatch.setattr(options, "load", lambda: opts)
    assert sicherung.run_if_due(db, DAY) is None and list(target.iterdir()) == []
    state = health.status(db)["external"]
    assert (state["configured"], state["folder_set"], state["stale"]) == (False, True, False)
    assert sicherung.alerts(db) == []


def test_alert_when_it_fails_for_days(db, target, monkeypatch):
    opts = _opts(target)
    monkeypatch.setattr(options, "load", lambda: opts)
    old = date.today() - timedelta(days=5)
    (target / f"kassensturz-sicherung-{old}.ksb").write_bytes(b"x")
    alert, = sicherung.alerts(db)
    assert "5 Tage alt" in alert["text"]
    health.back_up_now(db)
    assert sicherung.alerts(db) == []


def test_empty_installation_takes_the_encrypted_file(db, target, tmp_path, monkeypatch):
    stored = _fill(db, target)
    path = sicherung.create(db, DAY, _opts(target))
    inbox = tmp_path / "eingang"
    (inbox / "umzug").mkdir(parents=True)
    fresh = tmp_path / "neu" / "kassensturz.sqlite"
    copy = inbox / "umzug" / path.name
    copy.write_bytes(path.read_bytes())
    monkeypatch.setattr(options, "load", lambda: _opts(target, ""))
    assert umzug.adopt_if_fresh(fresh, inbox) is False and copy.exists() and not fresh.exists()
    monkeypatch.setattr(options, "load", lambda: _opts(target))
    assert umzug.adopt_if_fresh(fresh, inbox) is True and not copy.exists()
    assert (fresh.parent / "belege" / stored).read_bytes() == b"%PDF-erfunden"
    conn = sqlite3.connect(fresh)
    assert conn.execute("SELECT name FROM accounts").fetchone()[0] == "KS-Testgiro"
    conn.close()


def test_web_button(client, db, target, monkeypatch):
    monkeypatch.setattr(options, "load", lambda: _opts(target))
    assert client.post("/api/health/external-backup").json()["ok"] is True
    monkeypatch.setattr(options, "load", lambda: _opts(target, "kurz"))
    r = client.post("/api/health/external-backup").json()
    assert r["ok"] is False and "mindestens" in r["message"]
