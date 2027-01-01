"""HTTP-Routen: Konten, Personen, Teilen und Ausgleich. Aus main.py ausgelagert; main.py bindet sie ein."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Body
from fastapi.responses import Response

from . import (
    account_details,
    allowance,
    audit,
    categorize,
    dispo,
    dispo_zins,
    holdings,
    household,
    landeswaehrung,
    ledger,
    loans,
    marktwert,
    sharing,
    sparrate,
    transfers,
    wertverlust,
)
from .db import get_db, now_iso
from .routes_transactions import _note_tx
from .util import euro
from .web import _changed, _err

router = APIRouter()

# --- Konten ----------------------------------------------------------------------------

ACCOUNT_FIELDS = ("name", "kind", "iban", "bank", "settlement_pattern", "in_forecast", "archived", "sort", "matures_on",
                  "owner_person_id", "allowance_cents", "allowance_interval", "loan_rate_milli", "loan_payment_cents",
                  "loan_balloon_cents", "loan_amount_cents",
                  "loan_start", "loan_down_cents", "depreciation_milli", "loan_asset_id", "asset_details", "local_currency",
                  "saving_cents", "saving_next", "saving_from",
                  "overdraft_cents", "overdraft_rate_milli", "forecast_warn", "everyday_override_cents")


def _clean_account(data: dict) -> dict:
    if data.get("iban"):
        data["iban"] = data["iban"].replace(" ", "").upper()
    if "matures_on" in data:
        value = (data["matures_on"] or "").strip() or None
        if value:
            try:
                date.fromisoformat(value)
            except ValueError:
                _err(400, "Das Datum ist ungültig.")
        data["matures_on"] = value
    if "owner_person_id" in data:
        try:
            data["owner_person_id"] = household.parse_person_id(get_db(), data["owner_person_id"])
        except household.HouseholdError as error:
            _err(error.status, error.message)
    try:
        data.update(loans.clean_terms(data))
    except loans.LoanError as error:
        _err(error.status, error.message)
    try:
        if "loan_asset_id" in data:
            data["loan_asset_id"] = marktwert.check_asset(get_db(), data["loan_asset_id"])
        if "asset_details" in data:
            data["asset_details"] = marktwert.clean_details(data["asset_details"])
    except marktwert.AssetError as error:
        _err(400, str(error))
    return data


def _allowance_rules(existing: dict | None, data: dict) -> dict:
    """Taschengeld, Sparrate und Dispo: Angaben, die nur zu bestimmten Kontoarten gehören."""
    kind = data.get("kind") or (existing or {}).get("kind") or "giro"
    try:
        data.update(dispo.clean(kind, data))
    except dispo.DispoError as error:
        _err(400, str(error))
    if existing and data.get("kind") and data["kind"] not in dispo.KINDS and existing.get("overdraft_cents"):
        # Wird aus dem Girokonto etwas anderes, gilt sein Dispo nicht mehr.
        data.update({"overdraft_cents": None, "overdraft_rate_milli": None})
    dispo.with_source(existing, data)
    try:
        data = landeswaehrung.rules(existing, data)
        if "saving_from" in data:
            data["saving_from"] = sparrate.check_source(get_db(), data["saving_from"], (existing or {}).get("id"))
        return wertverlust.rules(existing, sparrate.rules(existing, allowance.rules(get_db(), existing, data)))
    except (allowance.AllowanceError, sparrate.SavingError, wertverlust.DepreciationError,
            landeswaehrung.CurrencyError) as error:
        _err(400, str(error))


# --- Haushalt ---------------------------------------------------------------

def _household(call, *args):
    try:
        return call(get_db(), *args)
    except household.HouseholdError as error:
        _err(error.status, error.message)


@router.get("/api/changes")
def changes(offset: int = 0, limit: int = 50, actor: str = ""):
    return audit.listing(get_db(), offset, limit, actor or None)


@router.get("/api/persons")
def persons():
    return household.list_persons(get_db())


@router.post("/api/persons")
def create_person(body: dict = Body(...)):
    result = _household(household.create_person, body)
    audit.subject(result.get("name"))
    return result


@router.patch("/api/persons/{pid}")
def update_person(pid: int, body: dict = Body(...)):
    before = get_db().scalar("SELECT name FROM persons WHERE id = ?", (pid,))
    result = _household(household.update_person, pid, body)
    after = result.get("name") if isinstance(result, dict) else None
    audit.subject(f"{before} heißt jetzt {after}" if before and after and before != after else before)
    return result


@router.delete("/api/persons/{pid}")
def delete_person(pid: int):
    audit.subject(get_db().scalar("SELECT name FROM persons WHERE id = ?", (pid,)))
    return _household(household.delete_person, pid)


@router.put("/api/persons/{pid}/budgets/{cid}")
def set_person_budget(pid: int, cid: int, body: dict = Body(...)):
    result = _household(household.set_own_budget, pid, cid, body.get("budget_cents"))
    _note_own_budget(get_db(), pid, result)
    _changed()
    return result


def _note_own_budget(db, person_id, result: dict) -> None:
    person = db.scalar("SELECT name FROM persons WHERE id = ?", (person_id,)) or "?"
    audit.note(f"Eigenes Budget von {person} für „{result['name']}“: "
               + (euro(result["limit_cents"]) if result.get("limit_cents") else "entfernt"))


def _sharing(call, *args):
    try:
        return call(get_db(), *args)
    except sharing.SharingError as error:
        _err(error.status, error.message)


@router.get("/api/household/sharing")
def household_sharing():
    return sharing.overview(get_db())


@router.get("/api/transactions/{tx_id}/share")
def transaction_share(tx_id: int):
    return _sharing(sharing.get_share, tx_id)


@router.put("/api/transactions/{tx_id}/share")
def share_transaction(tx_id: int, body: dict = Body(default={})):
    result = _sharing(sharing.set_share, tx_id, body.get("parts"))
    _note_tx(get_db(), tx_id, "mit dem Haushalt geteilt")
    return result


@router.delete("/api/transactions/{tx_id}/share")
def unshare_transaction(tx_id: int):
    result = _sharing(sharing.clear_share, tx_id)
    _note_tx(get_db(), tx_id, "Teilen aufgehoben")
    return result


@router.post("/api/household/settlements")
def add_settlement(body: dict = Body(...)):
    result = _sharing(sharing.add_settlement, body)
    audit.note(_settlement_text(result))
    return result


def _settlement_text(s: dict) -> str:
    return f"Ausgleichszahlung: {s.get('from')} an {s.get('to')}, {euro(s.get('cents'))}"


@router.delete("/api/household/settlements/{sid}")
def delete_settlement(sid: int):
    _sharing(sharing.delete_settlement, sid)
    return {"ok": True}


@router.get("/api/accounts")
def accounts():
    return ledger.accounts_with_balance(get_db(), include_archived=True)


@router.get("/api/account-categories")
def account_categories():
    return {"items": account_details.categories(get_db())}


@router.post("/api/account-categories", status_code=201)
def create_account_category(body: dict = Body(...)):
    try:
        return account_details.create_category(get_db(), body.get("name"))
    except account_details.AccountDetailsError as error:
        _err(error.status, str(error))


@router.get("/api/accounts/{aid}/image")
def account_image(aid: int):
    image = account_details.image(get_db(), aid)
    if image is None:
        _err(404, "Kein Kontobild vorhanden.")
    return Response(image["data"], media_type=image["content_type"], headers={"X-Content-Type-Options": "nosniff"})


def _account_details(db, body):
    try:
        return account_details.clean(db, body), account_details.decode_image(body.get("account_image"))
    except account_details.AccountDetailsError as error:
        _err(error.status, str(error))


@router.post("/api/accounts")
def create_account(body: dict = Body(...)):
    db = get_db()
    name = (body.get("name") or "").strip()
    if not name:
        _err(400, "Name fehlt.")
    data = {k: body.get(k) for k in ACCOUNT_FIELDS if k in body}
    data.update({"name": name[:60], "created": now_iso()})
    if "sort" not in body:
        data["sort"] = int(db.scalar("SELECT COALESCE(MAX(sort), 0) FROM accounts") or 0) + 1
    if "in_forecast" not in body and data.get("kind") in ledger.SAVINGS_KINDS:
        # Rücklagen, Anlagen und Kredite sind nicht für den Alltag da.
        data["in_forecast"] = 0
    if not (data.get("settlement_pattern") or "").strip():
        # Heißt das Konto nach einer bekannten Karte, gilt ihre Abbuchung auf dem Girokonto als Umbuchung.
        known = categorize.known_settlement(name, data.get("kind"))
        if known:
            data["settlement_pattern"] = known[0]
    details, image = _account_details(db, body)
    with db.tx():
        aid = db.insert("accounts", _allowance_rules(None, _clean_account(data)) | details)
        if image is not None:
            account_details.save_image(db, aid, image)
    audit.subject(name[:60], aid)
    landeswaehrung.ensure(db, data.get("local_currency"))
    categorize.recategorize(db)
    return db.one("SELECT * FROM accounts WHERE id = ?", (aid,))


@router.post("/api/accounts/{aid}/balance-check/reset")
def reset_balance_check(aid: int):
    ledger.reset_balance_checks(get_db(), aid)
    _changed()
    return {"ok": True}


@router.get("/api/networth")
def net_worth():
    return {"history": ledger.net_worth_history(get_db())}


@router.patch("/api/accounts/{aid}")
def update_account(aid: int, body: dict = Body(...)):
    db = get_db()
    existing = db.one("SELECT * FROM accounts WHERE id = ?", (aid,))
    if not existing:
        _err(404, "Konto nicht gefunden.")
    data = _allowance_rules(existing, _clean_account({k: body[k] for k in ACCOUNT_FIELDS if k in body}))
    if (data.get("kind") in ledger.SAVINGS_KINDS and existing["kind"] not in ledger.SAVINGS_KINDS
            and int(bool(data.get("in_forecast", existing["in_forecast"]))) == int(bool(existing["in_forecast"]))):
        # Wird ein Konto zum Spar- oder Tagesgeldkonto, gehört es nicht mehr in den Alltag, außer du stellst es
        # im selben Zug ausdrücklich anders ein.
        data["in_forecast"] = 0
    details, image = _account_details(db, body)
    with db.tx():
        if db.one("SELECT id FROM accounts WHERE id = ?", (aid,)) is None:
            _err(404, "Konto nicht gefunden.")
        db.update("accounts", "id", aid, data | details)
        if "account_image" in body:
            account_details.save_image(db, aid, image)
    renamed = data.get("name") and data["name"] != existing["name"]
    audit.subject(f"{existing['name']} heißt jetzt {data['name']}" if renamed else existing["name"], aid)
    landeswaehrung.ensure(db, data.get("local_currency"))
    if {"settlement_pattern", "iban", "kind", "archived"} & set(data):
        categorize.recategorize(db)
    _changed()
    return {"ok": True}


@router.post("/api/accounts/{aid}/balance")
def set_balance(aid: int, body: dict = Body(...)):
    db = get_db()
    cents = body.get("balance_cents")
    if cents is None:
        _err(400, "Betrag fehlt.")
    on = body.get("date") or date.today().isoformat()
    acc = db.one("SELECT kind FROM accounts WHERE id = ?", (aid,))
    if not acc:
        _err(404, "Konto nicht gefunden.")
    if holdings.has_holdings(db, aid):
        _err(409, "Der Wert dieses Depots ist die Summe seiner Positionen. Ändere die Stückzahl einer Position.")
    cents = ledger.signed_value(acc["kind"], int(cents))
    name = db.scalar("SELECT name FROM accounts WHERE id = ?", (aid,))
    word = "Restschuld" if acc["kind"] == "kredit" else "Wert" if acc["kind"] in ledger.VALUE_KINDS else "Kontostand"
    audit.note(f"{word} von „{name}“ eingetragen: {euro(abs(cents) if acc['kind'] == 'kredit' else cents)}", aid)
    ledger.set_balance_anchor(db, aid, cents, on)
    if acc["kind"] in ledger.VALUE_KINDS:
        ledger.record_valuation(db, aid, cents, on)
    _changed()
    return {"ok": True}


@router.get("/api/accounts/{aid}/forecast")
def account_forecast(aid: int):
    result = dispo.breakdown(get_db(), aid)
    if result is None:
        _err(404, "Kein Girokonto gefunden.")
    return result


@router.get("/api/accounts/{aid}/overdraft-rate")
def overdraft_rate(aid: int, bank: str = ""):
    """Vorschläge für den Dispozins aus dem Netz. Gesucht wird nur nach dem Banknamen, gespeichert wird nichts."""
    account = get_db().one("SELECT kind, bank FROM accounts WHERE id = ?", (aid,))
    if not account or account["kind"] not in dispo.KINDS:
        _err(404, "Kein Girokonto gefunden.")
    try:
        return dispo_zins.for_account(account, bank)
    except ValueError as error:
        _err(400, str(error))


def _transfer(call, *args):
    try:
        return call(get_db(), get_db(), *args)
    except transfers.TransferError as error:
        _err(error.status, error.message)


@router.get("/api/transfers")
def transfer_overview():
    return transfers.overview(get_db())


@router.post("/api/transfers")
def create_transfer(body: dict = Body(...)):
    result = _transfer(transfers.create, body)
    audit.note(transfers.describe(result))
    _changed()
    return result


@router.post("/api/transfers/exclude")
def exclude_transfer(body: dict = Body(...)):
    result = _transfer(transfers.exclude, body)
    audit.note(f"Umbuchung {result['source']} an {result['target']} zählt nicht mehr in der Prognose")
    _changed()
    return result


@router.patch("/api/transfers/{rid}")
def update_transfer(rid: int, body: dict = Body(...)):
    result = _transfer(transfers.update, rid, body)
    audit.note(transfers.describe(result))
    _changed()
    return result


@router.delete("/api/transfers/{rid}")
def delete_transfer(rid: int):
    _transfer(transfers.delete, rid)
    _changed()
    return {"ok": True}


@router.get("/api/accounts/{aid}/loan")
def loan_plan(aid: int, extra_cents: int = 0):
    try:
        return loans.overview(get_db(), aid, extra_cents)
    except loans.LoanError as error:
        _err(error.status, error.message)


@router.get("/api/loans")
def loan_summary():
    """Alle Kredite auf einen Blick, wie in der App: Restschuld, Raten, Ende, Fortschritt."""
    db = get_db()
    return loans.summary(db, db)


@router.get("/api/accounts/{aid}/loan/payees")
def loan_payee_choices(aid: int):
    """Empfänger der Abbuchungen der letzten 120 Tage, an die die Rate gehen könnte.

    Wer genau die Monatsrate bekommen hat, steht vorne, dann wer am häufigsten abbucht."""
    db = get_db()
    acc = db.one("SELECT loan_payment_cents FROM accounts WHERE id = ? AND kind = 'kredit'", (aid,))
    if not acc:
        _err(404, "Kredit nicht gefunden.")
    rows = db.query(
        "SELECT t.id, t.counterparty, t.amount_cents, t.booking_date FROM transactions t JOIN accounts a ON a.id = t.account_id "
        "WHERE a.kind != 'kredit' AND t.amount_cents < 0 AND TRIM(COALESCE(t.counterparty, '')) != '' "
        "AND t.booking_date >= date('now', '-120 days') ORDER BY t.booking_date DESC, t.id DESC")
    payment = acc["loan_payment_cents"] or 0
    seen: dict[str, dict] = {}
    for r in rows:
        key = " ".join(r["counterparty"].lower().split())
        item = seen.setdefault(key, {"transaction_id": r["id"], "counterparty": r["counterparty"], "count": 0,
                                     "last_cents": -r["amount_cents"], "last_date": r["booking_date"], "matches": False})
        item["count"] += 1
        if payment and -r["amount_cents"] == payment:
            item["matches"] = True
    items = sorted(seen.values(), key=lambda i: (not i["matches"], -i["count"], i["counterparty"].lower()))
    return {"items": items[:30]}


@router.put("/api/accounts/{aid}/loan/payee")
def link_loan_payee(aid: int, body: dict = Body(...)):
    """Verknüpft einen Kredit mit dem Empfänger einer Buchung; ``{"transaction_id": null}`` löst die Verknüpfung."""
    db = get_db()
    if set(body) != {"transaction_id"}:
        _err(400, "Erwartet wird genau das Feld transaction_id.")
    tx_id = body["transaction_id"]
    payee = None
    if tx_id is not None:
        row = db.one("SELECT amount_cents, counterparty FROM transactions WHERE id = ?", (tx_id,)) if (
            isinstance(tx_id, int) and not isinstance(tx_id, bool)) else None
        if row is None:
            _err(404, "Buchung nicht gefunden.")
        if row["amount_cents"] >= 0 or not (row["counterparty"] or "").strip():
            _err(400, "Verknüpfen lässt sich nur eine Abbuchung mit Empfänger.")
        payee = row["counterparty"]
    try:
        _name, sentence = loans.link_payee(db, aid, payee)
    except loans.LoanError as error:
        _err(error.status, error.message)
    audit.note(sentence, aid)
    _changed()
    return loans.overview(db, aid)


@router.delete("/api/accounts/{aid}")
def delete_account(aid: int):
    db = get_db()
    gone = db.one("SELECT name, (SELECT COUNT(*) FROM transactions WHERE account_id = ?) AS n FROM accounts WHERE id = ?", (aid, aid))
    if gone:
        # Mit Konto: So sieht den Eintrag am Handy nur, wer das Konto sehen durfte; nach dem Löschen niemand.
        audit.note(f"Konto „{gone['name']}“ gelöscht, mit {gone['n']} Buchungen", aid)
    ledger.delete_account(db, aid)
    categorize.recategorize(db)
    _changed()
    return {"ok": True}
