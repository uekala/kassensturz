"""Rauchtests der Weboberfläche im echten Browser, mit Beispieldaten.

Startet Kassensturz in einem leeren Ordner, lädt die Beispieldaten und bedient die Seiten mit Chrome über
Playwright. Fehlt Playwright oder Chrome, werden die Tests übersprungen; in der CI laufen sie.
Nur erfundene Daten.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

APP = Path(__file__).resolve().parents[1] / "kassensturz" / "app"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _call(base: str, path: str, method: str = "GET", body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read() or b"null")


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    port = _free_port()
    env = {**os.environ, "KASSENSTURZ_DATA": str(tmp_path_factory.mktemp("daten")), "KASSENSTURZ_HOST": "127.0.0.1",
           "KASSENSTURZ_PORT": str(port), "KASSENSTURZ_NO_BACKGROUND": "1", "KASSENSTURZ_INBOX": "",
           "KASSENSTURZ_LOG": "WARNING"}
    env.pop("SUPERVISOR_TOKEN", None)
    env.pop("KASSENSTURZ_WEB_PASSWORD", None)
    process = subprocess.Popen([sys.executable, "-m", "kassensturz"], cwd=APP, env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}/"
    for _ in range(100):
        try:
            _call(base, "healthz")
            break
        except OSError:
            if process.poll() is not None:
                pytest.fail(process.stdout.read().decode(errors="replace"))
            time.sleep(0.1)
    _call(base, "api/demo", "POST", {})
    # Ein Kredit, dessen Rate vom Girokonto abgebucht wird
    loan = _call(base, "api/accounts", "POST", {"name": "Erfundener Autokredit", "kind": "kredit",
                                                 "loan_rate_milli": 3900, "loan_payment_cents": 25_000})
    loan_id = loan["id"]
    _call(base, f"api/accounts/{loan_id}/balance", "POST", {"balance_cents": 900_000,
                                                            "date": date.today().replace(day=1).isoformat()})
    yield base
    process.terminate()
    process.wait(timeout=10)


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            chrome = p.chromium.launch(channel="chrome", args=["--no-sandbox"])
        except Exception as error:  # ohne Chrome kein Browsertest
            pytest.skip(f"Chrome nicht verfügbar: {error}")
        yield chrome
        chrome.close()


@pytest.fixture()
def page(browser, server):
    context = browser.new_context(viewport={"width": 1280, "height": 900}, locale="de-DE")
    tab = context.new_page()
    errors: list[str] = []
    tab.on("pageerror", lambda error: errors.append(str(error)))
    tab.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    tab.base = server
    yield tab
    context.close()
    assert not errors, errors


def _open(page, route: str) -> None:
    page.goto(page.base + "#/" + route)
    page.wait_for_selector("#view h1, #view .tally, #view .page-head", timeout=10_000)


@pytest.mark.parametrize("route, text", [
    ("", "Kontostand heute"), ("umsaetze", "Umsätze"), ("budgets", "Budgets"), ("konten", "Konten"),
    ("vertraege", "Verträge und Abos"), ("einstellungen", "Einstellungen"),
])
def test_every_page_loads_without_errors(page, route, text):
    _open(page, route)
    sync_api.expect(page.locator("#view")).to_contain_text(text, ignore_case=True)


def test_month_counts_from_the_salary(page):
    """Mit Gehalt am Monatsende: Die Planung zeigt das Gehalt im laufenden Monat und „bisher“."""
    _open(page, "budgets")
    tally = page.locator(".tally-lines")
    sync_api.expect(tally).to_contain_text("bisher")
    assert "+0,00" not in tally.inner_text()


def test_everyday_line_names_a_fixed_or_switched_off_amount(page, server):
    """„Rund 0 € im Monat“ stand da, wenn der Alltag aus war, obwohl die Buchungen etwas anderes sagen."""
    caption = page.locator(".hero-caption")
    try:
        _call(server, "api/forecast/everyday/fixed", "POST", {"cents": 0})
        _open(page, "")
        sync_api.expect(caption).to_contain_text("Der Alltag ist in der Prognose ausgeschaltet, nach deinen Buchungen gibst du rund")
        assert "rund 0" not in caption.inner_text()
        sync_api.expect(page.locator("#ov-everyday")).to_be_visible()
        _call(server, "api/forecast/everyday/fixed", "POST", {"cents": 80_000})
        page.reload()
        sync_api.expect(caption).to_contain_text("Für den Alltag hast du rund 800")
    finally:
        _call(server, "api/forecast/everyday/fixed", "POST", {"cents": None})
    page.reload()
    sync_api.expect(caption).to_contain_text("Für den Alltag gibst du sonst rund")


def test_a_due_payment_is_not_announced_for_tomorrow(page):
    def answer(route):
        data = route.fetch().json()
        data["upcoming"] = [{"name": "Fällig", "date": data["forecast"]["today"], "amount_cents": -6500, "overdue": True}]
        route.fulfill(json=data)

    page.route("**/api/overview", answer)
    _open(page, "")
    row = page.locator("#view li.row", has_text="Fällig").first
    sync_api.expect(row).to_contain_text("schon fällig, noch nicht gebucht")
    assert "morgen" not in row.inner_text() and "heute" not in row.inner_text()


def test_several_transactions_get_one_category(page, server):
    _open(page, "umsaetze")
    page.wait_for_selector("#tx-list [data-tx]")
    page.click("#tx-select")
    rows = page.locator("#tx-list [data-tx]")
    ids = [int(rows.nth(i).get_attribute("data-tx")) for i in range(2)]
    rows.nth(0).click()
    rows.nth(1).click()
    sync_api.expect(page.locator("#tx-bulk-count")).to_have_text("2 Buchungen ausgewählt")
    page.click("#tx-bulk-cat")
    page.fill("#cat-filter", "Freizeit")
    page.locator("#cat-list [data-cat]:visible").first.click()
    sync_api.expect(page.locator("#toast")).to_contain_text("geändert")
    items = _call(server, "api/transactions?limit=500")["items"]
    assert {t["category_name"] for t in items if t["id"] in ids} == {"Freizeit"}


def test_booking_is_put_into_a_contract_by_hand(page, server):
    choices = {c["key"]: c for c in _call(server, "api/contracts")["items"] if c["kind"] == "expense"}
    tx = next(t for t in _call(server, "api/transactions?limit=100&kind=out")["items"] if not t["contract_key"])
    target = next(iter(choices.values()))
    page.goto(page.base + f"#/umsaetze?q={urllib.parse.quote(tx['counterparty'])}")
    page.locator(f'#tx-list [data-tx="{tx["id"]}"]').click()
    page.click("#tx-contract-edit summary")
    page.click("#tx-contract-save")  # ohne Auswahl passiert nichts
    page.select_option("#tx-contract-key", target["key"])
    page.click("#tx-contract-save")
    sync_api.expect(page.locator("#toast")).to_contain_text("ugeordnet")
    sync_api.expect(page.locator("#tx-contract-box")).to_contain_text(f"{target['name']}, von dir zugeordnet")
    if shot := os.environ.get("KASSENSTURZ_SHOT"):
        page.locator("#tx-contract-edit summary").click()
        page.locator("#tx-contract-box").scroll_into_view_if_needed()
        page.screenshot(path=shot)
    page.click("#tx-contract-auto")
    sync_api.expect(page.locator("#tx-contract-box")).to_contain_text("zu keinem Vertrag")


def test_contract_is_made_from_a_booking(page, server):
    """Das Formular ist ausgefüllt, andere Häkchen ändern den Vorschlag, und die nebenher laufende Police bleibt draußen."""
    account = _call(server, "api/accounts", "POST", {"name": "Policenkonto", "kind": "giro"})["id"]
    ids = {}
    for cents, shift in ((-10000, 0), (-9800, 9)):
        for days in (190, 98, 6):
            day = (date.today() - timedelta(days=days + shift)).isoformat()
            made = _call(server, "api/transactions", "POST", {"account_id": account, "booking_date": day, "amount_cents": cents,
                                                              "counterparty": "Erfundene Police"})
            ids[cents, days] = made["id"]
    _open(page, "umsaetze?q=Erfundene+Police")
    page.locator(f"[data-tx='{ids[-10000, 6]}']").first.click()
    page.click("#tx-contract-new")
    sync_api.expect(page.locator("#m-amt")).to_have_value("-100,00")
    sync_api.expect(page.locator("#m-int")).to_have_value("vierteljährlich")
    sync_api.expect(page.locator("[data-m-tx]:checked")).to_have_count(3)
    sync_api.expect(page.locator("[data-m-tx]")).to_have_count(6)
    page.fill("#m-name", "Hausrat")
    if shots := os.environ.get("KASSENSTURZ_SHOTS"):
        page.screenshot(path=f"{shots}/formular.png")
        page.set_viewport_size({"width": 390, "height": 844})
        page.screenshot(path=f"{shots}/formular-schmal.png")
        page.set_viewport_size({"width": 1280, "height": 900})
    for days in (190, 98):
        page.uncheck(f"[data-m-tx='{ids[-10000, days]}']")
    sync_api.expect(page.locator("#m-int")).to_have_value("jährlich")
    sync_api.expect(page.locator("#m-future")).to_contain_text("nicht sicher zuordnen")
    for days in (190, 98):
        page.check(f"[data-m-tx='{ids[-10000, days]}']")
    sync_api.expect(page.locator("#m-int")).to_have_value("vierteljährlich")
    sync_api.expect(page.locator("#m-name")).to_have_value("Hausrat")
    page.click("#m-save")
    sync_api.expect(page.locator("#m-save")).to_have_count(0)
    made = next(c for c in _call(server, "api/contracts")["items"] if c["name"] == "Hausrat")
    assert (made["count"], made["amount_cents"], made["account_id"]) == (3, -10000, account)
    _open(page, "vertraege")
    sync_api.expect(page.locator("#view")).to_contain_text("Hausrat")


def test_main_income_is_shown_and_can_be_chosen(page):
    _open(page, "vertraege")
    sync_api.expect(page.locator("#view")).to_contain_text("Hauptgehalt")


def test_loans_overview_and_payee_link(page):
    _open(page, "konten")
    section = page.locator("section", has=page.locator("h2", has_text="Kredite"))
    sync_api.expect(section).to_contain_text("Erfundener Autokredit")
    section.locator("[data-loan]").first.click()
    page.click("#ln-payee")
    page.locator("[data-payee-tx]").first.click()
    sync_api.expect(page.locator("#toast")).to_contain_text("Rate verknüpft")
    sync_api.expect(page.locator(".sheet")).to_contain_text("Rate geht an")


def test_settings_offer_automatic_month(page):
    _open(page, "einstellungen")
    sync_api.expect(page.locator('[name="s-basis"][value="auto"]')).to_be_checked()



def test_bon_is_booked_as_cash_with_the_photo(page, server):
    """Kassenbon lesen: Die Texterkennung (Tesseract) wird hier nachgestellt, Buchen und Anhängen laufen echt."""
    cash = _call(server, "api/accounts", "POST", {"name": "Erfundene Geldbörse", "kind": "bargeld"})["id"]
    found = {"amount_cents": 1234, "date": date.today().isoformat(), "merchant": "Erfundener Kiosk", "text_found": True,
             "matches": [], "accounts": [{"id": cash, "name": "Erfundene Geldbörse", "kind": "bargeld"}]}
    page.route("**/api/receipts/scan", lambda route: route.fulfill(json=found))
    _open(page, "umsaetze")
    with page.expect_file_chooser() as chooser:
        page.click("#tx-bon")
    chooser.value.set_files({"name": "bon.png", "mimeType": "image/png", "buffer": PNG})
    sync_api.expect(page.locator(".sheet")).to_contain_text("Erfundener Kiosk")
    sync_api.expect(page.locator("#bon-amount")).to_have_value("12,34")
    page.click("#bon-book")
    sync_api.expect(page.locator("#toast")).to_contain_text("Barzahlung gebucht")
    items = _call(server, f"api/transactions?account={cash}")["items"]
    assert [(t["counterparty"], t["amount_cents"], t["receipt_count"]) for t in items] == [("Erfundener Kiosk", -1234, 1)]


# Ein 1×1-Pixel-PNG; als Beleg reicht das.
PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")


def test_overdraft_has_its_own_sheet_and_takes_a_found_rate(page, server):
    """Rahmen und Zins eines Girokontos stehen im eigenen Blatt; die Suche schlägt nur vor. Nichts geht ins Netz."""
    aid = _call(server, "api/accounts", "POST", {"name": "KS-Dispo-Giro", "kind": "giro"})["id"]
    _call(server, f"api/accounts/{aid}", "PATCH", {"bank": "Musterbank"})
    found = {"bank": "Musterbank", "status": "found", "links": [], "search_url": "https://duckduckgo.com/?q=x",
             "notice": "Bitte vergleichen.",
             "suggestions": [{"rate_milli": 11_900, "url": "https://musterbank.example/preise", "domain": "musterbank.example",
                              "title": "Preise", "quote": "<img src=x onerror=alert(1)> Dispozins 11,9 %",
                              "checked_on": "2026-12-15"},
                             {"rate_milli": 9_900, "url": "javascript:alert(1)", "domain": "boese.example",
                              "title": "", "quote": "Dispozins 9,9 %", "checked_on": "2026-12-15"}]}
    asked = []

    def answer(route):
        asked.append(route.request.url)
        route.fulfill(json=found)

    page.route("**/overdraft-rate?*", answer)
    saved = []
    page.on("request", lambda r: saved.append(r.post_data_json) if r.method == "PATCH" else None)
    _open(page, "konten")
    page.locator(f'[data-acc="{aid}"]').first.click()
    sync_api.expect(page.locator("#ac-od")).to_have_count(0)
    page.locator("#ac-dispo-open").click()
    page.locator("#ds-limit").fill("1.500,00")
    page.locator("#ds-search").click()
    sync_api.expect(page.locator("#ds-found")).to_contain_text("<img src=x")
    assert page.locator("#ds-found img").count() == 0
    assert [a.get_attribute("href") for a in page.locator("#ds-found a").all()] == ["https://musterbank.example/preise"]
    page.locator('[data-rate="11900"]').click()
    sync_api.expect(page.locator("#ds-rate")).to_have_value("11,9")
    assert saved == [] and asked[0].endswith("?bank=Musterbank")
    page.locator("#ds-rate").fill("45")
    page.locator("#ds-save").click()
    sync_api.expect(page.locator("#ds-rate")).to_have_attribute("aria-invalid", "true")
    page.locator("#ds-rate").fill("11,9")
    page.locator("#ds-save").click()
    sync_api.expect(page.locator("#ds-save")).to_have_count(0)
    assert saved == [{"overdraft_cents": 150_000, "overdraft_rate_milli": 11_900}]
    # Das große Formular lässt den Dispo in Ruhe.
    page.locator(f'[data-acc="{aid}"]').first.click()
    page.locator("#ac-save").click()
    sync_api.expect(page.locator("#ac-save")).to_have_count(0)
    assert "overdraft_cents" not in saved[-1] and "forecast_warn" in saved[-1]
    account = next(a for a in _call(server, "api/accounts") if a["id"] == aid)
    assert (account["overdraft_cents"], account["overdraft_rate_milli"]) == (150_000, 11_900)


def test_a_new_account_still_takes_the_overdraft(page):
    _open(page, "konten")
    page.locator("#a-new").click()
    sync_api.expect(page.locator("#ac-od")).to_be_visible()
    sync_api.expect(page.locator("#ac-dispo-open")).to_have_count(0)


def test_prices_are_fetched_next_to_the_banks(page):
    state = {"count": 3, "prices_at": "2026-11-14T23:05:00"}
    fetched = []

    def answer(route):
        if route.request.method == "POST":
            fetched.append(1)
            state["prices_at"] = "2026-11-15T09:00:00"
            route.fulfill(json={"updated": 2, "failed": 1})
        else:
            route.fulfill(json=state)

    page.route("**/api/holdings/prices", answer)
    page.goto(page.base + "#/konten")
    sync_api.expect(page.get_by_text("3 Positionen im Depot")).to_be_visible()
    page.locator("#a-prices").click()
    sync_api.expect(page.locator("#toast")).to_have_text("2 Kurse geholt, 1 nicht")
    sync_api.expect(page.get_by_text("2026 09:00, alle sechs Stunden")).to_be_visible()
    _open(page, "")
    page.locator("#ov-prices").click()
    sync_api.expect(page.locator("#toast")).to_have_text("2 Kurse geholt, 1 nicht")
    sync_api.expect(page.locator("#ov-prices")).to_be_enabled()
    assert len(fetched) == 2
    # Ohne Positionen kein Knopf
    state["count"] = 0
    page.goto(page.base + "#/konten")
    sync_api.expect(page.locator("#a-new")).to_be_visible()
    assert page.locator("#a-prices").count() == 0


def test_own_category_is_moved_and_deleted(page, server):
    cats = {c["builtin_key"]: c["id"] for c in _call(server, "api/categories")}
    own = _call(server, "api/categories", "POST", {"name": "Erfundenes Rad", "parent_id": cats["mobilitaet"]})["id"]
    _open(page, "einstellungen?bereich=kategorien")
    row = page.locator(f'[data-cat-edit="{own}"]')
    sync_api.expect(row).to_contain_text("unter Mobilität")
    row.click()
    page.locator("#kb-parent").select_option(str(cats["freizeit"]))
    page.locator("#kb-save").click()
    sync_api.expect(page.locator(f'[data-cat-edit="{own}"]')).to_contain_text("unter Freizeit")
    page.locator(f'[data-cat-edit="{own}"]').click()
    page.locator("#kb-del").click()
    page.locator("#kb-del").click()
    sync_api.expect(page.locator(f'[data-cat-edit="{own}"]')).to_have_count(0)
    assert own not in [c["id"] for c in _call(server, "api/categories")]


def _hold(page, locator) -> None:
    locator.scroll_into_view_if_needed()
    box = locator.bounding_box()
    page.mouse.move(box["x"] + 20, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.wait_for_timeout(700)
    page.mouse.up()


def test_holding_a_category_applies_it_to_the_whole_payee(page, server):
    account = _call(server, "api/accounts", "POST", {"name": "Erfundene Kasse", "kind": "bargeld"})["id"]
    ids = [_call(server, "api/transactions", "POST", {
        "account_id": account, "booking_date": date.today().isoformat(), "amount_cents": -1000 - n,
        "counterparty": name})["id"] for n, name in enumerate(["Quexladen", "Quexladen Ost", "Quexladen West"])]
    cats = {c["builtin_key"]: c["id"] for c in _call(server, "api/categories")}
    _call(server, f"api/transactions/{ids[2]}", "PATCH", {"category_id": cats["hobby"], "learn": False})

    def keys():
        found = {t["id"]: t["category_id"] for t in _call(server, "api/transactions?q=Quexladen")["items"]}
        return [found[i] for i in ids]

    page.goto(page.base + "#/umsaetze?q=Quexladen")
    page.locator(f'#tx-list [data-tx="{ids[0]}"]').click()
    page.locator("#tx-cat-details summary").click()
    page.fill("#tx-note", "bleibt erhalten")
    page.fill("#cat-filter", "Supermarkt")
    _hold(page, page.locator(f'#cat-list [data-cat="{cats["supermarkt"]}"]'))
    # Eine Buchung war schon von Hand anders zugeordnet: einmal nachfragen.
    sync_api.expect(page.locator("#over-yes")).to_be_visible()
    assert keys() == [cats["supermarkt"], cats["supermarkt"], cats["hobby"]]
    page.locator("#over-yes").click()
    sync_api.expect(page.locator("#toast")).to_contain_text("Supermarkt für 3 Buchungen")
    sync_api.expect(page.locator(".sheet")).to_have_count(0)
    assert keys() == [cats["supermarkt"]] * 3
    notes = {t["id"]: t["note"] for t in _call(server, "api/transactions?q=Quexladen")["items"]}
    assert notes[ids[0]] == "bleibt erhalten"


def test_a_wish_waits_and_is_then_dropped(page):
    _open(page, "budgets")
    page.click("#wi-add")
    page.fill("#wi-name", "Testkopfhörer")
    page.fill("#wi-amt", "120")
    page.click("#wi-save")
    row = page.locator("#sec-wuensche [data-wish]", has_text="Testkopfhörer")
    sync_api.expect(row).to_contain_text("noch 7 Tage Bedenkzeit")
    row.click()
    page.click('[data-wish-act="drop"]')
    sync_api.expect(page.locator("#sec-wuensche")).to_contain_text("120,00 € nicht ausgegeben")


def test_the_budget_sheet_switches_the_notice_per_purchase(page, server):
    shopping = next(c for c in _call(server, "api/categories") if c["builtin_key"] == "shopping")
    _call(server, f"api/categories/{shopping['id']}", "PATCH", {"budget_cents": 30000})
    _open(page, "budgets")
    page.click(f'[data-budget="{shopping["id"]}"]')
    sync_api.expect(page.locator("#bu-brake")).to_be_checked()
    page.uncheck("#bu-brake")
    page.click("#bu-save")
    sync_api.expect(page.locator("#bu-brake")).to_have_count(0)
    again = next(c for c in _call(server, "api/categories") if c["id"] == shopping["id"])
    assert again["brake"] in (0, False) and again["budget_cents"] == 30000


def test_a_paypal_purchase_with_a_wrong_day_asks_and_can_be_corrected(page, server):
    """Eine laufende Rate, die nicht zum Kaufdatum passt, zählte doppelt: erst nachfragen, danach ist das Datum änderbar."""
    from kassensturz.util import add_months
    today = date.today()
    account = _call(server, "api/accounts", "POST", {"name": "Erfundenes PayPal", "kind": "paypal"})["id"]
    bought = add_months(today, -5)
    for k in range(1, 5):
        _call(server, "api/transactions", "POST", {"account_id": account, "booking_date": add_months(bought, k).isoformat(),
                                                   "amount_cents": -4321, "counterparty": "PayPal (Europe) S.à r.l. et Cie"})
    page.goto(server + "#/konten")
    page.set_default_timeout(8000)
    page.click("#pp-new")
    page.select_option("#pp-acc", str(account))
    page.fill("#pp-payee", "Erfundener Drucker")
    page.fill("#pp-amount", "500")
    page.fill("#pp-rate", "43,21")
    page.fill("#pp-months", "12")
    page.click("#pp-save")
    page.wait_for_selector("text=läuft schon eine Rate")
    assert _call(server, "api/paypal-credit")["open"] == []
    page.click("#pp-save")
    page.click("text=Erfundener Drucker")
    page.fill("#pp-date", bought.isoformat())
    page.click("#pp-save")
    page.wait_for_selector("text=Raten ohne bekannten Kauf", state="detached")
    [item] = _call(server, "api/paypal-credit")["open"]
    assert (item["paid_count"], item["extra_cents"], item["amount_cents"]) == (4, 1852, 50000)
