"""Mitteilungen, die die App selbst abholt – nur erfundene Daten."""
from datetime import UTC, datetime, timedelta

import pytest
from test_mobile_write import https_client, paired_headers, reset_mobile_guards

from kassensturz import ha, household, mitteilungen, options, services


@pytest.fixture
def sent(monkeypatch):
    """Was an Home Assistant geht: (Dienst, Text)."""
    out = []
    monkeypatch.setattr(ha, "available", lambda: True)
    monkeypatch.setattr(ha, "_post", lambda path, payload: out.append((path.rsplit("/", 1)[-1], payload["message"])) or True)
    monkeypatch.setattr(ha, "push_sensors", lambda summary: 0)
    monkeypatch.setattr(ha, "state", lambda entity: None)
    monkeypatch.setattr(options, "load", lambda: dict(options.DEFAULTS, notify_service="notify.haushalt", events=False))
    return out


@pytest.fixture
def home(db):
    anna = household.create_person(db, {"name": "Anna"})["id"]
    ben = household.create_person(db, {"name": "Ben"})["id"]
    accounts = {name: db.insert("accounts", {"name": f"KS-{name}", "kind": "giro", "owner_person_id": owner})
                for name, owner in (("gemeinsam", None), ("anna", anna), ("ben", ben))}
    services.new_auto_transactions(db)
    return {"anna": anna, "ben": ben, "accounts": accounts}


def _phone(db, device_id, person_id, **extra):
    now = datetime.now(UTC).isoformat(timespec="seconds")
    db.insert("mobile_devices", {"id": device_id, "name": device_id, "created_at": now, "last_used_at": now,
                                 "person_id": person_id, **extra})
    return mitteilungen.turn_on(db, device_id, person_id)


def _fetched(db, account_id, who, cents=-1234):
    return db.insert("transactions", {"account_id": account_id, "booking_date": datetime.now().date().isoformat(),
                                      "amount_cents": cents, "counterparty": who, "source": services.AUTO_SOURCES[0]})


def _texts(db, person_id, after=0):
    return "\n".join(f"{n['title']}: {n['message']}" for n in mitteilungen.pull(db, person_id, after)["items"])


def test_every_phone_gets_only_what_its_person_sees(db, home, sent):
    anna, ben = _phone(db, "a", home["anna"]), _phone(db, "b", home["ben"])
    for name, account in home["accounts"].items():
        _fetched(db, account, f"KS-{name.upper()} Einkauf")
    services.refresh(db)
    for person, start, own, other in ((home["anna"], anna, "KS-ANNA", "KS-BEN"), (home["ben"], ben, "KS-BEN", "KS-ANNA")):
        text = _texts(db, person, start["after"])
        assert "2 neue Buchungen" in text and "Kassensturz:" not in text
        assert f"{own} Einkauf" in text and "KS-GEMEINSAM Einkauf" in text and f"{other} Einkauf" not in text
    # Home Assistant meldet dasselbe nicht noch einmal
    assert sent == []


def test_without_a_phone_home_assistant_stays_in_charge(db, home, sent):
    _fetched(db, home["accounts"]["gemeinsam"], "KS-EINS")
    services.refresh(db)
    assert [s for s, text in sent if "KS-EINS" in text] == ["haushalt"]
    assert db.scalar("SELECT COUNT(*) FROM phone_notices") == 0

    _phone(db, "a", home["anna"])
    mitteilungen.turn_off(db, "a")
    sent.clear()
    _fetched(db, home["accounts"]["gemeinsam"], "KS-ZWEI")
    services.refresh(db)
    assert [s for s, text in sent if "KS-ZWEI" in text] == ["haushalt"]


def test_a_person_with_an_own_service_keeps_it_until_her_phone_takes_over(db, home, sent):
    household.update_person(db, home["ben"], {"notify_service": "notify.mobile_app_ben"})
    _phone(db, "a", home["anna"])
    _fetched(db, home["accounts"]["gemeinsam"], "KS-EINS")
    services.refresh(db)
    assert [s for s, text in sent if "KS-EINS" in text] == ["mobile_app_ben"]
    _phone(db, "b", home["ben"])
    sent.clear()
    _fetched(db, home["accounts"]["gemeinsam"], "KS-ZWEI")
    services.refresh(db)
    assert sent == []


def test_known_hints_are_not_repeated_and_each_comes_once(db, home, sent, monkeypatch):
    hints = [{"key": "alt", "level": "warning", "title": "Alter Hinweis", "text": "Bekannt"}]
    monkeypatch.setattr(services, "alerts", lambda view, summary: list(hints))
    start = _phone(db, "a", home["anna"])
    services.refresh(db)
    assert mitteilungen.pull(db, home["anna"], start["after"])["items"] == []
    hints += [{"key": "neu", "level": "critical", "title": "Neuer Hinweis", "text": "12,00 €"},
              {"key": "info", "level": "info", "title": "Nur in der App", "text": ""}]
    services.refresh(db)
    services.refresh(db)
    out = mitteilungen.pull(db, home["anna"], start["after"])
    assert [n["title"] for n in out["items"]] == ["Neuer Hinweis"]
    assert mitteilungen.pull(db, home["anna"], out["after"]) == {"items": [], "after": out["after"]}


def test_old_notices_are_neither_shown_nor_kept(db, home, sent, monkeypatch):
    _phone(db, "a", home["anna"])
    mitteilungen._add(db, home["anna"], "k", "Titel", "Text")
    later = datetime.now(UTC) + timedelta(days=mitteilungen.SHOW_DAYS, minutes=1)
    assert mitteilungen.pull(db, home["anna"], 0)["items"]
    assert mitteilungen.pull(db, home["anna"], 0, later)["items"] == []
    old = (datetime.now(UTC) - timedelta(days=mitteilungen.TEXT_DAYS + 1)).isoformat(timespec="seconds")
    db.execute("UPDATE phone_notices SET created = ? WHERE key = 'k'", (old,))
    services.refresh(db)
    assert db.one("SELECT title, message FROM phone_notices WHERE key = 'k'") == {"title": "", "message": ""}


def test_a_failed_fetch_reaches_whoever_sees_the_bank(db, home, sent):
    conn = db.insert("connections", {"name": "KS-Bank", "blz": "1", "login": "x", "server": "x"})
    db.update("accounts", "id", home["accounts"]["anna"], {"connection_id": conn})
    _phone(db, "a", home["anna"])
    _phone(db, "b", home["ben"])
    mitteilungen.sync_failed(db, conn, "sync:1", "Kassensturz: Abruf braucht dich", "KS-Bank: TAN nötig")
    assert "Abruf braucht dich: KS-Bank" in _texts(db, home["anna"])
    assert "KS-Bank" not in _texts(db, home["ben"])


def test_the_key_ends_with_the_login_of_the_device(db, home, sent):
    token = _phone(db, "a", home["anna"])["token"]
    assert mitteilungen.device_for(db, token)["person_id"] == home["anna"]
    assert mitteilungen.device_for(db, "x" * 43) is None
    assert mitteilungen.device_for(db, token, datetime.now(UTC) + timedelta(days=31)) is None
    household.update_person(db, home["anna"], {"is_child": True})
    assert mitteilungen.device_for(db, token) is None
    household.update_person(db, home["anna"], {"is_child": False})
    db.update("mobile_devices", "id", "a", {"revoked_at": datetime.now(UTC).isoformat()})
    assert mitteilungen.device_for(db, token) is None


def test_the_api_hands_out_a_key_that_only_reads_notices(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    with https_client() as client:
        headers = paired_headers(client)
        assert client.put("/api/v1/notices", json={"enabled": "ja"}, headers=headers).status_code == 400
        first = client.put("/api/v1/notices", json={"enabled": True}, headers=headers).json()
        second = client.put("/api/v1/notices", json={"enabled": True}, headers=headers).json()
        assert first["enabled"] and len(second["token"]) == 43

        def new(token, **params):
            return client.get("/api/v1/notices/new", params=params, headers={"Authorization": f"Bearer {token}"})

        # Nur der neueste Schlüssel gilt, und die Anmeldung der App öffnet diesen Weg nicht.
        assert new(first["token"]).status_code == 401
        assert client.get("/api/v1/notices/new", headers=headers).status_code == 401
        assert client.get("/api/v1/notices/new").status_code == 401
        mitteilungen._add(db, None, "k", "Titel", "Text")
        out = new(second["token"], after=second["after"]).json()
        assert [(n["title"], n["message"]) for n in out["items"]] == [("Titel", "Text")]
        assert out["after"] == out["items"][0]["id"]
        assert new(second["token"], after=-1).status_code == 422
        # Der Schlüssel öffnet sonst nichts.
        for path in ("/api/v1/overview", "/api/v1/transactions", "/api/v1/me"):
            assert client.get(path, headers={"Authorization": f"Bearer {second['token']}"}).status_code == 401
        assert client.put("/api/v1/notices", json={"enabled": False}, headers=headers).json() == {"enabled": False}
        assert new(second["token"]).status_code == 401


def test_each_notice_names_its_kind_and_the_page_to_open(db, home, sent, monkeypatch):
    start = _phone(db, "a", home["anna"])
    hints = [{"key": "price:abc:-1599", "contract": "abc", "level": "warning", "title": "Preis", "text": ""},
             {"key": "budget:4:2026-12", "level": "warning", "title": "Budget", "text": ""},
             {"key": "warranty:9:2027-01-01", "level": "warning", "title": "Garantie", "text": ""},
             {"key": "low:ks-test", "level": "critical", "title": "Knapp", "text": ""}]
    monkeypatch.setattr(services, "alerts", lambda view, summary: hints)
    monkeypatch.setattr(services, "month_review_notice",
                        lambda view: {"key": "review:2026-11", "title": "Monat", "message": ""})
    monkeypatch.setattr(services, "week_review_notice",
                        lambda view, summary: {"key": "week:2026-51", "title": "Woche", "message": ""})
    _fetched(db, home["accounts"]["anna"], "KS-EINS")
    services.refresh(db)
    out = {n["title"]: (n["kind"], n["target"]) for n in mitteilungen.pull(db, home["anna"], start["after"])["items"]}
    assert out == {"Preis": ("hints", "contract:abc"), "Budget": ("hints", "planning"), "Garantie": ("hints", "papers"),
                   "Knapp": ("hints", "overview"), "Monat": ("reviews", "analysis:2026-11"),
                   "Woche": ("reviews", "analysis"), "Neue Buchung": ("bookings", "transactions")}
