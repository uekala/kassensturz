"""Kreditkartenrechnungen, die du selbst überweist: Erinnerung vor der Frist, erledigt mit der Zahlung.

Bei der Advanzia-Karte (gebührenfrei.de) bucht niemand den Rechnungsbetrag ab. Wer ihn nicht bis zur Frist
überweist, zahlt Zinsen. Beim Import der Monatsabrechnung als PDF merkt sich Kassensturz Betrag und Frist und
erinnert ein paar Tage vorher, am Tag davor und am Tag selbst.

Als bezahlt gilt die Rechnung, sobald seit dem Rechnungsdatum genug Geld angekommen ist: Gutschriften auf dem
Kartenkonto oder Überweisungen von einem anderen Konto, deren Empfänger oder Verwendungszweck nach Advanzia oder
gebührenfrei.de aussehen. Beide Seiten zählen getrennt, denn dieselbe Zahlung steht oft auf beiden Konten.
"""
from __future__ import annotations

from datetime import date

from .db import Database, now_iso
from .util import euro, norm

# An diesen Tagen vor der Frist kommt eine Erinnerung; 0 ist der Tag selbst.
REMIND_DAYS = (5, 1, 0)
# Wörter, an denen eine Überweisung an die Karte zu erkennen ist (nach util.norm).
PAYEE_WORDS = ("advanzia", "gebuhrenfrei", "gebuehrenfrei", "gebührenfrei")
# Kleine Rundungsunterschiede gelten noch als bezahlt.
TOLERANCE_CENTS = 100


def record(db: Database, account_id: int, bill: dict | None) -> int | None:
    """Merkt sich eine Rechnung aus einer importierten Abrechnung. Dieselbe Abrechnung noch einmal ändert nichts."""
    if not bill:
        return None
    existing = db.one("SELECT id FROM card_bills WHERE account_id = ? AND statement_date = ?",
                      (account_id, bill["statement_date"]))
    if existing:
        return int(existing["id"])
    bill_id = db.insert("card_bills", {
        "account_id": account_id, "statement_date": bill["statement_date"], "due_date": bill["due_date"],
        "due_estimated": 1 if bill.get("due_estimated") else 0, "cents": int(bill["cents"]), "status": "open",
        "created": now_iso()})
    # Eine neue Abrechnung löst die ältere ab: Ihr Betrag steht im neuen Saldo schon mit drin.
    db.execute("UPDATE card_bills SET status = 'replaced' WHERE account_id = ? AND status = 'open' AND "
               "statement_date < ?", (account_id, bill["statement_date"]))
    settle(db)
    return bill_id


def _paid(db: Database, bill: dict) -> int:
    on_card = db.scalar("SELECT COALESCE(SUM(amount_cents), 0) FROM transactions WHERE account_id = ? AND "
                        "amount_cents > 0 AND booking_date > ?", (bill["account_id"], bill["statement_date"]))
    from_bank = 0
    for row in db.query("SELECT amount_cents, counterparty, purpose FROM transactions WHERE account_id != ? AND "
                        "amount_cents < 0 AND booking_date >= ?", (bill["account_id"], bill["statement_date"])):
        text = norm(f"{row['counterparty'] or ''} {row['purpose'] or ''}")
        if any(word in text for word in PAYEE_WORDS):
            from_bank -= row["amount_cents"]
    return max(int(on_card or 0), from_bank)


def settle(db: Database, today: date | None = None) -> int:
    """Hakt bezahlte Rechnungen ab. Gibt zurück, wie viele es waren."""
    today = today or date.today()
    done = 0
    for bill in db.query("SELECT * FROM card_bills WHERE status = 'open'"):
        paid = _paid(db, bill)
        if paid >= bill["cents"] - TOLERANCE_CENTS:
            db.execute("UPDATE card_bills SET status = 'paid', paid_cents = ?, closed_on = ? WHERE id = ?",
                       (paid, today.isoformat(), bill["id"]))
            done += 1
        elif paid != (bill["paid_cents"] or 0):
            db.execute("UPDATE card_bills SET paid_cents = ? WHERE id = ?", (paid, bill["id"]))
    return done


def open_bills(db: Database) -> list[dict]:
    return db.query("SELECT b.*, a.name AS account_name, a.owner_person_id FROM card_bills b "
                    "JOIN accounts a ON a.id = b.account_id WHERE b.status = 'open' AND a.archived = 0 "
                    "ORDER BY b.due_date")


def alerts(db: Database, today: date | None = None) -> list[dict]:
    """Erinnert vor der Frist und meldet eine überfällige Rechnung."""
    today = today or date.today()
    settle(db, today)
    out = []
    for bill in open_bills(db):
        due = date.fromisoformat(bill["due_date"])
        days = (due - today).days
        if days > REMIND_DAYS[0]:
            continue
        rest = max(0, bill["cents"] - (bill["paid_cents"] or 0))
        amount = euro(rest)
        paid_note = f" Angekommen sind schon {euro(bill['paid_cents'])}." if bill["paid_cents"] else ""
        estimated = " (geschätzt: drei Wochen nach der Abrechnung)" if bill["due_estimated"] else ""
        base = {"level": "warning", "card_bill": int(bill["id"]), "account": int(bill["account_id"]),
                "owner_person_id": bill["owner_person_id"]}
        if days < 0:
            out.append({**base, "key": f"card-bill:{bill['id']}:overdue",
                        "title": f"{bill['account_name']}: Rechnung überfällig",
                        "text": f"{amount} sollten bis {due:%d.%m.}{estimated} überwiesen sein; eine Zahlung sieht "
                                f"Kassensturz noch nicht. Sonst fallen Zinsen an.{paid_note}"})
            continue
        stage = min(d for d in REMIND_DAYS if days <= d)
        when = "heute" if days == 0 else "morgen" if days == 1 else f"in {days} Tagen, am {due:%d.%m.}"
        out.append({**base, "key": f"card-bill:{bill['id']}:{stage}",
                    "title": f"{bill['account_name']}: Rechnung überweisen",
                    "text": f"{amount} bis {when}{estimated} überweisen, damit keine Zinsen anfallen.{paid_note}"})
    return out

