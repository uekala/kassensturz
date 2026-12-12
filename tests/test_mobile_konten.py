"""App wie Web, Schritt 4: Konten, Eingangsordner, Spaltenzuordnung, Open Banking – nur erfundene Daten.

Kein Test spricht mit einer Bank: Enable Banking wird überall ersetzt."""
import os
import time

from test_household import pair
from test_mobile_plans import book, home
from test_mobile_write import https_client

from kassensturz import openbanking

CSV = ("Datum;Betrag;Währung;Partner;Notiz\n"
       "01.12.2026;-12,50;EUR;KS-Erfundener Laden;Einkauf\n"
       "02.12.2026;-8,00;EUR;KS-Erfundenes Café;Kaffee\n"
       "03.12.2026;1500,00;EUR;KS-Erfundener Arbeitgeber;Lohn\n").encode()


def test_capabilities_and_account_delete(db, monkeypatch):
    h = home(db, monkeypatch)
    book(db, h["shared"], -1, -500, "KS-Bäcker")
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        mia = pair(client, h["mia"], "Mias Handy")
        caps = set(client.get("/api/v1/me", headers=anna).json()["capabilities"])
        assert {"accounts.delete", "inbox", "import.mapping", "banks.connect"} <= caps
        assert "inbox" not in client.get("/api/v1/me", headers=mia).json()["capabilities"]
        assert client.get("/api/v1/inbox", headers=mia).status_code == 403
        # Bens Konto sieht Anna nicht und kann es darum auch nicht löschen.
        assert client.delete(f"/api/v1/accounts/{h['bens']}", headers=anna).status_code == 404
        out = client.delete(f"/api/v1/accounts/{h['shared']}", headers=anna)
        assert out.status_code == 200 and out.json()["deleted_transactions"] == 1
        assert db.one("SELECT id FROM accounts WHERE id = ?", (h["shared"],)) is None


def test_hidden_accounts_are_shown_again(db, monkeypatch):
    h = home(db, monkeypatch)
    old = db.insert("accounts", {"name": "KS-Altes Konto", "kind": "giro", "archived": 1})
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        assert [a["name"] for a in client.get("/api/v1/accounts/hidden", headers=anna).json()["items"]] == ["KS-Altes Konto"]
        assert client.post(f"/api/v1/accounts/{old}/show", headers=anna).status_code == 200
        assert db.scalar("SELECT archived FROM accounts WHERE id = ?", (old,)) == 0


def test_import_with_column_mapping(db, monkeypatch):
    h = home(db, monkeypatch)
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        ben = pair(client, h["ben"], "Bens Handy")
        res = client.post("/api/v1/import/analyze?filename=export.csv", headers=anna, content=CSV)
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["headers"] == ["Datum", "Betrag", "Währung", "Partner", "Notiz"] and data["count"] == 3
        mapping = {**data["mapping"], "counterparty": 3, "purpose": [4]}
        remapped = client.post("/api/v1/import/remap", headers=anna, json={"token": data["token"], "mapping": mapping})
        assert remapped.status_code == 200, remapped.text
        assert remapped.json()["preview"][0]["counterparty"].startswith("KS-Erfundener")
        assert client.post("/api/v1/import/remap", headers=anna,
                           json={"token": data["token"], "mapping": {"date": "x"}}).status_code == 400
        # Ein anderes Handy kann die Datei nicht übernehmen, und nicht in ein fremdes Konto.
        assert client.post("/api/v1/import/commit", headers=ben,
                           json={"token": data["token"], "mapping": mapping, "account_id": h["shared"]}).status_code == 400
        assert client.post("/api/v1/import/commit", headers=anna,
                           json={"token": data["token"], "mapping": mapping, "account_id": h["bens"]}).status_code == 404
        done = client.post("/api/v1/import/commit", headers=anna,
                           json={"token": data["token"], "mapping": mapping, "account_id": h["shared"]})
        assert done.status_code == 200, done.text
        assert done.json()["added"] == 3
        names = {r["counterparty"] for r in db.query("SELECT counterparty FROM transactions WHERE account_id = ?",
                                                     (h["shared"],))}
        assert "KS-Erfundenes Café" in names
        # Die Zuordnung ist gespeichert: Derselbe Aufbau geht danach auch über den normalen Import.
        assert db.scalar("SELECT COUNT(*) FROM csv_profiles") == 1


def test_inbox_list_import_and_delete(db, monkeypatch, tmp_path):
    h = home(db, monkeypatch)
    folder = tmp_path / "eingang"
    folder.mkdir()
    monkeypatch.setenv("KASSENSTURZ_INBOX", str(folder))
    old = time.time() - 60
    for name in ("umsaetze.csv", "doppelt.csv"):
        (folder / name).write_bytes(CSV)
        os.utime(folder / name, (old, old))
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        scanned = client.post("/api/v1/inbox/scan", headers=anna)
        assert scanned.status_code == 200 and scanned.json()["pending"] == 2
        state = client.get("/api/v1/inbox", headers=anna).json()
        assert "path" not in state
        assert [f["filename"] for f in state["files"]] == ["doppelt.csv", "umsaetze.csv"]
        analyzed = client.post("/api/v1/inbox/analyze", headers=anna, json={"filename": "umsaetze.csv"})
        assert analyzed.status_code == 200, analyzed.text
        token = analyzed.json()["token"]
        done = client.post("/api/v1/import/commit", headers=anna,
                           json={"token": token, "mapping": {**analyzed.json()["mapping"], "counterparty": 3},
                                 "account_id": h["shared"]})
        assert done.status_code == 200, done.text
        assert not (folder / "umsaetze.csv").exists()
        assert client.post("/api/v1/inbox/analyze", headers=anna, json={"filename": "../geheim"}).status_code == 404
        assert client.delete("/api/v1/inbox/doppelt.csv", headers=anna).status_code == 200
        assert not (folder / "doppelt.csv").exists()
        assert client.get("/api/v1/inbox", headers=anna).json()["files"] == []


def test_open_banking_connect_and_disconnect(db, monkeypatch):
    h = home(db, monkeypatch)
    calls = []
    monkeypatch.setattr(openbanking, "call", lambda *a, **k: calls.append(a) or {})
    monkeypatch.setattr(openbanking, "start_auth",
                        lambda db_, name, country, renew, psu: {"url": "https://bank.example/ok", "days": 90})
    monkeypatch.setattr(openbanking, "pending_renewal", lambda text: None)
    monkeypatch.setattr(openbanking, "complete_auth", lambda db_, text, psu: {
        "id": 1, "aspsp": "KS-Erfundene Bank", "valid_until": "2027-03-01", "accounts": [{"id": 9, "name": "KS-Giro"}]})
    eb = db.insert("eb_sessions", {"session_id": "erfunden", "aspsp_name": "KS-Erfundene Bank", "aspsp_country": "DE",
                                   "valid_until": "2030-01-01T00:00:00+00:00", "status": "active"})
    db.update("accounts", "id", h["shared"], {"eb_session_id": eb})
    bens = db.insert("eb_sessions", {"session_id": "erfunden-2", "aspsp_name": "KS-Bens Bank", "aspsp_country": "DE",
                                     "valid_until": "2030-01-01T00:00:00+00:00", "status": "active"})
    db.update("accounts", "id", h["bens"], {"eb_session_id": bens})
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        listed = client.get("/api/v1/banks", headers=anna).json()
        assert [s["name"] for s in listed["sessions"]] == ["KS-Erfundene Bank"]
        assert "session_id" not in listed["sessions"][0]
        started = client.post("/api/v1/banks/connect", headers=anna, json={"aspsp": "KS-Erfundene Bank"})
        assert started.status_code == 200 and started.json()["url"] == "https://bank.example/ok"
        assert client.post("/api/v1/banks/connect", headers=anna, json={}).status_code == 400
        done = client.post("/api/v1/banks/connect/complete", headers=anna, json={"text": "https://x/?code=a&state=b"})
        assert done.status_code == 200 and done.json()["accounts"] == [{"id": 9, "name": "KS-Giro"}]
        assert client.delete(f"/api/v1/banks/{bens}", headers=anna).status_code == 404
        assert client.delete(f"/api/v1/banks/{eb}", headers=anna).status_code == 200
        assert db.one("SELECT id FROM eb_sessions WHERE id = ?", (eb,)) is None
        assert db.scalar("SELECT eb_session_id FROM accounts WHERE id = ?", (h["shared"],)) is None


def test_low_balance_warning_names_the_card_in_installments(db, monkeypatch):
    from datetime import date as _date

    from kassensturz import options, services

    giro = db.insert("accounts", {"name": "KS-Giro", "kind": "giro", "in_forecast": 1})
    card = db.insert("accounts", {"name": "KS-Ratenkarte", "kind": "kreditkarte", "in_forecast": 1})
    book(db, card, -5, -2000, "KS-Shop")
    today = _date.today().isoformat()
    db.update("accounts", "id", giro, {"balance_cents": 50000, "balance_date": today})
    db.update("accounts", "id", card, {"balance_cents": -450000, "balance_date": today})
    summary = services.build_summary(db)
    low = summary["forecast"]["low_point"]["cents"]
    assert services.card_debt_hints(db, summary)
    # Nur wegen der Karte unter der Schwelle: Warnung statt kritisch, mit Erklärung.
    monkeypatch.setattr(options, "load", lambda: {"warn_threshold": (low + 450000) // 100 - 1})
    alert = next(a for a in services.alerts(db, summary) if a["title"] == "Kontostand wird knapp")
    assert alert["level"] == "warning"
    assert "KS-Ratenkarte" in alert["text"] and "ohne sie" in alert["text"]
    # Auch ohne die Karte zu knapp: bleibt kritisch.
    monkeypatch.setattr(options, "load", lambda: {"warn_threshold": (low + 450000) // 100 + 100})
    alert = next(a for a in services.alerts(db, summary) if a["title"] == "Kontostand wird knapp")
    assert alert["level"] == "critical"
