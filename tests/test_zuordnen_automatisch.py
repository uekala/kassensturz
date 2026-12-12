"""Mehr automatisch zuordnen: Wortteile, Kartenwörter, Rückzahlungen, sichere Hinweise, alle Vorschläge
übernehmen. Nur erfundene Daten."""
import pytest
from test_mobile_write import https_client, paired_headers, reset_mobile_guards

from kassensturz import categorize, ledger


def _cat(db, key):
    return db.scalar("SELECT id FROM categories WHERE builtin_key = ?", (key,))


def _book(db, acc, who, cents=-2500, purpose="Test", day="2026-11-02", iban=None):
    ledger.import_rows(db, acc, [{"booking_date": day, "amount_cents": cents, "counterparty": who, "purpose": purpose,
                                  "counterparty_iban": iban}], "fints")
    return db.scalar("SELECT MAX(id) FROM transactions")


def _row(db, tx):
    return db.one("SELECT t.rule_ref, t.category_locked, c.builtin_key, c.id AS cid FROM transactions t "
                  "LEFT JOIN categories c ON c.id = t.category_id WHERE t.id = ?", (tx,))


def _key_of(db, tx):
    return _row(db, tx)["builtin_key"]


@pytest.fixture
def acc(db):
    return db.insert("accounts", {"name": "Testgiro", "kind": "giro"})


@pytest.mark.parametrize("who, key", [
    ("Erfundene Adlerapotheke", "gesundheit"),
    ("Stadtbaeckerei Erfunden", "supermarkt"),
    ("Autowerkstatt Erfunden", "auto"),
    ("Friseursalon Erfunden", "drogerie"),
    ("Grillhaus Erfunden", "restaurant"),
    ("Physiopraxis Erfunden", "gesundheit"),
    ("Tierarztpraxis Erfunden", "haushalt"),
    ("Optik Erfunden", "gesundheit"),
    ("SUMUP *Erfundener Kiosk", "supermarkt"),
    # Was nur zufällig ein Wortteil enthält, bleibt offen.
    ("Hamburger Strasse Erfunden", "sonstiges"),
    ("Transport Erfunden", "sonstiges"),
    ("Blumenthal Erfunden", "sonstiges"),
])
def test_compound_words_are_recognised(db, acc, who, key):
    assert _key_of(db, _book(db, acc, who)) == key


def test_compile_star_at_front_allows_letters_before():
    rx = categorize._compile("*apotheke")
    assert rx.search("adlerapotheke") and rx.search("adler-apotheke") and not rx.search("apothekenrundschau")
    assert categorize._compile("apotheke*").search("apothekenrundschau")


def test_card_words_are_not_learned_as_a_payee(client, db, acc):
    card = _book(db, acc, "Kartenzahlung", purpose="Erfundener Laden 4711")
    client.patch(f"/api/transactions/{card}", json={"category_id": _cat(db, "hobby")})
    assert not db.scalar("SELECT COUNT(*) FROM learned_categories")
    other = _book(db, acc, "Kartenzahlung", purpose="Ganz anderer Laden", day="2026-11-04")
    assert _key_of(db, other) == "sonstiges"


def test_card_word_before_the_merchant_is_ignored(client, db, acc):
    first = _book(db, acc, "VISA Erfundener Laden")
    client.patch(f"/api/transactions/{first}", json={"category_id": _cat(db, "hobby")})
    assert db.scalar("SELECT key FROM learned_categories") == "erfundener laden"
    assert _key_of(db, _book(db, acc, "Erfundener Laden", day="2026-11-05")) == "hobby"
    assert _key_of(db, _book(db, acc, "Kartenzahlung Erfundener Laden", day="2026-11-06")) == "hobby"


def test_old_learned_card_words_are_rewritten_on_upgrade(db, acc):
    hobby = _cat(db, "hobby")
    for key in ("visa erfundener laden", "kartenzahlung", "erfundene firma"):
        db.insert("learned_categories", {"key": key, "sign": "out", "label": key, "category_id": hobby, "updated": "x"})
    categorize.fix_learned_card_words(db)
    assert sorted(r["key"] for r in db.query("SELECT key FROM learned_categories")) == ["erfundene firma", "erfundener laden"]


def test_money_from_a_known_merchant_lowers_its_category(db, acc):
    # Zalando steht im Wörterbuch unter Online-Shopping: Geld von dort ist eine Retoure.
    assert _key_of(db, _book(db, acc, "Zalando SE", 3999)) == "online"
    assert _row(db, db.scalar("SELECT MAX(id) FROM transactions"))["rule_ref"] == "refund"


def test_money_from_a_learned_merchant_lowers_its_category(client, db, acc):
    paid = _book(db, acc, "Erfundener Sportladen")
    client.patch(f"/api/transactions/{paid}", json={"category_id": _cat(db, "hobby")})
    assert _key_of(db, _book(db, acc, "Erfundener Sportladen", 1500, day="2026-11-08")) == "hobby"


@pytest.mark.parametrize("who, key", [
    ("Erfundener Verkauf Kleinanzeigen", "sonstige_einnahmen"),  # eigener Verkauf, keine Rückzahlung
    ("Stadtkasse Erfundenstadt", "sonstige_einnahmen"),  # die Stadt zahlt auch Gehalt
    ("Erfundene Bausparkasse LBS", "sonstige_einnahmen"),  # Auszahlung, keine Rückzahlung
    ("Erfundene Person", "sonstige_einnahmen"),
])
def test_money_from_some_payees_is_no_refund(db, acc, who, key):
    assert _key_of(db, _book(db, acc, who, 5000)) == key


def test_learned_income_wins_over_refund(client, db, acc):
    paid = _book(db, acc, "Erfundener Nebenjob")
    client.patch(f"/api/transactions/{paid}", json={"category_id": _cat(db, "hobby")})
    income = _book(db, acc, "Erfundener Nebenjob", 9000, day="2026-11-09")
    client.patch(f"/api/transactions/{income}", json={"category_id": _cat(db, "sonstige_einnahmen")})
    assert _key_of(db, _book(db, acc, "Erfundener Nebenjob", 9000, day="2026-12-09")) == "sonstige_einnahmen"


def _teach(db, acc, word, key, count):
    for index in range(count):
        tx = _book(db, acc, f"Erfundenes {word} Filiale{'ABCDEFG'[index]}x", day=f"2026-10-0{index + 1}")
        db.update("transactions", "id", tx, {"category_id": _cat(db, key), "category_locked": 1, "rule_ref": "manual"})


def test_safe_hint_is_applied_without_asking(db, acc):
    _teach(db, acc, "Zauberwerk", "hobby", 4)
    new = _book(db, acc, "Erfundenes Zauberwerk Ost", day="2026-11-10")
    assert (_key_of(db, new), _row(db, new)["rule_ref"], _row(db, new)["category_locked"]) == ("hobby", "hint", 0)
    # Was selbst nur über den Hinweis kam, zählt nicht für weitere Hinweise.
    assert categorize.telling_words(db, 5, 1.0) == {}


def test_three_payees_give_a_suggestion_but_no_automatic_choice(db, acc):
    _teach(db, acc, "Zauberwerk", "hobby", 3)
    new = _book(db, acc, "Erfundenes Zauberwerk Ost", day="2026-11-10")
    assert _key_of(db, new) == "sonstiges"
    tx = db.one("SELECT id, counterparty, purpose, amount_cents FROM transactions WHERE id = ?", (new,))
    assert categorize.suggestions(db, [tx]) == {new: _cat(db, "hobby")}


def test_mixed_word_is_not_applied(db, acc):
    _teach(db, acc, "Zauberwerk", "hobby", 4)
    other = _book(db, acc, "Erfundenes Zauberwerk Sonder", day="2026-10-20")
    db.update("transactions", "id", other, {"category_id": _cat(db, "bildung"), "category_locked": 1, "rule_ref": "manual"})
    new = _book(db, acc, "Erfundenes Zauberwerk Ost", day="2026-11-10")
    assert _key_of(db, new) == "sonstiges"


def test_accept_all_suggestions_on_the_web(client, db, acc):
    _teach(db, acc, "Zauberwerk", "hobby", 3)
    new = _book(db, acc, "Erfundenes Zauberwerk Ost", day="2026-11-10")
    twin = _book(db, acc, "Erfundenes Zauberwerk Ost", day="2026-11-11")
    lonely = _book(db, acc, "Erfundener Einzelgaenger", day="2026-11-12")
    items = client.get("/api/triage").json()["items"]
    assert {i["id"] for i in items if i["suggestion"]} == {new, twin}

    r = client.post("/api/triage/accept", json={"ids": [new, lonely]})
    assert r.status_code == 200 and r.json()["changed"] == 1
    assert (_key_of(db, new), _row(db, new)["category_locked"]) == ("hobby", 1)
    # Gemerkt: Der gleiche Empfänger folgt, ohne gewählt worden zu sein.
    assert _key_of(db, twin) == "hobby" and r.json()["also_changed"] >= 1
    assert _key_of(db, lonely) == "sonstiges"
    for bad in ({}, {"ids": []}, {"ids": ["x"]}, {"ids": [True]}, {"ids": list(range(1, 102))}):
        assert client.post("/api/triage/accept", json=bad).status_code == 400, bad


def test_accept_all_suggestions_from_the_phone(db, acc, monkeypatch):
    reset_mobile_guards(monkeypatch)
    _teach(db, acc, "Zauberwerk", "hobby", 3)
    new = _book(db, acc, "Erfundenes Zauberwerk Ost", day="2026-11-10")
    with https_client() as mobile:
        url = "/api/v1/triage/accept"
        assert mobile.post(url, json={"ids": [new]}).status_code == 401
        headers = paired_headers(mobile)
        assert mobile.post(url, json={"ids": "x"}, headers=headers).status_code == 400
        r = mobile.post(url, json={"ids": [new, 999999]}, headers=headers)
        assert r.status_code == 200 and r.json()["changed"] == 1
        assert _key_of(db, new) == "hobby"
