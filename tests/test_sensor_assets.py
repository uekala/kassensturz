"""Option sensor_assets: nur die Sachwerte an Home Assistant, keine Kontostände. Nur erfundene Daten."""
import pytest

from kassensturz import ha, ledger, options, services


@pytest.fixture()
def gesendet(monkeypatch):
    """Alles, was an Home Assistant ginge, als Liste aus Pfad und Inhalt."""
    out = []
    monkeypatch.setattr(ha, "_token", lambda: "token")
    monkeypatch.setattr(ha, "state", lambda entity: None)
    monkeypatch.setattr(ha, "_post", lambda path, payload: out.append((path, payload)) or True)
    return out


def _optionen(monkeypatch, **werte):
    opts = {**options.DEFAULTS, **werte}
    monkeypatch.setattr(options, "load", lambda: opts)
    return opts


def _bestand(db, fahrzeug=True):
    giro = db.insert("accounts", {"name": "KS-Giro", "kind": "giro", "in_forecast": 1})
    ledger.set_balance_anchor(db, giro, 123_456, "2026-12-01")
    if fahrzeug:
        auto = db.insert("accounts", {"name": "KS-Auto", "kind": "fahrzeug", "in_forecast": 0})
        ledger.set_balance_anchor(db, auto, 1_500_000, "2026-12-01")
        db.insert("accounts", {"name": "KS-Kredit", "kind": "kredit", "in_forecast": 0, "loan_asset_id": auto,
                               "balance_cents": -987_654})


def _pfade(gesendet):
    return [pfad for pfad, _ in gesendet if pfad.startswith("/states/")]


def test_only_assets_are_sent_when_sensors_are_off(db, monkeypatch, gesendet):
    _bestand(db)
    _optionen(monkeypatch, sensors=False, sensor_assets=True)
    services.refresh(notify=False)
    assert _pfade(gesendet) == ["/states/sensor.kassensturz_sachwerte"]
    inhalt = gesendet[0][1]
    assert inhalt["state"] == 15_000
    assert [o["name"] for o in inhalt["attributes"]["objekte"]] == ["KS-Auto"]
    # Vom Kredit geht nur der Name mit, weder der Restbetrag noch der Kontostand des Girokontos.
    assert "9876" not in str(inhalt)
    assert "1234" not in str(inhalt)


def test_nothing_is_sent_by_default_when_sensors_are_off(db, monkeypatch, gesendet):
    _bestand(db)
    _optionen(monkeypatch, sensors=False)
    services.refresh(notify=False)
    assert _pfade(gesendet) == []


def test_without_assets_nothing_is_sent(db, monkeypatch, gesendet):
    _bestand(db, fahrzeug=False)
    _optionen(monkeypatch, sensors=False, sensor_assets=True)
    services.refresh(notify=False)
    assert _pfade(gesendet) == []


def test_all_sensors_stay_unchanged(db, monkeypatch, gesendet):
    _bestand(db)
    _optionen(monkeypatch, sensor_assets=True)
    services.refresh(notify=False)
    pfade = _pfade(gesendet)
    assert "/states/sensor.kassensturz_kontostand" in pfade
    assert pfade.count("/states/sensor.kassensturz_sachwerte") == 1


def test_probe_follows_the_options(db, monkeypatch):
    aus = {"sensors": False}
    nur = {"sensors": False, "sensor_assets": True}
    assert services.sensor_probe(db, {}) == ha.SENSOR_PROBE
    assert services.sensor_probe(db, aus) is None
    assert services.sensor_probe(db, nur) is None  # kein Sachwert: sonst liefe die Nachfrage jede Minute ins Leere
    _bestand(db)
    assert services.sensor_probe(db, nur) == ha.ASSETS_PROBE
    assert services.sensor_probe(db, aus) is None
