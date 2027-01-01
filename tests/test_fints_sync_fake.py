"""Der ganze FinTS-Abruf (_sync) gegen eine nachgebaute Bank, ohne Netz und ohne python-fints-Testserver.

Die Bank hier ist erfunden: Konten, IBANs und Buchungen gibt es nicht."""
import threading
import time
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fints.client import FinTSOperations, NeedTANResponse

from kassensturz import fints_sync, ledger

GIRO_IBAN = "DE00123456780000000001"
TAGESGELD_IBAN = "DE00123456780000000002"
DEPOT_IBAN = "DE00123456780000000003"


class TanNeeded(NeedTANResponse):
    def __init__(self, decoupled=False, challenge="Bitte TAN eingeben"):
        self.decoupled = decoupled
        self.challenge = challenge
        self.challenge_html = None
        self.challenge_matrix = None
        self.challenge_hhduc = None


def _tx(days_ago, cents, name, purpose):
    return SimpleNamespace(data={
        "amount": SimpleNamespace(amount=Decimal(cents) / 100, currency="EUR"),
        "date": date.today() - timedelta(days=days_ago),
        "entry_date": date.today() - timedelta(days=days_ago),
        "applicant_name": name, "purpose": purpose,
    })


class FakeBank:
    """Verhält sich wie FinTS3PinTanClient, soweit _sync ihn nutzt."""

    def __init__(self, mechanisms=("942",), media=None, init_tan=None, tan_on=None, ops=True, depot=False):
        self.mechanisms = {k: SimpleNamespace(name=f"Verfahren {k}", decoupled_max_poll_number=None) for k in mechanisms}
        self.current = None
        self.allowed_security_functions = []
        self.selected_tan_medium = None
        self.media = media
        self.init_tan_response = init_tan
        self.tan_on = set(tan_on or ())   # Aufrufe, vor denen die Bank eine TAN will
        self.tans = []
        self.after_tan = [None] if init_tan else []
        self.calls = []
        self.ops = ops
        self.depot = depot
        self.args = None

    # Aufruf wie der echte Konstruktor
    def __call__(self, *args, **kwargs):
        self.args = (args, kwargs)
        return self

    def get_current_tan_mechanism(self):
        return self.current

    def fetch_tan_mechanisms(self):
        self.calls.append("fetch_tan_mechanisms")

    def get_tan_mechanisms(self):
        return self.mechanisms

    def set_tan_mechanism(self, key):
        assert key in self.mechanisms
        self.current = key

    def is_tan_media_required(self):
        return self.media is not None

    def get_tan_media(self):
        return None, self.media

    def set_tan_medium(self, medium):
        self.selected_tan_medium = medium.tan_medium_name

    def __enter__(self):
        self.calls.append("open")
        return self

    def __exit__(self, *exc):
        self.calls.append("close")

    def _maybe_tan(self, name, result):
        if name in self.tan_on:
            self.tan_on.discard(name)
            self.after_tan.append(result)
            return TanNeeded()
        return result

    def send_tan(self, res, tan):
        self.tans.append(tan)
        return self.after_tan.pop(0)

    def get_sepa_accounts(self):
        accounts = [SimpleNamespace(iban=GIRO_IBAN, bic="ERFUNDEN", accountnumber="1", subaccount=None, blz="12345678"),
                    SimpleNamespace(iban=TAGESGELD_IBAN, bic="ERFUNDEN", accountnumber="2", subaccount=None, blz="12345678")]
        if self.depot:
            accounts.append(SimpleNamespace(iban=DEPOT_IBAN, bic="ERFUNDEN", accountnumber="3", subaccount=None,
                                            blz="12345678"))
        return self._maybe_tan("accounts", accounts)

    def get_information(self):
        tx_ops = {FinTSOperations.GET_TRANSACTIONS: True, FinTSOperations.GET_BALANCE: True} if self.ops else {}
        accounts = [
            {"iban": GIRO_IBAN, "type": 1, "product_name": "Girokonto", "supported_operations": tx_ops},
            {"iban": TAGESGELD_IBAN, "type": 10, "product_name": "Tagesgeld", "supported_operations": tx_ops},
        ]
        if self.depot:
            accounts.append({"iban": DEPOT_IBAN, "type": 30, "product_name": "Depot", "account_number": "3",
                             "supported_operations": {FinTSOperations.GET_HOLDINGS: True}})
        return {"bank": {"supported_operations": {FinTSOperations.GET_HOLDINGS: self.depot}}, "accounts": accounts}

    def get_transactions(self, account, start, end):
        self.calls.append(("transactions", account.iban, start))
        if account.iban == GIRO_IBAN:
            rows = [_tx(3, -4599, "Erfundener Supermarkt", "Einkauf"), _tx(1, 250000, "Erfundener Arbeitgeber", "Lohn")]
        else:
            rows = [_tx(2, 1234, "Erfundene Bank", "Zinsen")]
        return self._maybe_tan(("transactions", account.iban), rows)

    def get_balance(self, account):
        cents = 123456 if account.iban == GIRO_IBAN else 500000
        return SimpleNamespace(amount=SimpleNamespace(amount=Decimal(cents) / 100), date=date.today())

    def get_holdings(self, account):
        from fints.segments.depot import HKWPD6

        HKWPD6._fields["account"].type.from_sepa_account(account)  # wie python-fints: braucht ein Land im BIC
        self.calls.append(("holdings", account.accountnumber))
        return []

    def deconstruct(self, including_private=False):
        assert including_private is False  # die PIN darf nie in den gespeicherten Zustand
        return b"erfundener-zustand"


@pytest.fixture()
def bank(db, monkeypatch):
    monkeypatch.setenv("KASSENSTURZ_FINTS_PRODUCT_ID", "ERFUNDENEPRODUKTID")
    fake = FakeBank()
    monkeypatch.setattr(fints_sync, "_recording_client", lambda replies: fake)
    return fake


def _connection(db, **extra):
    return db.one("SELECT * FROM connections WHERE id = ?", (db.insert("connections", {
        "name": "KS-Testbank", "blz": "12345678", "login": "erfunden", "server": "https://bank.invalid/fints", **extra}),))


def _answer(job, *values):
    """Beantwortet die nächsten Fragen des Abrufs nacheinander, wie jemand in der Oberfläche."""
    def run():
        answered = None
        for value in values:
            for _ in range(250):
                question = job.question
                if question and job.state == "waiting" and question["qid"] != answered:
                    answered = question["qid"]
                    job.answer(value)
                    break
                time.sleep(0.02)
    threading.Thread(target=run, daemon=True).start()


def test_first_fetch_creates_accounts_imports_bookings_and_keeps_only_public_state(db, bank):
    conn = _connection(db)
    job = fints_sync.Job(conn["id"], conn["name"])
    summary = fints_sync._sync(job, conn, "00000", None, background=False)

    assert summary["added"] == 3 and len(summary["accounts"]) == 2
    accounts = {a["iban"]: a for a in db.query("SELECT * FROM accounts WHERE connection_id = ?", (conn["id"],))}
    assert accounts[GIRO_IBAN]["kind"] == "giro" and accounts[GIRO_IBAN]["in_forecast"] == 1
    assert accounts[TAGESGELD_IBAN]["kind"] == "tagesgeld" and accounts[TAGESGELD_IBAN]["in_forecast"] == 0
    giro = accounts[GIRO_IBAN]["id"]
    assert db.scalar("SELECT COUNT(*) FROM transactions WHERE account_id = ? AND source = 'fints'", (giro,)) == 2
    # Ohne frühere Buchungen: so weit zurück, wie der Zugang es vorgibt
    first = next(c for c in bank.calls if isinstance(c, tuple) and c[0] == "transactions")
    assert first[2] == date.today() - timedelta(days=365)
    # Einziges TAN-Verfahren wird ohne Frage gewählt; gespeichert wird nur der Zustand ohne PIN
    saved = db.one("SELECT * FROM connections WHERE id = ?", (conn["id"],))
    assert saved["tan_mechanism"] == "942" and saved["client_state"] == b"erfundener-zustand"
    assert "00000" not in str(saved["client_state"])
    args, kwargs = bank.args
    assert args[:3] == ("12345678", "erfunden", "00000") and kwargs["product_id"] == "ERFUNDENEPRODUKTID"


def test_second_fetch_starts_ten_days_before_the_last_booking_and_skips_known_ones(db, bank):
    conn = _connection(db)
    fints_sync._sync(fints_sync.Job(conn["id"], "x"), conn, "00000", None, background=False)
    bank.calls.clear()
    conn = db.one("SELECT * FROM connections WHERE id = ?", (conn["id"],))
    summary = fints_sync._sync(fints_sync.Job(conn["id"], "x"), conn, "00000", None, background=False)
    assert summary["added"] == 0 and summary["skipped"] == 3
    starts = [c[2] for c in bank.calls if isinstance(c, tuple) and c[0] == "transactions"]
    assert starts[0] == date.today() - timedelta(days=1 + 10)


def test_holiday_bookings_with_a_later_date_keep_the_bank_balance(db, bank, monkeypatch):
    """Am Feiertag bucht die Bank sofort, nennt aber den nächsten Bankarbeitstag."""
    def shown():
        return ledger.current_balance(db, db.one("SELECT * FROM accounts WHERE iban = ?", (GIRO_IBAN,)))

    def fetch():
        conn = db.one("SELECT * FROM connections WHERE id = ?", (cid,))
        fints_sync._sync(fints_sync.Job(cid, "x"), conn, "00000", None, background=False)

    cid = _connection(db)["id"]
    fetch()
    assert shown() == 123456
    rows = [_tx(-3, 100000, "Eigenes Konto", "Eingang"), _tx(-3, -150000, "Eigenes Konto", "Ausgang")]
    monkeypatch.setattr(bank, "get_transactions", lambda account, start, end: rows if account.iban == GIRO_IBAN else [])
    monkeypatch.setattr(bank, "get_balance", lambda account: SimpleNamespace(
        amount=SimpleNamespace(amount=Decimal(73456) / 100), date=date.today()))
    fetch()
    assert shown() == 73456


def test_several_tan_mechanisms_are_asked_once_by_hand_but_never_in_the_background(db, bank):
    bank.mechanisms = {"942": SimpleNamespace(name="mobileTAN", decoupled_max_poll_number=None),
                       "946": SimpleNamespace(name="App-Freigabe", decoupled_max_poll_number=60)}
    conn = _connection(db)
    with pytest.raises(fints_sync.UserFacingError, match="TAN-Verfahren"):
        fints_sync._sync(fints_sync.Job(conn["id"], "x"), conn, "00000", None, background=True)

    job = fints_sync.Job(conn["id"], "x")
    seen = []
    orig_ask = job.ask
    job.ask = lambda kind, payload, timeout=300: seen.append(payload) or orig_ask(kind, payload, timeout)
    _answer(job, "946")
    fints_sync._sync(job, conn, "00000", None, background=False)
    assert [o["hint"] for o in seen[0]["options"]] == ["", "App-Freigabe"]
    assert db.scalar("SELECT tan_mechanism FROM connections WHERE id = ?", (conn["id"],)) == "946"


def test_tan_medium_is_picked_from_several_devices(db, bank):
    bank.media = [SimpleNamespace(tan_medium_name="Altes Handy", mobile_number_masked="***11"),
                  SimpleNamespace(tan_medium_name="Neues Handy", mobile_number_masked="***22")]
    conn = _connection(db)
    with pytest.raises(fints_sync.UserFacingError, match="TAN-Medium"):
        fints_sync._sync(fints_sync.Job(conn["id"], "x"), conn, "00000", None, background=True)
    bank.current = None
    job = fints_sync.Job(conn["id"], "x")
    _answer(job, "1")
    fints_sync._sync(job, conn, "00000", None, background=False)
    assert db.scalar("SELECT tan_medium FROM connections WHERE id = ?", (conn["id"],)) == "Neues Handy"


def test_single_or_no_tan_medium_needs_no_question(db, bank):
    conn = _connection(db)
    bank.media = [SimpleNamespace(tan_medium_name="Einziges Handy")]
    fints_sync._sync(fints_sync.Job(conn["id"], "x"), conn, "00000", None, background=True)
    assert bank.selected_tan_medium == "Einziges Handy"
    bank.selected_tan_medium, bank.media = None, []
    fints_sync._sync(fints_sync.Job(conn["id"], "x"), conn, "00000", None, background=True)
    assert bank.selected_tan_medium == ""


def test_tan_at_login_and_before_the_account_list_is_asked_and_sent(db, bank):
    bank.init_tan_response = TanNeeded()
    bank.after_tan = [None]
    bank.tan_on = {"accounts"}
    conn = _connection(db)
    job = fints_sync.Job(conn["id"], "x")
    _answer(job, " 111111 ", "222222")
    summary = fints_sync._sync(job, conn, "00000", None, background=False)
    assert bank.tans == ["111111", "222222"] and summary["added"] == 3
    assert job.question is None


def test_tan_in_the_background_stops_without_waiting(db, bank):
    bank.tan_on = {("transactions", GIRO_IBAN)}
    conn = _connection(db)
    with pytest.raises(fints_sync.UserFacingError, match="von Hand"):
        fints_sync._sync(fints_sync.Job(conn["id"], "x"), conn, "00000", None, background=True)
    assert bank.calls[-1] == "close"  # Dialog wird trotzdem sauber beendet


def test_archived_accounts_and_those_via_open_banking_are_skipped(db, bank, monkeypatch):
    conn = _connection(db)
    fints_sync._sync(fints_sync.Job(conn["id"], "x"), conn, "00000", None, background=False)
    db.execute("UPDATE accounts SET archived = 1 WHERE iban = ?", (TAGESGELD_IBAN,))
    bank.calls.clear()
    fints_sync._sync(fints_sync.Job(conn["id"], "x"), conn, "00000", None, background=False)
    assert [c[1] for c in bank.calls if isinstance(c, tuple) and c[0] == "transactions"] == [GIRO_IBAN]

    monkeypatch.setattr(fints_sync, "via_open_banking", lambda _db, iban: True)
    bank.calls.clear()
    fints_sync._sync(fints_sync.Job(conn["id"], "x"), conn, "00000", None, background=False)
    assert not [c for c in bank.calls if isinstance(c, tuple) and c[0] == "transactions"]


def test_existing_account_with_the_same_iban_is_linked_not_duplicated(db, bank):
    aid = db.insert("accounts", {"name": "Mein Giro", "kind": "giro", "iban": GIRO_IBAN, "currency": "EUR",
                                 "created": "2026-01-01T00:00:00"})
    conn = _connection(db)
    fints_sync._sync(fints_sync.Job(conn["id"], "x"), conn, "00000", None, background=False)
    assert db.scalar("SELECT COUNT(*) FROM accounts WHERE iban = ?", (GIRO_IBAN,)) == 1
    assert db.scalar("SELECT connection_id FROM accounts WHERE id = ?", (aid,)) == conn["id"]


def test_depot_gets_holdings_instead_of_bookings(db, bank):
    bank.depot = True
    conn = _connection(db)
    summary = fints_sync._sync(fints_sync.Job(conn["id"], "x"), conn, "00000", None, background=False)
    assert ("holdings", "3") in bank.calls
    assert not [c for c in bank.calls if isinstance(c, tuple) and c[0] == "transactions" and c[1] == DEPOT_IBAN]
    depot = db.one("SELECT * FROM accounts WHERE connection_id = ? AND kind = 'depot'", (conn["id"],))
    assert depot and any(a["id"] == depot["id"] and a["holdings"] == 0 for a in summary["accounts"])


def test_start_runs_the_whole_fetch_and_saves_the_pin_only_when_asked(db, bank, monkeypatch):
    from kassensturz import secrets_store

    pins = {}
    monkeypatch.setattr(secrets_store, "get_pin", lambda c: pins.get(c))
    monkeypatch.setattr(secrets_store, "set_pin", lambda c, p: pins.__setitem__(c, p))
    conn = _connection(db)
    done = []
    job = fints_sync.start(conn["id"], "00000", save_pin=True, on_done=lambda: done.append(1))
    for _ in range(250):
        if job.state not in ("running", "waiting"):
            break
        time.sleep(0.02)
    assert job.state == "done", job.error
    assert job.result["added"] == 3 and done == [1] and pins == {conn["id"]: "00000"}
    assert db.scalar("SELECT last_status FROM connections WHERE id = ?", (conn["id"],)) == "ok"


def test_harmless_bank_replies_stay_out_of_the_log(caplog):
    from types import SimpleNamespace

    from fints.client import FinTS3Client
    for code in ("3060", "3076", "3920", "9942"):
        FinTS3Client._log_response(None, None, SimpleNamespace(code=code, text="Testtext", parameters=None))
    assert [r.fints_response_code for r in caplog.records] == ["3920", "9942"]
