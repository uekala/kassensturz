"""Bankabruf per FinTS/HBCI im Hintergrund, mit TAN-Rückfragen über die Oberfläche."""
from __future__ import annotations

import base64
import logging
import threading
import time
import uuid
from datetime import date, timedelta

from . import holdings, ledger, options, secrets_store
from .db import get_db, now_iso
from .importers import row_from_mt940

log = logging.getLogger("kassensturz.fints")

# Rückmeldungen ohne Bedeutung: 3060 ist der Umschlag „Teilweise liegen Warnungen/Hinweise vor“, 3076 sagt, dass
# keine starke Authentifizierung nötig ist. Was dahinter steckt, meldet die Bank mit einem eigenen Code.
HARMLESS_CODES = ("3060", "3076")


def _worth_logging(record: logging.LogRecord) -> bool:
    return getattr(record, "fints_response_code", None) not in HARMLESS_CODES


# Ein Filter gilt nur für den Logger, der die Zeile schreibt, nicht für „fints“ darüber.
logging.getLogger("fints.client").addFilter(_worth_logging)

# FinTS-Kontoarten laut ZKA: 1–9 Giro, 10–19 Spar, 20–29 Festgeld, 50–59 Kreditkarte
def _kind_for(account_type) -> str:
    try:
        t = int(account_type or 1)
    except (TypeError, ValueError):
        return "giro"
    if 10 <= t <= 29:
        return "tagesgeld"
    if 50 <= t <= 59:
        return "kreditkarte"
    return "giro"


def _patch_mt940() -> None:
    """python-fints parst MT940 ohne die Optionen für deutsche Banken – hier nachrüsten."""
    import fints.client

    from .importers import mt940_transactions

    def mt940_to_array(data):
        return mt940_transactions(data.replace("@@", "\r\n").replace("-0000", "+0000"))

    fints.client.mt940_to_array = mt940_to_array


def _patch_credit_line() -> None:
    """python-fints 5.0.1 verwirft die Kreditlinie. Der Name _get_balance muss bleiben:
    nach einer TAN macht die Bibliothek über den Methodennamen weiter."""
    import fints.client

    def _get_balance(self, command_seg, response):
        for resp in response.response_segments(command_seg, "HISAL"):
            balance = resp.balance_booked.as_mt940_Balance()
            if balance is not None:
                balance.line_of_credit = getattr(resp, "line_of_credit", None)
            return balance

    fints.client.FinTS3Client._get_balance = _get_balance


def _line_of_credit_cents(balance) -> int | None:
    """Kreditlinie am Saldo in Cent, nur EUR. Fehlt das Feld, ist das None."""
    credit = getattr(balance, "line_of_credit", None) if balance is not None else None
    if credit is None or getattr(credit, "currency", None) != "EUR":
        return None
    amount = getattr(credit, "amount", None)
    if amount is None:
        return None
    try:
        return round(amount * 100)
    except (TypeError, ValueError, ArithmeticError):
        return None


class JobCancelled(Exception):
    pass


class UserFacingError(Exception):
    pass


class Job:
    def __init__(self, connection_id: int, name: str):
        self.id = uuid.uuid4().hex[:12]
        self.connection_id = connection_id
        self.name = name
        self.state = "running"   # running | waiting | done | error | cancelled
        self.step = "Verbinde mit der Bank …"
        self.question: dict | None = None
        self.result: dict | None = None
        self.error: str | None = None
        # Die Bank erlaubt heute keinen weiteren Abruf; das meldet Kassensturz nicht als Fehler.
        self.limited = False
        self.created = time.time()
        self._event = threading.Event()
        self._answer = None
        self.cancelled = False
        # Was die Bank zuletzt geantwortet hat: (Code, Text). Für die Fehlermeldung, wenn die Anmeldung scheitert.
        self.bank_replies: list[tuple[str, str]] = []

    def public(self) -> dict:
        return {"id": self.id, "connection_id": self.connection_id, "name": self.name, "state": self.state, "step": self.step,
                "question": self.question, "result": self.result, "error": self.error}

    def set_step(self, text: str) -> None:
        self.step = text

    def ask(self, kind: str, payload: dict, timeout: int = 300):
        self._event.clear()
        self.question = {"kind": kind, "qid": uuid.uuid4().hex[:8], **payload}
        self.state = "waiting"
        got = self._event.wait(timeout)
        self.question = None
        if self.cancelled:
            raise JobCancelled()
        if not got:
            raise UserFacingError("Keine Eingabe innerhalb von fünf Minuten – der Abruf wurde abgebrochen.")
        self.state = "running"
        return self._answer

    def wait_external(self, kind: str, payload: dict, seconds: float) -> None:
        """Zeigt einen Hinweis (z. B. „in der App bestätigen") und wartet, bis zu `seconds` oder bis zum Klick."""
        if not self.question or self.question.get("kind") != kind:
            self._event.clear()
            self.question = {"kind": kind, "qid": uuid.uuid4().hex[:8], **payload}
        self.state = "waiting"
        self._event.wait(seconds)
        self._event.clear()
        if self.cancelled:
            raise JobCancelled()

    def clear_question(self) -> None:
        self.question = None
        self.state = "running"

    def answer(self, value) -> None:
        self._answer = value
        self._event.set()

    def cancel(self) -> None:
        self.cancelled = True
        self._event.set()


JOBS: dict[str, Job] = {}
_running: dict[int, str] = {}
_lock = threading.Lock()


# Codes, mit denen eine Bank die Anmeldung selbst ablehnt: falscher Anmeldename oder falsche PIN,
# unbekannter Zugang, gesperrt. Ein weiterer Versuch mit denselben Daten zählt als Fehlversuch.
LOGIN_REJECTED = {"9900", "9910", "9931", "9942", "9210"}


def _rejected_key(connection_id: int) -> str:
    return f"fints_login_rejected:{connection_id}"


def login_rejected(db, connection_id: int) -> str | None:
    """Wann die Bank die Anmeldung mit den gespeicherten Daten zuletzt abgelehnt hat; sonst ``None``."""
    value = db.get_setting(_rejected_key(connection_id))
    return value if isinstance(value, str) and value else None


def clear_login_rejected(db, connection_id: int) -> None:
    if login_rejected(db, connection_id):
        db.set_setting(_rejected_key(connection_id), None)


def _is_login_rejection(exc: Exception, replies: list | None) -> bool:
    from fints.exceptions import FinTSClientPINError, FinTSClientTemporaryAuthError
    if isinstance(exc, (FinTSClientPINError, FinTSClientTemporaryAuthError)):
        return True
    return any(code in LOGIN_REJECTED for code, _text in replies or [])


def start(connection_id: int, pin: str | None, save_pin: bool = False, history_days: int | None = None,
          on_done=None, background: bool = False) -> Job:
    db = get_db()
    conn = db.one("SELECT * FROM connections WHERE id = ?", (connection_id,))
    if not conn:
        raise UserFacingError("Bankzugang nicht gefunden.")
    if not pin and login_rejected(db, connection_id):
        # Mit der gespeicherten PIN nicht noch einmal: Nach wenigen Fehlversuchen sperrt die Bank den Zugang.
        raise UserFacingError("Die Bank hat die letzte Anmeldung abgelehnt. Damit sie den Zugang nicht sperrt, ruft "
                              "Kassensturz hier nicht mehr von selbst ab. Prüfe Anmeldename und PIN und starte den "
                              "Abruf einmal in der Weboberfläche mit eingegebener PIN.")
    with _lock:
        running = _running.get(connection_id)
        if running and JOBS.get(running) and JOBS[running].state in ("running", "waiting"):
            return JOBS[running]
        job = Job(connection_id, conn["name"])
        JOBS[job.id] = job
        _running[connection_id] = job.id
        for jid in [j for j, jb in JOBS.items() if time.time() - jb.created > 3600]:
            JOBS.pop(jid, None)
    pin = pin or secrets_store.get_pin(connection_id)

    def worker():
        try:
            if not pin:
                raise UserFacingError("Bitte gib deine Online-Banking-PIN ein.")
            job.result = _sync(job, conn, pin, history_days, background)
            if save_pin:
                secrets_store.set_pin(connection_id, pin)
            # Nur freigeben, wenn die gespeicherte PIN jetzt stimmt; sonst scheitert der nächste Abruf von selbst wieder.
            if secrets_store.get_pin(connection_id) == pin:
                clear_login_rejected(db, connection_id)
            db.update("connections", "id", connection_id, {"last_sync": now_iso(), "last_status": "ok"})
            job.step = "Fertig"
            job.state = "done"
            if on_done:
                on_done()
        except JobCancelled:
            job.state = "cancelled"
            job.step = "Abgebrochen"
        except Exception as exc:
            job.error = _explain(exc, job.bank_replies)
            # Mit Namen des Bankzugangs: Bei mehreren Banken sagt das Protokoll sonst nicht, welche es war.
            log.warning("FinTS-Abruf %s fehlgeschlagen: %s", conn["name"], exc, exc_info=not isinstance(exc, UserFacingError))
            if job.bank_replies:
                log.warning("Antworten der Bank (%s): %s", conn["name"],
                            "; ".join(f"{code} {text}" for code, text in job.bank_replies))
            if _is_login_rejection(exc, job.bank_replies):
                db.set_setting(_rejected_key(connection_id), now_iso())
            db.update("connections", "id", connection_id, {"last_status": job.error[:200]})
            # Zuletzt: Wer auf den Zustand wartet, sieht dann schon die Sperre.
            job.state = "error"
        finally:
            job.question = None
            if job.state in ("running", "waiting"):
                job.state = "error"
                job.error = job.error or "Abruf fehlgeschlagen."

    threading.Thread(target=worker, name=f"fints-{job.id}", daemon=True).start()
    return job


MAX_BANK_REPLIES = 20
# Die 1822direkt führt Konten unter der Bankleitzahl der Frankfurter Sparkasse (steht in der IBAN),
# erwartet für FinTS aber ihre eigene.
BLZ_1822_IBAN, BLZ_1822_FINTS = "50050201", "50050222"


def bank_access(conn: dict) -> tuple[str, str, str | None]:
    """Bankleitzahl, Anmeldename und Kunden-ID, wie die Bank sie für FinTS erwartet.

    Bei der 1822direkt: die eigene Bankleitzahl statt der aus der IBAN, die Online-Kennung
    (Kundennummer plus Buchstabe) in Großbuchstaben, und keine eigene Kunden-ID. Wer dort seine
    Kundennummer einträgt, bekommt „Benutzer für Kunden nicht bevollmächtigt“ (Code 9210)."""
    blz, login = (conn.get("blz") or "").strip().replace(" ", ""), (conn.get("login") or "").strip()
    customer = (conn.get("customer_id") or "").strip() or None
    if "1822direkt" in (conn.get("server") or "").lower():
        if blz == BLZ_1822_IBAN:
            blz = BLZ_1822_FINTS
        login, customer = login.upper(), None
    return blz, login, customer


def _recording_client(replies: list):
    """Der FinTS-Client, der sich merkt, was die Bank antwortet.

    python-fints protokolliert die Antworten beim Anmelden und Synchronisieren nicht und meldet dann nur
    „Could not find system_id“. Der Grund steht aber in der Antwort der Bank (Code und Text)."""
    from fints.client import FinTS3PinTanClient

    class RecordingClient(FinTS3PinTanClient):
        def _process_response(self, dialog, segment, response):
            code, text = str(getattr(response, "code", "") or ""), " ".join(str(getattr(response, "text", "") or "").split())
            if code and (code, text[:160]) not in replies:
                replies.append((code, text[:160]))
                del replies[:-MAX_BANK_REPLIES]
            return super()._process_response(dialog, segment, response)

    return RecordingClient


def _bank_said(replies: list | None) -> str:
    """Die Fehler der Bank (Codes ab 9000) als Satz, sonst ihre Warnungen (ab 3000)."""
    replies = replies or []
    picked = [r for r in replies if r[0].startswith("9")] or [r for r in replies if r[0].startswith("3")]
    if not picked:
        return ""
    return " Antwort der Bank: " + "; ".join(f"{text or 'ohne Text'} (Code {code})" for code, text in picked[-4:]) + "."


def _explain(exc: Exception, replies: list | None = None) -> str:
    from fints.exceptions import (
        FinTSClientPINError,
        FinTSClientTemporaryAuthError,
        FinTSConnectionError,
        FinTSDialogInitError,
        FinTSSCARequiredError,
    )

    if isinstance(exc, UserFacingError):
        return str(exc)
    said = _bank_said(replies)
    if any(code == "9078" for code, _text in replies or []) and not isinstance(exc, UserFacingError):
        return ("Die Bank kennt die FinTS-Produkt-ID noch nicht (Code 9078). Neue Registrierungen erreichen die Banken einmal "
                "pro Woche, und jede Bank übernimmt sie nach eigenem Zeitplan: wenige Tage bis mehrere Wochen. Prüfe, ob die "
                "ID in der Konfiguration der App genau die 25 Zeichen aus der Mail hat, und versuch es in einigen Tagen "
                "wieder. An PIN und Anmeldename liegt es nicht. Bis dahin: die Bank über Open Banking verbinden, wenn sie dort "
                "gelistet ist, oder die Umsätze als Datei importieren.")
    if any(code == "9210" for code, _text in replies or []) and not isinstance(exc, UserFacingError):
        # 9210 heißt bei der Anmeldung: Diese Bank kennt den Anmeldenamen so nicht.
        return ("Die Bank kennt diesen Zugang nicht." + said + " Prüfe im Bankzugang Bankleitzahl, Anmeldename und "
                "Kundennummer: Manche Banken erwarten für FinTS eine andere Bankleitzahl als die in der IBAN, und das Feld "
                "Kundennummer bleibt meist leer. Bitte nicht mehrfach wiederholen, sonst sperrt die Bank den Zugang.")
    if any(code in ("9900", "9910", "9942") for code, _text in replies or []) and not isinstance(exc, UserFacingError):
        # Die Produkt-ID hat die Bank dann angenommen; abgelehnt hat sie die Zugangsdaten.
        return ("Die Bank hat die Anmeldung abgelehnt." + said + " Meist stimmen Anmeldename oder PIN nicht. Prüfe sie "
                "zuerst auf der Webseite der Bank: Klappt die Anmeldung dort mit genau diesen Daten? Bis du den Abruf "
                "einmal mit eingegebener PIN startest, ruft Kassensturz hier nicht mehr von selbst ab. Bitte nicht "
                "mehrfach wiederholen: Nach wenigen Fehlversuchen sperrt die Bank den Zugang.")
    if isinstance(exc, FinTSClientPINError):
        return ("Die Bank hat die PIN abgelehnt. Prüfe PIN und Anmeldenamen – nach mehreren Fehlversuchen sperrt die Bank "
                "den Zugang." + said)
    if isinstance(exc, FinTSClientTemporaryAuthError):
        return "Der Zugang ist vorübergehend gesperrt. Entsperre ihn im Online-Banking und versuche es dann erneut."
    if isinstance(exc, FinTSSCARequiredError):
        return "Die Bank verlangt eine TAN-Freigabe. Starte den Abruf von Hand, um sie zu bestätigen."
    if isinstance(exc, FinTSConnectionError):
        return "Der FinTS-Server ist nicht erreichbar. Prüfe die Serveradresse in den Einstellungen des Bankzugangs."
    if isinstance(exc, FinTSDialogInitError):
        return "Die Bank hat die Anmeldung abgelehnt. Oft fehlt die Freischaltung für FinTS/HBCI im Online-Banking." + said
    if isinstance(exc, ValueError) and "system_id" in str(exc):
        # Die Bank hat beim ersten Kontakt keine Kennung für dieses Gerät vergeben, also die Anmeldung nicht angenommen.
        return ("Die Bank hat die Anmeldung nicht angenommen." + (said or " Einen Grund hat sie nicht genannt.")
                + " Bitte nicht mehrfach wiederholen: Bei falschen Zugangsdaten sperrt die Bank den Zugang.")
    text = str(exc) or exc.__class__.__name__
    return f"Abruf fehlgeschlagen: {text[:300]}" + (f".{said}" if said else "")


def _challenge_payload(res) -> dict:
    payload = {"text": res.challenge or "Bitte TAN eingeben.", "html": getattr(res, "challenge_html", None)}
    matrix = getattr(res, "challenge_matrix", None)
    if matrix and len(matrix) == 2 and matrix[1]:
        payload["image"] = f"data:{matrix[0]};base64,{base64.b64encode(matrix[1]).decode()}"
    hhduc = getattr(res, "challenge_hhduc", None)
    if hhduc and "image" not in payload:
        try:
            from fints.hhd.flicker import code_to_bitstream

            payload["flicker"] = code_to_bitstream(hhduc)
        except Exception:
            try:
                from fints.utils import decode_phototan_image

                img = decode_phototan_image(hhduc if isinstance(hhduc, bytes) else hhduc.encode("iso-8859-1"))
                payload["image"] = f"data:{img['mime_type']};base64,{base64.b64encode(img['image']).decode()}"
            except Exception:
                pass
    return payload


def _resolve(client, res, job: Job, background: bool):
    from fints.client import NeedTANResponse

    polls = 0
    while isinstance(res, NeedTANResponse):
        if background:
            raise UserFacingError("Die Bank verlangt eine TAN-Freigabe. Öffne Kassensturz und starte den Abruf von Hand.")
        if res.decoupled:
            polls += 1
            if polls > 60:
                raise UserFacingError("Die Freigabe in der Banking-App kam nicht innerhalb von fünf Minuten.")
            job.wait_external("decoupled", {"text": res.challenge or "Bitte bestätige den Zugriff in deiner Banking-App."},
                              5 if polls > 1 else 3)
            res = client.send_tan(res, "")
        else:
            tan = job.ask("tan", _challenge_payload(res))
            job.set_step("Prüfe TAN …")
            res = client.send_tan(res, str(tan or "").strip())
    job.clear_question()
    return res


def _sync(job: Job, conn: dict, pin: str, history_days: int | None, background: bool) -> dict:
    from fints.client import FinTSOperations

    _patch_mt940()
    _patch_credit_line()
    db = get_db()
    product_id = (options.load().get("fints_product_id") or "").strip()
    if not product_id:
        raise UserFacingError("Für den Bankabruf fehlt die FinTS-Produkt-ID. Trage sie in der Konfiguration der App ein, "
                              "ohne Home Assistant als Umgebungsvariable KASSENSTURZ_FINTS_PRODUCT_ID "
                              "(Registrierung kostenlos über fints.org).")
    blz, login, customer = bank_access(conn)
    client = _recording_client(job.bank_replies)(
        blz, login, pin, conn["server"].strip(),
        customer_id=customer, product_id=product_id, product_version=options.VERSION[:5],
        from_data=conn["client_state"] or None,
    )

    _keep_selected_mechanism(client)
    if not client.get_current_tan_mechanism():
        job.set_step("Frage TAN-Verfahren ab …")
        client.fetch_tan_mechanisms()
        mechs = list(client.get_tan_mechanisms().items())
        if len(mechs) == 1:
            client.set_tan_mechanism(mechs[0][0])
        elif len(mechs) > 1:
            if background:
                raise UserFacingError("Das TAN-Verfahren ist noch nicht gewählt. Starte den Abruf einmal von Hand.")
            opts = [{"value": k, "label": str(getattr(m, "name", k)),
                     "hint": "App-Freigabe" if getattr(m, "decoupled_max_poll_number", None) is not None else ""} for k, m in mechs]
            choice = job.ask("choice", {"title": "Welches TAN-Verfahren nutzt du?", "options": opts})
            client.set_tan_mechanism(str(choice))
    try:
        media_needed = client.selected_tan_medium is None and client.is_tan_media_required()
    except KeyError:
        media_needed = False  # Verfahren stammt aus gespeichertem Zustand; Bank meldet erlaubte Verfahren erst im Dialog
    if media_needed:
        job.set_step("Frage TAN-Medien ab …")
        media = client.get_tan_media()[1]
        if len(media) == 1:
            client.set_tan_medium(media[0])
        elif not media:
            client.selected_tan_medium = ""
        else:
            if background:
                raise UserFacingError("Das TAN-Medium ist noch nicht gewählt. Starte den Abruf einmal von Hand.")
            opts = [{"value": str(i), "label": str(m.tan_medium_name), "hint": str(getattr(m, "mobile_number_masked", "") or "")}
                    for i, m in enumerate(media)]
            choice = job.ask("choice", {"title": "Welches Gerät soll die TAN bekommen?", "options": opts})
            client.set_tan_medium(media[int(choice)])

    summary = {"accounts": [], "added": 0, "skipped": 0}
    job.set_step("Melde an …")
    with client:
        if client.init_tan_response:
            client.init_tan_response = _resolve(client, client.init_tan_response, job, background)
        job.set_step("Lade Kontenliste …")
        sepa_accounts = _resolve(client, client.get_sepa_accounts(), job, background)
        info = client.get_information()
        by_iban = {a.get("iban"): a for a in info.get("accounts", []) if a.get("iban")}
        for sa in sepa_accounts:
            meta = by_iban.get(sa.iban, {})
            ops = meta.get("supported_operations") or {}
            if meta and _is_depot(meta):
                continue  # Depots: Bestand statt Umsätze, siehe _sync_depots
            if ops and not (ops.get(FinTSOperations.GET_TRANSACTIONS) or ops.get(FinTSOperations.GET_TRANSACTIONS_XML)):
                continue
            if via_open_banking(db, sa.iban):
                continue
            acc = _ensure_account(db, conn, sa, meta)
            if acc["archived"]:
                continue
            last = db.scalar("SELECT MAX(booking_date) FROM transactions WHERE account_id = ? AND source = 'fints'", (acc["id"],))
            if last:
                start = date.fromisoformat(last) - timedelta(days=10)
            else:
                start = date.today() - timedelta(days=int(history_days or conn["history_days"] or 365))
            job.set_step(f"Lade Umsätze für {acc['name']} …")
            txs = _resolve(client, client.get_transactions(sa, start, date.today()), job, background) or []
            rows = [r for r in (row_from_mt940(getattr(t, "data", t)) for t in txs) if r]
            res_meta = None
            if not ops or ops.get(FinTSOperations.GET_BALANCE, True):
                try:
                    job.set_step(f"Lade Kontostand für {acc['name']} …")
                    bal = _resolve(client, client.get_balance(sa), job, background)
                    if bal is not None and getattr(bal, "amount", None) is not None:
                        cents = round(bal.amount.amount * 100)
                        res_meta = {"balance_cents": cents, "balance_date": (bal.date or date.today()).isoformat()}
                    limit = _line_of_credit_cents(bal)
                    if limit is not None:
                        from . import dispo
                        dispo.from_bank(db, acc["id"], limit)
                except Exception as exc:
                    log.info("Saldo nicht verfügbar: %s", exc)
            r = ledger.import_rows(db, acc["id"], rows, "fints", f"FinTS {conn['name']}", res_meta)
            if res_meta:
                ledger.set_balance_anchor(db, acc["id"], res_meta["balance_cents"], res_meta["balance_date"])
                ledger.check_balance(db, acc["id"], res_meta["balance_cents"])
            summary["accounts"].append({"id": acc["id"], "name": acc["name"], "added": r["added"]})
            summary["added"] += r["added"]
            summary["skipped"] += r["skipped"]
        _sync_depots(job, client, db, conn, info, background, summary, sepa_accounts)
    state = client.deconstruct(including_private=False)
    db.update("connections", "id", conn["id"], {"client_state": state, "tan_mechanism": client.get_current_tan_mechanism(),
                                                "tan_medium": client.selected_tan_medium})
    return summary


def _keep_selected_mechanism(client) -> None:
    """Hält das gespeicherte TAN-Verfahren auch dann gültig, wenn die Bank es im Dialog nicht noch einmal nennt.

    python-fints speichert die erlaubten Verfahren nicht mit und erfährt sie erst aus der Antwort 3920 der Bank.
    Verlangt eine Bank die TAN, bevor sie diese Antwort schickt (Code 9075), suchte python-fints das gewählte
    Verfahren in einer leeren Liste und brach mit ``KeyError: '903'`` ab. Das gewählte Verfahren hat die Bank
    beim ersten Abruf selbst angeboten; schickt sie 3920, gilt wieder ihre Liste."""
    current = client.get_current_tan_mechanism()
    if current and current != "999" and not client.allowed_security_functions:
        client.allowed_security_functions = [current]


def via_open_banking(db, iban: str | None) -> bool:
    """Ob ein Konto seine Umsätze schon über Open Banking bekommt und nicht an einem FinTS-Zugang hängt.

    Dann lässt FinTS es aus. So kann ein FinTS-Zugang nur für das Depot dazukommen (etwa bei der DKB), ohne
    dass die Umsätze des Girokontos doppelt abgerufen werden."""
    return bool(iban) and bool(db.scalar(
        "SELECT 1 FROM accounts WHERE iban = ? AND eb_session_id IS NOT NULL AND connection_id IS NULL", (iban,)))


# FinTS-Kontoarten 30–39: Depot
def _is_depot(meta: dict) -> bool:
    from fints.client import FinTSOperations

    ops = meta.get("supported_operations") or {}
    if ops:
        return bool(ops.get(FinTSOperations.GET_HOLDINGS))
    try:
        return 30 <= int(meta.get("type") or 0) <= 39
    except (TypeError, ValueError):
        return False


def _holding_rows(result) -> list[dict]:
    """Positionen aus der Antwort von ``get_holdings``.

    Ohne TAN liefert python-fints fertige ``Holding``-Einträge. Nach einer TAN-Freigabe kommen dagegen die
    rohen Antwortsegmente (HIWPD) zurück; die werden hier selbst gelesen."""
    from fints.utils import MT535_Miniparser

    parsed = []
    for item in result or []:
        raw = getattr(item, "holdings", None)
        if raw is None:
            parsed.append(item)
            continue
        text = raw.decode("iso-8859-1") if isinstance(raw, bytes) else str(raw)
        lines = text.splitlines()
        if lines and not lines[0].strip():
            del lines[0]
        try:
            parsed.extend(MT535_Miniparser().parse(lines))
        except Exception as exc:
            log.info("Depotbestand nicht lesbar: %s", exc)
    return [row for row in (holdings.from_fints(h) for h in parsed) if row]


def _depot_bic(meta: dict, sepa_accounts) -> str:
    """BIC für die Depotanfrage (HKWPD).

    python-fints liest daraus nur das Länderkennzeichen (Stelle 5–6) für die Kontoverbindung; fehlt der BIC,
    bricht ``get_holdings`` mit ``'NoneType' object is not subscriptable`` ab. Depots stehen meist ohne BIC in
    der Kontenliste, die anderen Konten desselben Zugangs haben aber den BIC der Bank. Sonst reicht ein
    Platzhalter mit dem Land aus IBAN oder Kreditinstitutskennung."""
    from fints.formals import BankIdentifier

    known = BankIdentifier.COUNTRY_ALPHA_TO_NUMERIC
    same_bank = [sa for sa in sepa_accounts or [] if (getattr(sa, "bic", None) or "")[4:6].upper() in known]
    for sa in same_bank:
        if sa.accountnumber == meta.get("account_number"):
            return sa.bic
    if same_bank:
        return same_bank[0].bic
    country = (meta.get("iban") or "")[:2].upper()
    if country not in known:
        numeric = getattr(meta.get("bank_identifier"), "country_identifier", None)
        country = next((a for a, n in known.items() if n == numeric), "DE")
    return f"XXXX{country}XX"


def _depot_label(meta: dict) -> str:
    """Depotnummer gekürzt fürs Protokoll: nur die letzten vier Stellen."""
    number = str(meta.get("account_number") or "")
    return f"Depot …{number[-4:]}" if number else "Depot"


def _sync_depots(job: Job, client, db, conn: dict, info: dict, background: bool, summary: dict,
                 sepa_accounts=None) -> None:
    """Fragt den Bestand aller Depots dieses Zugangs ab (HKWPD) und setzt ihre Positionen.

    Ein Fehler hier hält den Abruf der Umsätze nicht auf; er steht dann in ``summary["depot_errors"]``."""
    from fints.client import FinTSOperations
    from fints.exceptions import FinTSError
    from fints.models import SEPAAccount

    bank_ops = (info.get("bank") or {}).get("supported_operations") or {}
    if bank_ops and not bank_ops.get(FinTSOperations.GET_HOLDINGS):
        return
    for meta in info.get("accounts", []):
        if not _is_depot(meta) or not meta.get("account_number"):
            continue
        ident = meta.get("bank_identifier")
        blz = getattr(ident, "bank_code", None) or bank_access(conn)[0]
        account = SEPAAccount(meta.get("iban"), _depot_bic(meta, sepa_accounts), meta["account_number"],
                              meta.get("subaccount_number"), blz)
        acc = _ensure_depot(db, conn, meta)
        if acc["archived"]:
            continue
        try:
            job.set_step(f"Lade Depotbestand für {acc['name']} …")
            rows = _holding_rows(_resolve(client, client.get_holdings(account), job, background))
        except JobCancelled:
            raise
        except Exception as exc:
            where = f"{conn['name']}, {acc['name']} ({_depot_label(meta)})"
            if isinstance(exc, (FinTSError, UserFacingError)):
                log.warning("Depotbestand %s nicht abgerufen: %s", where, exc)
                error = _explain(exc)
            else:
                # Kein Fehler der Bank, sondern einer beim Bauen oder Lesen der Anfrage: mit Ablauf protokollieren.
                log.warning("Depotbestand %s nicht abgerufen, Fehler in Kassensturz: %s", where, exc, exc_info=True)
                error = (f"Den Depotbestand von {conn['name']} konnte Kassensturz nicht abrufen: ein Fehler im Programm, "
                         f"nicht bei der Bank ({exc.__class__.__name__}: {exc}). Die Umsätze der Konten sind davon nicht "
                         "betroffen.")
            summary.setdefault("depot_errors", []).append({"id": acc["id"], "name": acc["name"], "error": error[:300]})
            continue
        holdings.store_bank(db, acc["id"], rows)
        summary["accounts"].append({"id": acc["id"], "name": acc["name"], "added": 0, "holdings": len(rows)})


def _ensure_depot(db, conn: dict, meta: dict) -> dict:
    """Das Depot zu einer Depotnummer dieses Zugangs; beim ersten Abruf wird es angelegt."""
    ref = f"depot:{meta['account_number']}" + (f":{meta['subaccount_number']}" if meta.get("subaccount_number") else "")
    acc = db.one("SELECT * FROM accounts WHERE connection_id = ? AND fints_ref = ?", (conn["id"], ref))
    if acc:
        return acc
    name = (meta.get("product_name") or "").strip() or "Depot"
    aid = db.insert("accounts", {
        "name": f"{name} {conn['name']}".strip() if conn["name"] not in name else name,
        "kind": "depot", "iban": meta.get("iban") or None, "bank": conn["name"], "connection_id": conn["id"],
        "fints_ref": ref, "currency": meta.get("currency") or "EUR", "in_forecast": 0, "created": now_iso(),
    })
    return db.one("SELECT * FROM accounts WHERE id = ?", (aid,))


def _ensure_account(db, conn: dict, sa, meta: dict) -> dict:
    acc = db.one("SELECT * FROM accounts WHERE connection_id = ? AND iban = ?", (conn["id"], sa.iban))
    if acc:
        return acc
    acc = db.one("SELECT * FROM accounts WHERE iban = ? AND connection_id IS NULL", (sa.iban,))
    kind = _kind_for(meta.get("type"))
    if acc:
        db.update("accounts", "id", acc["id"], {"connection_id": conn["id"]})
        return db.one("SELECT * FROM accounts WHERE id = ?", (acc["id"],))
    name = (meta.get("product_name") or "").strip() or ("Kreditkarte" if kind == "kreditkarte" else "Girokonto")
    aid = db.insert("accounts", {
        "name": f"{name} {conn['name']}".strip() if conn["name"] not in name else name,
        "kind": kind, "iban": sa.iban, "bank": conn["name"], "connection_id": conn["id"], "currency": meta.get("currency") or "EUR",
        "in_forecast": 0 if kind == "tagesgeld" else 1, "created": now_iso(),
    })
    return db.one("SELECT * FROM accounts WHERE id = ?", (aid,))


def answer(job_id: str, value) -> Job | None:
    job = JOBS.get(job_id)
    if job:
        job.answer(value)
    return job


def cancel(job_id: str) -> Job | None:
    job = JOBS.get(job_id)
    if job:
        job.cancel()
    return job


# Vorbelegte FinTS-Server (bitte im Zweifel bei der Bank prüfen)
BANK_PRESETS = [
    {"name": "ING", "blz": "50010517", "server": "https://fints.ing.de/fints/"},
    {"name": "DKB", "blz": "12030000", "server": "https://fints.dkb.de/fints"},
    {"name": "comdirect", "blz": "", "server": "https://fints.comdirect.de/fints"},
    {"name": "1822direkt", "blz": "50050222", "server": "https://fints.1822direkt.com/fints/hbci"},
    {"name": "Volksbank / Raiffeisenbank (Atruvia)", "blz": "", "server": "https://fints1.atruvia.de/cgi-bin/hbciservlet"},
    {"name": "Sparkasse", "blz": "", "server": ""},
]
