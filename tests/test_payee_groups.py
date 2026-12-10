"""Ähnliche Empfänger zusammenfassen und wieder trennen. Nur erfundene Daten."""
from datetime import date

from kassensturz.util import counterparty_key

from kassensturz import analytics, ledger, mobile_read, payees


def _groups(names, threshold=90, separate=()):
    g = payees.Groups([counterparty_key(n) for n in names], threshold, separate)
    return {n: g.of(n) for n in names}


def test_spellings_of_one_shop_are_grouped():
    g = _groups(["Erfundmarkt GmbH 1234", "ERFUNDMARKT GMBH Duisburg", "Erfundmarkt Filiale 77",
                 "Testladen Dienstleistung", "TESTLADEN DIENSTLEISTUNQ", "Hans Müller", "Hans Mueller"])
    assert g["Erfundmarkt GmbH 1234"] == g["ERFUNDMARKT GMBH Duisburg"] == g["Erfundmarkt Filiale 77"]
    assert g["Testladen Dienstleistung"] == g["TESTLADEN DIENSTLEISTUNQ"]
    assert g["Hans Müller"] == g["Hans Mueller"]


def test_different_payers_with_similar_names_stay_apart():
    names = ["Stadt Duisburg", "Stadt Krefeld", "Stadt", "Sparkasse Duisburg", "Sparkasse Krefeld", "Sparkasse",
             "Anna Schmidt", "Anna Schmitt", "Deutsche Bahn", "Deutsche Telekom", "Deutsche",
             "PayPal Europe", "PAYPAL *ERFUNDENER SHOP", "SumUp", "SUMUP *Cafe Erfunden"]
    g = _groups(names)
    assert len(set(g.values())) == len(names)


def test_threshold_zero_turns_grouping_off_and_separate_splits():
    names = ["Erfundmarkt", "Erfundmarkt Duisburg", "Erfundmarkt Krefeld"]
    assert len(set(_groups(names, threshold=0).values())) == 3
    g = _groups(names, separate=["erfundmarkt krefeld"])
    assert g["Erfundmarkt"] == g["Erfundmarkt Duisburg"] != g["Erfundmarkt Krefeld"]


def test_settings_are_checked(db):
    assert payees.similarity(db) == 90
    payees.set_similarity(db, 0)
    assert payees.similarity(db) == 0
    for bad in (50, 101, "x"):
        try:
            payees.set_similarity(db, bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def _setup(db):
    acc = db.insert("accounts", {"name": "Testkonto", "kind": "giro"})
    rows = [
        {"booking_date": "2026-05-04", "amount_cents": -3000, "counterparty": "Erfundmarkt GmbH 1234", "purpose": "a"},
        {"booking_date": "2026-06-02", "amount_cents": -4500, "counterparty": "ERFUNDMARKT GMBH Duisburg", "purpose": "b"},
        {"booking_date": "2026-06-03", "amount_cents": -1500, "counterparty": "ERFUNDMARKT GMBH Duisburg", "purpose": "c"},
        {"booking_date": "2026-06-11", "amount_cents": 250000, "counterparty": "Stadt Duisburg", "purpose": "Lohn"},
        {"booking_date": "2026-06-12", "amount_cents": 180000, "counterparty": "Stadt Krefeld", "purpose": "Lohn"},
    ]
    ledger.import_rows(db, acc, rows, "datei")
    return acc


def test_payee_page_shows_variants_and_can_be_split(db):
    _setup(db)
    r = mobile_read.get_payee(db, "Erfundmarkt GmbH", today=date(2026, 6, 20))
    assert r["count"] == 3 and not r["separated"]
    assert [v["count"] for v in r["variants"]] == [2, 1]
    assert mobile_read.get_payee(db, "Stadt Duisburg", today=date(2026, 6, 20))["count"] == 1

    payees.set_separate(db, "ERFUNDMARKT GMBH Duisburg", True)
    alone = mobile_read.get_payee(db, "ERFUNDMARKT GMBH Duisburg", today=date(2026, 6, 20))
    assert alone["count"] == 2 and alone["separated"] and alone["variants"] == []
    assert mobile_read.get_payee(db, "Erfundmarkt GmbH", today=date(2026, 6, 20))["count"] == 1

    payees.set_separate(db, "ERFUNDMARKT GMBH Duisburg", False)
    assert mobile_read.get_payee(db, "Erfundmarkt GmbH", today=date(2026, 6, 20))["count"] == 3


def test_overview_lists_groups(db):
    _setup(db)
    o = payees.overview(db)
    assert o["similarity"] == 90 and o["group_count"] == 1
    assert o["groups"][0]["name"] == "ERFUNDMARKT GMBH Duisburg" and len(o["groups"][0]["variants"]) == 2


def test_everyday_payees_are_grouped(db):
    _setup(db)
    out = analytics.everyday_breakdown(db, [1], today=date(2026, 7, 20))
    names = [p["name"] for p in out["payees"]]
    assert names.count("ERFUNDMARKT GMBH Duisburg") == 1 and "Erfundmarkt GmbH 1234" not in names


def test_web_and_app_endpoints(client, db, monkeypatch):
    from test_mobile_write import https_client, paired_headers, reset_mobile_guards

    _setup(db)
    assert client.get("/api/settings").json()["payee_similarity"] == 90
    assert client.put("/api/settings", json={"payee_similarity": 50}).status_code == 400
    assert client.put("/api/settings", json={"payee_similarity": 95}).json()["payee_similarity"] == 95
    assert client.get("/api/payees/groups").json()["group_count"] == 1
    r = client.post("/api/payees/separate", json={"name": "erfundmarkt gmbh duisburg", "separate": True}).json()
    assert r["group_count"] == 0 and r["separate"][0]["name"] == "ERFUNDMARKT GMBH Duisburg"
    assert client.post("/api/payees/separate", json={"name": "", "separate": True}).status_code == 400

    reset_mobile_guards(monkeypatch)
    with https_client() as mobile:
        headers = paired_headers(mobile)
        url = "/api/v1/payee/separate"
        assert mobile.post(url, json={"name": "Erfundmarkt", "separate": False}).status_code == 401
        assert mobile.post(url, json={"name": "Erfundmarkt"}, headers=headers).status_code == 400
        ok = mobile.post(url, json={"name": "ERFUNDMARKT GMBH Duisburg", "separate": False}, headers=headers)
        assert ok.status_code == 200 and ok.json()["separated"] is False
        page = mobile.get("/api/v1/payee?name=Erfundmarkt", headers=headers).json()
        assert page["count"] == 3 and len(page["variants"]) == 2
