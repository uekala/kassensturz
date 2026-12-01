"""Wie alt die Zahlen sind: Stand je Konto, Hinweise zum Abruf, Sensoren – nur erfundene Daten."""
from datetime import UTC, date, datetime, timedelta

import pytest

from kassensturz import (
    fints_sync,
    freshness,
    ha,
    ledger,
    mobile_read,
    openbanking,
    secrets_store,
    services,
)

TODAY = date.today()


def day(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


def stamp(offset: int) -> str:
    return (datetime.now() + timedelta(days=offset)).replace(microsecond=0).isoformat()


def account(db, name, kind="giro", balance=10000, stand=0, **extra):
    acc = db.insert("accounts", {"name": name, "kind": kind, "in_forecast": 1, **extra})
    if stand is not None:
        ledger.set_balance_anchor(db, acc, balance, day(stand))
    return acc


def book(db, acc, offset, cents=-1500, who="Erfundener Laden"):
    ledger.import_rows(db, acc, [{"booking_date": day(offset), "amount_cents": cents, "counterparty": who,
                                  "purpose": f"Beleg {offset}"}], "csv")


def session(db, name="Erfundene Bank", last=-1, status="active", last_status="ok"):
    valid = (datetime.now(UTC) + timedelta(days=100)).isoformat()
    return db.insert("eb_sessions", {"session_id": f"geheim-{name}", "aspsp_name": name, "aspsp_country": "DE", "valid_until": valid,
                                     "status": status, "last_sync": stamp(last), "last_status": last_status})


def state(db):
    return freshness.summary(db, ledger.accounts_with_balance(db), TODAY)


def titles(db):
    summary = services.build_summary(db)
    return [a["title"] for a in services.alerts(db, summary)]


@pytest.fixture()
def with_key(monkeypatch):
    monkeypatch.setattr(openbanking, "is_configured", lambda _db: True)


def test_fresh_accounts_are_not_mentioned(db, with_key):
    eb = session(db, last=0)
    account(db, "KS-Giro", eb_session_id=eb)
    account(db, "KS-Karte", "kreditkarte", balance=-4000, stand=-5)
    got = state(db)
    assert got["stale"] == [] and got["oldest"] == day(-5)
    assert not [t for t in titles(db) if "Abruf" in t or "Stand vom" in t]


def test_a_successful_fetch_without_new_bookings_keeps_an_account_fresh(db, with_key):
    """Auf einem ruhigen Konto ist die letzte Buchung Wochen her; aktuell ist es trotzdem."""
    eb = session(db, last=0)
    acc = account(db, "KS-Ruhiges-Giro", stand=None, eb_session_id=eb)
    book(db, acc, -40)
    got = state(db)
    assert got["stale"] == [] and got["accounts"][0]["date"] == day(0)


def test_manual_account_is_named_after_a_week_and_gets_a_hint_after_a_billing_month(db):
    account(db, "KS-Giro")
    card = account(db, "KS-Karte", "kreditkarte", balance=-4000, stand=-10)
    got = state(db)
    assert [(i["name"], i["date"], i["days"], i["linked"]) for i in got["stale"]] == [("KS-Karte", day(-10), 10, False)]
    assert got["oldest"] == day(-10)
    assert not [t for t in titles(db) if "Stand vom" in t]          # zehn Tage sind bei einer Monatsabrechnung normal
    ledger.set_balance_anchor(db, card, -4000, day(-10))
    db.update("accounts", "id", card, {"balance_date": day(-40)})
    summary = services.build_summary(db)
    hint = next(a for a in services.alerts(db, summary) if a["key"] == f"stand:{card}:{day(-40)}")
    assert hint["level"] == "info" and hint["account"] == card
    assert hint["title"] == f"KS-Karte: Stand vom {date.fromisoformat(day(-40)).strftime('%d.%m.')}"
    assert "Seit 40 Tagen" in hint["text"]


def test_empty_quiet_account_rests_and_savings_cash_and_archive_do_not_count(db):
    account(db, "KS-Giro")
    account(db, "KS-Leeres-Konto", balance=0, stand=-200)
    account(db, "KS-Bargeld", "bargeld", stand=-60)
    account(db, "KS-Altes-Konto", stand=-60, archived=1)
    spar = account(db, "KS-Tagesgeld", "tagesgeld", stand=-60)
    db.update("accounts", "id", spar, {"in_forecast": 0})
    got = state(db)
    assert got["stale"] == [] and got["oldest"] == day(0)
    assert [(i["name"], i["dormant"]) for i in got["accounts"]] == [("KS-Giro", False), ("KS-Leeres-Konto", True)]


def test_empty_account_with_recent_bookings_is_still_followed(db):
    acc = account(db, "KS-Durchlaufkonto", balance=0, stand=-50)
    book(db, acc, -50)
    assert [i["name"] for i in state(db)["stale"]] == ["KS-Durchlaufkonto"]


def test_missing_key_gets_one_warning_for_all_banks(db, monkeypatch):
    monkeypatch.setattr(openbanking, "is_configured", lambda _db: False)
    account(db, "KS-Giro A", stand=-6, eb_session_id=session(db, "Erfundene Direktbank", last=-6))
    account(db, "KS-Giro B", stand=-6, eb_session_id=session(db, "Erfundene Sparkasse", last=-6))
    summary = services.build_summary(db)
    found = [a for a in services.alerts(db, summary) if a.get("sync")]
    assert len(found) == 1
    alert = found[0]
    assert alert["level"] == "warning" and alert["key"].startswith("sync:no-key:")
    assert alert["title"] == "Bankabruf steht: Schlüssel fehlt"
    assert "Erfundene Direktbank und Erfundene Sparkasse" in alert["text"] and "geheim" not in str(alert)
    # Unter dem Kontostand stehen die Konten trotzdem.
    assert [i["name"] for i in summary["freshness"]["stale"]] == ["KS-Giro A", "KS-Giro B"]


def test_fetch_that_has_not_run_for_days_is_reported_with_the_last_stand(db, with_key):
    account(db, "KS-Giro", stand=-4, eb_session_id=session(db, last=-4, last_status="Die Bank antwortet nicht."))
    summary = services.build_summary(db)
    alert = next(a for a in services.alerts(db, summary) if a.get("sync"))
    assert alert["title"] == "Erfundene Bank: seit 4 Tagen kein Abruf" and alert["level"] == "warning"
    assert "Der Abruf scheitert" in alert["text"]
    assert date.fromisoformat(day(-4)).strftime("%d.%m.") in alert["text"]


def test_one_failed_night_is_not_yet_a_warning(db, with_key):
    account(db, "KS-Giro", stand=-1, eb_session_id=session(db, last=-1, last_status="Die Bank antwortet nicht."))
    assert not [a for a in services.alerts(db, services.build_summary(db)) if a.get("sync")]


def test_rejected_fints_login_is_reported_at_once(db):
    conn = db.insert("connections", {"name": "Erfundene Volksbank", "blz": "00000000", "login": "erfunden",
                                     "server": "https://example.invalid", "last_sync": stamp(-1), "last_status": "abgelehnt"})
    secrets_store.set_pin(conn, "0000")
    db.set_setting(fints_sync._rejected_key(conn), stamp(0))
    account(db, "KS-Giro", stand=-1, connection_id=conn)
    alert = next(a for a in services.alerts(db, services.build_summary(db)) if a.get("sync"))
    assert alert["title"] == "Erfundene Volksbank wird nicht mehr abgerufen" and alert["level"] == "warning"
    assert "abgelehnt" in alert["text"] and "0000" not in str(alert)


def test_fints_without_stored_pin_reminds_quietly_after_two_weeks(db):
    conn = db.insert("connections", {"name": "Erfundene Volksbank", "blz": "00000000", "login": "erfunden",
                                     "server": "https://example.invalid", "last_sync": stamp(-5), "last_status": "ok"})
    acc = account(db, "KS-Giro", stand=-5, connection_id=conn)
    assert not [a for a in services.alerts(db, services.build_summary(db)) if a.get("sync")]
    assert [i["name"] for i in state(db)["stale"]] == ["KS-Giro"]
    db.update("accounts", "id", acc, {"balance_date": day(-16)})
    alert = next(a for a in services.alerts(db, services.build_summary(db)) if a.get("sync"))
    assert alert["level"] == "info" and alert["title"] == "Erfundene Volksbank: seit 16 Tagen kein Abruf"


def test_overview_and_sensors_carry_the_age_and_the_app_skips_what_its_own_card_shows(client, db, monkeypatch):
    monkeypatch.setattr(openbanking, "is_configured", lambda _db: False)
    account(db, "KS-Giro", stand=-6, eb_session_id=session(db, last=-6))
    account(db, "KS-Karte", "kreditkarte", balance=-4000, stand=-40)
    seen = client.get("/api/overview").json()
    assert seen["freshness"]["oldest"] == day(-40)
    assert [(i["name"], i["days"]) for i in seen["freshness"]["stale"]] == [("KS-Karte", 40), ("KS-Giro", 6)]
    assert any(a.get("sync") for a in seen["alerts"])

    posted = {}
    monkeypatch.setattr(ha, "available", lambda: True)
    monkeypatch.setattr(ha, "_post", lambda path, body: posted.update({path: body}) or True)
    summary = services.build_summary(db)
    ha.push_sensors(summary)
    for sensor in ("kontostand", "frei_verfuegbar"):
        attrs = posted[f"/states/sensor.kassensturz_{sensor}"]["attributes"]
        assert attrs["aeltester_stand"] == day(-40) and attrs["veraltete_konten"] == ["KS-Karte", "KS-Giro"]

    app = mobile_read.serialize_overview(summary, services.alerts(db, summary))
    assert not [a for a in app["alerts"] if "Schlüssel" in a["title"]]
    assert [a for a in app["alerts"] if a["title"].startswith("KS-Karte: Stand vom")]
