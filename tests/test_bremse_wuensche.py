"""Restbudget nach einem Kauf und Wunschliste mit Bedenkzeit – nur erfundene Daten."""
import sqlite3
from datetime import date, datetime, timedelta

import pytest
from test_household import pair
from test_mitteilungen import _fetched, _phone, home, sent  # noqa: F401
from test_mobile_write import https_client, reset_mobile_guards

from kassensturz import (
    analytics,
    bremse,
    household,
    kategorien,
    mitteilungen,
    periods,
    services,
    wuensche,
)
from kassensturz import db as dbmod

TODAY = date.today()


@pytest.fixture(autouse=True)
def calendar_month(db):
    periods.set_basis(db, periods.CALENDAR)


def _cat(db, key):
    return db.scalar("SELECT id FROM categories WHERE builtin_key = ?", (key,))


def _budget(db, key, cents):
    db.update("categories", "id", _cat(db, key), {"budget_cents": cents})


def _buy(db, account, cents, key="online", who="KS-Laden", **extra):
    tx = _fetched(db, account, who, -cents)
    db.update("transactions", "id", tx, {"category_id": _cat(db, key), "category_locked": 1, **extra})
    return tx


def _titles(db, person, after=0):
    return [n["title"] for n in mitteilungen.pull(db, person, after)["items"]]


def _days():
    return (periods.bounds(dbmod.get_db(), f"{TODAY:%Y-%m}")[1] - TODAY).days + 1


def _span():
    return "heute" if _days() == 1 else f"{_days()} Tage"


def test_a_purchase_tells_what_is_left_and_for_how_long(db, home, sent):  # noqa: F811
    _budget(db, "shopping", 90_000)
    start = _phone(db, "a", home["anna"])
    _buy(db, home["accounts"]["gemeinsam"], 69_000)
    services.refresh(db)
    services.refresh(db)
    found = [n for n in mitteilungen.pull(db, home["anna"], start["after"])["items"] if n["target"] == "planning"]
    assert [n["title"] for n in found] == [f"Shopping: noch 210,00 € für {_span()}"]
    assert "Neu: 690,00 € bei KS-Laden. Ausgegeben sind 690,00 € von 900,00 €." in found[0]["message"]


def test_the_last_day_counts_as_one(db):
    account = db.insert("accounts", {"name": "KS-Giro", "kind": "giro"})
    _budget(db, "shopping", 10_000)
    for day, expected in ((date(2026, 11, 19), "12 Tage"), (date(2026, 11, 30), "heute")):
        tx = _buy(db, account, 1_000, booking_date=day.isoformat())
        assert bremse.notices(db, None, [tx], day)[0]["title"].endswith(f"für {expected}")


def test_over_budget_is_said_once_and_without_a_minus(db, home, sent):  # noqa: F811
    _budget(db, "shopping", 10_000)
    start = _phone(db, "a", home["anna"])
    _buy(db, home["accounts"]["gemeinsam"], 12_500)
    services.refresh(db)
    services.refresh(db)
    titles = _titles(db, home["anna"], start["after"])
    assert "Shopping: 25,00 € über dem Budget" in titles
    assert not any("überschritten" in t for t in titles)


def test_the_hint_belongs_to_the_salary_month(db, freeze):
    """Gehaltsmonat Januar 2027 beginnt am 30.12.: Ein Budget, das im Dezember schon gerissen war, meldet sich neu."""
    periods.set_basis(db, periods.SALARY)
    account = db.insert("accounts", {"name": "KS-Giro", "kind": "giro"})
    _budget(db, "shopping", 10_000)
    cid = _cat(db, "shopping")
    for day, month in ((date(2026, 12, 20), "2026-12"), (date(2026, 12, 31), "2027-01"), (date(2027, 1, 2), "2027-01")):
        tx = _buy(db, account, 12_500, booking_date=day.isoformat())
        freeze(day)
        hints = [a["key"] for a in services.alerts(db, services.build_summary(db)) if a["key"].startswith("budget:")]
        assert hints == [f"budget:{cid}:{month}"] == [n["covers"] for n in bremse.notices(db, None, [tx], day)]


def test_only_new_spending_of_the_running_month_counts(db, home, sent):  # noqa: F811
    _budget(db, "shopping", 90_000)
    account = home["accounts"]["gemeinsam"]
    before = (TODAY.replace(day=1) - timedelta(days=1)).isoformat()
    ids = [_buy(db, account, 1_000, booking_date=before), _buy(db, account, 1_000, is_transfer=1),
           _buy(db, account, -1_000), _buy(db, account, 1_000, key="supermarkt")]
    assert bremse.notices(db, home["anna"], ids) == []
    assert bremse.notices(db, home["anna"], []) == []


def test_the_switch_and_its_default(db, home, sent):  # noqa: F811
    for key in ("shopping", "kleidung", "lebensmittel"):
        _budget(db, key, 50_000)
    on = {b["name"]: b["brake"] for b in analytics.budgets(db)}
    assert on == {"Shopping": True, "Kleidung & Schuhe": True, "Lebensmittel & Drogerie": False}
    account = home["accounts"]["gemeinsam"]
    ids = [_buy(db, account, 1_000, key="kleidung"), _buy(db, account, 2_000, key="supermarkt")]
    db.update("categories", "id", _cat(db, "shopping"), {"brake": 0})
    db.update("categories", "id", _cat(db, "lebensmittel"), {"brake": 1})
    assert sorted(n["title"].split(":")[0] for n in bremse.notices(db, None, ids)) == ["Kleidung & Schuhe", "Lebensmittel & Drogerie"]


def test_several_purchases_are_one_notice(db, home, sent):  # noqa: F811
    _budget(db, "shopping", 90_000)
    ids = [_buy(db, home["accounts"]["gemeinsam"], c) for c in (1_000, 2_500)]
    found = bremse.notices(db, None, ids)
    assert len(found) == 1 and "2 Käufe für zusammen 35,00 €" in found[0]["message"]


def test_a_split_counts_only_its_part(db, home, sent):  # noqa: F811
    _budget(db, "shopping", 90_000)
    tx = _buy(db, home["accounts"]["gemeinsam"], 5_000, key="supermarkt")
    for key, cents in (("supermarkt", -3_800), ("kleidung", -1_200)):
        db.insert("splits", {"tx_id": tx, "category_id": _cat(db, key), "amount_cents": cents})
    found = bremse.notices(db, home["anna"], [tx])
    assert "Neu: 12,00 €" in found[0]["message"] and "noch 888,00 €" in found[0]["title"]


def test_own_and_household_budgets_stay_apart(db, home, sent):  # noqa: F811
    _budget(db, "shopping", 90_000)
    household.set_own_budget(db, home["anna"], _cat(db, "shopping"), 20_000)
    anna, ben = _phone(db, "a", home["anna"]), _phone(db, "b", home["ben"])
    _buy(db, home["accounts"]["anna"], 5_000, who="KS-GEHEIM")
    services.refresh(db)
    assert any("noch 150,00 €" in t for t in _titles(db, home["anna"], anna["after"]))
    assert not any("Shopping" in t for t in _titles(db, home["ben"], ben["after"]))
    _buy(db, home["accounts"]["gemeinsam"], 10_000)
    services.refresh(db)
    for person, start in ((home["anna"], anna), (home["ben"], ben)):
        assert sum("noch 800,00 €" in t for t in _titles(db, person, start["after"])) == 1


def test_answering_the_category_question_triggers_it(db, home, sent):  # noqa: F811
    _budget(db, "shopping", 90_000)
    shopping = _cat(db, "shopping")
    for n in range(3):
        db.insert("transactions", {"account_id": home["accounts"]["gemeinsam"], "category_id": shopping, "amount_cents": -100,
                                   "booking_date": (TODAY - timedelta(days=60 + n)).isoformat(), "category_locked": 1})
    services.new_auto_transactions(db)
    start = _phone(db, "a", home["anna"])
    _fetched(db, home["accounts"]["gemeinsam"], "Quexolit Nurkens", -4_000)
    services.refresh(db)
    ask = next(n for n in mitteilungen.pull(db, home["anna"], start["after"])["items"] if n["choices"])
    assert not any("Shopping" in t for t in _titles(db, home["anna"], start["after"]))
    mitteilungen.choose(db, home["anna"], ask["id"], shopping)
    assert f"Shopping: noch 860,00 € für {_span()}" in _titles(db, home["anna"], start["after"])


def test_the_switch_over_the_api(client, db, home, sent, monkeypatch):  # noqa: F811
    reset_mobile_guards(monkeypatch)
    phone, shopping = https_client(), _cat(db, "shopping")
    _budget(db, "shopping", 90_000)
    anna = pair(phone, home["anna"])

    def state():
        return phone.get("/api/v1/overview", headers=anna).json()["budgets"][0]["brake"]

    assert state() is True
    assert phone.put(f"/api/v1/budgets/{shopping}/brake", json={"on": "nein"}, headers=anna).status_code == 400
    assert phone.put("/api/v1/budgets/99999/brake", json={"on": False}, headers=anna).status_code == 404
    assert phone.put(f"/api/v1/budgets/{shopping}/brake", json={"on": False}, headers=anna).json() == {"on": False}
    assert state() is False
    assert client.patch(f"/api/categories/{shopping}", json={"brake": 1}).status_code == 400
    assert client.patch(f"/api/categories/{shopping}", json={"brake": True}).status_code == 200
    assert state() is True


# --- Wunschliste ----------------------------------------------------------------

NOON = datetime.combine(TODAY, datetime.min.time()).replace(hour=12)


def _wish(db, person=wuensche.EVERYONE, today=TODAY, **extra):
    wuensche.create(db, {"name": "KS-Kopfhörer", "cents": 8_900, **extra}, person, today)
    return db.scalar("SELECT MAX(id) FROM wishes")


def test_a_wish_is_asked_about_once_after_the_wait(db):
    _budget(db, "shopping", 50_000)
    wish = _wish(db, days=3)
    assert wuensche.overview(db, None)["open"][0]["days_left"] == 3
    assert wuensche.alerts(db, None, NOON + timedelta(days=2)) == []
    due = NOON + timedelta(days=3)
    assert wuensche.alerts(db, None, due.replace(hour=8)) == []  # nicht schon in der Nacht
    first = wuensche.alerts(db, None, due)
    assert first[0]["title"] == "Willst du „KS-Kopfhörer“ noch?" and "89,00 €" in first[0]["text"]
    assert "Shopping" in first[0]["text"]
    wuensche.act(db, wish, "wait", {"days": 5}, None, due.date())
    assert wuensche.alerts(db, None, due) == []
    again = wuensche.alerts(db, None, due + timedelta(days=5))
    assert again[0]["key"] != first[0]["key"]


def test_decisions_and_what_was_not_spent(db):
    kept, bought = _wish(db), _wish(db, cents=1_000)
    wuensche.act(db, kept, "drop", {}, None)
    wuensche.act(db, bought, "bought", {}, None)
    seen = wuensche.overview(db, None)
    assert (seen["open"], seen["saved_cents"], seen["saved_count"], len(seen["closed"])) == ([], 8_900, 1, 2)
    with pytest.raises(wuensche.WishError) as error:
        wuensche.act(db, kept, "bought", {}, None)
    assert error.value.status == 409
    wuensche.act(db, kept, "reopen", {}, None)
    seen = wuensche.overview(db, None)
    assert seen["saved_cents"] == 0 and seen["open"][0]["days_left"] == wuensche.WAIT_DAYS


def test_a_wish_reaches_only_its_person(db, home, sent):  # noqa: F811
    anna, ben = _phone(db, "a", home["anna"]), _phone(db, "b", home["ben"])
    _wish(db, home["anna"], TODAY - timedelta(days=9), name="KS-GESCHENK", days=1)
    _wish(db, None, TODAY - timedelta(days=9), name="KS-SOFA", days=1)
    services.refresh(db)
    services.refresh(db)
    for person, start, names in ((home["anna"], anna, ["GESCHENK", "SOFA"]), (home["ben"], ben, ["SOFA"])):
        items = [n for n in mitteilungen.pull(db, person, start["after"])["items"] if n["target"] == "wishes"]
        assert sorted(n["title"].split("KS-")[1].split("“")[0] for n in items) == names


@pytest.mark.parametrize("bad", [{"name": " "}, {"name": 5}, {"cents": 0}, {"cents": 1.5}, {"cents": True}, {"days": 0},
                                 {"days": 91}, {"category_id": 99_999}, {"category_id": "1"}, {"extra": 1}])
def test_bad_wishes_are_refused(client, bad):
    assert client.post("/api/wishes", json={"name": "X", "cents": 100, **bad}).status_code == 400
    assert client.get("/api/wishes").json()["open"] == []


def test_wishes_over_the_api_stay_private(client, db, home, sent, monkeypatch):  # noqa: F811
    reset_mobile_guards(monkeypatch)
    phone = https_client()
    anna, ben = pair(phone, home["anna"]), pair(phone, home["ben"])
    made = phone.post("/api/v1/wishes", json={"name": "KS-GESCHENK", "cents": 5_000, "days": 7}, headers=anna)
    assert made.status_code == 200
    wish = made.json()["open"][0]["id"]
    # Den Besitzer bestimmt das Handy, nicht die Anfrage.
    stolen = {"name": "X", "cents": 1, "owner_person_id": home["ben"]}
    assert phone.post("/api/v1/wishes", json=stolen, headers=anna).status_code == 400
    assert phone.get("/api/v1/wishes", headers=ben).json()["open"] == []
    assert phone.post(f"/api/v1/wishes/{wish}/drop", json={}, headers=ben).status_code == 404
    assert phone.delete(f"/api/v1/wishes/{wish}", headers=ben).status_code == 404
    assert "KS-GESCHENK" not in phone.get("/api/v1/changes", headers=ben).text
    db.update("wishes", "id", wish, {"remind_on": (TODAY - timedelta(days=1)).isoformat()})
    mine = [a for a in phone.get("/api/v1/overview", headers=anna).json()["alerts"] if a.get("actions") == ["wish"]]
    assert "KS-GESCHENK" in mine[0]["title"]
    assert "KS-GESCHENK" not in phone.get("/api/v1/overview", headers=ben).text
    assert "KS-GESCHENK" in client.get("/api/overview").text
    assert phone.post(f"/api/v1/wishes/{wish}/quatsch", json={}, headers=anna).status_code == 404
    assert phone.post(f"/api/v1/wishes/{wish}/drop", json={}, headers=anna).json()["saved_cents"] == 5_000
    assert phone.delete(f"/api/v1/wishes/{wish}", headers=anna).json()["closed"] == []
    household.update_person(db, home["ben"], {"is_child": True})
    assert phone.get("/api/v1/wishes", headers=ben).status_code == 403
    assert phone.post("/api/v1/wishes", json={"name": "X", "cents": 1}, headers=ben).status_code == 403


def test_wishes_go_with_their_person_and_keep_a_category(db):
    ben = household.create_person(db, {"name": "Ben"})["id"]
    own = db.insert("categories", {"name": "KS-Rad", "kind": "expense", "parent_id": _cat(db, "shopping")})
    _wish(db, ben)
    kept = _wish(db, category_id=own)
    kategorien.delete(db, own)
    household.delete_person(db, ben)
    assert db.query("SELECT id, category_id FROM wishes") == [{"id": kept, "category_id": _cat(db, "shopping")}]


def test_an_old_file_gets_the_column_and_the_table(tmp_path):
    path = tmp_path / "alt.sqlite"
    old = dbmod.Database(path)
    old.insert("categories", {"name": "Alt", "kind": "expense", "budget_cents": 5_000})
    old.close()
    raw = sqlite3.connect(path)
    raw.executescript("ALTER TABLE categories DROP COLUMN brake; DROP TABLE wishes; PRAGMA user_version = 34;")
    raw.close()
    new = dbmod.Database(path)
    assert new.one("SELECT budget_cents, brake FROM categories") == {"budget_cents": 5_000, "brake": None}
    assert new.scalar("SELECT COUNT(*) FROM wishes") == 0
    assert new.scalar("PRAGMA user_version") == dbmod.SCHEMA_VERSION >= 35
    new.close()
