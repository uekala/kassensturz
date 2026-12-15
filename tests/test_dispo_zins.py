"""Dispozins suchen: nur erfundene Banken, Seiten und Beträge. Kein Test geht ins Netz."""
import time

import pytest
from test_household import pair
from test_mobile_plans import home
from test_mobile_write import https_client

from kassensturz import dispo_zins, provider_research

BANK = "Musterbank Beispielstadt"
SITE = "www.musterbank-beispielstadt.de"


def hit(domain=SITE, snippet="", title="Preise", path="/"):
    return {"title": title, "url": f"https://{domain}{path}", "domain": domain, "snippet": snippet}


@pytest.fixture
def net(monkeypatch):
    """Ersetzt Suche und Seitenabruf; merkt sich, was hinausginge."""
    state = {"hits": [], "pages": {}, "queries": []}

    def search(query, *args):
        state["queries"].append(query)
        if isinstance(state["hits"], Exception):
            raise state["hits"]
        return state["hits"]

    def fetch(url, timeout):
        page = state["pages"].get(url)
        if page is None:
            raise RuntimeError("nicht erreichbar")
        return {"host": "", "http_status": 200, "html": page}

    monkeypatch.setattr(provider_research, "search_public", search)
    monkeypatch.setattr(provider_research, "fetch_public_html", fetch)
    dispo_zins._cache.clear()
    yield state
    dispo_zins._cache.clear()


@pytest.mark.parametrize("bank, host, own", [
    ("Sparkasse Krefeld", "www.sparkasse-krefeld.de", True),
    ("Sparkasse Krefeld", "www.sparkasse.de", False),
    ("Sparkasse Krefeld", "www.krefeld.de", False),
    ("Sparkasse", "www.sparkasse.de", False),
    ("Volksbank Köln eG", "volksbank-koeln.de", True),
    ("Deutsche Bank AG", "www.deutsche-bank.de", True),
    ("Deutsche Bank", "www.deutsche.de", False),
    ("ING", "www.ing.de", True),
    ("ING-DiBa AG", "www.ing.de", True),
    ("ING", "www.online-banking.de", False),
    ("DKB", "www.dkb.de", True),
    ("DKB", "dkb.vergleich.de", False),
    ("AG", "ag.de", False),
    (BANK, "localhost", False),
])
def test_own_site(bank, host, own):
    assert dispo_zins.own_site(bank, host) is own


@pytest.mark.parametrize("text, expected", [
    ("Dispozins 11,90 % p. a.", [11_900]),
    ("Sollzinssatz für eingeräumte Kontoüberziehung: 10.5 Prozent", [10_500]),
    ("Eingeräumte Überziehung 11,9 %, geduldete Überziehung 16,4 %", [11_900]),
    ("Dispokredit: effektiver Jahreszins 12,4 %", []),
    ("Dispo und Guthabenzins 2,0 %", []),
    ("Der Dispozins sinkt um 1,5 Prozentpunkte", []),
    ("Ratenkredit ab 6,9 %", []),
    ("Dispozins 0,5 % und Dispozins 29,9 %", []),
    ("Dispozins Giro Start 12,9 %, Dispozins Giro Plus 9,9 %, Dispozins Giro Plus 9,9 %", [12_900, 9_900]),
    ("Dispo " + "x " * 150 + "8 %", []),
    ("", []),
])
def test_rates(text, expected):
    assert [item["rate_milli"] for item in dispo_zins.rates(text)] == expected


def test_quote_stays_short_and_ends_with_the_rate():
    quote = dispo_zins.rates("Dispozins " + "für Privatkunden " * 11 + "11,9 %")[0]["quote"]
    assert len(quote) <= 160 and quote.endswith("11,9 %")


def test_only_the_bank_itself_counts_and_only_its_name_goes_out(net):
    net["hits"] = [hit("www.vergleich.example", "Musterbank Beispielstadt Dispozins 7,7 %"), hit(path="/preise")]
    net["pages"][f"https://{SITE}/preise"] = ("<style>Dispozins 5 %</style><script>'Dispozins 6 %'</script>"
                                              "<p>Dispozins <b>11,9 %</b></p>")
    out = dispo_zins.suggest(f"  {BANK} ")
    assert out["status"] == "found" and out["bank"] == BANK
    [item] = out["suggestions"]
    assert (item["rate_milli"], item["domain"], item["url"]) == (11_900, SITE, f"https://{SITE}/preise")
    assert [link["domain"] for link in out["links"]] == [SITE]
    assert net["queries"] == [f"{BANK} Dispozins Girokonto Sollzinssatz eingeräumte Kontoüberziehung"]
    # Beim zweiten Mal aus dem Speicher, und als eigene Kopie.
    out["suggestions"].clear()
    assert len(dispo_zins.suggest(BANK)["suggestions"]) == 1 and len(net["queries"]) == 1


def test_several_rates_point_to_the_statement_and_a_dead_page_is_skipped(net):
    net["hits"] = [hit(snippet="Dispozins 12,9 %", path="/tot"), hit(snippet="Dispozins 9,9 %", path="/auch-tot")]
    out = dispo_zins.suggest(BANK)
    assert [s["rate_milli"] for s in out["suggestions"]] == [12_900, 9_900]
    assert "Kontomodell" in out["notice"]


def test_nothing_found_and_search_down(net):
    net["hits"] = [hit()]
    out = dispo_zins.suggest(BANK)
    assert out["status"] == "nothing" and out["links"] and out["search_url"].startswith("https://duckduckgo.com/?q=")
    net["hits"] = RuntimeError("kaputt")
    out = dispo_zins.suggest(BANK)
    assert out["status"] == "unavailable" and out["suggestions"] == []
    for bad in ("", "x", "x" * 81):
        with pytest.raises(ValueError):
            dispo_zins.suggest(bad)


def test_slow_pages_do_not_hold_up_the_answer(net, monkeypatch):
    monkeypatch.setattr(dispo_zins, "TOTAL_SECONDS", 0.3)
    monkeypatch.setattr(provider_research, "fetch_public_html", lambda *_: time.sleep(1.5))
    net["hits"] = [hit(snippet="Dispozins 11,9 %")]
    begin = time.monotonic()
    assert dispo_zins.suggest(BANK)["status"] == "found"
    assert time.monotonic() - begin < 1


def test_snippet_of_a_search_result_arrives():
    parser = provider_research._ResultsParser()
    parser.feed('<a class="result__a" href="https://a.example.com/">Eins</a><a class="result__snippet" href="#">Auszug <b>1</b></a>'
                '<a class="result__a" href="https://b.example.com/">Zwei</a><div class="result__snippet">Auszug 2</div>Rest')
    assert [(r["title"], r["snippet"]) for r in parser.results] == [("Eins", "Auszug 1"), ("Zwei", "Auszug 2")]


def test_web_route(client, db, net):
    aid = db.insert("accounts", {"name": "KS-Geheim", "kind": "giro", "bank": BANK, "iban": "DE00123"})
    net["hits"] = [hit(snippet="Dispozins 11,9 %")]
    out = client.get(f"/api/accounts/{aid}/overdraft-rate").json()
    assert out["bank"] == BANK and out["suggestions"][0]["rate_milli"] == 11_900
    assert client.get(f"/api/accounts/{aid}/overdraft-rate?bank=Andere Bank").json()["bank"] == "Andere Bank"
    assert all("Geheim" not in q and "DE00" not in q for q in net["queries"])
    assert client.get(f"/api/accounts/{aid}/overdraft-rate?bank=x").status_code == 400
    # Gespeichert wird nichts.
    assert db.scalar("SELECT overdraft_rate_milli FROM accounts WHERE id = ?", (aid,)) is None
    db.update("accounts", "id", aid, {"bank": None})
    assert client.get(f"/api/accounts/{aid}/overdraft-rate").json()["status"] == "bank_missing"
    db.update("accounts", "id", aid, {"kind": "tagesgeld"})
    assert client.get(f"/api/accounts/{aid}/overdraft-rate").status_code == 404
    assert client.get("/api/accounts/999999/overdraft-rate").status_code == 404


def test_app_route(db, monkeypatch, net):
    h = home(db, monkeypatch)
    net["hits"] = [hit(snippet="Dispozins 11,9 %")]
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        mia = pair(client, h["mia"], "Mias Handy")

        def get(aid, who, **params):
            return client.get(f"/api/v1/accounts/{aid}/overdraft-rate", headers=who, params=params)

        assert get(h["shared"], anna).json()["status"] == "bank_missing"
        assert get(h["shared"], anna, bank=BANK).json()["suggestions"][0]["rate_milli"] == 11_900
        assert get(h["shared"], anna, bank="x").status_code == 400
        assert get(h["bens"], anna, bank=BANK).status_code == 404
        assert get(h["shared"], mia, bank=BANK).status_code == 403
        db.update("accounts", "id", h["shared"], {"kind": "tagesgeld"})
        assert get(h["shared"], anna, bank=BANK).status_code == 404
