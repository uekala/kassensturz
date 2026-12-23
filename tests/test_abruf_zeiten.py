"""Mehrere Abrufe am Tag: Termine, FinTS nur einmal, Tageslimit der Bank ist kein Fehler."""
import time
from datetime import datetime, timedelta

import pytest

from kassensturz import banksync, fints_sync, openbanking, options, secrets_store, services


@pytest.mark.parametrize(("start", "count", "slots"), [
    ("06:30", 3, ["06:30", "12:30", "18:30"]),
    ("06:30", 1, ["06:30"]),
    ("14:05", 3, ["14:05", "20:05"]),
    ("06:30", 9, ["06:30", "12:30", "18:30"]),
    ("06:30", None, ["06:30"]),
    ("kaputt", 3, ["06:30"]),
])
def test_slots(start, count, slots):
    assert options.sync_slots({"sync_time": start, "syncs_per_day": count}) == slots


def test_due_and_next_slot():
    slots = ["06:30", "12:30", "18:30"]
    day = datetime(2026, 12, 23)
    assert services.due_slot(day.replace(hour=6), slots) is None
    assert services.due_slot(day.replace(hour=12, minute=30), slots) == day.replace(hour=12, minute=30)
    assert services.due_slot(day.replace(hour=23), slots) == day.replace(hour=18, minute=30)
    assert banksync._next_daily(day.replace(hour=7), slots) == "2026-12-23T12:30:00"
    assert banksync._next_daily(day.replace(hour=19), slots) == "2026-12-24T06:30:00"


@pytest.fixture
def bank(db, monkeypatch):
    # Termine um die jetzige Uhrzeit herum, damit der Test nicht von der Tageszeit abhängt.
    now = datetime.now().replace(second=0, microsecond=0)
    second = now.replace(hour=12, minute=30)
    monkeypatch.setattr(options, "sync_slots", lambda opts=None: ["06:30", "12:30", "18:30"])
    monkeypatch.setattr(openbanking, "is_configured", lambda db: True)
    monkeypatch.setattr(services, "_fints_day", None)
    monkeypatch.setattr(services, "_watch_background_job", lambda job: None)
    sid = db.insert("eb_sessions", {"session_id": "ks-erfunden", "aspsp_name": "KS-Testbank", "aspsp_country": "DE",
                                    "status": "active", "created": "2026-01-01"})
    db.insert("connections", {"name": "KS-FinTS", "blz": "00000000", "login": "erfunden",
                              "server": "https://example.invalid/fints", "created": "2026-01-01"})
    monkeypatch.setattr(secrets_store, "has_pin", lambda c: True)
    started = []
    monkeypatch.setattr(openbanking, "start_sync", lambda *a, **k: started.append(("eb", k["extra"])))
    monkeypatch.setattr(fints_sync, "start", lambda *a, **k: started.append(("fints", None)))
    return sid, second, started


def test_fints_once_and_open_banking_again(db, bank):
    sid, second, started = bank
    services.run_daily_sync(second.replace(hour=6))
    assert started == [("fints", None), ("eb", False)]
    started.clear()
    # Frisch genug nach einem Abruf von Hand kurz vor dem Termin, sonst noch einmal.
    db.update("eb_sessions", "id", sid, {"last_sync": (second - timedelta(hours=1)).isoformat()})
    services.run_daily_sync(second)
    assert started == []
    db.update("eb_sessions", "id", sid, {"last_sync": (second - timedelta(hours=6)).isoformat()})
    services.run_daily_sync(second)
    assert started == [("eb", True)]


def test_fints_is_caught_up_when_the_first_slot_was_missed(db, bank):
    _, second, started = bank
    services.run_daily_sync(second)
    services.run_daily_sync(second.replace(hour=18))
    assert [s[0] for s in started].count("fints") == 1


@pytest.mark.parametrize("extra", [True, False])
def test_daily_limit_of_the_bank(db, monkeypatch, extra):
    sid = db.insert("eb_sessions", {"session_id": "ks-erfunden", "aspsp_name": "KS-Testbank", "aspsp_country": "DE",
                                    "status": "active", "created": "2026-01-01", "last_status": "ok"})

    def limited(*a):
        raise openbanking.EBError("Zu viele Abrufe", 429)
    monkeypatch.setattr(openbanking, "_sync", limited)
    job = openbanking.start_sync(sid, background=True, extra=extra)
    for _ in range(100):
        if job.state != "running" and (extra or db.scalar("SELECT last_status FROM eb_sessions") != "ok"):
            break
        time.sleep(0.02)
    assert job.state == "error"
    time.sleep(0.05)
    assert job.limited is extra
    assert (db.scalar("SELECT last_status FROM eb_sessions") == "ok") is extra
