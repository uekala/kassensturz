"""Kontoauszug-Datei vom Handy – nur erfundene Daten."""
import json

from test_advanzia_pdf import LINES, statement
from test_mobile_write import https_client, paired_headers, reset_mobile_guards

from kassensturz import household, importers

RAW = {"Content-Type": "application/octet-stream"}
PLAIN_CSV = (b"Datum;Verwendungszweck;Betrag;Erfundene Spalte\n"
             b"01.11.2026;Erfundener Laden;-12,00;a\n"
             b"02.11.2026;Erfundene Gutschrift;5,00;b\n")


def _post(client, headers, data, query="filename=rechnung.pdf"):
    return client.post(f"/api/v1/import?{query}", content=data, headers={**headers, **RAW})


def test_statement_lands_on_the_matching_account(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    card = db.insert("accounts", {"name": "Advanzia", "kind": "kreditkarte"})
    with https_client() as client:
        headers = paired_headers(client)
        assert "import" in client.get("/api/v1/me", headers=headers).json()["capabilities"]
        r = _post(client, headers, statement(LINES))
        assert r.status_code == 200, r.text
        body = r.json()
        assert (body["status"], body["added"], body["skipped"], body["sum_matches"]) == ("imported", 3, 0, True)
        assert body["account"] == {"id": card, "name": "Advanzia"}
        assert (body["first"], body["last"], body["count"]) == ("2026-10-16", "2026-11-05", 3)
        assert db.scalar("SELECT COUNT(*) FROM transactions WHERE account_id = ?", (card,)) == 3
        # Dieselbe Datei noch einmal bringt nichts Neues.
        again = _post(client, headers, statement(LINES)).json()
        assert (again["added"], again["skipped"]) == (0, 3)
        entry = db.one("SELECT text, account_id FROM audit_log ORDER BY id DESC LIMIT 1 OFFSET 1")
        assert "vom Handy importiert: 3 neue Buchungen" in entry["text"] and entry["account_id"] == card


def test_without_a_matching_account_the_app_is_asked_to_choose(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    one = db.insert("accounts", {"name": "Erste Karte", "kind": "kreditkarte"})
    with https_client() as client:
        headers = paired_headers(client)
        body = _post(client, headers, statement(LINES)).json()
        assert body["status"] == "choose_account" and body["count"] == 3 and "added" not in body
        assert db.scalar("SELECT COUNT(*) FROM transactions") == 0
        done = _post(client, headers, statement(LINES), f"filename=rechnung.pdf&account_id={one}").json()
        assert (done["status"], done["added"], done["account"]["id"]) == ("imported", 3, one)
        for bad in ("999999", "abc", "-1"):
            assert _post(client, headers, statement(LINES), f"account_id={bad}").status_code == 404, bad


def test_unknown_files_are_refused_with_a_reason(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    db.insert("accounts", {"name": "Testgiro", "kind": "giro"})
    with https_client() as client:
        headers = paired_headers(client)
        unknown = _post(client, headers, PLAIN_CSV, "filename=umsatz.csv")
        assert unknown.status_code == 400 and "Weboberfläche" in unknown.json()["error"]["message"]
        assert _post(client, headers, b"<html>Anmeldung</html>").status_code == 400
        assert _post(client, headers, b"").status_code == 400
        other_pdf = _post(client, headers, statement(LINES, marker="Erfundene Sparkasse Kontoauszug"))
        assert other_pdf.status_code == 400 and "Advanzia" in other_pdf.json()["error"]["message"]
        monkeypatch.setattr(importers, "MAX_IMPORT_BYTES", 16)
        assert _post(client, headers, statement(LINES)).status_code == 413
        assert client.post("/api/v1/import", content=b"x", headers=RAW).status_code == 401
        assert db.scalar("SELECT COUNT(*) FROM transactions") == 0


def test_a_format_mapped_once_in_the_web_works_from_the_phone(db, monkeypatch, client):
    reset_mobile_guards(monkeypatch)
    giro = db.insert("accounts", {"name": "Testgiro", "kind": "giro"})
    res = importers.analyze(PLAIN_CSV, "umsatz.csv")
    db.execute("INSERT INTO csv_profiles(signature, mapping, account_id, updated) VALUES(?, ?, ?, '2026-11-01')",
               (res["signature"], json.dumps(res["mapping"]), giro))
    with https_client() as phone:
        headers = paired_headers(phone)
        body = _post(phone, headers, PLAIN_CSV, "filename=umsatz.csv").json()
        assert (body["status"], body["added"], body["account"]["id"]) == ("imported", 2, giro), body


def test_private_accounts_and_children_are_protected(db, monkeypatch):
    reset_mobile_guards(monkeypatch)
    anna = household.create_person(db, {"name": "Anna"})["id"]
    ben = household.create_person(db, {"name": "Ben"})["id"]
    card = db.insert("accounts", {"name": "Advanzia", "kind": "kreditkarte", "owner_person_id": ben})
    with https_client() as client:
        secret = client.post("/api/mobile/pairings", json={"person_id": anna}).json()["pairing_secret"]
        token = client.post("/api/v1/pair", json={"pairing_secret": secret, "device_name": "Anna"}).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        # Annas Handy sieht Bens Karte nicht: weder von selbst noch mit genannter Nummer.
        assert _post(client, headers, statement(LINES)).json()["status"] == "choose_account"
        assert _post(client, headers, statement(LINES), f"account_id={card}").status_code == 404
        assert db.scalar("SELECT COUNT(*) FROM transactions") == 0
