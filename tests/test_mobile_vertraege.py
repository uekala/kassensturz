"""App wie Web, Schritt 3: Vertragsdaten, Kündigungsvorgänge und Anbieterrecherche – nur erfundene Daten."""
from urllib.parse import quote

from kassensturz.db import now_iso
from test_household import pair
from test_mobile_plans import home
from test_mobile_write import https_client

from kassensturz import provider_research


def contract(db, key, account_id, name="KS-Streaming", status="confirmed"):
    db.insert("contracts", {
        "key": key, "name": name, "counterparty": name, "kind": "expense", "interval": "monatlich",
        "amount_cents": -1299, "next_due": "2030-01-01", "account_id": account_id, "status": status,
        "active": 1, "manual": 0, "count": 3, "updated": now_iso(),
    })
    return quote(key, safe="")


def test_offered_to_adults_and_scoped_to_visible_contracts(db, monkeypatch):
    h = home(db, monkeypatch)
    ours = contract(db, "ks:streaming", h["shared"])
    bens = contract(db, "ks:bens-abo", h["bens"], name="KS-Bens Abo")
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        mia = pair(client, h["mia"], "Mias Handy")
        assert "contracts.manage" in client.get("/api/v1/me", headers=anna).json()["capabilities"]
        assert "contracts.manage" not in client.get("/api/v1/me", headers=mia).json()["capabilities"]
        assert client.get(f"/api/v1/contracts/{ours}/details", headers=mia).status_code == 403
        assert client.get(f"/api/v1/contracts/{bens}/details", headers=anna).status_code == 404
        assert client.post(f"/api/v1/contracts/{bens}/cancellations", headers=anna, json={}).status_code == 404
        details = client.get(f"/api/v1/contracts/{ours}/details", headers=anna)
        assert details.status_code == 200, details.text
        assert details.json()["events"] == [] and details.json()["customer_no"] is None


def test_details_are_edited_like_in_the_web(db, monkeypatch):
    h = home(db, monkeypatch)
    key = contract(db, "ks:versicherung", h["shared"], name="KS-Versicherung")
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        out = client.put(f"/api/v1/contracts/{key}/details", headers=anna, json={
            "customer_no": "KS-4711", "notice_months": 3, "contract_end": "2030-06-30",
            "provider_email": "kuendigung@example.org", "provider_address": "KS-Straße 1\n12345 Musterstadt",
            "notes": "erfunden",
        })
        assert out.status_code == 200, out.text
        row = db.one("SELECT * FROM contracts WHERE key = 'ks:versicherung'")
        assert (row["customer_no"], row["notice_months"], row["contract_end"]) == ("KS-4711", 3, "2030-06-30")
        assert row["provider_email"] == "kuendigung@example.org"
        for bad in ({"status": "cancelled"}, {"notice_months": -1}, {"contract_end": "morgen"},
                    {"provider_email": "keine adresse"}, {"name": ""}):
            assert client.put(f"/api/v1/contracts/{key}/details", headers=anna, json=bad).status_code == 400, bad
        cleared = client.put(f"/api/v1/contracts/{key}/details", headers=anna, json={"customer_no": None})
        assert cleared.json()["customer_no"] is None


def test_cancellation_steps_need_explicit_confirmation(db, monkeypatch):
    h = home(db, monkeypatch)
    key = contract(db, "ks:fitness", h["shared"], name="KS-Fitness")
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        started = client.post(f"/api/v1/contracts/{key}/cancellations", headers=anna, json={"mode": "ordinary"})
        assert started.status_code == 200, started.text
        event = started.json()["event"]
        assert event["status"] == "handed_off"
        pending = client.get("/api/v1/cancellations/pending", headers=anna).json()["items"]
        assert [p["contract_name"] for p in pending] == ["KS-Fitness"]
        base = f"/api/v1/contracts/{key}/cancellations/{event['id']}"
        assert client.post(f"{base}/received", headers=anna, json={"user_confirmed_received": True}).status_code == 409
        assert client.post(f"{base}/sent", headers=anna, json={}).status_code == 400
        assert client.post(f"{base}/sent", headers=anna, json={"user_confirmed_sent": "ja"}).status_code == 400
        sent = client.post(f"{base}/sent", headers=anna, json={"user_confirmed_sent": True})
        assert sent.status_code == 200 and sent.json()["event"]["status"] == "sent"
        assert client.post(f"{base}/abort", headers=anna, json={"user_confirmed_aborted": True}).status_code == 409
        got = client.post(f"{base}/received", headers=anna, json={"user_confirmed_received": True})
        assert got.status_code == 200 and got.json()["event"]["status"] == "provider_confirmed"
        assert client.get("/api/v1/cancellations/pending", headers=anna).json()["items"] == []
        other = client.post(f"/api/v1/contracts/{key}/cancellations", headers=anna, json={"mode": "extraordinary"}).json()
        aborted = client.post(f"/api/v1/contracts/{key}/cancellations/{other['event']['id']}/abort", headers=anna,
                              json={"user_confirmed_aborted": True})
        assert aborted.status_code == 200 and aborted.json()["event"]["status"] == "aborted"
        assert client.post(f"/api/v1/contracts/{key}/cancellations", headers=anna, json={"mode": "x"}).status_code == 400
        assert db.scalar("SELECT COUNT(*) FROM audit_log WHERE text LIKE 'Kündigung%'") >= 4


def test_hidden_contracts_can_be_shown_again(db, monkeypatch):
    h = home(db, monkeypatch)
    key = contract(db, "ks:alt", h["shared"], name="KS-Alt", status="ignored")
    contract(db, "ks:bens-alt", h["bens"], name="KS-Bens Alt", status="ignored")
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        hidden = client.get("/api/v1/contracts/hidden", headers=anna).json()["items"]
        assert [c["name"] for c in hidden] == ["KS-Alt"]
        assert client.patch(f"/api/v1/contracts/{key}", headers=anna, json={"status": "detected"}).status_code == 200
        assert client.get("/api/v1/contracts/hidden", headers=anna).json()["items"] == []


def test_research_and_confirmed_contact(db, monkeypatch):
    h = home(db, monkeypatch)
    key = contract(db, "ks:mobilfunk", h["shared"], name="KS-Mobilfunk")
    found = {"results": [{"title": "KS Kündigung", "url": "https://example.org/kuendigen", "domain": "example.org",
                          "snippet": "erfunden"}], "notice": "Ungeprüft."}
    monkeypatch.setattr(provider_research, "search_provider", lambda name: found)
    monkeypatch.setattr(provider_research, "fetch_public_page_evidence",
                        lambda url: {"page_title": "KS", "emails_found": ["kuendigung@example.org"]})
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        result = client.post(f"/api/v1/contracts/{key}/research", headers=anna)
        assert result.status_code == 200 and result.json() == found
        page = client.post(f"/api/v1/contracts/{key}/page-evidence", headers=anna, json={"url": found["results"][0]["url"]})
        assert page.json()["emails_found"] == ["kuendigung@example.org"]
        assert client.post(f"/api/v1/contracts/{key}/page-evidence", headers=anna, json={"url": ""}).status_code == 400
        body = {"sources": found["results"], "source_url": "https://example.org/kuendigen",
                "email": "kuendigung@example.org"}
        assert client.post(f"/api/v1/contracts/{key}/contact/confirm", headers=anna, json=body).status_code == 400
        done = client.post(f"/api/v1/contracts/{key}/contact/confirm", headers=anna, json={**body, "user_confirmed": True})
        assert done.status_code == 200, done.text
        assert done.json()["contract_fields_updated"] == ["provider_email"]
        assert done.json()["details"]["contact"]["status"] == "verified"
        # Ein anderer, schon eingetragener Kontakt wird nicht überschrieben.
        clash = client.post(f"/api/v1/contracts/{key}/contact/confirm", headers=anna,
                            json={**body, "email": "andere@example.org", "user_confirmed": True})
        assert clash.status_code == 409
        saved = client.put(f"/api/v1/contracts/{key}/contact", headers=anna, json={"sources": found["results"]})
        assert saved.status_code == 200 and saved.json()["sources"]
