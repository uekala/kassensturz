"""Eine Kategorie für alle Buchungen einer Gegenstelle setzen und mehr Namen von selbst erkennen.
Nur erfundene Buchungen."""
import pytest
from test_mobile_write import https_client, paired_headers, reset_mobile_guards
from test_zuordnen_automatisch import _book, _cat, _key_of, _row

from kassensturz import categorize


@pytest.fixture
def acc(db):
    return db.insert("accounts", {"name": "Testgiro", "kind": "giro"})


def _all(client, db, tx, key, **extra):
    r = client.put(f"/api/transactions/{tx}/payee-category", json={"category_id": _cat(db, key), **extra})
    assert r.status_code == 200, r.text
    return r.json()


def test_all_spellings_follow_and_future_ones_too(client, db, acc):
    first = _book(db, acc, "Erfundener Dorfladen")
    town = _book(db, acc, "Erfundener Dorfladen Krefeld", day="2026-11-03")
    card = _book(db, acc, "VISA Erfundener Dorfladen", day="2026-11-04")
    other = _book(db, acc, "Anderer Betrieb", day="2026-11-05")
    r = _all(client, db, first, "supermarkt")
    assert (r["count"], r["changed"], r["kept"], r["payee"]) == (3, 3, 0, "Erfundener Dorfladen")
    assert {_key_of(db, t) for t in (first, town, card)} == {"supermarkt"}
    assert _key_of(db, other) == "sonstiges"
    # Nur die gewählte Buchung ist fest; der Rest folgt späteren Änderungen.
    assert [_row(db, t)["category_locked"] for t in (first, town, card)] == [1, 0, 0]
    new = _book(db, acc, "Erfundener Dorfladen Moers", day="2026-12-01")
    assert (_key_of(db, new), _row(db, new)["rule_ref"]) == ("supermarkt", "similar")


def test_income_and_expenses_stay_apart(client, db, acc):
    bought = _book(db, acc, "Erfundener Versand")
    back = [_book(db, acc, "Erfundener Versand", 900, day=f"2026-11-0{d}") for d in (5, 6)]
    assert _all(client, db, back[0], "erstattungen")["count"] == 2
    assert {_key_of(db, t) for t in back} == {"erstattungen"}
    assert _key_of(db, bought) == "sonstiges"


def test_fixed_bookings_are_asked_about_once(client, db, acc):
    first, mine, imported = (_book(db, acc, "Erfundener Dorfladen", day=f"2026-11-0{d}") for d in (2, 3, 4))
    for tx, ref in ((mine, "manual"), (imported, "finanzguru")):
        db.update("transactions", "id", tx, {"category_id": _cat(db, "hobby"), "category_locked": 1, "rule_ref": ref})
    r = _all(client, db, first, "supermarkt")
    assert (r["count"], r["kept"]) == (1, 2)
    assert {_key_of(db, mine), _key_of(db, imported)} == {"hobby"}
    r = _all(client, db, first, "supermarkt", overwrite=True)
    assert (r["count"], r["changed"], r["kept"]) == (3, 2, 0)
    assert {_key_of(db, t) for t in (first, mine, imported)} == {"supermarkt"}


def test_splits_and_own_transfers_are_left_alone(client, db, acc):
    other = db.insert("accounts", {"name": "Zweites", "kind": "giro", "iban": "DE02120300000000202051"})
    first = _book(db, acc, "Erfundene Person")
    split = _book(db, acc, "Erfundene Person", day="2026-11-03")
    db.insert("splits", {"tx_id": split, "amount_cents": -500, "category_id": _cat(db, "hobby")})
    own = _book(db, acc, "Erfundene Person", -7000, day="2026-11-04", iban="DE02120300000000202051")
    assert other and _row(db, own)["rule_ref"] == "own-iban"
    r = _all(client, db, first, "spenden", overwrite=True)
    assert r["count"] == 1
    assert _row(db, own)["rule_ref"] == "own-iban"


def test_an_own_rule_is_named(client, db, acc):
    db.insert("rules", {"pattern": "dorfladen", "field": "any", "sign": "out", "category_id": _cat(db, "hobby"),
                        "mark_transfer": 0, "priority": 100, "enabled": 1})
    first = _book(db, acc, "Erfundener Dorfladen")
    second = _book(db, acc, "Erfundener Dorfladen", day="2026-11-03")
    r = _all(client, db, first, "supermarkt")
    assert (r["count"], r["rule"]) == (2, "dorfladen")
    assert _key_of(db, second) == "supermarkt"


@pytest.mark.parametrize("who, purpose", [("Kartenzahlung", "Erfundener Laden"), ("PayPal Europe", "ohne Angabe")])
def test_unclear_payee_changes_only_this_booking(client, db, acc, who, purpose):
    first = _book(db, acc, who, purpose=purpose)
    second = _book(db, acc, who, purpose="etwas ganz anderes", day="2026-11-03")
    r = _all(client, db, first, "hobby")
    assert (r["count"], r["payee"]) == (1, None)
    assert (_key_of(db, first), _key_of(db, second)) == ("hobby", "sonstiges")


def test_bad_requests(client, db, acc):
    tx = _book(db, acc, "Erfundener Dorfladen")
    cat = _cat(db, "hobby")
    for bad in ({}, {"category_id": None}, {"category_id": 999999}, {"category_id": cat, "overwrite": "ja"},
                {"category_id": cat, "note": "x"}):
        assert client.put(f"/api/transactions/{tx}/payee-category", json=bad).status_code == 400, bad
    assert client.put("/api/transactions/999999/payee-category", json={"category_id": cat}).status_code == 404


def test_phone_changes_and_counts_only_what_it_sees(client, db, acc, monkeypatch):
    reset_mobile_guards(monkeypatch)
    person = db.insert("persons", {"name": "Erfundene Anna"})
    private = db.insert("accounts", {"name": "Privat", "kind": "giro", "owner_person_id": person})
    seen = _book(db, acc, "Erfundener Dorfladen")
    also = _book(db, acc, "Erfundener Dorfladen", day="2026-11-03")
    hidden = _book(db, private, "Erfundener Dorfladen", day="2026-11-04")
    db.update("transactions", "id", hidden, {"category_id": _cat(db, "hobby"), "category_locked": 1, "rule_ref": "manual"})
    with https_client() as mobile:
        url = f"/api/v1/transactions/{seen}/payee-category"
        body = {"category_id": _cat(db, "supermarkt"), "overwrite": True}
        assert mobile.put(url, json=body).status_code == 401
        headers = paired_headers(mobile)
        r = mobile.put(url, json=body, headers=headers)
        assert r.status_code == 200 and (r.json()["count"], r.json()["kept"]) == (2, 0)
        assert (_key_of(db, also), _key_of(db, hidden)) == ("supermarkt", "hobby")
        assert mobile.put(f"/api/v1/transactions/{hidden}/payee-category", json=body, headers=headers).status_code == 404


@pytest.mark.parametrize("who, key", [
    ("Hannoversche Leben", "versicherungen"), ("KKH Kaufmaennische", "versicherungen"),
    ("Erfundene Sterbegeldversicherung", "versicherungen"), ("ADAC Versicherung AG", "versicherungen"),
    ("Uber Eats", "restaurant"), ("Uber", "oepnv"), ("Flaschenpost SE", "supermarkt"), ("Amazon Fresh", "supermarkt"),
    ("dm Krefeld", "drogerie"), ("VISA BP Station", "laden"), ("SumUp *Mango", "kleidung"),
    ("Globus Baumarkt", "haushalt"), ("Globus", "supermarkt"),
    # Mitten im Namen zählen die kurzen Wörter nicht.
    ("Erfundener Verein bp", "sonstiges"), ("Erfundene Saftbar Mango", "sonstiges"),
])
def test_more_names_are_recognised(db, acc, who, key):
    assert _key_of(db, _book(db, acc, who)) == key


def test_ambiguous_names_do_not_count_in_the_purpose(db, acc):
    assert _key_of(db, _book(db, acc, "Erfundene Person", purpose="Saft Mango und Grill fuer Aida")) == "sonstiges"


def test_money_back_from_a_newly_known_merchant(db, acc):
    assert _key_of(db, _book(db, acc, "Mango Online", 1500)) == "kleidung"


def test_mixed_learning_is_not_passed_on(client, db, acc):
    for who, key, day in (("Erfundener Dorfladen", "hobby", "2"), ("Erfundener Dorfladen Ost", "auto", "3")):
        tx = _book(db, acc, who, day=f"2026-11-0{day}")
        client.patch(f"/api/transactions/{tx}", json={"category_id": _cat(db, key)})
    assert _key_of(db, _book(db, acc, "Erfundener Dorfladen West", day="2026-11-09")) == "sonstiges"


def test_every_builtin_rule_names_a_known_category():
    known = {c[0] for c in categorize.DEFAULT_CATEGORIES}
    assert {r[0] for r in categorize.BUILTIN_RULES} | set(categorize.NAME_TERMS) <= known
    assert set(categorize.MORE_TERMS) <= {r[0] for r in categorize.BUILTIN_RULES}
