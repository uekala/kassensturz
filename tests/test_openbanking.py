import time
from datetime import date, timedelta

import eb_mock
import pytest


@pytest.fixture()
def bank(db, monkeypatch):
    from kassensturz import openbanking

    pem, pub = eb_mock.make_key()
    b = eb_mock.Bank(pub)
    srv = eb_mock.start(b)
    monkeypatch.setattr(openbanking, "API", f"http://127.0.0.1:{srv.server_port}")
    openbanking._token_cache.clear()
    openbanking._aspsp_cache.clear()
    openbanking._pending.clear()
    b.pem = pem
    yield b
    srv.shutdown()


def _wait(job):
    for _ in range(200):
        if job.state not in ("running", "waiting"):
            return job
        time.sleep(0.02)
    raise AssertionError("Abruf hängt")


def test_config_validates_key(client, bank):
    bad = client.put("/api/eb/config", json={"app_id": "nope", "private_key": bank.pem})
    assert bad.status_code == 400 and "UUID" in bad.json()["detail"]
    other_pem, _ = eb_mock.make_key()
    wrong = client.put("/api/eb/config", json={"app_id": eb_mock.APP_ID, "private_key": other_pem})
    assert wrong.status_code == 400 and "App-ID" in wrong.json()["detail"]
    ok = client.put("/api/eb/config", json={"app_id": eb_mock.APP_ID, "private_key": bank.pem})
    assert ok.status_code == 200
    st = client.get("/api/eb").json()
    assert st["configured"] and st["redirect_url"] == "https://enablebanking.com/"


def test_full_flow_connect_sync_renew_expire(client, db, bank, monkeypatch):
    # Als Home-Assistant-App: Ingress reicht die Adresse des Browsers per X-Forwarded-For weiter.
    from kassensturz import main

    monkeypatch.setattr(main, "STANDALONE", False)
    client.put("/api/eb/config", json={"app_id": eb_mock.APP_ID, "private_key": bank.pem})
    # vorhandenes N26-Konto aus einem früheren CSV-Import wird über die IBAN wiedererkannt
    existing = client.post("/api/accounts", json={"name": "N26", "kind": "giro", "iban": eb_mock.IBAN}).json()
    banks = client.get("/api/eb/aspsps?country=DE").json()
    assert [b["name"] for b in banks] == ["N26", "PayPal"]
    auth = client.post("/api/eb/auth", json={"aspsp": "N26", "country": "DE"}, headers={"x-forwarded-for": "192.0.2.7"}).json()
    sent = next(r for r in bank.requests if r[1] == "/auth")
    assert sent[2]["psu_type"] == "personal" and sent[2]["redirect_url"] == "https://enablebanking.com/"
    assert sent[3].get("Psu-Ip-Address") == "192.0.2.7"
    assert auth["days"] == 180

    bad = client.post("/api/eb/complete", json={"text": f"https://enablebanking.com/?state={auth['state']}&error=access_denied"})
    assert bad.status_code == 400 and "nicht erteilt" in bad.json()["detail"]
    auth = client.post("/api/eb/auth", json={"aspsp": "N26", "country": "DE"}).json()
    r = client.post("/api/eb/complete", json={"text": f"https://enablebanking.com/?state={auth['state']}&code=good-1"}).json()
    assert r["accounts"] == [{"id": existing["id"], "name": "N26", "new": False}]
    job = _wait(__import__("kassensturz.fints_sync", fromlist=["JOBS"]).JOBS[r["job"]["id"]])
    assert job.state == "done", job.error
    # 8 REWE + Gehalt + Kartenzahlung; vorgemerkt und USD werden ausgelassen
    assert job.result["added"] == 10
    acc = next(a for a in client.get("/api/accounts").json() if a["id"] == existing["id"])
    assert acc["balance_now"] == 123456 and acc["balance_date"] == date.today().isoformat()
    card = client.get("/api/transactions?q=Starbucks").json()["items"][0]
    assert card["counterparty"] == "Starbucks Berlin" and card["purpose"] == "Kartenzahlung" and card["amount_cents"] == -480

    # zweiter Abruf: nur 30 Tage zurück, keine Duplikate
    job2 = _wait(__import__("kassensturz.openbanking", fromlist=["start_sync"]).start_sync(r["id"]))
    assert job2.state == "done" and job2.result["added"] == 0
    last = [q for q in bank.requests if q[1] == "/accounts/acc-1/transactions"][-1]
    assert (date.today() - date.fromisoformat(last[2]["date_from"])).days <= 30

    # Freigabe abgelaufen
    bank.expired = True
    job3 = _wait(__import__("kassensturz.openbanking", fromlist=["start_sync"]).start_sync(r["id"]))
    assert job3.state == "error" and "abgelaufen" in job3.error
    assert "Code EXPIRED_SESSION, obwohl die Freigabe bis" in job3.error
    sess = client.get("/api/eb").json()["sessions"][0]
    assert sess["status"] == "expired"
    assert any(a["title"].startswith("Freigabe für N26 abgelaufen") for a in client.get("/api/overview").json()["alerts"])

    # Erneuern: gleiche Verbindung, neue Sitzung, Konten bleiben verknüpft. Die alte Sitzung wird nicht gelöscht,
    # weil das bei manchen Banken auch die neue Einwilligung beendet.
    auth = client.post("/api/eb/auth", json={"aspsp": "N26", "country": "DE", "renew_id": r["id"]}).json()
    r2 = client.post("/api/eb/complete", json={"text": f"code=good-2&state={auth['state']}"}).json()
    assert r2["id"] == r["id"] and r2["accounts"][0]["id"] == existing["id"]
    assert not [q for q in bank.requests if q[0] == "DELETE"]
    _wait(__import__("kassensturz.fints_sync", fromlist=["JOBS"]).JOBS[r2["job"]["id"]])
    assert client.get("/api/eb").json()["sessions"][0]["status"] == "active"
    assert db.scalar("SELECT COUNT(*) FROM transactions") == 10


def test_history_fallback_and_new_account(client, bank):
    client.put("/api/eb/config", json={"app_id": eb_mock.APP_ID, "private_key": bank.pem})
    auth = client.post("/api/eb/auth", json={"aspsp": "N26", "country": "DE"}).json()
    bank.always_limit = True  # Bank liefert nie mehr als 90 Tage
    r = client.post("/api/eb/complete", json={"text": f"https://enablebanking.com/?code=good-3&state={auth['state']}"}).json()
    assert r["accounts"][0]["new"] is True and r["accounts"][0]["name"] == "N26 Hauptkonto"
    from kassensturz.fints_sync import JOBS
    job = _wait(JOBS[r["job"]["id"]])
    assert job.state == "done", job.error
    assert job.result["added"] == 7  # nur die letzten 89 Tage
    acc = client.get("/api/accounts").json()[0]
    assert acc["settlement_pattern"] == "n26"


def test_delete_session_keeps_bookings(client, db, bank):
    client.put("/api/eb/config", json={"app_id": eb_mock.APP_ID, "private_key": bank.pem})
    auth = client.post("/api/eb/auth", json={"aspsp": "N26", "country": "DE"}).json()
    r = client.post("/api/eb/complete", json={"text": f"https://enablebanking.com/?code=good-4&state={auth['state']}"}).json()
    from kassensturz.fints_sync import JOBS
    _wait(JOBS[r["job"]["id"]])
    client.delete(f"/api/eb/sessions/{r['id']}")
    assert client.get("/api/eb").json()["sessions"] == []
    assert db.scalar("SELECT COUNT(*) FROM transactions") > 0
    assert db.scalar("SELECT eb_uid FROM accounts") is None


def test_open_banking_callback_requires_exact_state(db, monkeypatch):
    from kassensturz import openbanking

    state = "expected-state"
    openbanking._pending[state] = {
        "aspsp": "N26", "country": "DE", "renew": None, "created": time.time(), "days": 180,
    }
    calls = []
    monkeypatch.setattr(openbanking, "call", lambda *args, **kwargs: calls.append((args, kwargs)))

    with pytest.raises(openbanking.EBError, match="state"):
        openbanking.complete_auth(db, "https://enablebanking.com/?code=unexpected-code")

    with pytest.raises(openbanking.EBError, match="offenen Vorgang"):
        openbanking.complete_auth(db, "https://enablebanking.com/?code=unexpected-code&state=attacker-state")

    assert calls == []
    assert state in openbanking._pending



@pytest.mark.parametrize("renew", [False, True])
def test_consent_without_accounts_is_not_saved(db, monkeypatch, renew):
    from kassensturz import openbanking

    old_id = None
    if renew:
        old_id = db.insert("eb_sessions", {"session_id": "ks-test-alt", "aspsp_name": "KS-TESTBANK", "aspsp_country": "DE",
                                           "valid_until": "2099-01-01T00:00:00+00:00", "status": "active", "created": "2026-01-01"})
    state = f"ks-test-state-{renew}"
    openbanking._pending[state] = {"aspsp": "KS-TESTBANK", "country": "DE", "renew": old_id, "created": time.time(), "days": 180}
    calls = []

    def fake(method, path, **kwargs):
        calls.append((method, path))
        return {"session_id": "ks-test-neu", "accounts": [], "aspsp": {"name": "KS-TESTBANK"}} if method == "POST" else {}
    monkeypatch.setattr(openbanking, "call", fake)

    with pytest.raises(openbanking.EBError, match="keine Konten freigegeben"):
        openbanking.complete_auth(db, f"https://enablebanking.com/?code=ks-test-code&state={state}")
    # Beim Erneuern nicht löschen: Das könnte bei der Bank auch die bestehende Freigabe beenden.
    assert (("DELETE", "/sessions/ks-test-neu") in calls) is not renew
    rows = db.query("SELECT session_id FROM eb_sessions")
    assert rows == ([{"session_id": "ks-test-alt"}] if renew else [])


@pytest.mark.parametrize(("status", "data", "expected"), [
    (503, {"code": 503, "error": "ASPSP_TIMEOUT", "message": "ASPSP timeout"}, "Die Bank hat über Enable Banking gerade nicht geantwortet (Code ASPSP_TIMEOUT)"),
    (422, {"code": 422, "error": "ASPSP_ERROR", "message": "ASPSP error"}, "kurze Störung bei der Bank"),
    (502, None, "Enable Banking hat gerade nicht geantwortet (Code 502)"),
    (422, {"code": 422, "error": "ASPSP_PSU_ACTION_REQUIRED", "message": "PSU action required"}, "Aktion von dir"),
    (422, {"code": 422, "error": "ASPSP_ACCOUNT_NOT_ACCESSIBLE", "message": "Account not accessible"}, "Konto dabei mit aus"),
    (422, {"code": 422, "error": "ASPSP_RATE_LIMIT_EXCEEDED", "message": "Rate limit"}, "nur wenige Abrufe pro Tag"),
    (429, {}, "nur wenige Abrufe pro Tag"),
    # Unverändert: abgelaufene Freigabe, falsche Anmeldung und alles Unbekannte
    (422, {"code": 422, "error": "EXPIRED_SESSION", "message": "Session is expired"}, "abgelaufen oder wurde widerrufen"),
    (401, {"code": 401, "error": "EXPIRED_SESSION", "message": "Session is expired"}, "abgelaufen oder wurde widerrufen"),
    (401, {"code": 401, "message": "Invalid JWT"}, "Prüfe App-ID und Schlüssel"),
    (422, {"code": 422, "error": "WRONG_REQUEST_PARAMETERS", "message": "Erfundene Meldung"},
     "Enable Banking meldet einen Fehler (422): Erfundene Meldung"),
])
def test_bank_errors_are_explained_in_plain_words(status, data, expected):
    from kassensturz import openbanking

    err = openbanking._explain(status, data, "Erfundener Text")
    assert expected in str(err)
    assert err.status == status
    assert err.rate_limited == ("wenige Abrufe" in expected)


def test_rate_limit_by_error_code_stops_without_another_request(client, bank):
    from kassensturz import fints_sync, openbanking

    client.put("/api/eb/config", json={"app_id": eb_mock.APP_ID, "private_key": bank.pem})
    auth = client.post("/api/eb/auth", json={"aspsp": "N26", "country": "DE"}).json()
    # Manche Banken melden das Tageslimit nicht mit 429, sondern mit 422 und eigenem Code.
    bank.failures = {"transactions": (422, "ASPSP_RATE_LIMIT_EXCEEDED")}
    r = client.post("/api/eb/complete", json={"text": f"https://enablebanking.com/?code=good-5&state={auth['state']}"}).json()
    job = _wait(fints_sync.JOBS[r["job"]["id"]])
    assert job.state == "error" and job.error == openbanking.RATE_LIMIT_TEXT
    # Vorher fragte Kassensturz gleich noch einmal mit 89 Tagen nach; jetzt bleibt es bei einer Anfrage.
    assert len([q for q in bank.requests if q[1] == "/accounts/acc-1/transactions"]) == 1
    assert not [q for q in bank.requests if q[1] == "/accounts/acc-1/balances"]


def test_unreachable_enable_banking_has_a_short_message(db, monkeypatch):
    import requests

    from kassensturz import openbanking

    pem, _ = eb_mock.make_key()
    openbanking._token_cache.clear()

    def refuse(*args, **kwargs):
        raise requests.ConnectionError("HTTPSConnectionPool(host='api.example.invalid', port=443): Max retries exceeded")
    monkeypatch.setattr(openbanking.requests, "request", refuse)
    with pytest.raises(openbanking.EBError) as refused:
        openbanking.call("GET", "/application", db=db, app_id=eb_mock.APP_ID, pem=pem)
    assert str(refused.value).startswith("Enable Banking ist nicht erreichbar (ConnectionError).")
    assert "HTTPSConnectionPool" not in str(refused.value)

    def slow(*args, **kwargs):
        raise requests.ReadTimeout("Read timed out. (read timeout=40)")
    monkeypatch.setattr(openbanking.requests, "request", slow)
    with pytest.raises(openbanking.EBError, match="nicht rechtzeitig geantwortet"):
        openbanking.call("GET", "/application", db=db, app_id=eb_mock.APP_ID, pem=pem)


@pytest.mark.parametrize("account,expected", [
    ({"cash_account_type": "CACC", "product": "C24 Smartkonto"}, "giro"),
    ({"cash_account_type": "CACC", "product": "Tagesgeld-Pocket"}, "tagesgeld"),
    ({"cash_account_type": "CACC", "name": "Sparkonto"}, "tagesgeld"),
    ({"cash_account_type": "SVGS", "product": "Pocket"}, "tagesgeld"),
    ({"cash_account_type": "CACC", "product": "Pocket"}, "giro"),
])
def test_savings_reported_as_current_account_by_product_name(account, expected):
    from kassensturz import openbanking

    assert openbanking._kind_for(account, "C24 Bank")[0] == expected


# --- Dispo-Rahmen von der Bank ---------------------------------------------------------------

@pytest.mark.parametrize("details,expected", [
    ({"credit_limit": {"currency": "EUR", "amount": "1000.00"}}, 100_000),
    ({"credit_limit": {"currency": "eur", "amount": "-500.5"}}, 50_050),
    ({"credit_limit": {"currency": "EUR", "amount": "0"}}, 0),
    ({"credit_limit": {"currency": "USD", "amount": "1000.00"}}, None),
    ({"credit_limit": {"amount": "1000.00"}}, None),
    ({"credit_limit": {"currency": "EUR", "amount": "unbekannt"}}, None),
    ({"credit_limit": {"currency": "EUR"}}, None),
    ({"credit_limit": "1000"}, None),
    ({"credit_limit": None}, None),
    ({}, None),
    ([], None),
    (None, None),
])
def test_credit_limit_only_in_euro_and_without_sign(details, expected):
    from kassensturz import openbanking

    assert openbanking.credit_limit_cents(details) == expected


def _connect(client, bank, code):
    """Verbindet das Konto, wartet den ersten Abruf ab und gibt (Verbindung, Konto) zurück."""
    from kassensturz import fints_sync

    client.put("/api/eb/config", json={"app_id": eb_mock.APP_ID, "private_key": bank.pem})
    auth = client.post("/api/eb/auth", json={"aspsp": "N26", "country": "DE"}).json()
    r = client.post("/api/eb/complete",
                    json={"text": f"https://enablebanking.com/?code={code}&state={auth['state']}"}).json()
    job = _wait(fints_sync.JOBS[r["job"]["id"]])
    assert job.state == "done", job.error
    return r["id"], r["accounts"][0]["id"]


def _sync_again(eb_id):
    from kassensturz import openbanking

    return _wait(openbanking.start_sync(eb_id))


def _details_calls(bank):
    return len([q for q in bank.requests if q[1] == "/accounts/acc-1/details"])


def _limit_row(db, aid):
    row = db.one("SELECT overdraft_cents, overdraft_source, overdraft_checked FROM accounts WHERE id = ?", (aid,))
    return row["overdraft_cents"], row["overdraft_source"], row["overdraft_checked"]


@pytest.mark.parametrize("known", [True, False])
def test_credit_limit_is_taken_over_when_linking(client, db, bank, known):
    """Schon die Antwort auf die Freigabe kann den Rahmen enthalten, bei neuen und bei bekannten Konten."""
    from kassensturz import openbanking

    if known:
        client.post("/api/accounts", json={"name": "N26", "kind": "giro", "iban": eb_mock.IBAN})
    eb_id = db.insert("eb_sessions", {"aspsp_name": "N26", "aspsp_country": "DE", "status": "active"})
    account = {"uid": "acc-1", "account_id": {"iban": eb_mock.IBAN}, "name": "Hauptkonto", "currency": "EUR",
               "cash_account_type": "CACC", "identification_hash": "hash-1",
               "credit_limit": {"currency": "EUR", "amount": "1500.00"}}
    out = openbanking.link_accounts(db, eb_id, "N26", [account])
    assert out[0]["new"] is not known
    assert _limit_row(db, out[0]["id"]) == (150_000, "bank", None)
    # Erneute Freigabe ohne die Angabe lässt den Rahmen stehen.
    openbanking.link_accounts(db, eb_id, "N26", [{**account, "credit_limit": None}])
    assert _limit_row(db, out[0]["id"])[:2] == (150_000, "bank")


def test_sync_asks_for_the_credit_limit_every_seven_days(client, db, bank):
    today = date.today()
    eb_id, aid = _connect(client, bank, "good-limit-1")
    # Die Bank nennt keinen Rahmen: gefragt ist gefragt, eingetragen wird nichts.
    assert _details_calls(bank) == 1
    assert _limit_row(db, aid) == (None, None, today.isoformat())

    bank.credit_limit = {"currency": "EUR", "amount": "1000.00"}
    assert _sync_again(eb_id).state == "done"
    db.update("accounts", "id", aid, {"overdraft_checked": (today - timedelta(days=6)).isoformat()})
    assert _sync_again(eb_id).state == "done"
    assert _details_calls(bank) == 1 and _limit_row(db, aid)[0] is None

    db.update("accounts", "id", aid, {"overdraft_checked": (today - timedelta(days=7)).isoformat()})
    assert _sync_again(eb_id).state == "done"
    assert _details_calls(bank) == 2
    assert _limit_row(db, aid) == (100_000, "bank", today.isoformat())

    # Ein unlesbares Datum sperrt nicht, und die Bank darf ihren eigenen Wert ändern.
    bank.credit_limit = {"currency": "EUR", "amount": "2500.00"}
    db.update("accounts", "id", aid, {"overdraft_checked": "kaputt"})
    assert _sync_again(eb_id).state == "done"
    assert _limit_row(db, aid) == (250_000, "bank", today.isoformat())
    acc = next(a for a in client.get("/api/accounts").json() if a["id"] == aid)
    assert acc["dispo"]["limit_cents"] == 250_000 and acc["dispo"]["limit_source"] == "bank"


def test_sync_never_asks_when_the_limit_was_entered_by_hand(client, db, bank):
    eb_id, aid = _connect(client, bank, "good-limit-2")
    assert client.patch(f"/api/accounts/{aid}", json={"overdraft_cents": 30_000}).status_code == 200
    db.update("accounts", "id", aid, {"overdraft_checked": None})
    bank.credit_limit = {"currency": "EUR", "amount": "1000.00"}
    before = _details_calls(bank)
    assert _sync_again(eb_id).state == "done"
    assert _details_calls(bank) == before and _limit_row(db, aid) == (30_000, "hand", None)

    # Geleert: Der nächste Abruf füllt wieder.
    assert client.patch(f"/api/accounts/{aid}", json={"overdraft_cents": None}).status_code == 200
    assert _sync_again(eb_id).state == "done"
    assert _limit_row(db, aid) == (100_000, "bank", date.today().isoformat())


def test_sync_does_not_ask_for_savings_accounts(client, db, bank):
    eb_id, aid = _connect(client, bank, "good-limit-3")
    db.update("accounts", "id", aid, {"kind": "tagesgeld", "overdraft_checked": None})
    before = _details_calls(bank)
    assert _sync_again(eb_id).state == "done"
    assert _details_calls(bank) == before and _limit_row(db, aid) == (None, None, None)


@pytest.mark.parametrize("failure", [(500, "ASPSP_ERROR"), (404, "NOT_FOUND"), (429, "ASPSP_RATE_LIMIT_EXCEEDED")])
def test_failed_details_do_not_stop_the_sync(client, db, bank, failure):
    bank.failures = {"details": failure}
    eb_id, aid = _connect(client, bank, "good-limit-4")
    # Umsätze und Kontostand sind trotzdem da.
    assert db.scalar("SELECT COUNT(*) FROM transactions WHERE account_id = ?", (aid,)) == 10
    acc = next(a for a in client.get("/api/accounts").json() if a["id"] == aid)
    assert acc["balance_now"] == 123456
    assert _limit_row(db, aid) == (None, None, date.today().isoformat())
    # Auch nach einem Fehler gilt der Abstand, sonst fragt jeder Abruf erneut.
    asked = _details_calls(bank)
    assert _sync_again(eb_id).state == "done"
    assert _details_calls(bank) == asked
    # Ein schon bekannter Rahmen bleibt bei einem Fehler stehen.
    db.update("accounts", "id", aid, {"overdraft_cents": 80_000, "overdraft_source": "bank", "overdraft_checked": None})
    assert _sync_again(eb_id).state == "done"
    assert _details_calls(bank) > asked and _limit_row(db, aid)[:2] == (80_000, "bank")


def test_expired_consent_at_the_details_ends_the_session(client, db, bank):
    eb_id, aid = _connect(client, bank, "good-limit-5")
    db.update("accounts", "id", aid, {"overdraft_checked": None})
    bank.failures = {"details": (422, "EXPIRED_SESSION")}
    job = _sync_again(eb_id)
    assert job.state == "error" and "abgelaufen" in job.error
    assert db.scalar("SELECT status FROM eb_sessions WHERE id = ?", (eb_id,)) == "expired"
