"""Änderungsprotokoll: wer im Haushalt wann was geändert hat.

Jede erfolgreiche Änderung über Home Assistant oder ein gekoppeltes Handy wird ein Eintrag: wann, wer,
was. Was im Hintergrund von selbst passiert (Bankabruf, Taschengeld, automatische Zuordnung), steht
nicht darin; das ist keine Änderung durch eine Person.

Wer: in Home Assistant der angemeldete Benutzer. Den Namen setzt der Supervisor nur bei Anfragen über
Ingress; nur dort wird er geglaubt. Am Handy die Person, der das Gerät gehört, sonst der Gerätename.

Was: ein Satz zur Route („Konto geändert“). Wo die Route mehr weiß, sagt sie es genauer
(„REWE, −23,40 € am 12.11.2026: Kategorie „Lebensmittel““). Was in Formularen steht, wird nie
mitgeschrieben: PINs, Schlüssel und TANs kommen so nie ins Protokoll.

Die Route legt ihre Einträge über ``note`` und ``subject`` ab; geschrieben wird erst, wenn die Anfrage
erfolgreich war (``finish``, aus der Middleware). Ohne laufende Anfrage, etwa in Hintergrundläufen,
tun ``note`` und ``subject`` nichts.
"""
from __future__ import annotations

import contextlib
from contextvars import ContextVar, Token
from datetime import date, datetime, timedelta

from .db import Database, now_iso
from .util import euro

WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
INGRESS_IP = "172.30.32.2"
KEEP_DAYS = 400
KEEP_ROWS = 20_000
MAX_TEXT = 300
MAX_NOTES = 20

# Was eine Route ändert, in einem Satz. Schlüssel: Methode und Pfad, wie die Route ihn deklariert.
LABELS: dict[tuple[str, str], str] = {
    ("POST", "/api/expected"): "Erwarteten Eingang angelegt",
    ("POST", "/api/expected/{item_id}/received"): "Erwarteten Eingang abgehakt",
    ("POST", "/api/expected/{item_id}/drop"): "Erwarteten Eingang abgelegt",
    ("POST", "/api/expected/{item_id}/reopen"): "Erwarteten Eingang wieder geöffnet",
    ("POST", "/api/projects"): "Projekt angelegt",
    ("POST", "/api/projects/unassign"): "Buchungen aus ihrem Projekt genommen",
    ("POST", "/api/projects/{project_id}"): "Projekt geändert",
    ("DELETE", "/api/projects/{project_id}"): "Projekt gelöscht",
    ("POST", "/api/projects/{project_id}/assign"): "Buchungen einem Projekt zugeordnet",
    ("POST", "/api/wishes"): "Wunsch angelegt",
    ("POST", "/api/wishes/{wish_id}/{action}"): "Über einen Wunsch entschieden",
    ("DELETE", "/api/wishes/{wish_id}"): "Wunsch gelöscht",
    ("POST", "/api/planned"): "Geplante Ausgabe angelegt",
    ("POST", "/api/planned/{item_id}"): "Geplante Ausgabe geändert",
    ("POST", "/api/planned/{item_id}/paid"): "Geplante Ausgabe abgehakt",
    ("POST", "/api/planned/{item_id}/drop"): "Geplante Ausgabe gestrichen",
    ("POST", "/api/planned/{item_id}/reopen"): "Geplante Ausgabe wieder geöffnet",
    ("POST", "/api/anomalies/ack"): "Auffälligkeit als geprüft ausgeblendet",
    ("POST", "/api/hints/dismiss"): "Hinweis ausgeblendet",
    ("POST", "/api/forecast/everyday/payee"): "Empfänger im Alltag der Prognose geändert",
    ("POST", "/api/forecast/everyday/fixed"): "Alltag der Prognose festgelegt",
    ("PATCH", "/api/transactions/{tx_id}"): "Buchung geändert",
    ("POST", "/api/transactions/{tx_id}/receipts"): "Beleg hinzugefügt",
    ("DELETE", "/api/receipts/{receipt_id}"): "Beleg gelöscht",
    ("POST", "/api/transactions/{tx_id}/reset"): "Buchung wieder automatisch zugeordnet",
    ("PUT", "/api/transactions/{tx_id}/splits"): "Aufteilung einer Buchung geändert",
    ("PUT", "/api/transactions/{tx_id}/receipt-items"): "Buchung nach Artikeln aufgeteilt",
    ("PUT", "/api/v1/transactions/{tx_id}/receipt-items"): "Buchung nach Artikeln aufgeteilt",
    ("PUT", "/api/transactions/{tx_id}/contract"): "Vertrag einer Buchung geändert",
    ("POST", "/api/transactions/{tx_id}/contract"): "Vertrag aus einer Buchung angelegt",
    ("PUT", "/api/transactions/{tx_id}/payee-category"): "Kategorie für alle Buchungen einer Gegenstelle gesetzt",
    ("POST", "/api/transactions/bulk"): "Mehrere Buchungen geändert",
    ("POST", "/api/triage/accept"): "Vorschläge in „Zuordnen“ übernommen",
    ("POST", "/api/transactions"): "Buchung angelegt",
    ("POST", "/api/categories"): "Kategorie angelegt",
    ("PATCH", "/api/categories/{cid}"): "Kategorie geändert",
    ("DELETE", "/api/categories/{cid}"): "Kategorie gelöscht",
    ("DELETE", "/api/learned/{lid}"): "Gelernte Zuordnung gelöscht",
    ("POST", "/api/rules"): "Regel angelegt",
    ("PATCH", "/api/rules/{rid}"): "Regel geändert",
    ("DELETE", "/api/rules/{rid}"): "Regel gelöscht",
    ("POST", "/api/recategorize"): "Alle Buchungen neu zugeordnet",
    ("POST", "/api/persons"): "Person angelegt",
    ("PATCH", "/api/persons/{pid}"): "Person geändert",
    ("DELETE", "/api/persons/{pid}"): "Person entfernt",
    ("PUT", "/api/persons/{pid}/budgets/{cid}"): "Eigenes Budget geändert",
    ("PUT", "/api/transactions/{tx_id}/share"): "Ausgabe mit dem Haushalt geteilt",
    ("DELETE", "/api/transactions/{tx_id}/share"): "Teilen einer Ausgabe aufgehoben",
    ("POST", "/api/household/settlements"): "Ausgleichszahlung eingetragen",
    ("DELETE", "/api/household/settlements/{sid}"): "Ausgleichszahlung entfernt",
    ("PUT", "/api/lock"): "PIN-Sperre der Weboberfläche geändert",
    ("POST", "/api/accounts"): "Konto angelegt",
    ("POST", "/api/account-categories"): "Kontokategorie angelegt",
    ("POST", "/api/accounts/{aid}/balance-check/reset"): "Hinweis zum Kontostand ausgeblendet",
    ("PATCH", "/api/accounts/{aid}"): "Konto geändert",
    ("POST", "/api/transfers"): "Regelmäßige Umbuchung angelegt",
    ("PATCH", "/api/transfers/{rid}"): "Regelmäßige Umbuchung geändert",
    ("DELETE", "/api/transfers/{rid}"): "Regelmäßige Umbuchung entfernt",
    ("POST", "/api/transfers/exclude"): "Erkannte Umbuchung aus der Prognose genommen",
    ("POST", "/api/accounts/{aid}/balance"): "Kontostand eingetragen",
    ("DELETE", "/api/accounts/{aid}"): "Konto gelöscht",
    ("PUT", "/api/accounts/{aid}/loan/payee"): "Kreditrate verknüpft",
    ("POST", "/api/accounts/{aid}/holdings"): "Depot-Position angelegt",
    ("POST", "/api/v1/accounts/{account_id}/holdings"): "Depot-Position angelegt",
    ("PATCH", "/api/v1/holdings/{holding_id}"): "Depot-Position geändert",
    ("DELETE", "/api/v1/holdings/{holding_id}"): "Depot-Position gelöscht",
    ("PATCH", "/api/holdings/{hid}"): "Depot-Position geändert",
    ("DELETE", "/api/holdings/{hid}"): "Depot-Position gelöscht",
    ("POST", "/api/import/commit"): "Datei importiert",
    ("POST", "/api/import/finanzguru/commit"): "Finanzguru-Export übernommen",
    ("POST", "/api/import/finanzguru/missing"): "Fehlende Buchungen aus Finanzguru übernommen",
    ("POST", "/api/charging/import"): "Ladevorgänge aus Ladecockpit übernommen",
    ("POST", "/api/charging/{session_id}/link"): "Ladevorgang einer Buchung zugeordnet",
    ("POST", "/api/connections"): "Bankzugang angelegt",
    ("PATCH", "/api/connections/{cid}"): "Bankzugang geändert",
    ("POST", "/api/connections/{cid}/reset-tan"): "TAN-Verfahren eines Bankzugangs zurückgesetzt",
    ("DELETE", "/api/connections/{cid}"): "Bankzugang gelöscht",
    ("DELETE", "/api/connections/{cid}/pin"): "Gespeicherte PIN gelöscht",
    ("POST", "/api/connections/{cid}/sync"): "Bankabruf gestartet",
    ("PATCH", "/api/contracts/{key:path}"): "Vertrag geändert",
    ("POST", "/api/contracts"): "Vertrag angelegt",
    ("DELETE", "/api/contracts/{key:path}"): "Vertrag gelöscht",
    ("PUT", "/api/contracts/{key:path}/cancellation-contact"): "Kündigungsweg eines Vertrags eingetragen",
    ("POST", "/api/contracts/{key:path}/cancellation-contact/confirm"): "Kündigungsweg eines Vertrags bestätigt",
    ("POST", "/api/contracts/{key:path}/cancellation-page-evidence"): "Kündigungsseite eines Vertrags festgehalten",
    ("POST", "/api/contracts/{key:path}/cancellation-events"): "Kündigung begonnen",
    ("POST", "/api/contracts/{key:path}/cancellation-events/{event_id}/handoff"): "Kündigung übergeben",
    ("POST", "/api/contracts/{key:path}/cancellation-events/{event_id}/confirm-sent"): "Kündigung als verschickt markiert",
    ("POST", "/api/contracts/{key:path}/cancellation-events/{event_id}/abort"): "Kündigung abgebrochen",
    ("POST", "/api/contracts/{key:path}/cancellation-events/{event_id}/confirm-received"): "Kündigungsbestätigung eingetragen",
    ("POST", "/api/goals"): "Sparziel angelegt",
    ("PATCH", "/api/goals/{gid}"): "Sparziel geändert",
    ("DELETE", "/api/goals/{gid}"): "Sparziel gelöscht",
    ("POST", "/api/budget-strategy"): "Budget-Strategie angewandt",
    ("POST", "/api/v1/budget-strategy"): "Budget-Strategie angewandt",
    ("POST", "/api/budget-strategy/notgroschen"): "Notgroschen angelegt",
    ("POST", "/api/salary-rules"): "Einkommensregel angelegt",
    ("PATCH", "/api/salary-rules/{rid}"): "Einkommensregel geändert",
    ("DELETE", "/api/salary-rules/{rid}"): "Einkommensregel gelöscht",
    ("PUT", "/api/settings"): "Einstellungen geändert",
    ("POST", "/api/payees/separate"): "Empfänger getrennt oder wieder zusammengefasst",
    ("POST", "/api/demo"): "Beispieldaten geladen",
    ("DELETE", "/api/demo"): "Beispieldaten entfernt",
    ("POST", "/api/refresh"): "Aktualisieren angestoßen",
    ("PUT", "/api/eb/config"): "Open-Banking-Zugang eingerichtet",
    ("DELETE", "/api/eb/config"): "Open-Banking-Zugang entfernt",
    ("POST", "/api/eb/complete"): "Bank über Open Banking verbunden",
    ("POST", "/api/eb/sessions/{eb_id}/sync"): "Bankabruf gestartet",
    ("PATCH", "/api/eb/sessions/{eb_id}"): "Open-Banking-Verbindung geändert",
    ("DELETE", "/api/eb/sessions/{eb_id}"): "Open-Banking-Verbindung getrennt",
    ("DELETE", "/api/inbox/{filename}"): "Datei aus dem Eingangsordner gelöscht",
    ("POST", "/api/calendar"): "Zahlungskalender",
    ("POST", "/api/mobile/pairings"): "Kopplungscode für ein Handy erstellt",
    ("DELETE", "/api/mobile/devices/{device_id}"): "Handy widerrufen",
    ("PATCH", "/api/mobile/devices/{device_id}"): "Handy einer Person zugeordnet",
    ("POST", "/api/tax/suggestions/accept"): "Steuer-Vorschläge übernommen",
    ("POST", "/api/tax/suggestions/dismiss"): "Steuer-Vorschlag aus- oder eingeblendet",
    ("PUT", "/api/exemption/joint"): "Sparer-Pauschbetrag geändert",
    ("POST", "/api/exemption/orders"): "Freistellungsauftrag eingetragen",
    ("PUT", "/api/exemption/orders/{order_id}"): "Freistellungsauftrag geändert",
    ("DELETE", "/api/exemption/orders/{order_id}"): "Freistellungsauftrag entfernt",
    ("PUT", "/api/vorabpauschale/position"): "Angaben zur Vorabpauschale geändert",
    ("PUT", "/api/vorabpauschale/church"): "Kirchensteuer für die Vorabpauschale geändert",
    ("POST", "/api/paypal-credit"): "PayPal-Kauf eingetragen",
    ("PATCH", "/api/paypal-credit/{credit_id}"): "PayPal-Kauf geändert",
    ("DELETE", "/api/paypal-credit/{credit_id}"): "PayPal-Kauf entfernt",
    # Vom Handy
    ("POST", "/api/v1/paypal-credit"): "PayPal-Kauf eingetragen",
    ("PATCH", "/api/v1/paypal-credit/{credit_id}"): "PayPal-Kauf geändert",
    ("DELETE", "/api/v1/paypal-credit/{credit_id}"): "PayPal-Kauf entfernt",
    ("POST", "/api/v1/tax/suggestions/accept"): "Steuer-Vorschläge übernommen",
    ("POST", "/api/v1/tax/suggestions/dismiss"): "Steuer-Vorschlag aus- oder eingeblendet",
    ("PUT", "/api/v1/exemption/joint"): "Sparer-Pauschbetrag geändert",
    ("POST", "/api/v1/exemption/orders"): "Freistellungsauftrag eingetragen",
    ("PUT", "/api/v1/exemption/orders/{order_id}"): "Freistellungsauftrag geändert",
    ("DELETE", "/api/v1/exemption/orders/{order_id}"): "Freistellungsauftrag entfernt",
    ("PUT", "/api/v1/vorabpauschale/position"): "Angaben zur Vorabpauschale geändert",
    ("PUT", "/api/v1/vorabpauschale/church"): "Kirchensteuer für die Vorabpauschale geändert",
    ("POST", "/api/v1/sync"): "Bankabruf gestartet",
    ("POST", "/api/v1/sync/answer"): "Rückfrage der Bank beim Abruf beantwortet",
    ("POST", "/api/v1/banks/renew/complete"): "Bankfreigabe erneuert",
    ("POST", "/api/v1/accounts"): "Konto angelegt",
    ("POST", "/api/v1/account-categories"): "Kontokategorie angelegt",
    ("PATCH", "/api/v1/accounts/{account_id}"): "Konto geändert",
    ("POST", "/api/v1/import"): "Datei vom Handy importiert",
    ("POST", "/api/v1/projects"): "Projekt angelegt",
    ("PATCH", "/api/v1/projects/{project_id}"): "Projekt geändert",
    ("POST", "/api/v1/goals"): "Sparziel angelegt",
    ("PATCH", "/api/v1/goals/{goal_id}"): "Sparziel geändert",
    ("DELETE", "/api/v1/goals/{goal_id}"): "Sparziel gelöscht",
    ("POST", "/api/v1/categories"): "Kategorie angelegt",
    ("PATCH", "/api/v1/categories/{category_id}"): "Kategorie geändert",
    ("DELETE", "/api/v1/categories/{category_id}"): "Kategorie gelöscht",
    ("PUT", "/api/v1/rewards"): "Erfolge",
    ("PUT", "/api/v1/notices"): "Mitteilungen der App",
    ("POST", "/api/v1/notices/category"): "Kategorie in der Mitteilung gewählt",
    ("POST", "/api/v1/rewards/challenge"): "Wochen-Challenge begonnen",
    ("DELETE", "/api/v1/rewards/challenge"): "Wochen-Challenge beendet",
    ("DELETE", "/api/v1/learned/{learned_id}"): "Gelerntes vergessen",
    ("PUT", "/api/v1/accounts/{account_id}/value"): "Wert eingetragen",
    ("PUT", "/api/v1/accounts/{account_id}/loan/payee"): "Kreditrate verknüpft",
    ("POST", "/api/v1/accounts/{account_id}/balance-check/reset"): "Hinweis zum Kontostand ausgeblendet",
    ("POST", "/api/v1/transactions"): "Buchung angelegt",
    ("PATCH", "/api/v1/transactions/{tx_id}"): "Buchung geändert",
    ("DELETE", "/api/v1/transactions/{tx_id}"): "Buchung gelöscht",
    ("POST", "/api/v1/transactions/bulk"): "Mehrere Buchungen geändert",
    ("POST", "/api/v1/triage/accept"): "Vorschläge in „Zuordnen“ übernommen",
    ("POST", "/api/v1/rules"): "Regel angelegt",
    ("POST", "/api/v1/payee/separate"): "Empfänger getrennt oder wieder zusammengefasst",
    ("PATCH", "/api/v1/rules/{rule_id}"): "Regel geändert",
    ("DELETE", "/api/v1/rules/{rule_id}"): "Regel gelöscht",
    ("POST", "/api/v1/transactions/{tx_id}/receipts"): "Beleg hinzugefügt",
    ("DELETE", "/api/v1/receipts/{receipt_id}"): "Beleg gelöscht",
    ("PUT", "/api/v1/transactions/{tx_id}/splits"): "Aufteilung einer Buchung geändert",
    ("PUT", "/api/v1/transactions/{tx_id}/share"): "Ausgabe mit dem Haushalt geteilt",
    ("DELETE", "/api/v1/transactions/{tx_id}/share"): "Teilen einer Ausgabe aufgehoben",
    ("POST", "/api/v1/household/settlements"): "Ausgleichszahlung eingetragen",
    ("PUT", "/api/v1/budgets/{category_id}"): "Budget geändert",
    ("PUT", "/api/v1/budgets/own/{category_id}"): "Eigenes Budget geändert",
    ("PATCH", "/api/v1/contracts/{key:path}"): "Vertrag geändert",
    ("POST", "/api/v1/upcoming/change"): "Geplante Zahlung geändert",
    ("POST", "/api/v1/contracts"): "Eintrag von Hand angelegt",
    ("DELETE", "/api/v1/contracts/{key:path}"): "Vertrag gelöscht",
    ("POST", "/api/v1/alerts/ack"): "Auffälligkeit als geprüft ausgeblendet",
    ("PUT", "/api/v1/transactions/{tx_id}/project"): "Projekt einer Buchung geändert",
    ("PUT", "/api/v1/transactions/{tx_id}/contract"): "Vertrag einer Buchung geändert",
    ("POST", "/api/v1/transactions/{tx_id}/contract"): "Vertrag aus einer Buchung angelegt",
    ("PUT", "/api/v1/transactions/{tx_id}/payee-category"): "Kategorie für alle Buchungen einer Gegenstelle gesetzt",
    # Ohne Namen: Das Protokoll sehen alle, ein Wunsch gehört nur seiner Person.
    ("POST", "/api/v1/wishes"): "Wunsch angelegt",
    ("POST", "/api/v1/wishes/{wish_id}/{action}"): "Über einen Wunsch entschieden",
    ("DELETE", "/api/v1/wishes/{wish_id}"): "Wunsch gelöscht",
    ("PUT", "/api/v1/budgets/{category_id}/brake"): "Meldung nach jedem Kauf geändert",
    ("POST", "/api/v1/planned"): "Geplante Ausgabe angelegt",
    ("POST", "/api/v1/transfers"): "Regelmäßige Umbuchung angelegt",
    ("PATCH", "/api/v1/transfers/{rule_id}"): "Regelmäßige Umbuchung geändert",
    ("DELETE", "/api/v1/transfers/{rule_id}"): "Regelmäßige Umbuchung entfernt",
    ("POST", "/api/v1/transfers/exclude"): "Erkannte Umbuchung aus der Prognose genommen",
    ("POST", "/api/v1/planned/{item_id}/{action}"): "Geplante Ausgabe abgehakt oder gestrichen",
    ("POST", "/api/v1/expected"): "Erwarteten Eingang angelegt",
    ("POST", "/api/v1/expected/{item_id}/{action}"): "Erwarteten Eingang abgehakt oder abgelegt",
    ("PUT", "/api/v1/settings"): "Einstellungen geändert",
    ("POST", "/api/v1/persons"): "Person angelegt",
    ("PATCH", "/api/v1/persons/{person_id}"): "Person geändert",
    ("DELETE", "/api/v1/persons/{person_id}"): "Person entfernt",
    ("PUT", "/api/v1/persons/{person_id}/budgets/{category_id}"): "Eigenes Budget geändert",
    ("DELETE", "/api/v1/household/settlements/{settlement_id}"): "Ausgleichszahlung entfernt",
    ("POST", "/api/v1/calendar"): "Zahlungskalender",
    ("DELETE", "/api/v1/devices/{device_id}"): "Handy widerrufen",
    ("POST", "/api/v1/forecast/everyday/payee"): "Empfänger im Alltag der Prognose geändert",
    ("POST", "/api/v1/forecast/everyday/fixed"): "Alltag der Prognose festgelegt",
    ("POST", "/api/v1/hints/dismiss"): "Hinweis ausgeblendet",
    ("PATCH", "/api/v1/planned/{item_id}"): "Geplante Ausgabe geändert",
    ("POST", "/api/v1/transactions/{tx_id}/reset"): "Buchung wieder automatisch zugeordnet",
    ("DELETE", "/api/v1/projects/{project_id}"): "Projekt gelöscht",
    ("POST", "/api/v1/projects/{project_id}/assign"): "Buchungen einem Projekt zugeordnet",
    ("POST", "/api/v1/charging/{session_id}/link"): "Ladevorgang einer Buchung zugeordnet",
    ("PUT", "/api/v1/contracts/{key:path}/details"): "Vertragsdaten geändert",
    ("POST", "/api/v1/contracts/{key:path}/cancellations"): "Kündigung begonnen und an die Mail-App übergeben",
    ("POST", "/api/v1/contracts/{key:path}/cancellations/{event_id}/sent"): "Kündigung als verschickt markiert",
    ("POST", "/api/v1/contracts/{key:path}/cancellations/{event_id}/abort"): "Kündigung abgebrochen",
    ("POST", "/api/v1/contracts/{key:path}/cancellations/{event_id}/received"): "Kündigungsbestätigung eingetragen",
    ("PUT", "/api/v1/contracts/{key:path}/contact"): "Recherchequellen eines Vertrags gespeichert",
    ("POST", "/api/v1/contracts/{key:path}/contact/confirm"): "Kündigungsweg eines Vertrags bestätigt",
    ("DELETE", "/api/v1/accounts/{account_id}"): "Konto gelöscht",
    ("POST", "/api/v1/accounts/{account_id}/show"): "Konto wieder eingeblendet",
    ("POST", "/api/v1/import/commit"): "Datei importiert",
    ("POST", "/api/v1/import/finanzguru/commit"): "Finanzguru-Export vom Handy übernommen",
    ("POST", "/api/v1/import/finanzguru/missing"): "Fehlende Buchungen aus Finanzguru vom Handy übernommen",
    ("POST", "/api/v1/inbox/scan"): "Eingangsordner geprüft",
    ("DELETE", "/api/v1/inbox/{filename}"): "Datei aus dem Eingangsordner gelöscht",
    ("POST", "/api/v1/banks/connect/complete"): "Bank über Open Banking verbunden",
    ("DELETE", "/api/v1/banks/{eb_id}"): "Bankverbindung getrennt",
}

# Anfragen, die nichts ändern, was jemand nachlesen muss: Anmeldung, Vorschauen, Prüfungen, TAN-Antworten.
SKIP: frozenset[tuple[str, str]] = frozenset({
    ("POST", "/api/v1/pair"), ("POST", "/api/v1/auth/refresh"), ("POST", "/api/v1/auth/logout"),
    ("POST", "/api/v1/news/seen"), ("POST", "/api/v1/rewards/seen"), ("POST", "/api/v1/contracts/{key:path}/letter"),
    ("POST", "/api/jobs/{job_id}/answer"), ("POST", "/api/jobs/{job_id}/cancel"),
    ("POST", "/api/import/analyze"), ("POST", "/api/import/remap"), ("POST", "/api/import/finanzguru/preview"),
    ("POST", "/api/inbox/analyze"), ("POST", "/api/inbox/scan"), ("POST", "/api/health/backup-check"), ("POST", "/api/health/restore-rehearsal"), ("POST", "/api/health/external-backup"), ("POST", "/api/import/finanzguru/compare"),
    ("POST", "/api/contracts/{key:path}/cancellation-research"),
    ("POST", "/api/contracts/{key:path}/cancellation-source-check"),
    ("POST", "/api/letter"), ("POST", "/api/eb/auth"), ("POST", "/api/lock/unlock"), ("POST", "/api/lock/lock"), ("POST", "/api/v1/banks/renew"),
    ("POST", "/api/v1/receipts/scan"),
    ("POST", "/api/v1/health/backup-check"), ("POST", "/api/v1/health/restore-rehearsal"), ("POST", "/api/v1/health/external-backup"),
    ("POST", "/api/v1/contracts/{key:path}/research"), ("POST", "/api/v1/contracts/{key:path}/source-check"),
    ("POST", "/api/v1/contracts/{key:path}/page-evidence"),
    ("POST", "/api/v1/import/analyze"), ("POST", "/api/v1/import/remap"), ("POST", "/api/v1/inbox/analyze"),
    ("POST", "/api/v1/import/finanzguru/preview"), ("POST", "/api/v1/import/finanzguru/compare"),
    ("POST", "/api/v1/banks/connect"),
    ("POST", "/api/receipts/scan"),
    # Kurse holen ändert nur Werte, die ohnehin von selbst neu kommen.
    ("POST", "/api/holdings/prices"), ("POST", "/api/v1/holdings/prices"),
    # Ein Gedankenspiel ändert keine Daten.
    ("PUT", "/api/debt-plan"), ("PUT", "/api/v1/debt-plan"),
    ("PUT", "/api/outlook/changes"), ("PUT", "/api/v1/outlook/changes"),
    ("POST", "/api/vorabpauschale/refresh"), ("POST", "/api/v1/vorabpauschale/refresh"),
})

_REQUEST: ContextVar[dict | None] = ContextVar("kassensturz_audit", default=None)


def _header(request, name: str) -> str:
    """Kopfzeile als Text. Der Supervisor schickt Namen als UTF-8; Starlette liest sie als Latin-1."""
    value = (request.headers.get(name) or "").strip()
    with contextlib.suppress(UnicodeEncodeError, UnicodeDecodeError):
        value = value.encode("latin-1").decode("utf-8")
    return " ".join(value.split())[:60]


def begin(request) -> tuple[dict, Token]:
    """Beginnt eine Anfrage. Wer sie stellt, steht vorerst nach der Herkunft fest; ein Handy meldet sich
    erst mit seinem Schlüssel an und trägt sich dann über ``set_device`` ein."""
    peer = request.client.host if request.client else ""
    if request.url.path.startswith("/api/v1/"):
        actor, kind = "Handy", "phone"
    elif getattr(request.state, "web_login_user", None):
        # Eigenständiger Betrieb: an der Weboberfläche mit Benutzername und Passwort angemeldet.
        actor, kind = str(request.state.web_login_user)[:60], "web"
    elif peer == INGRESS_IP:
        actor = (_header(request, "x-remote-user-display-name") or _header(request, "x-remote-user-name")
                 or "Home Assistant")
        kind = "ha"
    else:
        actor, kind = "Lokal", "local"
    holder = {"actor": actor, "kind": kind, "person_id": None, "notes": [], "subject": None, "skip": False}
    return holder, _REQUEST.set(holder)


def end(token: Token) -> None:
    _REQUEST.reset(token)


def set_device(db: Database, device) -> None:
    """Das Handy hat sich angemeldet: seine Person, sonst sein Name."""
    holder = _REQUEST.get()
    if holder is None:
        return
    name = None
    if device.person_id is not None:
        name = db.scalar("SELECT name FROM persons WHERE id = ?", (device.person_id,))
    holder.update({"actor": (name or device.name or "Handy")[:60], "kind": "phone", "person_id": device.person_id})


def note(text: str, account_id: int | None = None) -> None:
    """Ein genauer Eintrag statt des Satzes zur Route. Mehrere Einträge je Anfrage sind möglich."""
    holder = _REQUEST.get()
    if holder is not None and text and len(holder["notes"]) < MAX_NOTES:
        holder["notes"].append((" ".join(str(text).split())[:MAX_TEXT], account_id))


def subject(name: str | None, account_id: int | None = None) -> None:
    """Worum es ging, angehängt an den Satz zur Route: „Projekt angelegt: Urlaub 2027“."""
    holder = _REQUEST.get()
    if holder is not None and name:
        holder["subject"] = (" ".join(str(name).split())[:80], account_id)


def skip() -> None:
    """Die Anfrage hat nichts geändert, etwa ein Speichern ohne neue Werte."""
    holder = _REQUEST.get()
    if holder is not None:
        holder["skip"] = True


def finish(db: Database, holder: dict, method: str, route_path: str) -> int:
    """Schreibt die Einträge einer erfolgreichen Anfrage. Gibt zurück, wie viele es waren."""
    key = (method.upper(), route_path)
    if key in SKIP or holder["skip"]:
        return 0
    rows = list(holder["notes"])
    if not rows:
        label = LABELS.get(key, "Sonstige Änderung")
        if holder["subject"]:
            rows = [(f"{label}: {holder['subject'][0]}", holder["subject"][1])]
        else:
            rows = [(label, None)]
    at = now_iso()
    for text, account_id in rows:
        db.insert("audit_log", {"at": at, "actor": holder["actor"], "actor_kind": holder["kind"],
                                "person_id": holder["person_id"], "text": text, "account_id": account_id,
                                "route": f"{key[0]} {key[1]}"[:120]})
    return len(rows)


def tx_label(tx: dict) -> str:
    """Eine Buchung in wenigen Worten: Gegenseite, Betrag, Tag."""
    name = " ".join(str(tx.get("counterparty") or tx.get("purpose") or "Buchung").split())[:40]
    try:
        day = date.fromisoformat(str(tx.get("booking_date"))[:10]).strftime("%d.%m.%Y")
    except ValueError:
        day = str(tx.get("booking_date") or "")
    return f"{name}, {euro(tx.get('amount_cents'))} am {day}"


def listing(db: Database, offset: int = 0, limit: int = 50, actor: str | None = None) -> dict:
    """Die jüngsten Einträge zuerst, auf Wunsch nur von einer Person oder einem Gerät."""
    limit = max(1, min(int(limit), 200))
    offset = max(0, int(offset))
    where, params = ("WHERE actor = ?", (actor,)) if actor else ("", ())
    items = db.query(f"SELECT id, at, actor, actor_kind, text FROM audit_log {where} ORDER BY id DESC LIMIT ? OFFSET ?",
                     (*params, limit, offset))
    total = db.scalar(f"SELECT COUNT(*) FROM audit_log {where}", params)
    actors = [r["actor"] for r in db.query("SELECT actor, MAX(id) AS last FROM audit_log GROUP BY actor ORDER BY last DESC")]
    return {"items": items, "total": total, "actors": actors}


def prune(db: Database, today: date | None = None) -> None:
    """Hält das Protokoll klein: höchstens gut ein Jahr und 20.000 Einträge."""
    cutoff = datetime.combine((today or date.today()) - timedelta(days=KEEP_DAYS), datetime.min.time()).isoformat()
    db.execute("DELETE FROM audit_log WHERE at < ?", (cutoff,))
    db.execute("DELETE FROM audit_log WHERE id <= (SELECT id FROM audit_log ORDER BY id DESC LIMIT 1 OFFSET ?)", (KEEP_ROWS,))
