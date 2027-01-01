"""Buchungen speichern, Duplikate vermeiden, Kontostände berechnen."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta

from . import categorize, dispo, landeswaehrung
from .db import Database, now_iso
from .util import counterparty_key, tx_hash

TX_COLUMNS = ("booking_date", "value_date", "amount_cents", "currency", "counterparty", "counterparty_iban", "purpose",
              "booking_text", "creditor_id", "mandate_ref", "end_to_end")


def import_rows(db: Database, account_id: int, rows: list[dict], source: str, filename: str | None = None,
                meta: dict | None = None) -> dict:
    """Speichert neue Buchungen. Überlappende Zeiträume werden erkannt: pro (Tag, Betrag) wird nur der
    Überschuss gegenüber dem Bestand eingefügt – so stören auch Mischungen aus FinTS und CSV nicht."""
    rows = [r for r in rows if r.get("booking_date") and r.get("amount_cents")]
    added_ids: list[int] = []
    skipped = 0
    if any(r.get("paypal_report") for r in rows):
        rows, skipped = _paypal_report_rows(db, account_id, rows)
    if rows:
        first = min(r["booking_date"] for r in rows)
        last = max(r["booking_date"] for r in rows)
        existing = db.query(
            "SELECT booking_date, amount_cents, hash FROM transactions WHERE account_id = ? AND booking_date BETWEEN ? AND ?",
            (account_id, first, last),
        )
        have_counts: dict[tuple, Counter] = defaultdict(Counter)
        for e in existing:
            have_counts[(e["booking_date"], e["amount_cents"])][e["hash"]] += 1
        groups: dict[tuple, list[dict]] = defaultdict(list)
        for r in rows:
            r["hash"] = tx_hash(account_id, r["booking_date"], r["amount_cents"], r.get("counterparty"), r.get("purpose"))
            groups[(r["booking_date"], r["amount_cents"])].append(r)
        with db.tx():
            import_id = db.insert("imports", {"account_id": account_id, "source": source, "filename": filename, "created": now_iso(),
                                               "added": 0, "skipped": 0})
            created = now_iso()
            for key, group in groups.items():
                # Zuerst exakte Hashes zuordnen und jedes vorhandene Vorkommen nur einmal verbrauchen.
                # Übrige Zeilen mit gleichem Tag und Betrag behalten den alten unscharfen Rückfall
                # (z. B. geänderter Händlertext zwischen FinTS- und CSV-Importen).
                available = have_counts.get(key, Counter()).copy()
                unmatched = []
                exact_matches = 0
                for r in group:
                    if available[r["hash"]] > 0:
                        available[r["hash"]] -= 1
                        exact_matches += 1
                    else:
                        unmatched.append(r)
                fuzzy_matches = min(len(unmatched), sum(available.values()))
                to_insert = unmatched[fuzzy_matches:]
                for r in to_insert:
                    data = {c: r.get(c) for c in TX_COLUMNS}
                    data.update({"account_id": account_id, "source": source, "import_id": import_id, "hash": r["hash"], "created": created})
                    added_ids.append(db.insert("transactions", data))
                skipped += exact_matches + fuzzy_matches
            db.update("imports", "id", import_id, {"added": len(added_ids), "skipped": skipped})
        categorize.recategorize(db, added_ids)
    if meta and meta.get("balance_cents") is not None and meta.get("balance_date"):
        set_balance_anchor(db, account_id, meta["balance_cents"], meta["balance_date"], only_if_newer=True)
    return {"added": len(added_ids), "skipped": skipped, "ids": added_ids}


# So weit darf die Bank den Buchungstag einer Buchung nachträglich verschieben.
MOVED_DAYS = 5
# Ändert sich dabei auch der Name ganz (etwa „Deutsche Post“ zu „DHL“), muss es enger beieinander liegen.
RENAMED_DAYS = 2
# Alles, was an einer Buchung hängen kann. Daran wird beim Aufräumen nichts gelöscht.
_TX_LINKS = (("splits", "tx_id"), ("receipts", "tx_id"), ("tx_shares", "tx_id"), ("project_tx", "tx_id"),
             ("contract_links", "tx_id"), ("charging_sessions", "tx_id"), ("planned_expenses", "paid_tx_id"),
             ("expected_incomes", "tx_id"), ("expected_incomes", "received_tx_id"))


def _untouched(db: Database, tx: dict) -> bool:
    """Ob an einer Buchung nichts von Hand hängt: eigene Kategorie, Notiz, Steuerart, Garantie, Beleg, Aufteilung."""
    if tx["category_locked"] or tx["note"] or tx["tax_kind"] or tx["warranty_until"]:
        return False
    return not any(db.scalar(f"SELECT 1 FROM {table} WHERE {column} = ? LIMIT 1", (tx["id"],)) for table, column in _TX_LINKS)


def follow_moved_dates(db: Database, account_id: int, rows: list[dict], since: date) -> dict:
    """Erkennt Buchungen wieder, deren Buchungstag die Bank seit dem letzten Abruf geändert hat.

    Manche Banken (etwa C24 bei Kartenzahlungen) melden einen Umsatz erst mit vorläufigem und später mit
    endgültigem Buchungstag. ``import_rows`` vergleicht Tag und Betrag und hielte ihn für einen neuen.
    Maßgeblich ist, was die Bank jetzt meldet: Fehlt eine gespeicherte Buchung ab ``since`` in ihrer Liste
    und steht dort dieselbe (Betrag, Empfänger) an einem nahen Tag, ist es ein und derselbe Umsatz.
    Oft wechselt dabei der Händlername („dm“ wird zu „DM DROGERIE SAGT DANKE“). Dann reicht das gleiche erste
    Wort, bei ganz anderem Namen nur ein eindeutiger Treffer kurz danach. Meldet die Bank beide, bleiben beide stehen."""
    # Auch Buchungen kurz vor ``since`` belegen ihre Zeile in der Bankliste, sonst hielte sie jemand für frei.
    stored = db.query("SELECT id, booking_date, amount_cents, counterparty, source, category_locked, note, tax_kind, warranty_until "
                      "FROM transactions WHERE account_id = ? AND booking_date >= ? ORDER BY booking_date, id",
                      (account_id, (since - timedelta(days=MOVED_DAYS)).isoformat()))
    listed: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        if r.get("booking_date") and r.get("amount_cents"):
            listed[(r["booking_date"], r["amount_cents"])].append(r)

    # Was gespeichert ist und noch gemeldet wird: erst mit gleichem Empfänger, dann wie beim Import nach Tag und Betrag.
    present, gone = [], stored
    for same_payee in (True, False):
        rest = []
        for tx in gone:
            pool = listed.get((tx["booking_date"], tx["amount_cents"]), [])
            hit = next((r for r in pool if not same_payee
                        or counterparty_key(r.get("counterparty")) == counterparty_key(tx["counterparty"])), None)
            if hit is None:
                rest.append(tx)
            else:
                pool.remove(hit)
                present.append(tx)
        gone = rest
    def may_change(tx: dict) -> bool:
        return tx["source"] == "openbanking" and tx["booking_date"] >= since.isoformat()

    gone = [tx for tx in gone if may_change(tx)]
    fresh = [r for pool in listed.values() for r in pool]

    def first_word(name: str | None) -> str:
        return counterparty_key(name).partition(" ")[0]

    def nearest(tx: dict, candidates: list[dict], match) -> dict | None:
        day = date.fromisoformat(tx["booking_date"])
        near = [(abs((date.fromisoformat(c["booking_date"]) - day).days), i) for i, c in enumerate(candidates)
                if c["amount_cents"] == tx["amount_cents"] and match(tx, c)]
        gap, i = min(near, default=(MOVED_DAYS + 1, -1))
        return candidates.pop(i) if gap <= MOVED_DAYS else None

    def by_payee(tx: dict, c: dict) -> bool:
        return bool(key := counterparty_key(tx["counterparty"])) and counterparty_key(c.get("counterparty")) == key

    def by_first_word(tx: dict, c: dict) -> bool:
        return bool(word := first_word(tx["counterparty"])) and first_word(c.get("counterparty")) == word

    def by_single_candidate(tx: dict, c: dict) -> bool:
        def near(x: dict, y: dict) -> bool:
            gap = (date.fromisoformat(y["booking_date"]) - date.fromisoformat(x["booking_date"])).days
            return x["amount_cents"] == y["amount_cents"] and 0 <= gap <= RENAMED_DAYS
        return near(tx, c) and sum(near(tx, y) for y in fresh + twins) == 1 and sum(near(x, c) for x in gone) == 1

    moved = removed = 0
    twins = [tx for tx in present if may_change(tx)]
    with db.tx():
        # Erst die sicheren Treffer, damit ein ähnlicher Name keinem genauen die Buchung wegnimmt.
        for match in (by_payee, by_first_word, by_single_candidate):
            rest = []
            for tx in gone:
                if (r := nearest(tx, fresh, match)) is not None:
                    db.update("transactions", "id", tx["id"], {
                        "booking_date": r["booking_date"], "value_date": r.get("value_date"),
                        "hash": tx_hash(account_id, r["booking_date"], r["amount_cents"], r.get("counterparty"), r.get("purpose"))})
                    moved += 1
                elif _untouched(db, tx) and (twin := nearest(tx, twins, match)) is not None:
                    # Altlast: Der Umsatz steht schon mit neuem Tag da, der alte Eintrag blieb übrig.
                    # Eine offene Frage nach der Kategorie auf dem Handy gilt dann für die Buchung, die bleibt.
                    db.execute("UPDATE phone_notices SET tx_id = ? WHERE tx_id = ?", (twin["id"], tx["id"]))
                    db.execute("DELETE FROM transactions WHERE id = ?", (tx["id"],))
                    # Hat ein Selbsttest sie schon mitgezählt, gleicht der nächste das wieder aus.
                    if db.scalar("SELECT 1 FROM balance_checks WHERE account_id = ? AND last_tx_id < ? LIMIT 1", (account_id, tx["id"])):
                        note_backfill(db, account_id, tx["amount_cents"])
                    removed += 1
                else:
                    rest.append(tx)
            gone = rest
    return {"moved": moved, "removed": removed}


# So weit liegen Buchungstage im PayPal-Bericht und im Bankabruf höchstens auseinander.
PAYPAL_REPORT_DAYS = 2


def _paypal_report_rows(db: Database, account_id: int, rows: list[dict]) -> tuple[list[dict], int]:
    """Der PayPal-Aktivitätsbericht auf einem Konto, das selbst abruft: Er soll nur nachtragen, was der Abruf nicht
    bringt, etwa Käufe mit „Später bezahlen“. Die Finanzierungszeilen (siehe importers.PAYPAL_LEG) fallen weg, und
    eine Zeile gilt schon als vorhanden, wenn der Abruf denselben Betrag bis zu zwei Tage daneben hat.

    Ohne eigenen Abruf bleibt alles: Dann ergibt erst der ganze Bericht den Kontostand."""
    acc = db.one("SELECT eb_uid, connection_id, fints_ref FROM accounts WHERE id = ?", (account_id,))
    automatic = bool(acc and (acc["eb_uid"] or (acc["connection_id"] and acc["fints_ref"])))
    rows = [{k: v for k, v in r.items() if k not in ("paypal_report", "paypal_leg")} | {"_leg": r.get("paypal_leg")}
            for r in rows]
    if not automatic:
        return [{k: v for k, v in r.items() if k != "_leg"} for r in rows], 0
    keep = [r for r in rows if not r["_leg"]]
    skipped = len(rows) - len(keep)
    if not keep:
        return [], skipped
    lo = (date.fromisoformat(min(r["booking_date"] for r in keep)) - timedelta(days=PAYPAL_REPORT_DAYS)).isoformat()
    hi = (date.fromisoformat(max(r["booking_date"] for r in keep)) + timedelta(days=PAYPAL_REPORT_DAYS)).isoformat()
    pool: dict[int, list[date]] = defaultdict(list)
    for e in db.query("SELECT booking_date, amount_cents FROM transactions WHERE account_id = ? "
                      "AND booking_date BETWEEN ? AND ?", (account_id, lo, hi)):
        pool[e["amount_cents"]].append(date.fromisoformat(e["booking_date"]))
    out = []
    for r in sorted(keep, key=lambda x: x["booking_date"]):
        day = date.fromisoformat(r["booking_date"])
        near = sorted((abs((d - day).days), d) for d in pool.get(r["amount_cents"], [])
                      if abs((d - day).days) <= PAYPAL_REPORT_DAYS)
        if near:
            pool[r["amount_cents"]].remove(near[0][1])
            skipped += 1
        else:
            out.append({k: v for k, v in r.items() if k != "_leg"})
    return out, skipped


def set_balance_anchor(db: Database, account_id: int, cents: int, on: str, only_if_newer: bool = False) -> None:
    acc = db.one("SELECT balance_date FROM accounts WHERE id = ?", (account_id,))
    if not acc:
        return
    if only_if_newer and acc["balance_date"] and acc["balance_date"] > on:
        return
    db.update("accounts", "id", account_id, {"balance_cents": int(cents), "balance_date": on})


# Konten, bei denen man einen Wert einträgt, statt Buchungen abzurufen.
VALUE_KINDS = ("depot", "festgeld", "vl", "immobilie", "fahrzeug", "kredit")
# Rücklagen und Anlagen: nicht für den Alltag, also nicht in „frei verfügbar“ und Prognose.
SAVINGS_KINDS = ("tagesgeld", "sparkonto", *VALUE_KINDS)
MATURING_KINDS = ("festgeld", "kredit")
WORTH_GROUPS = ("alltag", "ruecklagen", "depots", "immobilien", "sachwerte", "kredite")


def worth_group(account: dict) -> str:
    """In welchem Teil des Vermögens ein Konto zählt."""
    kind = account.get("kind")
    if kind == "taschengeld":
        # Kein Bankguthaben, sondern eine Abmachung; zählt nicht zum Vermögen.
        return "taschengeld"
    if kind == "kredit":
        return "kredite"
    if kind == "immobilie":
        return "immobilien"
    if kind == "fahrzeug":
        return "sachwerte"
    if kind == "depot":
        return "depots"
    if account.get("in_forecast"):
        return "alltag"
    # Eine Kreditkarte im Minus, die nicht im Alltag zählt, ist keine Rücklage, sondern eine Schuld.
    if kind == "kreditkarte" and (account.get("balance_now") or 0) < 0:
        return "kredite"
    return "ruecklagen"


def signed_value(kind: str | None, cents: int) -> int:
    """Kredite sind Schulden: Die Restschuld zählt immer negativ."""
    return -abs(int(cents)) if kind == "kredit" else int(cents)


def included_in_worth(account: dict, *, include_excluded: bool = False) -> bool:
    return (not account.get("archived") and bool(account["balance_known"])
            and account.get("kind") != "taschengeld" and (include_excluded or bool(account.get("in_net_worth", 1))))


def net_worth_history(db: Database, months: int = 12, today: date | None = None) -> list[dict]:
    """Vermögen zum Ende der letzten Monate und heute.

    Konten mit Buchungen: heutiger Stand minus spätere Buchungen. Konten mit eingetragenem
    Wert: der letzte Wert bis zu diesem Tag."""
    today = today or date.today()
    days = []
    year, month = today.year, today.month
    for _ in range(months):
        days.append(date(year, month, 1) - timedelta(days=1))
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    days = [*sorted(days), today]
    accounts = [a for a in accounts_with_balance(db) if included_in_worth(a)]
    # Der Verlauf beginnt erst, wenn für alle Konten Daten vorliegen. Sonst sähe ein neu
    # angelegtes Depot oder ein neu erfasster Kredit wie ein Sprung im Vermögen aus.
    starts = []
    for a in accounts:
        if a["kind"] in VALUE_KINDS:
            starts.append(db.scalar("SELECT MIN(on_date) FROM valuations WHERE account_id = ?", (a["id"],)) or a["balance_date"])
        else:
            starts.append(min(a["first_date"] or a["balance_date"], a["balance_date"]))
    if not starts:
        return []
    start = max(starts)
    out = []
    for day in days:
        iso = day.isoformat()
        if iso < start:
            continue
        total = 0
        for a in accounts:
            if a["kind"] in VALUE_KINDS:
                total += db.scalar("SELECT value_cents FROM valuations WHERE account_id = ? AND on_date <= ? "
                                   "ORDER BY on_date DESC LIMIT 1", (a["id"], iso)) or 0
            else:
                later = db.scalar("SELECT COALESCE(SUM(amount_cents), 0) FROM transactions WHERE account_id = ? "
                                  "AND booking_date > ?", (a["id"], iso))
                if day == today:
                    later -= booked_ahead_today(db, a, today)
                total += a["balance_now"] - later
        out.append({"date": iso, "cents": total})
    return out


DRIFT_DAYS = 3
DRIFT_KEEP = 60

def outside_balance(kind: str | None, tx: dict) -> bool:
    """Ob eine Buchung den Kontostand bei der Bank gar nicht berührt, etwa eine PayPal-Rate."""
    return kind == "paypal" and (tx.get("amount_cents") or 0) < 0 and categorize.is_paypal_credit(tx)


def check_balance(db: Database, account_id: int, bank_cents: int, today: date | None = None) -> int:
    """Selbsttest nach einem Bankabruf; gibt die Abweichung dieses Abrufs in Cent zurück.

    Der Bankstand darf sich seit dem letzten Abruf nur um die Summe der neu dazugekommenen
    Buchungen ändern. Was übrig bleibt, ist eine fehlende oder doppelte Buchung – oder ein
    vorgemerkter Umsatz, der sich beim nächsten Abruf wieder ausgleicht. Der erste Abruf
    eines Kontos legt nur den Ausgangspunkt fest. Buchungen, die den Bankstand gar nicht
    berühren (PayPal-Raten, siehe ``outside_balance``), zählen nicht mit."""
    last_tx = int(db.scalar("SELECT COALESCE(MAX(id), 0) FROM transactions WHERE account_id = ?", (account_id,)) or 0)
    prev = db.one("SELECT bank_cents, last_tx_id, backfill_cents FROM balance_checks WHERE account_id = ? "
                  "ORDER BY id DESC LIMIT 1", (account_id,))
    diff = 0
    if prev:
        kind = db.scalar("SELECT kind FROM accounts WHERE id = ?", (account_id,))
        rows = db.query("SELECT amount_cents, counterparty, purpose, booking_text FROM transactions "
                        "WHERE account_id = ? AND id > ?", (account_id, prev["last_tx_id"]))
        booked = sum(r["amount_cents"] for r in rows if not outside_balance(kind, r))
        # Nachgetragene alte Buchungen haben den Bankstand seit dem letzten Abruf nicht verändert.
        diff = (int(bank_cents) - prev["bank_cents"]) - (int(booked) - int(prev["backfill_cents"] or 0))
    db.insert("balance_checks", {"account_id": account_id, "checked_on": (today or date.today()).isoformat(),
                                 "bank_cents": int(bank_cents), "last_tx_id": last_tx, "diff_cents": diff})
    db.execute("DELETE FROM balance_checks WHERE account_id = ? AND id NOT IN "
               "(SELECT id FROM balance_checks WHERE account_id = ? ORDER BY id DESC LIMIT ?)",
               (account_id, account_id, DRIFT_KEEP))
    return diff


# So weit zurück zählen Abweichungen für die Frage, ob die Bank spätere Buchungen schon mitgerechnet hat.
AHEAD_CHECK_DAYS = 14


def booked_ahead(db: Database, account_id: int, on: str, today: date | None = None) -> int:
    """Summe der Buchungen mit späterem Buchungstag, die im Kontostand vom Tag ``on`` schon enthalten sind.

    An Feiertagen und Wochenenden (etwa ING) bucht die Bank sofort, nennt aber den nächsten Bankarbeitstag. Der
    Kontostand von heute ist dann schon der danach. Nur wenn der Selbsttest zeigt, dass er sich durch genau diese
    Buchungen nicht geändert hat, fehlen sie darin noch. Waren sie vorher vorgemerkt, hat er sich schon damals geändert:
    Die Abweichung seit der Buchung gleicht dann nur die davor aus. Ein Stand von einem früheren Tag enthält sie nie."""
    today = today or date.today()
    if on < today.isoformat():
        return 0
    kind = db.scalar("SELECT kind FROM accounts WHERE id = ?", (account_id,))
    ahead = [t for t in db.query("SELECT id, amount_cents, counterparty, purpose, booking_text FROM transactions WHERE account_id = ? "
                                 "AND booking_date > ? AND source IN ('fints', 'openbanking')", (account_id, on))
             if not outside_balance(kind, t)]
    if not ahead:
        return 0
    total = sum(t["amount_cents"] for t in ahead)
    checks = db.query("SELECT last_tx_id, diff_cents FROM balance_checks WHERE account_id = ? AND checked_on >= ?",
                      (account_id, (today - timedelta(days=AHEAD_CHECK_DAYS)).isoformat()))
    first = min(t["id"] for t in ahead)
    before = sum(c["diff_cents"] for c in checks if c["last_tx_id"] < first)
    after = sum(c["diff_cents"] for c in checks if c["last_tx_id"] >= first)
    # Beides zusammen, falls inzwischen andere fällig wurden.
    missing = (after == -total and before != total) or before + after == -total
    return 0 if missing else total


def booked_ahead_today(db: Database, account: dict, today: date) -> int:
    """Wie ``booked_ahead``, für Verläufe: was im heutigen Kontostand schon steckt, aber später gebucht ist."""
    if account.get("balance_date") != today.isoformat():
        return 0
    return booked_ahead(db, account["id"], today.isoformat(), today)


def set_bank_balance(db: Database, account_id: int, cents: int, on: str, today: date | None = None) -> None:
    """Kontostand aus einem Bankabruf: erst der Selbsttest, dann der Stichtag.

    ``current_balance`` zählt alles nach dem Stichtag dazu. Was die Bank schon mitgerechnet hat, wird deshalb
    vorher herausgenommen, sonst stünde es doppelt im Kontostand."""
    check_balance(db, account_id, cents, today)
    set_balance_anchor(db, account_id, int(cents) - booked_ahead(db, account_id, on, today), on)


def note_backfill(db: Database, account_id: int, cents: int) -> None:
    """Hält fest, dass alte Buchungen nachgetragen wurden – etwa die Historie aus einer anderen App.

    Sie sind neu in der Datenbank, aber nicht neu bei der Bank. Ohne diesen Vermerk hielte der
    nächste Selbsttest ihre Summe für eine Abweichung. Ohne bisherigen Abruf ist nichts zu tun:
    Der erste Abruf legt den Ausgangspunkt ohnehin erst fest."""
    last = db.one("SELECT id FROM balance_checks WHERE account_id = ? ORDER BY id DESC LIMIT 1", (account_id,))
    if last and cents:
        db.execute("UPDATE balance_checks SET backfill_cents = COALESCE(backfill_cents, 0) + ? WHERE id = ?",
                   (int(cents), last["id"]))


def balance_drift(db: Database, account_id: int, today: date | None = None) -> dict | None:
    """Anhaltende Abweichung eines Kontos, oder None.

    Vorgemerkte Umsätze erzeugen erst ein Minus und beim Buchen ein gleich großes Plus. Gemeldet
    wird deshalb nur, was in der Summe übrig bleibt und sich seit mindestens drei Tagen nicht
    mehr verändert hat."""
    rows = db.query("SELECT checked_on, diff_cents FROM balance_checks WHERE account_id = ? ORDER BY id", (account_id,))
    total = sum(r["diff_cents"] for r in rows)
    if not total:
        return None
    since, running = None, 0
    for r in rows:
        running += r["diff_cents"]
        if running != total:
            since = None
        elif since is None:
            since = r["checked_on"]
    if since is None or ((today or date.today()) - date.fromisoformat(since)).days < DRIFT_DAYS:
        return None
    return {"cents": total, "since": since}


def reset_balance_checks(db: Database, account_id: int) -> None:
    """Verwirft die bisherigen Abweichungen; der nächste Abruf ist der neue Ausgangspunkt."""
    db.execute("DELETE FROM balance_checks WHERE account_id = ?", (account_id,))


def record_valuation(db: Database, account_id: int, cents: int, on: str) -> None:
    """Hält den Wert eines Depots fest; ein Eintrag je Tag, der letzte gilt."""
    db.execute("INSERT INTO valuations(account_id, on_date, value_cents, created) VALUES(?, ?, ?, ?) "
               "ON CONFLICT(account_id, on_date) DO UPDATE SET value_cents = excluded.value_cents, created = excluded.created",
               (account_id, on, int(cents), now_iso()))


def valuations(db: Database, account_id: int) -> list[dict]:
    return db.query("SELECT on_date, value_cents FROM valuations WHERE account_id = ? ORDER BY on_date", (account_id,))


def current_balance(db: Database, account: dict) -> int:
    if account.get("balance_date") is not None and account.get("balance_cents") is not None:
        after = db.scalar("SELECT COALESCE(SUM(amount_cents), 0) FROM transactions WHERE account_id = ? AND booking_date > ?",
                          (account["id"], account["balance_date"]))
        return account["balance_cents"] + after
    return db.scalar("SELECT COALESCE(SUM(amount_cents), 0) FROM transactions WHERE account_id = ?", (account["id"],))


def accounts_with_balance(db: Database, include_archived: bool = False) -> list[dict]:
    sql = ("SELECT a.*, c.name AS account_category_name, i.revision AS account_image_revision FROM accounts a "
           "LEFT JOIN account_categories c ON c.id = a.account_category_id "
           "LEFT JOIN account_images i ON i.account_id = a.id")
    sql += ("" if include_archived else " WHERE a.archived = 0") + " ORDER BY a.sort, a.id"
    out = []
    for a in db.query(sql):
        a["balance_now"] = current_balance(db, a)
        a["balance_known"] = a["balance_date"] is not None
        stats = db.one("SELECT COUNT(*) AS n, MIN(booking_date) AS first, MAX(booking_date) AS last FROM transactions WHERE account_id = ?",
                       (a["id"],))
        a.update({"tx_count": stats["n"], "first_date": stats["first"], "last_date": stats["last"]})
        a.pop("fints_ref", None)
        a["group"] = worth_group(a)
        a["dispo"] = dispo.status(a)
        a["local_value"] = landeswaehrung.value(db, a)
        drift = balance_drift(db, a["id"])
        a["drift_cents"], a["drift_since"] = (drift["cents"], drift["since"]) if drift else (None, None)
        a["value_prev_cents"] = a["value_prev_date"] = None
        # Depot mit Positionen: Der Wert kommt aus Stückzahl und Kurs, nicht von Hand.
        a["holdings_count"] = int(db.scalar("SELECT COUNT(*) FROM holdings WHERE account_id = ?", (a["id"],)) or 0)
        if a["kind"] in VALUE_KINDS and a["balance_date"]:
            prev = db.one("SELECT on_date, value_cents FROM valuations WHERE account_id = ? AND on_date < ? "
                          "ORDER BY on_date DESC LIMIT 1", (a["id"], a["balance_date"]))
            if prev:
                a["value_prev_cents"], a["value_prev_date"] = prev["value_cents"], prev["on_date"]
        out.append(a)
    return out


def balance_series(db: Database, account_ids: list[int], start: date, end: date) -> list[tuple[str, int]]:
    """Tagesend-Salden (Summe der Konten) zwischen start und end."""
    if not account_ids:
        return [(d.isoformat(), 0) for d in _days(start, end)]
    accounts = db.query(f"SELECT * FROM accounts WHERE id IN ({','.join('?' * len(account_ids))})", tuple(account_ids))
    total_now = 0
    for a in accounts:
        total_now += current_balance(db, a)
    # Rückwärts vom heutigen Stand rechnen
    today = date.today()
    rows = db.query(
        f"SELECT booking_date, SUM(amount_cents) AS s FROM transactions WHERE account_id IN ({','.join('?' * len(account_ids))}) "
        "AND booking_date > ? GROUP BY booking_date",
        (*account_ids, start.isoformat()),
    )
    per_day = {r["booking_date"]: r["s"] for r in rows}
    future_sum = sum(v for k, v in per_day.items() if k > today.isoformat())
    # Stand Ende heute ohne zukünftig datierte Buchungen, außer die Bank hat sie heute schon mitgerechnet
    ahead = sum(booked_ahead_today(db, a, today) for a in accounts)
    bal = total_now - future_sum + ahead
    per_day[today.isoformat()] = per_day.get(today.isoformat(), 0) + ahead
    series = {}
    d = today
    while d >= start:
        series[d.isoformat()] = bal
        bal -= per_day.get(d.isoformat(), 0)
        d -= timedelta(days=1)
    return [(d.isoformat(), series[d.isoformat()]) for d in _days(start, min(end, today))]


def _days(a: date, b: date):
    d = a
    while d <= b:
        yield d
        d += timedelta(days=1)


def entries(db: Database, start: str | None = None, end: str | None = None, account_ids: list[int] | None = None) -> list[dict]:
    """Buchungen inklusive Aufteilungen als flache Einträge für Auswertungen."""
    sql = ("SELECT t.id, t.account_id, t.booking_date, t.amount_cents, t.category_id, t.is_transfer, t.contract_key, t.counterparty, "
           "c.kind AS cat_kind, c.parent_id AS cat_parent FROM transactions t LEFT JOIN categories c ON c.id = t.category_id "
           "JOIN accounts a ON a.id = t.account_id WHERE a.archived = 0")
    params: list = []
    if start:
        sql += " AND t.booking_date >= ?"
        params.append(start)
    if end:
        sql += " AND t.booking_date <= ?"
        params.append(end)
    if account_ids:
        sql += f" AND t.account_id IN ({','.join('?' * len(account_ids))})"
        params += account_ids
    txs = db.query(sql, tuple(params))
    if not txs:
        return []
    split_rows = db.query(
        "SELECT s.tx_id, s.amount_cents, s.category_id, c.kind AS cat_kind, c.parent_id AS cat_parent FROM splits s "
        "LEFT JOIN categories c ON c.id = s.category_id"
    )
    by_tx = defaultdict(list)
    for s in split_rows:
        by_tx[s["tx_id"]].append(s)
    out = []
    for t in txs:
        parts = by_tx.get(t["id"])
        if not parts:
            t["is_transfer"] = 1 if (t["is_transfer"] or t["cat_kind"] == "transfer") else 0
            out.append(t)
            continue
        rest = t["amount_cents"] - sum(p["amount_cents"] for p in parts)
        # Von Hand oder per Regel als Umbuchung markiert (nicht über die Kategorie): Dann sind auch die Teile Umbuchung.
        marked = bool(t["is_transfer"]) and t["cat_kind"] != "transfer"
        for p in parts:
            e = dict(t)
            e.update({"amount_cents": p["amount_cents"], "category_id": p["category_id"], "cat_kind": p["cat_kind"],
                      "cat_parent": p["cat_parent"], "is_transfer": 1 if marked or p["cat_kind"] == "transfer" else 0})
            out.append(e)
        if rest:
            e = dict(t)
            e["amount_cents"] = rest
            e["is_transfer"] = 1 if (t["is_transfer"] or t["cat_kind"] == "transfer") else 0
            out.append(e)
    return out


def delete_account(db: Database, account_id: int) -> None:
    with db.tx():
        db.execute("DELETE FROM splits WHERE tx_id IN (SELECT id FROM transactions WHERE account_id = ?)", (account_id,))
        db.execute("DELETE FROM contract_links WHERE tx_id IN (SELECT id FROM transactions WHERE account_id = ?)", (account_id,))
        db.execute("DELETE FROM transactions WHERE account_id = ?", (account_id,))
        db.execute("DELETE FROM imports WHERE account_id = ?", (account_id,))
        db.execute("DELETE FROM valuations WHERE account_id = ?", (account_id,))
        db.execute("DELETE FROM holdings WHERE account_id = ?", (account_id,))
        db.execute("DELETE FROM balance_checks WHERE account_id = ?", (account_id,))
        db.execute("DELETE FROM account_images WHERE account_id = ?", (account_id,))
        db.execute("DELETE FROM paypal_credits WHERE account_id = ?", (account_id,))
        db.execute("UPDATE contracts SET own_account_id = NULL WHERE own_account_id = ?", (account_id,))
        db.execute("UPDATE goals SET account_id = NULL WHERE account_id = ?", (account_id,))
        db.execute("UPDATE accounts SET saving_from = NULL WHERE saving_from = ?", (account_id,))
        db.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
