"""Erkennung wiederkehrender Zahlungen (Verträge, Abos, Gehalt) samt Preisänderungen."""
from __future__ import annotations

import itertools
import re
import statistics
from collections import Counter, defaultdict
from datetime import date, timedelta

from .db import Database, now_iso
from .util import add_months, at_month_end, counterparty_key, last_bank_day, norm

# Name, Tage, Toleranz (Tage), Mindestanzahl Buchungen, Monate (für exakte Fortschreibung)
INTERVALS = [
    ("wöchentlich", 7, 2, 5, None),
    ("monatlich", 30.44, 6, 3, 1),
    ("alle 2 Monate", 60.9, 8, 3, 2),
    ("vierteljährlich", 91.3, 12, 2, 3),
    ("halbjährlich", 182.6, 18, 2, 6),
    ("jährlich", 365.25, 25, 2, 12),
]
INTERVAL_BY_NAME = {i[0]: i for i in INTERVALS}

LOOKBACK_DAYS = 430
# Eingänge desselben Absenders gehören zu einer Reihe, solange sie höchstens um diesen Faktor vom üblichen abweichen.
INCOME_SPREAD = 3
# Weicht der letzte Eingang nach lauter gleichen um mehr als diesen Anteil ab, gilt er als Sonderzahlung.
INCOME_ONE_OFF = 0.25
# Ein Eingang in der Kategorie Gehalt ist nach zwei Monaten erkannt, sonst erst nach drei.
SALARY_MIN_MONTHS = 2
# Eine von Hand zugeordnete Buchung führt die Reihe fort, solange sie höchstens um diesen Anteil vom üblichen Betrag
# abweicht. Eine Nachzahlung gehört dann zum Vertrag, ändert aber weder den erwarteten Betrag noch den Termin.
LINK_SPREAD = 0.30
# So weit verschiebt eine Bank den Buchungstag einer schon gemeldeten Buchung höchstens.
MOVED_DAYS = 5
# Welcher Eingang das Hauptgehalt ist. Ohne Angabe ist es der größte laufende Eingang.
MAIN_INCOME_SETTING = "main_income"
MAIN_INCOME_MIN_CENTS = 20000


def monthly_factor(interval: str | None) -> float:
    spec = INTERVAL_BY_NAME.get(interval or "")
    return 30.44 / spec[1] if spec else 0.0


def next_after(d: date, interval: str, month_end_pay: bool = False) -> date:
    """Der nächste Termin nach ``d``. Mit ``month_end_pay`` ist es der letzte Bankarbeitstag des Zielmonats,
    wie beim Gehalt zum Monatsende: auf den 30. November folgt der 30. Dezember (Silvester buchen die Banken
    nicht), auf den 27. Februar der 31. März und nicht der 27."""
    spec = INTERVAL_BY_NAME[interval]
    if spec[4]:
        if month_end_pay:
            return last_bank_day(add_months(d.replace(day=1), spec[4]))
        return add_months(d, spec[4])
    return d + timedelta(days=round(spec[1]))


def paid_at_month_end(dates: list[date]) -> bool:
    """Ob ein Eingang zum Monatsende kommt: Die meisten der letzten sechs Buchungen liegen am letzten
    Bankarbeitstag ihres Monats (Wochenende und bundeseinheitliche Feiertage ausgenommen). Ein fester
    Zahltag am 27. oder 28. zählt nicht als Monatsende, auch wenn der Kalendermonat nur wenige Tage länger
    ist. Kam das Gehalt einmal früher (vor Weihnachten), bleibt es trotzdem beim Monatsende."""
    recent = dates[-6:]
    near = sum(1 for d in recent if at_month_end(d))
    return len(recent) >= 2 and near * 3 >= len(recent) * 2


def _month_end_contract(c: dict, d: date) -> bool:
    """Ein Eingang, dessen nächster Termin auf dem Monatsende liegt, bleibt dort."""
    return c.get("kind") == "income" and at_month_end(d)


def _pretty(name: str) -> str:
    name = re.sub(r"\s+", " ", name or "").strip()
    name = re.sub(r"(?i)\b(sagt danke|vielen dank|zweigniederlassung.*)$", "", name).strip(" ,.-/")
    if name.isupper() and len(name) > 3:
        name = name.title().replace("Gmbh", "GmbH").replace(" Ag", " AG").replace(" Se", " SE")
        name = re.sub(r"\.(Com|De|Net|Org|Io|Eu)\b", lambda m: "." + m.group(1).lower(), name)
    return name[:60] or "Unbekannt"


def _analyze(txs: list[dict], tol_ratio: float, salary: bool = False) -> dict | None:
    """Prüft eine Buchungsfolge auf Regelmäßigkeit und stabile Beträge.

    ``salary``: Die Eingänge stehen in der Kategorie Gehalt. Dann reichen zwei Monate, und ein schwankender
    Betrag (Stunden, Zulagen, Nebenjob) ist kein Grund, die Reihe zu verwerfen; erwartet wird die Mitte der
    letzten drei Eingänge."""
    by_day: dict[str, list[int]] = defaultdict(list)
    for t in txs:
        by_day[t["booking_date"]].append(t["amount_cents"])
    days = sorted(by_day)
    if len(days) < 2:
        return None
    dates = [date.fromisoformat(d) for d in days]
    # Mehrere Buchungen am selben Tag sind keine gemeinsame Zahlung. Für eine
    # bereits nach Betrag gruppierte Folge wird ein tatsächlich gebuchter
    # Repräsentant gewählt, statt die Einzelbeträge zu einer Summe zu addieren.
    amounts = []
    for day in days:
        values = by_day[day]
        median = statistics.median(values)
        amounts.append(min(values, key=lambda value: abs(value - median)))
    gaps = [(b - a).days for a, b in itertools.pairwise(dates)]
    best = None
    for name, length, tol, min_n, _months in INTERVALS:
        if salary and name == "monatlich":
            min_n = SALARY_MIN_MONTHS
        if len(dates) < min_n:
            continue
        ok = 0
        for g in gaps:
            if any(abs(g - k * length) <= tol * k for k in (1, 2)):
                ok += 1
        ratio = ok / len(gaps)
        med = statistics.median(gaps)
        if ratio >= 0.75 and abs(med - length) <= tol * 1.5:
            score = ratio - abs(med - length) / length
            if not best or score > best[0]:
                best = (score, name, length)
    if not best:
        return None
    _, interval, length = best
    recent = amounts[-6:]
    med_amt = statistics.median(recent)
    tol_abs = max(150, abs(med_amt) * tol_ratio)
    within = sum(1 for a in recent if abs(a - med_amt) <= tol_abs) / len(recent)
    before_last = recent[:-1]
    stable_before = len(before_last) >= 2 and max(before_last) - min(before_last) <= max(100, abs(statistics.median(before_last)) * 0.03)
    if within < 0.6 and not stable_before and not salary:
        return None
    last_amount = amounts[-1]
    prev_amount = None
    if len(amounts) >= 3:
        older = amounts[:-1][-4:]
        ref = statistics.median(older)
        if max(older) - min(older) <= max(100, abs(ref) * 0.03):
            diff = last_amount - ref
            if abs(diff) >= 50 and abs(diff) >= abs(ref) * 0.01:
                prev_amount = int(ref)
    variable = within < 1.0 and not stable_before
    forecast_amount = int(statistics.median(amounts[-3:])) if variable else last_amount
    # Sonderzahlung: Kam nach lauter gleichen Eingängen einmal deutlich mehr oder weniger (Weihnachtsgeld, eine
    # Nachzahlung), ist das kein neues Gehalt. Erwartet wird weiter der übliche Betrag, und eine Preisänderung ist es
    # auch nicht. Bleibt es beim neuen Betrag, sind die Eingänge im nächsten Monat nicht mehr gleich, und es zählt
    # die Mitte der letzten drei.
    if last_amount > 0 and stable_before:
        usual = int(statistics.median(before_last))
        if abs(last_amount - usual) > usual * INCOME_ONE_OFF:
            forecast_amount, prev_amount = usual, None
    last = dates[-1]
    nxt = next_after(last, interval, last_amount > 0 and paid_at_month_end(dates))
    active = date.today() <= last + timedelta(days=round(length * 1.5) + 6)
    return {
        "interval": interval, "amount_cents": forecast_amount, "prev_amount_cents": prev_amount,
        "first_date": dates[0].isoformat(), "last_date": last.isoformat(), "next_due": nxt.isoformat(),
        "count": len(dates), "active": 1 if active else 0, "variable": variable,
    }


def _regular_income(group: list[dict]) -> list[dict]:
    """Die Eingänge eines Absenders ohne das, was der Höhe nach nicht dazugehört.

    Der Arbeitgeber überweist das Gehalt und einmal eine Erstattung über 30 €; die Kasse zahlt die Rente und
    einmal eine Kleinigkeit nach. Zählt der kleine Betrag als letzte Zahlung der Reihe, erwartet die Prognose
    im nächsten Monat 30 € statt des Gehalts. Was weniger als ein Drittel oder mehr als das Dreifache des
    üblichen Eingangs ist, bleibt deshalb außen vor. Eine Sonderzahlung liegt darunter und zählt weiter mit."""
    if len(group) < 3:
        return group
    usual = statistics.median(t["amount_cents"] for t in group)
    kept = [t for t in group if usual / INCOME_SPREAD <= t["amount_cents"] <= usual * INCOME_SPREAD]
    return kept if len(kept) >= 2 else group


def _group_key(t: dict) -> str | None:
    sign = "in" if t["amount_cents"] > 0 else "out"
    if t.get("creditor_id") and sign == "out":
        return f"cred:{t['creditor_id'].upper()}:{(t.get('mandate_ref') or '').upper()}"
    k = counterparty_key(t.get("counterparty"))
    if not k:
        k = counterparty_key(t.get("purpose"))[:24]
    if len(k) < 3:
        return None
    return f"name:{k}:{sign}"


class Links:
    """Die von Hand zugeordneten Verträge. Eine einzeln zugeordnete Buchung geht vor; sonst zählt die Zuordnung
    ihres Empfängers, deren Betrag am nächsten liegt."""

    def __init__(self, db: Database):
        self.by_tx: dict[int, str] = {}
        self.series: dict[str, list[dict]] = defaultdict(list)
        for r in db.query("SELECT l.* FROM contract_links l JOIN contracts k ON k.key = l.contract_key"):
            if r["tx_id"] is not None:
                self.by_tx[r["tx_id"]] = r["contract_key"]
            else:
                self.series[r["series_key"]].append(r)

    def series_for(self, t: dict) -> dict | None:
        fits = [r for r in self.series.get(_group_key(t) or "", ())
                if abs(t["amount_cents"] - r["amount_cents"]) <= r["tol_cents"]]
        return min(fits, key=lambda r: abs(t["amount_cents"] - r["amount_cents"]), default=None)

    def target(self, t: dict) -> str | None:
        if t["id"] in self.by_tx:
            return self.by_tx[t["id"]]
        link = self.series_for(t)
        return link["contract_key"] if link else None


def _near(cents: int, usual: int | None) -> bool:
    return bool(usual) and abs(cents - usual) <= max(150, abs(usual) * LINK_SPREAD)


def still_paid(last: str | None, interval: str | None, next_due: str | None) -> bool:
    """Ob nach der letzten Zahlung noch eine zu erwarten ist, mit derselben Frist wie bei der Erkennung. Ein von Hand
    eingetragener Termin in der Zukunft zählt auch dann, wenn die letzte Zahlung lange her ist."""
    today = date.today()
    if next_due and next_due >= today.isoformat():
        return True
    spec = INTERVAL_BY_NAME.get(interval or "")
    if not last or not spec:
        return False
    return today <= date.fromisoformat(last) + timedelta(days=round(spec[1] * 1.5) + 6)


def pattern_rx(pattern: str | None) -> re.Pattern | None:
    """Der Suchbegriff eines Vertrags als ganzes Wort, passend zu ``norm``."""
    word = norm(pattern)
    return re.compile(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])") if word else None


def pattern_hits(db: Database, links: Links) -> dict[str, list[dict]]:
    """Die Buchungen, die ein Suchbegriff seinem Vertrag zuordnet. Passen mehrere Begriffe, gewinnt der längste.

    Was von Hand zugeordnet ist, holt sich kein Suchbegriff. Bei einem Vertrag aus einer Buchung muss auch der Betrag
    ungefähr stimmen: Unter einer Kundennummer laufen oft Tarif und Handyrate."""
    wanted = [(c, rx) for c in db.query("SELECT * FROM contracts WHERE manual = 1") if (rx := pattern_rx(c["match_pattern"]))]
    out: dict[str, list[dict]] = defaultdict(list)
    if not wanted:
        return out
    wanted.sort(key=lambda w: len(norm(w[0]["match_pattern"])))
    for t in db.query("SELECT id, account_id, booking_date, amount_cents, counterparty, purpose, creditor_id, mandate_ref "
                      "FROM transactions WHERE amount_cents <> 0 AND booking_date >= ?",
                      ((date.today() - timedelta(days=LOOKBACK_DAYS)).isoformat(),)):
        texts = norm(t["counterparty"]), norm(t["purpose"])
        kind = "income" if t["amount_cents"] > 0 else "expense"
        fits = [c for c, rx in wanted if c["kind"] == kind and any(rx.search(text) for text in texts)
                and (not c["auto_end"] or _near(t["amount_cents"], c["amount_cents"]))]
        if fits and links.target(t) is None:
            out[fits[-1]["key"]].append(t)
    return out


def _usual_account(txs: list[dict]) -> int:
    """Das Konto, von dem die nächste Zahlung zu erwarten ist: das häufigste der letzten drei, sonst das letzte.
    Eine einzelne Zahlung von einem anderen Konto verschiebt die Prognose nicht, ein Kontowechsel schon."""
    recent = [t["account_id"] for t in sorted(txs, key=lambda t: (t["booking_date"], t["id"]))[-3:]][::-1]
    return Counter(recent).most_common(1)[0][0]


def half_interval(interval: str | None) -> float:
    spec = INTERVAL_BY_NAME.get(interval or "")
    return spec[1] / 2 if spec else 0.0


def in_parallel(t: dict, others: list[dict], interval: str | None) -> bool:
    """Ob die Reihe um diese Zeit schon eine eigene Zahlung hat, die Buchung also keine Fälligkeit ersetzt."""
    day, reach = date.fromisoformat(t["booking_date"]), half_interval(interval)
    return any(abs((day - date.fromisoformat(o["booking_date"])).days) < reach for o in others)


def _with_linked(old: dict, res: dict | None, base: list[dict], extra: list[dict]) -> dict:
    """Die Reihe eines erkannten Vertrags samt den Buchungen, die von Hand dazukamen."""
    interval = (res or old)["interval"]
    usual = (res or old)["amount_cents"]
    regular = base + [t for t in extra if (_near(t["amount_cents"], usual) or _near(t["amount_cents"], old["amount_cents"]))
                      and not in_parallel(t, base, interval)]
    everything = sorted(base + extra, key=lambda t: (t["booking_date"], t["id"]))
    regular.sort(key=lambda t: (t["booking_date"], t["id"]))
    out = None
    if regular and interval in INTERVAL_BY_NAME:
        out = _analyze(regular, LINK_SPREAD, old["kind"] == "income")
        if not out or out["interval"] != interval:
            # Zu wenige oder zu unregelmäßige Buchungen für eine eigene Erkennung: Der Vertrag ist aber bekannt,
            # also geht es im bisherigen Rhythmus ab der letzten Zahlung weiter.
            dates = sorted({date.fromisoformat(t["booking_date"]) for t in regular})
            last, cents = dates[-1], regular[-1]["amount_cents"]
            moved = usual is not None and abs(cents - usual) >= max(50, abs(usual) * 0.01)
            days = INTERVAL_BY_NAME[interval][1]
            out = {
                "interval": interval, "amount_cents": cents,
                "prev_amount_cents": usual if moved else old["prev_amount_cents"],
                "next_due": next_after(last, interval, cents > 0 and paid_at_month_end(dates)).isoformat(),
                "last_date": last.isoformat(),
                "active": 1 if date.today() <= last + timedelta(days=round(days * 1.5) + 6) else 0,
            }
    if out is None:
        out = dict(res) if res else {k: old[k] for k in ("interval", "amount_cents", "prev_amount_cents", "last_date",
                                                        "next_due", "active")}
    first = everything[0]["booking_date"]
    return {**out, "first_date": min(first, old["first_date"] or first), "count": len({t["booking_date"] for t in everything}),
            "account_id": _usual_account(regular) if regular else old["account_id"], "counterparty": old["counterparty"]}


def _join_linked(found: dict, own: dict[str, list[dict]], existing: dict[str, dict], loose: list[dict]) -> None:
    """Hängt die von Hand zugeordneten Buchungen an ihre Verträge."""
    for key, extra in own.items():
        old = existing[key]
        if old["manual"]:
            continue
        if key not in found:
            # Der Schlüssel eines Vertrags kann den Betrag enthalten und wandert dann mit dem Preis. Der Vertrag mit
            # der Zuordnung bleibt derselbe, wenn die meisten seiner Buchungen jetzt unter einem neuen Schlüssel stehen.
            known = sum(t["contract_key"] == key for t in loose)
            for other, (_res, group) in found.items():
                if other not in existing and sum(t["contract_key"] == key for t in group) * 2 > known > 0:
                    found[key] = found.pop(other)
                    break
        res, base = found.get(key, (None, []))
        if res is None:
            taken = {t["id"] for _res, group in found.values() for t in group}
            base = [t for t in loose if t["contract_key"] == key and t["id"] not in taken]
        found[key] = (_with_linked(old, res, base, extra), base + extra)


def detect(db: Database) -> dict:
    since = (date.today() - timedelta(days=LOOKBACK_DAYS)).isoformat()
    txs = db.query(
        "SELECT t.id, t.account_id, t.booking_date, t.amount_cents, t.counterparty, t.purpose, t.creditor_id, t.mandate_ref, "
        "t.contract_key, t.category_id, t.is_transfer, c.kind AS cat_kind, c.builtin_key AS cat_key FROM transactions t LEFT JOIN categories c ON c.id = t.category_id "
        "JOIN accounts a ON a.id = t.account_id WHERE a.archived = 0 AND t.booking_date >= ? ORDER BY t.booking_date",
        (since,),
    )
    txs = [t for t in txs if not t["is_transfer"] and t["cat_kind"] != "transfer"]
    links = Links(db)
    own: dict[str, list[dict]] = defaultdict(list)
    for t in txs:
        if target := links.target(t):
            own[target].append(t)
    hits = pattern_hits(db, links)
    # Was zu einem Vertrag von Hand gehört, bildet daneben keine eigene Reihe. Sonst stünde es doppelt in der Prognose.
    linked_ids = {t["id"] for group in (*own.values(), *hits.values()) for t in group}
    txs = [t for t in txs if t["id"] not in linked_ids]
    groups: dict[str, list[dict]] = defaultdict(list)
    for t in txs:
        k = _group_key(t)
        if k:
            groups[k].append(t)

    found: dict[str, tuple[dict, list[dict]]] = {}
    for key, group in groups.items():
        tol = 0.30 if key.startswith("cred:") else 0.12
        salary = False
        if key.endswith(":in"):
            group = _regular_income(group)
            salary = sum(t["cat_key"] == "gehalt" for t in group) * 2 > len(group)
        # Bei mehreren Buchungen desselben Zahlungspartners am selben Tag
        # zuerst nach Einzelbeträgen clustern. Eine Gesamtsumme pro Tag kann
        # sonst unterschiedliche Abos oder Käufe zu einer Zahlung verfälschen.
        has_same_day_bookings = len({t["booking_date"] for t in group}) < len(group)
        res = None if has_same_day_bookings else _analyze(group, tol, salary)
        if res:
            found[key] = (res, group)
            continue
        if len(group) < 3:
            continue
        # Händler mit gemischten Käufen (z. B. Amazon): nach Betrag clustern
        clusters: list[list[dict]] = []
        for t in sorted(group, key=lambda x: x["amount_cents"]):
            if clusters:
                ref = statistics.median(c["amount_cents"] for c in clusters[-1])
                if abs(t["amount_cents"] - ref) <= max(50, abs(ref) * 0.04):
                    clusters[-1].append(t)
                    continue
            clusters.append([t])
        for c in clusters:
            if len(c) >= 4:
                res = _analyze(sorted(c, key=lambda x: x["booking_date"]), 0.03)
                if res:
                    ref = int(statistics.median(x["amount_cents"] for x in c))
                    found[f"{key}:{ref}"] = (res, c)

    existing = {c["key"]: c for c in db.query("SELECT * FROM contracts")}
    _join_linked(found, own, existing, txs)
    # Bereits beendete Folgen nur weiterführen, wenn sie schon bekannt sind
    found = {k: v for k, v in found.items() if v[0]["active"] or k in existing}
    with db.tx():
        db.execute("UPDATE transactions SET contract_key = NULL WHERE contract_key IS NOT NULL AND contract_key NOT LIKE 'manual:%'")
        for key, (res, group) in found.items():
            names = Counter(_pretty(t["counterparty"] or t["purpose"] or "") for t in group)
            cats = Counter(t["category_id"] for t in group if t["category_id"])
            accs = Counter(t["account_id"] for t in group)
            data = {
                "counterparty": res.get("counterparty") or names.most_common(1)[0][0],
                "kind": "income" if res["amount_cents"] > 0 else "expense",
                "interval": res["interval"], "amount_cents": res["amount_cents"], "prev_amount_cents": res["prev_amount_cents"],
                "first_date": res["first_date"], "last_date": res["last_date"], "next_due": res["next_due"], "count": res["count"],
                "category_id": cats.most_common(1)[0][0] if cats else None, "account_id": res.get("account_id") or accs.most_common(1)[0][0],
                "active": res["active"], "updated": now_iso(),
            }
            if key in existing:
                old = existing[key]
                if old["status"] == "cancelled" and old["cancel_effective"] and old["cancel_effective"] < res["last_date"]:
                    data["status"] = "detected"  # trotz Kündigung weiter abgebucht – wieder sichtbar machen
                if old["price_change_ack"] is not None and old["price_change_ack"] != res["amount_cents"]:
                    data["price_change_ack"] = None
                db.update("contracts", "key", key, data)
            else:
                data.update({"key": key, "name": data["counterparty"], "status": "detected"})
                db.insert("contracts", data)
            ids = [t["id"] for t in group]
            db.execute(f"UPDATE transactions SET contract_key = ? WHERE id IN ({','.join('?' * len(ids))})", (key, *ids))
        account_ids = {a["id"] for a in db.query("SELECT id FROM accounts")}
        for key, old in existing.items():
            if key in found or old["manual"]:
                continue
            touched = (old["status"] in ("confirmed", "cancelled", "ignored") or old["notes"] or old["customer_no"]
                       or old["own_category_id"] or old["own_account_id"])
            # Ist das Konto gelöscht, gibt es keine Buchungen mehr, aus denen der
            # Vertrag stammt. Dann verschwindet er auch, wenn er bestätigt war.
            if touched and old["account_id"] in account_ids:
                db.update("contracts", "key", key, {"active": 0})
            else:
                db.execute("DELETE FROM contract_links WHERE contract_key = ?", (key,))
                db.execute("DELETE FROM planned_changes WHERE contract_key = ?", (key,))
                db.execute("DELETE FROM contracts WHERE key = ?", (key,))
        # Einzeln zugeordnete Buchungen behalten ihren Vertrag auch, wenn sie älter als der Suchzeitraum sind.
        db.execute("DELETE FROM contract_links WHERE tx_id IS NOT NULL AND tx_id NOT IN (SELECT id FROM transactions)")
        db.execute("UPDATE transactions SET contract_key = (SELECT l.contract_key FROM contract_links l WHERE l.tx_id = transactions.id) "
                   "WHERE is_transfer = 0 AND id IN (SELECT l.tx_id FROM contract_links l JOIN contracts k ON k.key = l.contract_key)")
        _link_manual(db, hits, own)
    return {"found": len(found)}


def _same_payment(c: dict, upd: dict) -> bool:
    """Ob die letzte Zahlung noch die bekannte ist. Die Bank kann ihren Buchungstag nachträglich um ein paar Tage
    verschieben; die Zahl der Buchungen bleibt dann gleich."""
    if not c["last_date"] or upd["last_date"] == c["last_date"]:
        return bool(c["last_date"])
    shift = abs((date.fromisoformat(upd["last_date"]) - date.fromisoformat(c["last_date"])).days)
    return shift <= MOVED_DAYS and upd["count"] == c["count"]


def _link_manual(db: Database, found: dict[str, list[dict]], own: dict[str, list[dict]]) -> None:
    """Hängt Buchungen an die Verträge von Hand: ``found`` über den Suchbegriff, ``own`` von Hand zugeordnet."""
    for c in db.query("SELECT * FROM contracts WHERE manual = 1"):
        linked = own.get(c["key"], [])
        hits = found.get(c["key"], [])
        regular = hits + [t for t in linked if _near(t["amount_cents"], c["amount_cents"])]
        hits = hits + linked
        upd = {}
        if hits:
            ids = [h["id"] for h in hits]
            db.execute(f"UPDATE transactions SET contract_key = ? WHERE id IN ({','.join('?' * len(ids))})", (c["key"], *ids))
            # Auch Buchungen vor dem Suchzeitraum zählen mit, sie stehen ja beim Vertrag.
            upd = db.one("SELECT MIN(booking_date) AS first_date, COUNT(*) AS count FROM transactions WHERE contract_key = ?",
                         (c["key"],))
            upd["last_date"] = max(h["booking_date"] for h in regular or hits)
        # Bei einem Vertrag aus einer Buchung gelten Betrag und Termin aus dem Formular bis zur nächsten Zahlung.
        if regular and not (c["auto_end"] and _same_payment(c, upd)):
            last = max(regular, key=lambda h: h["booking_date"])
            upd["amount_cents"] = last["amount_cents"]
            if c["interval"] in INTERVAL_BY_NAME:
                dates = sorted(date.fromisoformat(h["booking_date"]) for h in regular)
                upd["next_due"] = next_after(dates[-1], c["interval"], c["kind"] == "income" and paid_at_month_end(dates)).isoformat()
        if regular and (linked or c["auto_end"]):
            upd["account_id"] = _usual_account(regular)
        if c["auto_end"]:
            state = {**c, **upd}
            upd["active"] = 1 if still_paid(state["last_date"], state["interval"], state["next_due"]) else 0
        if upd:
            db.update("contracts", "key", c["key"], upd)


def deadline_for(c: dict) -> str | None:
    if not c.get("contract_end") or not c.get("notice_months"):
        return None
    try:
        end = date.fromisoformat(c["contract_end"])
    except ValueError:
        return None
    return add_months(end, -int(c["notice_months"])).isoformat()


def enrich(c: dict) -> dict:
    c = dict(c)
    c["monthly_cents"] = round((c["amount_cents"] or 0) * monthly_factor(c["interval"]))
    c["price_change_cents"] = None
    if c.get("prev_amount_cents") is not None and c.get("price_change_ack") != c.get("amount_cents"):
        c["price_change_cents"] = c["amount_cents"] - c["prev_amount_cents"]
    c["deadline"] = deadline_for(c)
    c["days_to_deadline"] = (date.fromisoformat(c["deadline"]) - date.today()).days if c["deadline"] else None
    return c


def list_contracts(db: Database) -> list[dict]:
    # Eine eigene Zuordnung (own_…) gilt vor dem, was die Erkennung aus den Buchungen liest.
    rows = db.query(
        "SELECT k.*, c.name AS category_name, a.name AS account_name FROM contracts k "
        "LEFT JOIN categories c ON c.id = COALESCE(k.own_category_id, k.category_id) "
        "LEFT JOIN accounts a ON a.id = COALESCE(k.own_account_id, k.account_id) ORDER BY k.kind DESC, ABS(k.amount_cents) DESC"
    )
    for r in rows:
        r["category_id"] = r["own_category_id"] or r["category_id"]
        r["account_id"] = r["own_account_id"] or r["account_id"]
    return [enrich(r) for r in rows]


def incomes(contracts: list[dict], on: date) -> list[dict]:
    """Die laufenden Eingänge, größter zuerst."""
    return sorted((c for c in contracts if c["kind"] == "income" and is_running(c, on)),
                  key=lambda c: -(c.get("monthly_cents") or 0))


def main_income_key(db, contracts: list[dict], on: date | None = None) -> str | None:
    """Das Hauptgehalt: der gewählte Eingang, sonst der größte ab 200 € im Monat.

    Nach ihm richtet sich „bis zum nächsten Gehalt“. Weitere Eingänge (zweiter Arbeitgeber, Nebenjob) zählen als
    Einnahme im Zeitraum mit, beenden ihn aber nicht."""
    running = incomes(contracts, on or date.today())
    chosen = getattr(db, "parent", db).get_setting(MAIN_INCOME_SETTING)
    if chosen and any(c["key"] == chosen for c in running):
        return chosen
    big = [c for c in running if (c.get("amount_cents") or 0) >= MAIN_INCOME_MIN_CENTS]
    return big[0]["key"] if big else None


def is_running(c: dict, on: date) -> bool:
    """Ob der Vertrag an diesem Tag noch Zahlungen auslöst."""
    if c["status"] == "ignored" or (not c["active"] and (not c["manual"] or c.get("auto_end"))):
        return False
    if c["status"] == "cancelled":
        eff = c.get("cancel_effective")
        if not eff or on > date.fromisoformat(eff):
            return False
    return True


def _series(c: dict, anchor: date):
    """Die Termine eines Vertrags ab ``anchor``. Monatliche und längere Takte zählen immer vom Tag des Ankers aus,
    damit ein Vertrag am 31. nach dem Februar wieder am 31. liegt: 31.01. → 28.02. → 31.03., nicht → 28.03.
    Eingänge zum Monatsende folgen weiter dem letzten Bankarbeitstag."""
    months = INTERVAL_BY_NAME[c["interval"]][4]
    d, k = anchor, 0
    while True:
        yield d
        if months and not _month_end_contract(c, d):
            k += 1
            d = add_months(anchor, k * months)
        else:
            d = next_after(d, c["interval"], _month_end_contract(c, d))
            anchor, k = d, 0


def changes(db: Database) -> dict[str, list[dict]]:
    """Die Änderungen an einzelnen erwarteten Zahlungen, je Vertrag."""
    out: dict[str, list[dict]] = defaultdict(list)
    for r in db.query("SELECT * FROM planned_changes ORDER BY due"):
        out[r["contract_key"]].append(r)
    return out


def occurrences(c: dict, until: date, own: list[dict] | None = None) -> list[tuple[date, dict | None]]:
    """Die berechneten Termine eines Vertrags ab dem nächsten bis ``until``, je mit seiner Änderung.

    Kommt eine Buchung ein paar Tage früher oder später, rücken die Termine danach mit. Eine Änderung ohne genau
    passenden Termin gilt darum für den nächstgelegenen innerhalb der Toleranz der Erkennung. Liegt ihr Termin
    weiter zurück, ist die Zahlung schon gebucht und die Änderung erledigt."""
    if not c.get("next_due") or c["interval"] not in INTERVAL_BY_NAME:
        return []
    tol = INTERVAL_BY_NAME[c["interval"]][2]
    own = own or []
    last = max([until, *(date.fromisoformat(r["due"]) + timedelta(days=tol) for r in own)])
    dates = []
    for d in _series(c, date.fromisoformat(c["next_due"])):
        if d > last or len(dates) >= 400:
            break
        dates.append(d)
    found: dict[date, dict] = {}
    rest = []
    for r in own:
        due = date.fromisoformat(r["due"])
        if due in dates:
            found[due] = r
        else:
            rest.append((due, r))
    for due, r in rest:
        near = min((d for d in dates if d not in found and abs((d - due).days) <= tol), key=lambda d: abs((d - due).days), default=None)
        if near:
            found[near] = r
    return [(d, found.get(d)) for d in dates]


def next_payment(c: dict, own: list[dict] | None) -> dict:
    """Der Vertrag mit Tag und Betrag der nächsten Zahlung, wie sie nach den Änderungen erwartet wird."""
    if not own or not c.get("next_due") or c["interval"] not in INTERVAL_BY_NAME:
        return c
    anchor = date.fromisoformat(c["next_due"])
    left = [((ch or {}).get("moved_to") or d.isoformat(), (ch or {}).get("amount_cents") or c["amount_cents"])
            for d, ch in occurrences(c, add_months(anchor, 24), own) if not (ch and ch["skip"])]
    if not left:
        return c
    day, cents = min(left, key=lambda x: x[0])
    return {**c, "next_due": day, "amount_cents": cents}


def upcoming(db: Database, start: date, end: date, contracts: list[dict] | None = None) -> list[dict]:
    """Erwartete Zahlungen aus Verträgen zwischen start und end (inklusive).

    ``due`` ist der berechnete Termin, ``date`` der Tag, an dem die Zahlung erwartet wird."""
    out = []
    changed = changes(db) if db is not None else {}
    for c in contracts if contracts is not None else list_contracts(db):
        item = {"key": c["key"], "name": c["name"], "kind": c["kind"],
                "account_id": c["account_id"], "interval": c["interval"],
                "category_id": c.get("category_id"), "category_name": c.get("category_name")}
        assigned = bool(c.get("own_category_id") or c.get("own_account_id"))
        for i, (due, ch) in enumerate(occurrences(c, end, changed.get(c["key"]))):
            if ch and ch["skip"]:
                continue
            moved = date.fromisoformat(ch["moved_to"]) if ch and ch["moved_to"] else None
            day = moved or due
            if day > end:
                continue
            late = day < start
            # überfällig, aber noch aktiv: einmal als „demnächst" werten
            if late and ((start - day).days > 10 or (i and not moved)):
                continue
            # Eine verschobene Zahlung darf länger ausbleiben, als die Erkennung einen Vertrag für aktiv hält.
            if not is_running({**c, "active": 1} if moved else c, start if late else due):
                continue
            out.append({**item, "amount_cents": (ch and ch["amount_cents"]) or c["amount_cents"],
                        "date": (start if late else day).isoformat(), "overdue": late,
                        "due": due.isoformat(), "changed": bool(ch) or assigned})
    out.sort(key=lambda x: (x["date"], x["amount_cents"]))
    return out
