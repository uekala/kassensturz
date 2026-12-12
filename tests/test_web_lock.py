"""PIN-Sperre der Weboberfläche."""
import pytest

from kassensturz import main, options, web_lock


@pytest.fixture(autouse=True)
def fresh_lock(monkeypatch):
    monkeypatch.setattr(web_lock, "_sessions", {})
    monkeypatch.setattr(web_lock, "_failures", [])


def set_pin(client, pin="2468", **extra):
    got = client.put("/api/lock", json={"pin": pin, **extra})
    assert got.status_code == 200, got.text
    return got.json()


def test_without_pin_everything_stays_open(client):
    assert client.get("/api/state").status_code == 200
    state = client.get("/api/lock").json()
    assert state["enabled"] is False and state["unlocked"] is True and state["idle_minutes"] == 5


def test_pin_is_stored_hashed_and_locks_the_data(client, db):
    body = set_pin(client)
    assert body["enabled"] and body["unlocked"] and body["token"]
    stored = db.get_setting(web_lock.PIN_KEY)
    # Nur Hash, Salz und scrypt-Parameter, kein Feld darf die PIN im Klartext tragen. Hash und Salz sind
    # zufälliges Hex und können „2468“ zufällig enthalten, deshalb wird nicht im ganzen Text gesucht.
    assert set(stored) == {"hash", "salt", "algo", "n", "r", "p"}
    assert "2468" not in stored.values() and stored["algo"] == "scrypt" and len(stored["salt"]) == 32
    # Der Browser, der die PIN gesetzt hat, bleibt entsperrt (Cookie).
    assert client.get("/api/state").status_code == 200
    client.cookies.clear()
    locked = client.get("/api/state")
    assert locked.status_code == 423 and locked.json()["locked"] is True
    assert client.get("/api/export.csv").status_code == 423
    assert client.get("/api/mobile/devices").status_code == 423
    # Was keine Daten trägt, bleibt erreichbar.
    assert client.get("/").status_code == 200
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/healthz").status_code == 200
    assert client.get("/api/lock").json() == {**client.get("/api/lock").json(), "enabled": True, "unlocked": False}


def test_unlock_with_cookie_or_header(client):
    set_pin(client)
    client.cookies.clear()
    assert client.post("/api/lock/unlock", json={"pin": "1111"}).status_code == 403
    ok = client.post("/api/lock/unlock", json={"pin": "2468"})
    assert ok.status_code == 200 and ok.json()["unlocked"] is True
    cookie = ok.headers["set-cookie"]
    assert "httponly" in cookie.lower() and "samesite=strict" in cookie.lower() and "Path=/" in cookie
    assert client.get("/api/state").status_code == 200
    token = ok.json()["token"]
    client.cookies.clear()
    assert client.get("/api/state", headers={"X-Kassensturz-Unlock": token}).status_code == 200
    assert client.get("/api/state", headers={"X-Kassensturz-Unlock": "falsch"}).status_code == 423


def test_cookie_is_scoped_to_the_ingress_path(client):
    set_pin(client)
    client.cookies.clear()
    ok = client.post("/api/lock/unlock", json={"pin": "2468"},
                     headers={"X-Ingress-Path": "/api/hassio_ingress/abc123"})
    assert "Path=/api/hassio_ingress/abc123/" in ok.headers["set-cookie"]


def test_lock_now_ends_the_session(client):
    token = set_pin(client)["token"]
    assert client.post("/api/lock/lock").status_code == 200
    client.cookies.clear()
    assert client.get("/api/state", headers={"X-Kassensturz-Unlock": token}).status_code == 423


def test_idle_session_expires(client, monkeypatch):
    token = set_pin(client, idle_minutes=1)["token"]
    assert client.get("/api/lock").json()["idle_minutes"] == 1
    web_lock._sessions[token] -= 61
    client.cookies.clear()
    assert client.get("/api/state", headers={"X-Kassensturz-Unlock": token}).status_code == 423
    assert token not in web_lock._sessions


def test_five_wrong_pins_block_for_a_while(client):
    set_pin(client)
    client.cookies.clear()
    for _ in range(5):
        assert client.post("/api/lock/unlock", json={"pin": "0000"}).status_code == 403
    blocked = client.post("/api/lock/unlock", json={"pin": "2468"})
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) > 0


def test_change_and_remove_need_the_current_pin(client):
    set_pin(client)
    assert client.put("/api/lock", json={"pin": "1357", "current_pin": "0000"}).status_code == 403
    assert client.put("/api/lock", json={"pin": None}).status_code == 403
    changed = client.put("/api/lock", json={"pin": "1357", "current_pin": "2468"})
    assert changed.status_code == 200
    assert client.put("/api/lock", json={"pin": None, "current_pin": "1357"}).json()["enabled"] is False
    client.cookies.clear()
    assert client.get("/api/state").status_code == 200


def test_changing_settings_needs_an_unlocked_session(client):
    set_pin(client)
    client.cookies.clear()
    assert client.put("/api/lock", json={"idle_minutes": 60}).status_code == 423
    assert client.put("/api/lock", json={"pin": None, "current_pin": "2468"}).status_code == 423


def test_pin_format_and_idle_choices(client):
    assert client.put("/api/lock", json={"pin": "12"}).status_code == 400
    assert client.put("/api/lock", json={"pin": "abcd"}).status_code == 400
    assert client.put("/api/lock", json={"idle_minutes": 7}).status_code == 400


def test_reset_option_removes_the_pin_and_blocks_a_new_one(client, db, monkeypatch):
    set_pin(client)
    monkeypatch.setattr(options, "load", lambda: {**options.DEFAULTS, "web_pin_reset": True})
    assert web_lock.reset(db) is True
    client.cookies.clear()
    assert client.get("/api/state").status_code == 200
    refused = client.put("/api/lock", json={"pin": "2468"})
    assert refused.status_code == 409 and "zurücksetzen" in refused.json()["detail"]


def test_mobile_api_is_not_covered(client):
    set_pin(client)
    client.cookies.clear()
    # Die Handy-API hat eigene Geräte-Tokens; die PIN-Sperre antwortet dort nicht mit 423.
    assert client.get("/api/v1/health").status_code != 423
    assert web_lock.needs_unlock("/api/v1/overview") is False
    assert web_lock.needs_unlock("/api/state") is True
    assert web_lock.needs_unlock("/api/lock/unlock") is False


def test_unlock_is_not_in_the_audit_log(client, db):
    set_pin(client)
    client.post("/api/lock/unlock", json={"pin": "2468"})
    texts = [row["text"] for row in db.query("SELECT text FROM audit_log")]
    assert any("PIN" in text for text in texts)
    assert not any("unlock" in text.lower() or "Sonstige" in text for text in texts)


def test_main_reads_the_token_from_header_first():
    from types import SimpleNamespace

    fake = SimpleNamespace(headers={"x-kassensturz-unlock": "a"}, cookies={web_lock.COOKIE: "b"})
    assert main.unlock_token(fake) == "a"
    assert main.unlock_token(SimpleNamespace(headers={}, cookies={web_lock.COOKIE: "b"})) == "b"
