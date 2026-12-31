"""Prognose, „frei verfügbar", Budgets und Monatsauswertungen."""
from __future__ import annotations

import calendar
import statistics
from collections import defaultdict
from datetime import date, timedelta

from . import contracts as contracts_mod
from . import ledger, paypal_credit, periods, planned, salary_rules, savings, sharing, vorab
from . import payees as payee_groups
from .db import Database
from .util import add_months, counterparty_key, euro, month_end, month_start

HORIZON_DAYS = 45
# Ab diesem Betrag ist eine einzelne Ausgabe kein Alltag mehr, wenn sie sich nicht wiederholt.
ONE_OFF_MIN_CENTS = 50_000
ONE_OFF_LOOKBACK_MONTHS = 6
ONE_OFF_SHOWN = 12
# Volle Monate, aus denen je Kategorie der übliche Monat kommt
EVERYDAY_MONTHS = 6
# Kategorien, in denen Jahresbeiträge typisch sind, und ab welchem Betrag sie als möglicher Vertrag auffallen
YEARLY_CATEGORY_KEYS = ("versicherungen", "abos", "gebuehren", "steuern", "auto", "rundfunk", "bildung")
YEARLY_MIN_CENTS = 3_000
# Überträge aus der Prognose heraus: so viele volle Monate zurück, so weit dürfen die Beträge auseinanderliegen,
# und so lange zählt ein fälliger Übertrag noch, der nicht gebucht ist (wie bei Verträgen).
TRANSFER_MONTHS = 3
TRANSFER_TOLERANCE = 0.25
TRANSFER_GRACE_DAYS = 10


def _forecast_accounts(db: Database) -> list[dict]:
    return [a for a in ledger.accounts_with_balance(db) if a["in_forecast"]]


def one_offs(db: Database, today: date | None = None) -> dict[int, dict]:
    """Große Einzelausgaben des letzten halben Jahres, nach Buchung.

    Eine Anschaffung, eine Anzahlung, eine Handwerkerrechnung: ab 500 €, kein Vertrag, keine Umbuchung, und
    derselbe Empfänger hat in keinem anderen Monat so viel bekommen. Sie sind passiert, sagen aber nichts
    darüber, was ein gewöhnlicher Monat kostet. Was sich wiederholt (die Miete per Überweisung, die
    Werkstatt jeden Monat), bleibt Alltag."""
    today = today or date.today()
    start = month_start(add_months(today, -ONE_OFF_LOOKBACK_MONTHS))
    rows = db.query(
        "SELECT t.id, t.account_id, t.booking_date, t.amount_cents, t.counterparty, t.purpose, a.name AS account, "
        "c.kind AS cat_kind FROM transactions t JOIN accounts a ON a.id = t.account_id "
        "LEFT JOIN categories c ON c.id = t.category_id "
        "WHERE a.archived = 0 AND a.kind != 'taschengeld' AND t.amount_cents <= ? AND t.is_transfer = 0 "
        "AND t.contract_key IS NULL AND t.booking_date >= ? AND t.booking_date <= ? ORDER BY t.booking_date, t.id",
        (-ONE_OFF_MIN_CENTS, start.isoformat(), today.isoformat()))
    rows = [r for r in rows if r["cat_kind"] != "transfer"]
    months = defaultdict(set)
    grouping = payee_groups.groups(db)
    for r in rows:
        r["payee"] = grouping.of(r["counterparty"])
        if r["payee"]:
            months[r["payee"]].add(r["booking_date"][:7])
    return {r["id"]: r for r in rows if not r["payee"] or len(months[r["payee"]]) < 2}


def everyday_window(today: date | None = None) -> date:
    """Ab wann die Alltagsausgaben für die Tagesrate zählen: die letzten sechs vollen Monate und der laufende."""
    return month_start(add_months(today or date.today(), -EVERYDAY_MONTHS))


def everyday(db: Database, account_ids: list[int], today: date | None = None) -> dict:
    """Was die Tagesrate außen vor lässt, zum Nachlesen in der Übersicht."""
    today = today or date.today()
    start = everyday_window(today).isoformat()
    left_out = [r for r in one_offs(db, today).values() if r["account_id"] in account_ids and r["booking_date"] >= start]
    left_out.sort(key=lambda r: r["amount_cents"])
    parts = everyday_breakdown(db, account_ids, today, payees=False)
    return {
        "months": parts["months"],
        "categories": parts["categories"],
        "basis": parts["basis"],
        "explain": parts["explain"],
        "fixed_cents": parts.get("fixed_cents"),
        "auto_month_cents": parts.get("auto_month_cents", 0),
        "excluded_count": len(excluded_payees(db)),
        "one_off_min_cents": ONE_OFF_MIN_CENTS,
        "one_off_count": len(left_out),
        "one_off_cents": sum(-r["amount_cents"] for r in left_out),
        "one_offs": [{"id": r["id"], "date": r["booking_date"], "name": r["counterparty"] or r["purpose"] or "Ohne Bezeichnung",
                      "account": r["account"], "amount_cents": r["amount_cents"]} for r in left_out[:ONE_OFF_SHOWN]],
    }


def _by_amount(series: dict) -> list[tuple[tuple[int, int], list[dict], str]]:
    """Teilt die Überträge an ein Ziel nach ihrer Höhe auf: ((Quelle, Ziel), Buchungen, Schlüssel).

    Ein Sparplan mit zwei Fonds bucht am selben Tag zweimal ab, 250 € und 25 €. Zusammen wären das zwei
    Überträge im Monat und damit keiner, der „genau einmal“ kommt. Nach Höhe getrennt sind es zwei Reihen, die
    je einmal im Monat laufen. Die größte behält den Schlüssel ohne Betrag."""
    out = []
    for (source, target), items in series.items():
        groups: list[list[dict]] = []
        for r in sorted(items, key=lambda r: r["amount_cents"]):
            middle = statistics.median(-x["amount_cents"] for x in groups[-1]) if groups else 0
            if groups and abs(-r["amount_cents"] - middle) <= middle * TRANSFER_TOLERANCE:
                groups[-1].append(r)
            else:
                groups.append([r])
        for index, group in enumerate(groups):
            group.sort(key=lambda r: r["booking_date"])
            key = f"transfer:{source}:{target}"
            if index:
                key += f":{int(statistics.median(-x['amount_cents'] for x in group))}"
            out.append(((source, target), group, key))
    return out


def standing_transfers(db: Database, account_ids: list[int], start: date, end: date, today: date | None = None,
                       raw: bool = False) -> list[dict]:
    """Regelmäßige Überträge von Prognose-Konten auf eigene Konten außerhalb der Prognose, als Zahlungen.

    Die Sparrate aufs Tagesgeld oder die Monatsrate an eine Kreditkarte, die nicht in der Prognose zählt, ist
    für den Alltag weg wie eine Abbuchung. Als Umbuchung taucht sie aber in keinem Vertrag auf. Erkannt wird,
    was in mindestens zwei der letzten drei vollen Monate genau einmal und in ähnlicher Höhe kam, zuletzt im
    Vormonat oder schon in diesem. Liegt das Ziel selbst in der Prognose, bleibt es eine Umbuchung."""
    if not account_ids:
        return []
    found = _detected_transfers(db, account_ids, start, end, today)
    if raw:
        return found
    from . import transfers

    # Von Hand angelegte, bestätigte und ausgeschlossene Umbuchungen (siehe transfers.py).
    return transfers.apply(db, found, account_ids, start, end)


def _detected_transfers(db: Database, account_ids: list[int], start: date, end: date, today: date | None) -> list[dict]:
    today = today or date.today()
    first = month_start(add_months(today, -TRANSFER_MONTHS))
    marks = ",".join("?" * len(account_ids))
    rows = db.query(
        f"SELECT t.account_id, t.booking_date, t.amount_cents, t.counterparty_iban, t.rule_ref FROM transactions t "
        f"WHERE t.account_id IN ({marks}) AND t.is_transfer = 1 AND t.amount_cents < 0 AND t.booking_date >= ? "
        "AND t.booking_date <= ? ORDER BY t.booking_date, t.id", (*account_ids, first.isoformat(), today.isoformat()))
    if not rows:
        return []
    targets = {a["id"]: a for a in db.query("SELECT id, name, iban, kind FROM accounts WHERE archived = 0")}
    by_iban = {(a["iban"] or "").replace(" ", "").upper(): a["id"] for a in targets.values() if a["iban"]}
    series = defaultdict(list)
    for r in rows:
        ref = r["rule_ref"] or ""
        target = int(ref[11:]) if ref.startswith("settlement:") and ref[11:].isdigit() else \
            by_iban.get((r["counterparty_iban"] or "").replace(" ", "").upper())
        if target is None or target not in targets or target in account_ids or target == r["account_id"]:
            continue
        if targets[target]["kind"] == "taschengeld":
            continue  # Taschengeld bucht Kassensturz selbst
        series[(r["account_id"], target)].append(r)
    this_month = today.strftime("%Y-%m")
    full = [add_months(month_start(today), -i).strftime("%Y-%m") for i in range(1, TRANSFER_MONTHS + 1)]
    out = []
    for (source, target), items, key in _by_amount(series):
        per_month = defaultdict(list)
        for r in items:
            per_month[r["booking_date"][:7]].append(r)
        regular = [per_month[m][0] for m in full if len(per_month[m]) == 1]
        if len(regular) < 2 or not (per_month.get(full[0]) or per_month.get(this_month)):
            continue
        middle = statistics.median(-r["amount_cents"] for r in regular)
        if any(abs(-r["amount_cents"] - middle) > middle * TRANSFER_TOLERANCE for r in regular):
            continue
        last = items[-1]
        # Der Tag wandert mit Wochenenden; die Mitte der bisherigen Tage trifft ihn am ehesten.
        day = int(statistics.median(int(r["booking_date"][8:10]) for r in regular))
        item = {"key": key, "name": f"Übertrag an {targets[target]['name']}", "target_id": target,
                "amount_cents": last["amount_cents"], "kind": "transfer", "account_id": source, "interval": "monatlich", "day": day}
        cursor = month_start(today)
        while cursor <= end:
            due = date(cursor.year, cursor.month, min(day, calendar.monthrange(cursor.year, cursor.month)[1]))
            if not per_month.get(cursor.strftime("%Y-%m")):
                if start <= due <= end:
                    out.append({**item, "date": due.isoformat(), "overdue": False})
                elif due < start and (start - due).days <= TRANSFER_GRACE_DAYS:
                    # Fällig, aber noch nicht gebucht: steht wie ein überfälliger Vertrag einmal aus.
                    out.append({**item, "date": start.isoformat(), "overdue": True})
            cursor = add_months(cursor, 1)
    out.sort(key=lambda x: (x["date"], x["amount_cents"]))
    return out


EVERYDAY_EXCLUDED_KEY = "everyday_excluded_payees"
EVERYDAY_PAYEES_SHOWN = 12


def excluded_payees(db: Database) -> list[dict]:
    """Empfänger, die du aus dem Alltag genommen hast: [{key, name}]."""
    value = db.get_setting(EVERYDAY_EXCLUDED_KEY, [])
    return [v for v in value if isinstance(v, dict) and v.get("key")] if isinstance(value, list) else []


def set_payee_excluded(db: Database, name: str, excluded: bool) -> bool:
    """Nimmt einen Empfänger aus der Alltagsrate oder zählt ihn wieder mit. Budgets und Kontostand bleiben."""
    key = counterparty_key(name)
    if not key:
        return False
    items = [i for i in excluded_payees(db) if i["key"] != key]
    if excluded:
        items.append({"key": key, "name": " ".join(str(name).split())[:80]})
    db.set_setting(EVERYDAY_EXCLUDED_KEY, items)
    return True


EVERYDAY_FIXED_KEY = "everyday_fixed_cents"
EVERYDAY_FIXED_MAX_CENTS = 10_000_000


def everyday_fixed(db: Database) -> int | None:
    """Der selbst festgelegte Alltag im Monat (Cent). Er ersetzt die Automatik für alle Konten der Prognose."""
    value = db.get_setting(EVERYDAY_FIXED_KEY, None)
    return int(value) if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def set_everyday_fixed(db: Database, cents: int | None) -> bool:
    """Festen Alltag setzen; ``None`` schaltet zurück auf die Automatik."""
    if cents is not None and (isinstance(cents, bool) or not isinstance(cents, int)
                              or not 0 <= cents <= EVERYDAY_FIXED_MAX_CENTS):
        return False
    db.set_setting(EVERYDAY_FIXED_KEY, cents)
    return True


def _everyday_entries(db: Database, account_ids: list[int], today: date) -> dict:
    """Die Ausgaben, die als Alltag zählen, und die vollen Monate, aus denen die Tagesrate entsteht."""
    start = everyday_window(today)
    es = [e for e in ledger.entries(db, start.isoformat(), today.isoformat(), account_ids)
          if e["amount_cents"] < 0 and not e["is_transfer"] and not e["contract_key"]]
    # Was als einmalige Ausgabe geplant war oder eine große Einzelausgabe ist, ist kein Alltag und soll die
    # Tagesrate nicht heben. Dazu kommt, was du selbst herausgenommen hast.
    once = planned.paid_tx_ids(db) | set(one_offs(db, today))
    if once:
        es = [e for e in es if e["id"] not in once]
    grouping = payee_groups.groups(db)
    out_keys = {grouping.canon(i["key"]) for i in excluded_payees(db)}
    left_out = []
    if out_keys:
        left_out = [e for e in es if grouping.of(e["counterparty"]) in out_keys]
        es = [e for e in es if grouping.of(e["counterparty"]) not in out_keys]
    first_s = db.scalar(f"SELECT MIN(booking_date) FROM transactions WHERE account_id IN ({','.join('?' * len(account_ids))})",
                        tuple(account_ids)) if account_ids else None
    first = date.fromisoformat(first_s) if first_s else today
    full = []
    for i in range(1, EVERYDAY_MONTHS + 1):
        m = add_months(month_start(today), -i)
        if first <= m + timedelta(days=3):
            full.append(m)
    return {"entries": es, "full": sorted(full), "first": first, "start": start, "excluded": left_out}


def _month_sums(es: list[dict]) -> dict[str, int]:
    months = defaultdict(int)
    for e in es:
        months[e["booking_date"][:7]] += -e["amount_cents"]
    return months


def _to_daily(month_cents: float) -> int:
    """Cent im Monat auf den Tag: ein Jahr hat zwölf Monate und 365 Tage."""
    return round(month_cents * 12 / 365)


def _category_rates(db: Database, data: dict, today: date) -> dict:
    """Je Kategorie, was ein gewöhnlicher Monat kostet: der mittlere Monat (Median) der vollen Monate.

    Gezählt wird je Oberkategorie; „Sparen & Investieren“ und „Kredite & Raten“ stehen für sich, damit sie sich als
    „Sparen und Raten“ abheben lassen. Was nur in einem von sechs Monaten anfällt, etwa eine Jahresversicherung,
    hat so den Median 0 und hebt die Rate nicht; was fast jeden Monat anfällt, zählt mit seinem üblichen Betrag.
    Ohne vollen Monat gilt der Schnitt pro Tag seit der ersten Buchung, auf einen Monat gerechnet."""
    cats, top = category_tree(db)
    saving = saving_category_ids(db)
    roots = {r["id"] for r in db.query(f"SELECT id FROM categories WHERE builtin_key IN ({','.join('?' * len(SAVING_CATEGORY_KEYS))})",
                                        SAVING_CATEGORY_KEYS)}

    def bucket(cid):
        if cid in saving:
            c = cid
            while c is not None and c not in roots:
                c = cats.get(c, {}).get("parent_id")
            return c if c is not None else cid
        return top.get(cid, cid)

    labels = [m.strftime("%Y-%m") for m in data["full"]]
    per: dict = defaultdict(lambda: defaultdict(int))
    for e in data["entries"]:
        per[bucket(e["category_id"])][e["booking_date"][:7]] += -e["amount_cents"]
    month: dict = {}
    if labels:
        for b, months in per.items():
            month[b] = round(statistics.median(months.get(m, 0) for m in labels))
        days = None
    else:
        days = max(14, (today - max(data["first"], data["start"])).days + 1)
        for b, months in per.items():
            month[b] = round(sum(months.values()) * 365 / 12 / days)
    return {"month": month, "per": per, "labels": labels, "saving": {b for b in per if b in saving}, "cats": cats,
            "days": days}


SAVING_CATEGORY_KEYS = ("sparen", "kredite")


def saving_category_ids(db: Database) -> set[int]:
    """Die Kategorien „Sparen & Investieren“ und „Kredite & Raten“ samt eigenen Unterkategorien."""
    marks = ",".join("?" * len(SAVING_CATEGORY_KEYS))
    found = {r["id"] for r in db.query(f"SELECT id FROM categories WHERE builtin_key IN ({marks})", SAVING_CATEGORY_KEYS)}
    while True:
        more = {r["id"] for r in db.query("SELECT id, parent_id FROM categories") if r["parent_id"] in found} - found
        if not more:
            return found
        found |= more


def overrides(db: Database, account_ids: list[int]) -> dict[int, int]:
    """Von Hand festgelegte Ausgaben je Monat für Konten, deren Alltag die Automatik nicht trifft."""
    if not account_ids:
        return {}
    rows = db.query(f"SELECT id, everyday_override_cents FROM accounts WHERE id IN ({','.join('?' * len(account_ids))}) "
                    "AND everyday_override_cents IS NOT NULL", tuple(account_ids))
    return {r["id"]: int(r["everyday_override_cents"]) for r in rows}


def daily_parts(db: Database, account_ids: list[int], today: date | None = None) -> dict:
    """Tägliche Ausgaben ohne Verträge und Umbuchungen, aufgeteilt in Alltag und „Sparen und Raten“.

    Zusammen ergeben sie die Rate der Prognose. Ein Konto mit festgelegtem Betrag zählt mit diesem Betrag
    (je Monat, auf den Tag umgerechnet) statt mit seinen Buchungen."""
    today = today or date.today()
    own = everyday_fixed(db)
    if own is not None and account_ids:
        # Selbst festgelegt: ein Betrag für alles, ohne Automatik und ohne Beträge je Konto.
        return {"everyday": _to_daily(own), "saving": 0, "total": _to_daily(own), "override_cents": own}
    fixed = overrides(db, account_ids)
    auto = [i for i in account_ids if i not in fixed]
    total = saving = 0
    if auto:
        rates = _category_rates(db, _everyday_entries(db, auto, today), today)
        total = _to_daily(sum(rates["month"].values()))
        saving = min(total, _to_daily(sum(v for b, v in rates["month"].items() if b in rates["saving"])))
    manual = sum(_to_daily(c) for c in fixed.values())
    return {"everyday": total - saving + manual, "saving": saving, "total": total + manual,
            "override_cents": sum(fixed.values()) if fixed else None}


def variable_daily_rate(db: Database, account_ids: list[int]) -> int:
    """Typische tägliche Ausgaben ohne Verträge, Umbuchungen und große Einzelausgaben (Cent, positiv)."""
    if not account_ids:
        return 0
    return daily_parts(db, account_ids)["total"]


def _yearly_category_ids(db: Database) -> set[int]:
    marks = ",".join("?" * len(YEARLY_CATEGORY_KEYS))
    found = {r["id"] for r in db.query(f"SELECT id FROM categories WHERE builtin_key IN ({marks})", YEARLY_CATEGORY_KEYS)}
    rows = db.query("SELECT id, parent_id FROM categories")
    while True:
        more = {r["id"] for r in rows if r["parent_id"] in found} - found
        if not more:
            return found
        found |= more


def _rare_payments(db: Database, data: dict, labels: list[str]) -> list[dict]:
    """Zahlungen, die in sechs Monaten nur einmal vorkamen und nach Jahresbeitrag aussehen (Versicherung, Abo,
    Gebühr, Steuer): Als Vertrag stehen sie an ihrem Tag in der Prognose, statt im Alltag zu verschwinden."""
    if len(labels) < 3:
        return []
    yearly = _yearly_category_ids(db)
    grouping = payee_groups.groups(db)
    groups: dict[str, list[dict]] = defaultdict(list)
    for e in data["entries"]:
        key = grouping.of(e["counterparty"])
        if key:
            groups[key].append(e)
    out = []
    for key, es in groups.items():
        if len({e["booking_date"][:7] for e in es}) != 1 or not any(e["category_id"] in yearly for e in es):
            continue
        cents = sum(-e["amount_cents"] for e in es)
        if cents < YEARLY_MIN_CENTS:
            continue
        last = max(es, key=lambda e: e["booking_date"])
        name = " ".join((last["counterparty"] or "").split())
        out.append({"key": key, "name": name, "cents": cents, "date": last["booking_date"], "account_id": last["account_id"],
                    "category_id": last["category_id"], "next_due": add_months(date.fromisoformat(last["booking_date"]), 12).isoformat()})
    return sorted(out, key=lambda r: -r["cents"])


def everyday_breakdown(db: Database, account_ids: list[int] | None = None, today: date | None = None, payees: bool = True) -> dict:
    """Woraus sich „so viel gibst du im Alltag aus“ zusammensetzt.

    Die vollen Monate mit ihrer Summe, je Kategorie der mittlere Monat (zusammen die Rate), die Empfänger mit den
    größten Summen im Schnitt und Zahlungen, die nach Jahresbeitrag aussehen. Ohne vollen Monat gilt der Zeitraum
    seit der ersten Buchung."""
    today = today or date.today()
    ids = account_ids if account_ids is not None else [a["id"] for a in _forecast_accounts(db)]
    if not ids:
        return {"month_cents": 0, "months": [], "categories": [], "payees": [], "excluded": excluded_payees(db),
                "basis": "none", "explain": "", "rare": []}
    data = _everyday_entries(db, ids, today)
    rates = _category_rates(db, data, today)
    labels = rates["labels"]
    cats = rates["cats"]
    sums = _month_sums(data["entries"])
    month_cents = sum(rates["month"].values())

    def share(e: dict) -> float:
        # Empfänger: Schnitt über die vollen Monate, ohne vollen Monat pro Tag auf einen Monat gerechnet.
        if labels:
            return (1 / len(labels)) if e["booking_date"][:7] in labels else 0
        return 365 / 12 / rates["days"]

    own = everyday_fixed(db)
    categories = sorted(({"id": b, "name": cats[b]["name"] if b in cats else "Ohne Kategorie", "month_cents": v,
                          "months": [rates["per"][b].get(m, 0) for m in labels]}
                         for b, v in rates["month"].items()), key=lambda c: -c["month_cents"])
    out = {
        "month_cents": month_cents,
        "daily_cents": _to_daily(month_cents),
        "basis": "months" if labels else "days",
        "months": [{"month": m, "cents": sums.get(m, 0), "used": True} for m in labels],
        "categories": [c for c in categories if c["month_cents"] > 0],
        "explain": _everyday_explain(labels, month_cents),
        "rare": _rare_payments(db, data, labels),
        # Selbst festgelegter Betrag; dann rechnet die Prognose mit ihm, die Zahlen darunter sind nur zum Vergleich.
        "fixed_cents": own,
        "auto_month_cents": month_cents,
    }
    if own is not None:
        out["month_cents"] = own
        out["daily_cents"] = _to_daily(own)
        out["explain"] = (("Alltag ist aus: Die Prognose rechnet nur mit Einkommen, Verträgen und Geplantem. "
                           if own == 0 else
                           f"Du hast {euro(own)} im Monat festgelegt, damit rechnet die Prognose ({euro(_to_daily(own))} am Tag). ")
                          + f"Aus den Buchungen ergäben sich {euro(month_cents)}.")
    if payees:
        grouping = payee_groups.groups(db)
        by_payee: dict[str, dict] = {}
        spelled: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for e in data["entries"]:
            if not share(e):
                continue
            name = " ".join((e["counterparty"] or "").split())
            key = grouping.of(name) or "-"
            item = by_payee.setdefault(key, {"key": key, "name": name or "Ohne Bezeichnung", "cents": 0, "count": 0,
                                             "can_exclude": key != "-", "month": 0.0})
            item["cents"] += -e["amount_cents"]
            item["month"] += -e["amount_cents"] * share(e)
            item["count"] += 1
            spelled[key][name] += 1
        for key, item in by_payee.items():
            # Ähnliche Schreibweisen stehen zusammen; gezeigt wird die häufigste.
            if spelled[key] and item["name"] != "Ohne Bezeichnung":
                item["name"] = max(spelled[key].items(), key=lambda kv: kv[1])[0] or item["name"]
        ranked = sorted(by_payee.values(), key=lambda i: -i["month"])
        out["payees"] = [{k: v for k, v in i.items() if k != "month"} | {"month_cents": round(i["month"])}
                         for i in ranked[:EVERYDAY_PAYEES_SHOWN]]
        left = defaultdict(float)
        for e in data["excluded"]:
            left[grouping.of(e["counterparty"])] += -e["amount_cents"] * share(e)
        out["excluded"] = [{**i, "month_cents": round(left.get(grouping.canon(i["key"]), 0))}
                           for i in excluded_payees(db)]
    return out


def _month_label(m: str) -> str:
    return f"{MONTH_NAMES[int(m[5:7]) - 1]} {m[:4]}"


def _everyday_explain(labels: list[str], month_cents: int) -> str:
    """Ein Satz, wie aus den Buchungen die Alltagsausgaben der Prognose werden."""
    tail = f"Zusammen {euro(month_cents)} im Monat, {euro(_to_daily(month_cents))} am Tag."
    if not labels:
        return f"Es gibt noch keinen vollen Monat, gerechnet wird mit dem bisherigen Schnitt pro Tag. {tail}"
    if len(labels) == 1:
        return f"Gerechnet wird mit dem letzten vollen Monat, {_month_label(labels[0])}. {tail}"
    return (f"Je Kategorie zählt der mittlere Monat aus {_month_label(labels[0])} bis {_month_label(labels[-1])}. "
            "Was nur in einem Monat anfällt, etwa eine Jahresversicherung, hebt die Rate so nicht; was fast jeden Monat "
            f"anfällt, zählt mit seinem üblichen Betrag. {tail}")


def _salary_period(db: Database, today: date) -> bool:
    """Aktives Hauptgehalt, und der Zeitraum ist kein Kalendermonat."""
    if periods.basis(db, today) == periods.CALENDAR:
        return False
    base = getattr(db, "parent", db)
    return any(rule.get("active") and int(rule.get("is_primary") or 0) == 1
               for rule in salary_rules.list_rules(base))


def _main_salary_key(db: Database, cons: list[dict], today: date) -> str | None:
    """Der Vertrag zum Hauptgehalt: der der jüngsten Buchung, die die Regel trifft, sonst der größte Eingang."""
    base = getattr(db, "parent", db)
    rules = salary_rules.list_rules(base)
    known = {c["key"] for c in cons}
    rows = base.query(
        "SELECT account_id, amount_cents, counterparty, counterparty_iban, purpose, is_transfer, contract_key "
        "FROM transactions WHERE amount_cents > 0 AND COALESCE(is_transfer, 0) = 0 AND contract_key IS NOT NULL "
        "ORDER BY booking_date DESC, id DESC")
    for tx in rows:
        if tx["contract_key"] not in known:
            continue
        hit = salary_rules.match_rule(base, tx, rules)
        if hit and int(hit.get("is_primary") or 0) == 1:
            return tx["contract_key"]
    return contracts_mod.main_income_key(db, cons, today)


def _before_next_salary(db: Database, cons: list[dict], upcoming: list[dict], period_end: date, today: date) -> date:
    """Der letzte Tag vor dem nächsten Hauptgehalt, höchstens ``period_end``.

    Die Budgetperiode rechnet mit dem erwarteten Tag, der Vertrag mit dem letzten Bankarbeitstag. Fällt der 30. auf
    einen Samstag, kommt das Gehalt schon am 29., also am letzten Tag der Periode, und zählte sonst mit. Als nächstes
    Gehalt gilt ein Termin in den letzten Tagen der Periode, so weit wie eine Buchung vor dem erwarteten Tag die
    neue Periode beginnt. Ein noch offenes Gehalt vom Anfang der Periode bleibt eine feste Einnahme."""
    key = _main_salary_key(db, cons, today)
    since = (period_end + timedelta(days=1 - periods.RULE_WINDOW_DAYS)).isoformat()
    for u in upcoming:
        # ``due`` ist der wahre Termin, bei einer überfälligen Zahlung steht in ``date`` schon morgen.
        if u["key"] == key and since <= u["due"] <= period_end.isoformat():
            return max(today, min(period_end, date.fromisoformat(u["date"]) - timedelta(days=1)))
    return period_end


def _budgets_reserved(db: Database, today: date, in_period: list[dict]) -> int:
    """Offene Restbudgets ohne das, was schon als Zahlung feststeht. Ohne die Einstellung bleibt der Posten null.

    ``in_period`` sind die festen Zahlungen des Zeitraums: Die Miete steckt schon in den Abbuchungen, vom Budget
    „Wohnen“ zählt nur noch, was darüber hinaus offen ist. Hat eine Oberkategorie ein Budget, enthält es ihre
    Unterkategorien; deren eigene Budgets kommen dann nicht noch einmal dazu."""
    if not db.get_setting("forecast_reserve_budgets", False):
        return 0
    # Ein Kind sieht nur sein eigenes Geld: Budgets des Haushalts mindern es nicht, und ihre Summe geht es nichts an.
    person = getattr(db, "person_id", None)
    if person is not None and db.scalar("SELECT is_child FROM persons WHERE id = ?", (person,)):
        return 0
    _cats, top = category_tree(db)
    fixed: dict[int, int] = defaultdict(int)
    for u in in_period:
        cid = u.get("category_id")
        if cid is None or u["amount_cents"] >= 0:
            continue
        for budget_of in {cid, top.get(cid, cid)}:
            fixed[budget_of] -= u["amount_cents"]
    rows = [row for row in budgets(db, today) if row["budget_cents"] > 0]
    own = {row["category_id"] for row in rows}
    total = 0
    for row in rows:
        cid = row["category_id"]
        parent = top.get(cid, cid)
        if parent != cid and parent in own:
            continue
        total += max(0, row["left_cents"] - fixed[cid])
    return total


def forecast(db: Database, horizon_days: int = HORIZON_DAYS) -> dict:
    today = date.today()
    accounts = _forecast_accounts(db)
    ids = [a["id"] for a in accounts]
    balance_now = sum(a["balance_now"] for a in accounts)
    cons = contracts_mod.list_contracts(db)
    horizon_end = today + timedelta(days=horizon_days)
    # Mit Hauptgehalt endet der Zeitraum am letzten Tag der laufenden Budgetperiode, spätestens am Tag vor dem
    # nächsten Gehalt.
    # Ohne Regel bleibt es beim nächsten Hauptgehalt binnen 40 Tagen oder dem Monatsende.
    period_end = None
    forecast_basis = "bisher"
    period_label = "bis Monatsende"
    if _salary_period(db, today):
        period_end = max(periods.bounds(db, periods.month_of(db, today))[1], today)
        forecast_basis = "hauptgehalt"
        period_label = "bis zum nächsten Gehalt"
    end = max(horizon_end, period_end) if period_end else horizon_end
    window = today + timedelta(days=1)
    upcoming = [u for u in contracts_mod.upcoming(db, window, end, cons)
                if u["account_id"] in ids or u["account_id"] is None]
    if period_end:
        period_end = _before_next_salary(db, cons, upcoming, period_end, today)
    # Überträge auf eigene Konten außerhalb der Prognose stehen fest wie eine Abbuchung.
    standing = standing_transfers(db, ids, window, end, today)
    # Käufe mit PayPal „Später bezahlen“: Der Kauf ist gebucht, das Geld geht erst mit den Raten vom Bankkonto.
    credits = paypal_credit.upcoming(db, ids, window, end, today, standing)
    # Steuer auf Fonds, die die Bank Anfang Januar einzieht (Schätzung).
    taxes = vorab.upcoming(db, ids, window, end, today)
    upcoming = sorted(upcoming + standing + credits + taxes, key=lambda x: (x["date"], x["amount_cents"]))
    # Geplante Einmalausgaben: stehen fest wie eine Abbuchung, gehören aber zu keinem Vertrag.
    plans = planned.upcoming(db, ids, window, end)
    parts = daily_parts(db, ids) if ids else {"total": 0, "everyday": 0, "saving": 0}
    rate = parts["total"]

    if period_end is None:
        # Zeitraum bis zum nächsten Hauptgehalt (oder Monatsende). Ein zweiter Arbeitgeber oder ein Nebenjob
        # mitten im Monat beendet ihn nicht, sein Eingang zählt im Zeitraum als feste Einnahme mit.
        main_key = contracts_mod.main_income_key(db, cons, today)
        next_income = next((u for u in upcoming if u["key"] == main_key), None)
        if next_income and (date.fromisoformat(next_income["date"]) - today).days <= 40:
            period_end = date.fromisoformat(next_income["date"]) - timedelta(days=1)
            period_label = "bis zum nächsten Gehalt"
        else:
            period_end = month_end(today)
        if period_end < today:
            period_end = today
    in_period = [u for u in upcoming if u["date"] <= period_end.isoformat()]
    fixed_out = sum(u["amount_cents"] for u in in_period if u["amount_cents"] < 0)
    fixed_in = sum(u["amount_cents"] for u in in_period if u["amount_cents"] > 0)
    # Was heute oder früher fällig war und noch offen ist, steht mit dem Datum von morgen in der Liste. Es zählt
    # trotzdem in diesen Zeitraum, auch am letzten Tag des Monats oder am Tag vor dem Gehalt.
    planned_out = sum(p["amount_cents"] for p in plans if p["late"] or p["date"] <= period_end.isoformat())
    buffer = int(db.get_setting("buffer_cents", 0) or 0)
    days_left = (period_end - today).days + 1
    # Rücklage für seltene Kosten: immer ausgewiesen, abgezogen nur auf Wunsch. Wer sie auf
    # einem Tagesgeldkonto hält, hat sie schon aus dem Alltag herausgenommen.
    # Mit den Änderungen an einzelnen Zahlungen, sonst zählte eine verschobene doppelt oder gar nicht.
    changed = contracts_mod.changes(db)
    rsv = savings.reserve([contracts_mod.next_payment(c, changed.get(c["key"])) for c in cons], today, period_end)
    deduct = bool(db.get_setting("deduct_reserve", False))
    budgets_reserved = _budgets_reserved(db, today, in_period)
    free = (balance_now + fixed_in + fixed_out + planned_out - buffer
            - (rsv["reserved_cents"] if deduct else 0) - budgets_reserved)

    # Tagesverlauf: Vergangenheit + Prognose
    past = ledger.balance_series(db, ids, today - timedelta(days=60), today)
    by_day = defaultdict(int)
    upcoming = sorted(upcoming + plans, key=lambda x: (x["date"], x["amount_cents"]))
    for u in upcoming:
        by_day[u["date"]] += u["amount_cents"]
    future = []
    bal = balance_now
    for i in range(1, horizon_days + 1):
        d = today + timedelta(days=i)
        bal += by_day.get(d.isoformat(), 0) - rate
        future.append((d.isoformat(), int(bal)))
    low = min(future, key=lambda x: x[1]) if future else (today.isoformat(), balance_now)
    me = month_end(today).isoformat()
    month_end_value = next((v for d, v in future if d == me), balance_now if me == today.isoformat() else None)
    return {
        "today": today.isoformat(),
        "balance_now": balance_now,
        "accounts": [{"id": a["id"], "name": a["name"], "balance": a["balance_now"], "known": a["balance_known"]} for a in accounts],
        "free_cents": free,
        "free_per_day_cents": int(free / days_left) if days_left else free,
        "period_end": period_end.isoformat(),
        "period_label": period_label,
        "forecast_end": period_end.isoformat(),
        "forecast_basis": forecast_basis,
        "budgets_reserved_cents": budgets_reserved,
        "days_left": days_left,
        "fixed_out_cents": fixed_out,
        "fixed_in_cents": fixed_in,
        "planned_out_cents": planned_out,
        "variable_daily_cents": rate,
        # Davon Sparen, Investieren und Kreditraten ohne erkannten Vertrag; der Rest ist Alltag.
        "saving_daily_cents": parts["saving"],
        "variable_expected_cents": rate * days_left,
        "everyday": everyday(db, ids, today),
        "buffer_cents": buffer,
        "reserve_cents": rsv["reserved_cents"],
        "reserve_monthly_cents": rsv["monthly_cents"],
        "reserve_deducted": deduct,
        "reserve_items": rsv["items"],
        "month_end_cents": month_end_value,
        "low_point": {"date": low[0], "cents": low[1]},
        "past": past,
        "future": future,
        "upcoming": upcoming,
    }


def spend_cents(e: dict) -> int | None:
    """Was ein Eintrag zu den Ausgaben beiträgt: positiv für eine Ausgabe, negativ für eine Erstattung.

    Eine Gutschrift in einer Ausgaben-Kategorie ist eine Erstattung, etwa eine Retoure unter „Kleidung“: Sie mindert
    die Ausgaben dieser Kategorie, statt als Einnahme zu zählen. ``None`` heißt Einnahme (oder gar nichts)."""
    cents = e["amount_cents"]
    if cents < 0:
        return -cents
    if cents > 0 and e.get("cat_kind") == "expense":
        return -cents
    return None


def flows(es) -> tuple[int, dict]:
    """Einnahmen und Ausgaben je Kategorie, ohne Umbuchungen.

    Erstattungen mindern ihre Kategorie höchstens bis auf null; was darüber hinausgeht, etwa weil der Kauf im Monat
    davor lag, zählt als Einnahme. So bleiben Ausgaben und Kategorien nie negativ."""
    income = 0
    by_cat: dict = defaultdict(int)
    for e in es:
        if e["is_transfer"]:
            continue
        spent = spend_cents(e)
        if spent is None:
            income += max(e["amount_cents"], 0)
        else:
            by_cat[e["category_id"]] += spent
    for cid, cents in list(by_cat.items()):
        if cents < 0:
            income += -cents
            del by_cat[cid]
        elif cents == 0:
            del by_cat[cid]
    return income, dict(by_cat)


def category_tree(db: Database) -> tuple[dict, dict]:
    cats = {c["id"]: c for c in db.query("SELECT * FROM categories")}
    top = {}
    for cid, c in cats.items():
        p = c
        while p.get("parent_id") and p["parent_id"] in cats:
            p = cats[p["parent_id"]]
        top[cid] = p["id"]
    return cats, top


def _rule_income(db: Database, start: date, end: date) -> tuple[int, bool, bool]:
    """Summe aktiver Regeln, ob ein Rückfall darin steckt, ob es aktive Regeln gibt."""
    rows = _budget_rule_rows(db, start, end)
    cents = sum(int(row["cents"]) for row in rows)
    return cents, any(row["fallback"] for row in rows), bool(rows)


def _active_rule_rows(db: Database, start: date, end: date) -> list[dict]:
    """Aktive Einkommensregeln mit dem Betrag der Periode, in Regelreihenfolge."""
    active = {rule["id"] for rule in salary_rules.list_rules(db) if rule.get("active")}
    return [row for row in salary_rules.income_by_rule(db, start, end) if row["rule_id"] in active]


INCOME_MODES = ("stabil", "periode")
STABLE_PERIODS = 6


def income_mode(db: Database) -> str:
    """Grundlage der Prozent-Budgets: „stabil“ (regelmäßiges Einkommen) oder „periode“ (was eingegangen ist)."""
    mode = db.get_setting("budget_income_mode", "stabil")
    return mode if mode in INCOME_MODES else "stabil"


def _stable_rule_rows(db: Database, start: date, end: date) -> list[dict]:
    """Regelmäßiges Einkommen je Regel: der feste Betrag der Regel, sonst der Median der letzten Perioden.

    So werfen Weihnachtsgeld oder eine Prämie die Budgets nicht um."""
    rows = _active_rule_rows(db, start, end)
    rules = {rule["id"]: rule for rule in salary_rules.list_rules(db)}
    seen = {row["rule_id"]: ([int(row["cents"])] if row["cents"] and not row["fallback"] else []) for row in rows}
    lo = start
    for _ in range(STABLE_PERIODS - 1):
        lo, hi = periods.bounds(db, periods.month_of(db, lo - timedelta(days=1)))
        for row in _active_rule_rows(db, lo, hi):
            if row["rule_id"] in seen and row["cents"] and not row["fallback"]:
                seen[row["rule_id"]].append(int(row["cents"]))
    for row in rows:
        row["actual_cents"] = int(row["cents"])
        expected = rules.get(row["rule_id"], {}).get("expected_cents")
        # „fallback“ bleibt: Er sagt, dass in dieser Periode noch nichts eingegangen ist.
        if expected:
            row["cents"] = int(expected)
        elif seen[row["rule_id"]]:
            row["cents"] = statistics.median_low(seen[row["rule_id"]])
    return rows


def _budget_rule_rows(db: Database, start: date, end: date) -> list[dict]:
    if income_mode(db) == "stabil":
        return _stable_rule_rows(db, start, end)
    rows = _active_rule_rows(db, start, end)
    for row in rows:
        row["actual_cents"] = int(row["cents"])
    return rows


def period_income(db: Database, on: date | None = None) -> dict:
    """Einkommen der laufenden Periode als Grundlage der Budgets (je nach Einstellung regelmäßig oder tatsächlich).
    Ohne aktive Regel ist die Summe 0 und die Liste leer."""
    on = on or date.today()
    start, end = periods.bounds(db, periods.month_of(db, on))
    rows = _budget_rule_rows(db, start, end)
    primary = next((row["name"] for row in rows if int(row["is_primary"] or 0) == 1), "")
    return {
        "cents": sum(int(row["cents"]) for row in rows),
        "actual_cents": sum(int(row["actual_cents"]) for row in rows),
        "mode": income_mode(db),
        "fallback": any(row["fallback"] for row in rows),
        "primary": primary,
        "rules": [{"name": row["name"], "cents": int(row["cents"]), "actual_cents": int(row["actual_cents"])}
                  for row in rows],
    }


def budget_total(budget_rows: list[dict]) -> dict:
    """Alle Budgets zusammen, jedes Geld einmal. Hat eine Oberkategorie ein Budget, stecken Betrag und Verbrauch ihrer
    Unterkategorien schon in ihrer Zeile (``budgets``); deren eigene Zeilen kommen dann nicht dazu."""
    rows = [b for b in budget_rows if int(b.get("budget_cents") or 0) > 0]
    own = {b["category_id"] for b in rows}
    counted = [b for b in rows if b.get("parent_id") not in own]
    return {"limit_cents": sum(int(b["budget_cents"]) for b in counted),
            "spent_cents": sum(int(b["spent_cents"]) for b in counted)}


def budget_plan(budget_rows: list[dict], income: dict) -> dict | None:
    """Budgets zusammen gegen das Einkommen (regelmäßig oder der Periode). Ohne Einkommensregel: None."""
    income_cents = int(income.get("cents") or 0)
    if not income_cents:
        return None
    planned = budget_total(budget_rows)["limit_cents"]
    return {"planned_cents": planned, "income_cents": income_cents, "over_cents": max(0, planned - income_cents),
            "mode": income.get("mode") or "stabil"}


def budget_plan_text(plan: dict) -> str:
    basis = "regelmäßig" if plan["mode"] == "stabil" else "in dieser Periode"
    return (f"Zusammen {euro(plan['planned_cents'])} verplant, {basis} kommen {euro(plan['income_cents'])} rein – "
            f"{euro(plan['over_cents'])} mehr als das Einkommen. Festbeträge prüfen oder automatisch aufteilen.")


def _budget_income_db(db: Database) -> Database:
    """Volle Datenbank fürs Einkommen der Budgets.

    Kategorie-Budgets gelten haushaltsweit. Liegt das Gehalt auf einem privaten Konto, sieht eine
    Sicht nur der gemeinsamen Konten die Buchung nicht – der Deckel und die Prozent-Budgets müssen
    trotzdem dasselbe Einkommen nutzen wie beim Speichern (``fixed_error`` / ``share_error``)."""
    return getattr(db, "parent", db)


def brake_on(category: dict, top: dict | None) -> bool:
    """Ob das Handy nach einem Kauf den Rest dieses Budgets meldet. Ohne eigene Wahl nur bei Shopping."""
    chosen = category.get("brake")
    return bool(chosen) if chosen is not None else (top or category).get("builtin_key") == "shopping"


def budgets(db: Database, on: date | None = None, limits: dict[int, int] | None = None) -> list[dict]:
    """Budgets des Monats mit Verbrauch. ``limits`` ersetzt die Budgets der Kategorien,
    etwa durch die eigenen einer Person; gezählt wird, was ``db`` an Buchungen zeigt.
    Ist budget_bp gesetzt, gilt der Anteil am Einkommen der Periode, abgerundet."""
    on = on or date.today()
    start, end = periods.bounds(db, periods.month_of(db, on))
    cats, top = category_tree(db)
    spent = defaultdict(int)
    # Wie in der Auswertung: Eine Erstattung mindert nur ihre eigene Kategorie, höchstens bis auf null. Eine Retoure
    # unter „Schuhe“ ohne Schuhkauf im Monat senkt also nicht den Verbrauch von „Kleidung“.
    _inc, by_cat = flows(sharing.spending(db, start.isoformat(), end.isoformat()))
    for cid, cents in by_cat.items():
        if not cid:
            continue
        spent[cid] += cents
        if top.get(cid) != cid:
            spent[("top", top.get(cid))] += cents
    days = (end - start).days + 1
    pace = min(max((on - start).days + 1, 0), days) / days
    out = []
    income, fell_back, has_rules = 0, False, False
    if limits is None:
        # Verbrauch aus ``db`` (z. B. nur gemeinsame Konten), Einkommen haushaltsweit.
        income, fell_back, has_rules = _rule_income(_budget_income_db(db), start, end)
    for cid, c in cats.items():
        bp = c.get("budget_bp") if limits is None else None
        if bp is not None:
            bp = int(bp)
            b = (income * bp) // 10_000 if has_rules else 0
            basis = "prozent"
        else:
            b = c["budget_cents"] if limits is None else limits.get(cid)
            basis = "fest"
            if not b:
                continue
        s = max(0, spent.get(cid, 0) + (spent.get(("top", cid), 0) if top.get(cid) == cid else 0))
        ratio = s / b if b else 0
        over = s > b
        state = "over" if over else ("warn" if b and ratio > max(0.8, pace + 0.1) else "ok")
        item = {"category_id": cid, "name": c["name"], "budget_cents": b, "spent_cents": s,
                "left_cents": b - s, "ratio": round(ratio, 3), "pace": round(pace, 3),
                "state": state, "parent_id": c["parent_id"], "brake": brake_on(c, cats.get(top.get(cid)))}
        if limits is None:
            item.update(budget_bp=bp, budget_basis=basis, income_cents=income,
                        budget_fallback=fell_back)
            if basis == "prozent" and not has_rules:
                item["budget_hint"] = "Keine Einkommensregel"
        out.append(item)
    out.sort(key=lambda x: -x["ratio"])
    return out


def month_stats(db: Database, month: str) -> dict:
    """Einnahmen und Ausgaben eines Auswertungsmonats (Kalender- oder Gehaltsmonat, siehe ``periods``)."""
    start, end = periods.bounds(db, month)
    cats, top = category_tree(db)
    inc, by_cat = flows(sharing.spending(db, start.isoformat(), end.isoformat()))
    exp = sum(by_cat.values())
    by_top = defaultdict(int)
    for cid, cents in by_cat.items():
        by_top[top.get(cid) if cid else None] += cents
    breakdown = []
    for t, cents in sorted(by_top.items(), key=lambda x: -x[1]):
        children = [{"category_id": cid, "name": cats[cid]["name"] if cid in cats else "Ohne Kategorie", "cents": v}
                    for cid, v in sorted(by_cat.items(), key=lambda x: -x[1]) if (top.get(cid) if cid else None) == t]
        breakdown.append({"category_id": t, "name": cats[t]["name"] if t in cats else "Ohne Kategorie", "cents": cents,
                          "children": children})
    return {"month": month, "income_cents": inc, "expense_cents": exp, "saldo_cents": inc - exp, "breakdown": breakdown,
            "basis": periods.basis(db), "start": start.isoformat(), "end": end.isoformat()}


def monthly_totals(db: Database, months: int = 12) -> list[dict]:
    today = date.today()
    first = periods._first(periods.month_of(db, today))
    labels = [add_months(first, i - (months - 1)).strftime("%Y-%m") for i in range(months)]
    res = {k: {"month": k, "income_cents": 0, "expense_cents": 0} for k in labels}
    # Die Grenzen jedes Monats einmal bestimmen; im Gehaltsmonat hängen sie am Gehaltseingang.
    edges = [(periods.bounds(db, k), k) for k in labels]
    start = edges[0][0][0]
    per_month: dict = defaultdict(list)
    for e in sharing.spending(db, start.isoformat(), today.isoformat()):
        day = e["booking_date"][:10]
        k = next((label for (lo, hi), label in edges if lo.isoformat() <= day <= hi.isoformat()), None)
        if k is not None:
            per_month[k].append(e)
    for k, es in per_month.items():
        inc, by_cat = flows(es)
        res[k]["income_cents"] = inc
        res[k]["expense_cents"] = sum(by_cat.values())
    return list(res.values())


def fixed_costs_monthly(cons: list[dict]) -> int:
    total = 0
    today = date.today()
    for c in cons:
        if c["kind"] != "expense" or not contracts_mod.is_running(c, today):
            continue
        total += -c["monthly_cents"]
    return total


MONTH_NAMES = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
               "November", "Dezember")
MAX_AFFORD_CENTS = 100_000_000


def afford(fc: dict, amount_cents: int, threshold_cents: int = 0) -> dict:
    """Was eine Ausgabe von heute für den Rest des Zeitraums bedeutet.

    „Nein“, wenn sie mehr kostet, als nach den festen Abbuchungen frei ist. „Knapp“, wenn danach
    weniger für den Alltag bleibt, als du sonst ausgibst, oder die Prognose unter die Warnschwelle
    fällt. Sonst „ja“."""
    amount = abs(int(amount_cents))
    days = max(1, int(fc["days_left"]))
    free_after = fc["free_cents"] - amount
    everyday = int(fc["variable_expected_cents"])
    low_after = fc["low_point"]["cents"] - amount
    if free_after < 0:
        verdict = "no"
    elif free_after < everyday or low_after < threshold_cents:
        verdict = "tight"
    else:
        verdict = "yes"
    return {
        "amount_cents": amount,
        "verdict": verdict,
        "free_before_cents": int(fc["free_cents"]),
        "free_after_cents": int(free_after),
        "per_day_before_cents": int(fc["free_cents"] / days),
        "per_day_after_cents": int(free_after / days),
        "usual_per_day_cents": int(fc["variable_daily_cents"]),
        "days_left": days,
        "period_end": fc["period_end"],
        "period_label": fc["period_label"],
        "low_point_after": {"date": fc["low_point"]["date"], "cents": int(low_after)},
        "below_threshold": low_after < threshold_cents,
    }


def month_review(db: Database, month: str) -> dict:
    """Monatsabschluss: Einnahmen, Ausgaben, Sparquote und was vom Üblichen abweicht.

    Verglichen wird mit dem Schnitt der drei Monate davor, soweit es dafür Buchungen gibt."""
    y, m = (int(x) for x in month.split("-"))
    first = date(y, m, 1)
    start, end = periods.bounds(db, month)
    stats = month_stats(db, month)
    earlier = [month_stats(db, add_months(first, -i).strftime("%Y-%m")) for i in (1, 2, 3)]
    earlier = [s for s in earlier if s["income_cents"] or s["expense_cents"]]
    usual_expense = int(sum(s["expense_cents"] for s in earlier) / len(earlier)) if earlier else None
    usual_by_cat: dict = defaultdict(int)
    for s in earlier:
        for item in s["breakdown"]:
            usual_by_cat[item["category_id"]] += item["cents"]
    categories = []
    for item in stats["breakdown"][:5]:
        usual = int(usual_by_cat[item["category_id"]] / len(earlier)) if earlier else None
        categories.append({"category_id": item["category_id"], "name": item["name"], "cents": item["cents"],
                           "usual_cents": usual, "change_cents": None if usual is None else item["cents"] - usual})
    reasons = category_reasons(db, month, [c["category_id"] for c in categories
                                           if c["change_cents"] is not None and c["change_cents"] >= REASON_MIN_CENTS])
    for c in categories:
        c["reasons"] = reasons.get(c["category_id"], [])
    # Auffällig: mindestens 30 € und ein Viertel über dem Üblichen, die größte Abweichung zuerst.
    notable = sorted((c for c in categories if c["change_cents"] is not None and c["change_cents"] >= 3000
                      and c["change_cents"] * 4 >= (c["usual_cents"] or 0)), key=lambda c: -c["change_cents"])
    biggest = None
    for e in sharing.spending(db, start.isoformat(), end.isoformat()):
        if e["is_transfer"] or e["amount_cents"] >= 0 or e["contract_key"]:
            continue
        if biggest is None or e["amount_cents"] < biggest["amount_cents"]:
            biggest = {"name": (e.get("counterparty") or "Ohne Empfänger")[:60], "amount_cents": e["amount_cents"],
                       "date": e["booking_date"]}
    income, expense = stats["income_cents"], stats["expense_cents"]
    return {
        "month": month,
        "label": f"{MONTH_NAMES[m - 1]} {y}",
        "basis": stats["basis"], "start": stats["start"], "end": stats["end"],
        "has_data": bool(income or expense),
        # Ein laufender Monat lässt sich noch nicht mit ganzen Monaten vergleichen.
        "complete": end < date.today(),
        "income_cents": income,
        "expense_cents": expense,
        "saved_cents": income - expense,
        "savings_rate": round((income - expense) / income, 4) if income > 0 else None,
        "usual_expense_cents": usual_expense,
        "expense_change_cents": None if usual_expense is None else expense - usual_expense,
        "compared_months": len(earlier),
        "categories": categories,
        "notable": [c["name"] for c in notable[:3]],
        "biggest_expense": biggest,
    }


REASON_MIN_CENTS = 3000
REASON_COUNT = 3


def category_reasons(db: Database, month: str, top_ids: list, earlier: int = 3) -> dict:
    """Warum eine Kategorie mehr kostet als sonst: die Empfänger, bei denen es am meisten mehr war.

    Je Oberkategorie in ``top_ids`` die Empfänger dieses Monats mit Betrag, Schnitt der ``earlier`` Monate davor
    (nur Monate mit Buchungen zählen) und Unterschied; nur Empfänger mit mehr als sonst, der größte Unterschied
    zuerst. Ein Empfänger, der sonst nie vorkam, hat den Schnitt 0 und gilt als neu."""
    wanted = set(top_ids)
    if not wanted:
        return {}
    _, top = category_tree(db)
    first = date.fromisoformat(month + "-01")
    labels = [month] + [add_months(first, -i).strftime("%Y-%m") for i in range(1, earlier + 1)]
    sums: dict = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))  # top -> key -> month -> cents
    names: dict = defaultdict(lambda: defaultdict(int))
    counts: dict = defaultdict(int)
    active: set[str] = set()
    grouping = payee_groups.groups(db)
    for label in labels:
        lo, hi = periods.bounds(db, label)
        for e in sharing.spending(db, lo.isoformat(), hi.isoformat()):
            cents = spend_cents(e)
            if e["is_transfer"] or cents is None:
                continue
            if cents > 0:
                active.add(label)
            t = top.get(e["category_id"]) if e["category_id"] else None
            if t not in wanted:
                continue
            name = (e.get("counterparty") or "").strip() or "Ohne Empfänger"
            key = grouping.of(name) or name.lower()
            sums[t][key][label] += cents
            if label == month:
                # Angezeigt wird der Name, wie er in diesem Monat gebucht ist.
                names[key][name[:60]] += 1
                counts[(t, key)] += 1
    compared = [label for label in labels[1:] if label in active]
    out: dict = {}
    for t in wanted:
        items = []
        for key, by_month in sums[t].items():
            if not names.get(key):
                # Nur Empfänger, bei denen in diesem Monat gebucht wurde. Eine frühere Erstattung allein
                # (Schnitt unter null) ist kein Grund für mehr Ausgaben.
                continue
            cents = by_month.get(month, 0)
            usual = int(sum(by_month.get(label, 0) for label in compared) / len(compared)) if compared else 0
            change = cents - usual
            # Wer im Monat unterm Strich nur erstattet hat, erklärt keine höheren Ausgaben.
            if cents <= 0 or change <= 0:
                continue
            shown = max(names[key].items(), key=lambda kv: kv[1])[0]
            items.append({"name": shown, "cents": cents, "usual_cents": usual, "change_cents": change,
                          "count": counts[(t, key)], "new": usual == 0})
        items.sort(key=lambda i: -i["change_cents"])
        out[t] = items[:REASON_COUNT]
    return out


WEEK_HISTORY = 8
WEEK_NOTICE_HOUR = 18


def week_review(db: Database, today: date | None = None) -> dict:
    """Die laufende Woche (Montag bis heute) im Vergleich zum Schnitt der acht Wochen davor.

    Gezählt werden Ausgaben ohne Umbuchungen und ohne Verträge, also der Alltag, den man in der Woche steuern
    kann. Wochen vor der ersten Buchung zählen nicht zum Schnitt."""
    today = today or date.today()
    start = today - timedelta(days=today.weekday())

    def spent(lo: date, hi: date) -> tuple[int, dict]:
        _inc, by_cat = flows(e for e in sharing.spending(db, lo.isoformat(), hi.isoformat())
                             if not e.get("contract_key"))
        by_top: dict = defaultdict(int)
        for cid, cents in by_cat.items():
            by_top[top.get(cid) if cid else None] += cents
        return sum(by_cat.values()), by_top

    cats, top = category_tree(db)
    first_day = db.scalar("SELECT MIN(booking_date) FROM transactions")
    total, by_top = spent(start, today)
    weeks = []
    for i in range(1, WEEK_HISTORY + 1):
        lo = start - timedelta(days=7 * i)
        if first_day and lo.isoformat() < first_day[:10]:
            break
        weeks.append(spent(lo, lo + timedelta(days=6))[0])
    usual = int(sum(weeks) / len(weeks)) if weeks else None
    top_items = sorted(((cid, cents) for cid, cents in by_top.items()), key=lambda kv: -kv[1])[:3]
    return {
        "start": start.isoformat(),
        "end": today.isoformat(),
        "week": f"{start.isocalendar()[0]}-W{start.isocalendar()[1]:02d}",
        "spent_cents": total,
        "usual_cents": usual,
        "compared_weeks": len(weeks),
        "change_cents": None if usual is None else total - usual,
        "categories": [{"category_id": cid, "name": cats[cid]["name"] if cid in cats else "Ohne Kategorie",
                        "cents": cents} for cid, cents in top_items],
    }


def week_message(review: dict, budgets: list[dict] | None = None) -> str:
    """Der Wochenrückblick in zwei, drei Sätzen für die Benachrichtigung."""
    parts = [f"Diese Woche {euro(review['spent_cents'])} ausgegeben, ohne feste Zahlungen."]
    change = review["change_cents"]
    if change is not None and review["compared_weeks"] >= 2:
        if abs(change) < 1000:
            parts.append("Etwa wie in einer üblichen Woche.")
        else:
            parts.append(f"{euro(abs(change))} {'über' if change > 0 else 'unter'} deinem Schnitt "
                         f"von {euro(review['usual_cents'])}.")
    if review["categories"]:
        parts.append("Am meisten: " + ", ".join(f"{c['name']} {euro(c['cents'])}" for c in review["categories"][:2])
                     + ".")
    tight = sorted((b for b in budgets or [] if b.get("budget_cents") and b.get("ratio", 0) >= 0.8),
                   key=lambda b: -b["ratio"])
    if tight:
        parts.append("Budget " + ", ".join(f"{b['name']} bei {round(b['ratio'] * 100)} %" for b in tight[:2]) + ".")
    return " ".join(parts)


def review_message(review: dict) -> str:
    """Der Monatsabschluss in zwei, drei Sätzen für die Benachrichtigung."""
    saved = review["saved_cents"]
    parts = [f"Einnahmen {euro(review['income_cents'])}, Ausgaben {euro(review['expense_cents'])}."]
    if review["savings_rate"] is not None and saved > 0:
        parts.append(f"Gespart {euro(saved)}, Sparquote {round(review['savings_rate'] * 100)} %.")
    elif saved < 0:
        parts.append(f"{euro(-saved)} mehr ausgegeben als eingenommen.")
    change = review["expense_change_cents"]
    if change is not None and abs(change) >= 5000:
        parts.append(f"{euro(abs(change))} {'mehr' if change > 0 else 'weniger'} als sonst.")
    if review["notable"]:
        parts.append("Auffällig: " + ", ".join(review["notable"]) + ".")
    return " ".join(parts)


SUGGEST_MONTHS = 3


def _round_budget(cents: int) -> int:
    """Auf einen runden Betrag nach oben: 5 € bis 50 €, 10 € bis 500 €, darüber 50 €."""
    step = 500 if cents <= 5000 else 1000 if cents <= 50000 else 5000
    return -(-cents // step) * step


def budget_suggestions(db: Database, today: date | None = None) -> dict:
    """Budgets aus den Ausgaben der letzten vollen Monate.

    Je Oberkategorie der Durchschnitt, aufgerundet, ohne große Einzelausgaben. Das Auffangbecken
    „Sonstiges" bekommt keinen Vorschlag: Dort hilft Zuordnen, kein Budget.
    """
    today = today or date.today()
    end = month_start(today) - timedelta(days=1)
    first = db.scalar("SELECT MIN(booking_date) FROM transactions")
    months = []
    if first:
        first_day = date.fromisoformat(first[:10])
        cursor = month_start(end)
        for _ in range(SUGGEST_MONTHS):
            # Nur Monate, die ganz in den Daten liegen; ein angebrochener erster Monat verfälscht den Schnitt.
            if cursor < month_start(first_day) or (cursor == month_start(first_day) and first_day.day > 5):
                break
            months.append(cursor)
            cursor = month_start(cursor - timedelta(days=1))
    if not months:
        return {"months": 0, "items": []}
    cats, top = category_tree(db)
    spent = defaultdict(int)
    # Eine Anschaffung im Zeitraum soll kein Monatsbudget in die Höhe treiben.
    once = one_offs(db, today)
    skipped = set()
    for e in sharing.spending(db, months[-1].isoformat(), end.isoformat()):
        cents = spend_cents(e)
        if e["is_transfer"] or cents is None or not e["category_id"]:
            continue
        if e["id"] in once:
            skipped.add(e["id"])
            continue
        spent[top.get(e["category_id"], e["category_id"])] += cents
    items = []
    # Ein Anteil am Einkommen (etwa aus der Budget-Strategie) ersetzt den Vorschlag aus den Ausgaben,
    # auch wenn er an Unterkategorien hängt.
    shared = {top.get(i, i) for i, x in cats.items() if x.get("budget_bp") is not None}
    for cid, c in cats.items():
        if c["kind"] != "expense" or c["parent_id"] or c.get("builtin_key") == "sonstiges":
            continue
        if cid in shared:
            continue
        average = spent.get(cid, 0) // len(months)
        if average < 500:
            continue
        suggested = _round_budget(average)
        current = c["budget_cents"] or None
        # Ein Budget, das schon passt, braucht keinen Vorschlag.
        if current and abs(current - suggested) <= suggested * 0.2:
            continue
        items.append({"category_id": cid, "name": c["name"], "average_cents": average,
                      "suggested_cents": suggested, "current_cents": current})
    items, free = _fit_income(db, items, today)
    items.sort(key=lambda i: -i["average_cents"])
    return {"months": len(months), "items": items, "one_off_count": len(skipped), "one_off_min_cents": ONE_OFF_MIN_CENTS,
            "free_cents": free}


def _fit_income(db: Database, items: list[dict], today: date) -> tuple[list[dict], int | None]:
    """Vorschläge nur so weit, wie das Einkommen der Budgets reicht.

    Senkungen zuerst (sie machen Platz), dann Erhöhungen nach Größe; was nicht mehr ganz passt, wird auf den
    freien Rest gekürzt oder fällt weg. Jeder einzelne Vorschlag bleibt zudem unter dem freien Rest dieser
    Kategorie (ohne die anderen Vorschläge). Übernimmt man alle, liegen die Budgets nie über dem Einkommen.
    Ohne Einkommensregel bleibt alles, wie es ist.

    Das Einkommen kommt von der vollen Datenbank: Gehalt auf einem privaten Konto darf die Vorschläge der
    gemeinsamen Budgets nicht ungekappt lassen, während Speichern denselben Deckel prüft."""
    from . import budget_strategy

    income_db = _budget_income_db(db)
    free = budget_strategy.free_budget_cents(income_db, today=today)
    if free is None:
        return items, None
    out = []
    for item in sorted(items, key=lambda i: (i["suggested_cents"] >= (i["current_cents"] or 0), -i["average_cents"])):
        current = item["current_cents"] or 0
        suggested = item["suggested_cents"]
        # Einzeln: höchstens so viel, wie diese Kategorie allein darf (bisheriges Budget zählt nicht mit).
        alone = budget_strategy.free_budget_cents(income_db, item["category_id"], today)
        if alone is not None and suggested > alone:
            step = 500 if alone <= 5000 else 1000 if alone <= 50000 else 5000
            suggested = alone // step * step
            if suggested <= current or suggested < 500:
                continue
            item = {**item, "suggested_cents": suggested, "capped": True}
        delta = item["suggested_cents"] - current
        if delta <= free:
            out.append(item)
            free -= delta
            continue
        room = current + max(0, free)
        step = 500 if room <= 5000 else 1000 if room <= 50000 else 5000
        capped = room // step * step
        if capped > current and capped >= 500:
            out.append({**item, "suggested_cents": capped, "capped": True})
            free -= capped - current
    return out, max(0, free)


def _year_period(db: Database, start: date, end: date) -> dict:
    """Summen eines Zeitraums für den Jahresrückblick, ohne Umbuchungen."""
    _cats, top = category_tree(db)
    fixed = count = 0
    by_month: dict = defaultdict(list)
    singles = []
    es = [e for e in sharing.spending(db, start.isoformat(), end.isoformat()) if not e["is_transfer"]]
    for e in es:
        count += 1
        by_month[e["booking_date"][:7]].append(e)
        if e["amount_cents"] < 0:
            if e["contract_key"]:
                fixed += -e["amount_cents"]
            else:
                singles.append(e)
    inc, by_cat = flows(es)
    exp = sum(by_cat.values())
    by_top: dict = defaultdict(int)
    for cid, cents in by_cat.items():
        by_top[top.get(cid) if cid else None] += cents
    months: dict = defaultdict(lambda: [0, 0])
    for k, group in by_month.items():
        m_inc, m_cat = flows(group)
        months[k] = [m_inc, sum(m_cat.values())]
    singles.sort(key=lambda e: e["amount_cents"])
    return {"income_cents": inc, "expense_cents": exp, "fixed_cents": fixed, "count": count, "by_top": by_top,
            "months": months, "singles": singles[:5]}


def year_review(db: Database, year: int, today: date | None = None) -> dict:
    """Jahresrückblick: Einnahmen, Ausgaben, Sparquote, Monate, Kategorien und große Einzelausgaben.

    Verglichen wird mit dem Vorjahr. Im laufenden Jahr nur bis zum selben Tag, damit ein halbes Jahr nicht
    gegen ein ganzes steht."""
    today = today or date.today()
    if not 2000 <= year <= today.year:
        raise ValueError("year")
    start = date(year, 1, 1)
    running = year == today.year
    end = today if running else date(year, 12, 31)
    cur = _year_period(db, start, end)
    prev_end = end.replace(year=year - 1) if not (end.month == 2 and end.day == 29) else date(year - 1, 2, 28)
    prev = _year_period(db, date(year - 1, 1, 1), prev_end)
    has_prev = bool(prev["income_cents"] or prev["expense_cents"])
    cats, _top = category_tree(db)

    def name(cid):
        return cats[cid]["name"] if cid in cats else "Ohne Kategorie"

    categories = []
    for cid, cents in sorted(cur["by_top"].items(), key=lambda x: -x[1])[:8]:
        before = prev["by_top"].get(cid, 0) if has_prev else None
        categories.append({"category_id": cid, "name": name(cid), "cents": cents,
                           "share": round(cents / cur["expense_cents"], 4) if cur["expense_cents"] else 0,
                           "previous_cents": before, "change_cents": None if before is None else cents - before})
    # Was im Vergleich zum Vorjahr am stärksten gestiegen oder gefallen ist, ab 100 €
    moved = []
    if has_prev:
        for cid in set(cur["by_top"]) | set(prev["by_top"]):
            change = cur["by_top"].get(cid, 0) - prev["by_top"].get(cid, 0)
            if abs(change) >= 10000:
                moved.append({"category_id": cid, "name": name(cid), "change_cents": change,
                              "cents": cur["by_top"].get(cid, 0), "previous_cents": prev["by_top"].get(cid, 0)})
        moved.sort(key=lambda c: -abs(c["change_cents"]))
    months = []
    last_month = end.month
    for m in range(1, 13):
        k = f"{year}-{m:02d}"
        inc, exp = cur["months"].get(k, [0, 0])
        months.append({"month": k, "label": MONTH_NAMES[m - 1], "income_cents": inc, "expense_cents": exp,
                       "saldo_cents": inc - exp, "future": m > last_month})
    # Bester und schwächster Monat nur unter ganzen Monaten mit Buchungen
    full = [mo for mo in months if not mo["future"] and (mo["income_cents"] or mo["expense_cents"])
            and not (running and mo["month"] == today.strftime("%Y-%m"))]
    best = max(full, key=lambda mo: mo["saldo_cents"]) if len(full) >= 2 else None
    worst = min(full, key=lambda mo: mo["saldo_cents"]) if len(full) >= 2 else None
    income, expense = cur["income_cents"], cur["expense_cents"]
    first = db.scalar("SELECT MIN(booking_date) FROM transactions")
    years = list(range(int(first[:4]), today.year + 1)) if first else [today.year]
    return {
        "year": year,
        "running": running,
        "until": end.isoformat(),
        "has_data": bool(income or expense),
        "years": years,
        "income_cents": income,
        "expense_cents": expense,
        "saved_cents": income - expense,
        "savings_rate": round((income - expense) / income, 4) if income > 0 else None,
        "fixed_cents": cur["fixed_cents"],
        "count": cur["count"],
        "previous": {
            "income_cents": prev["income_cents"], "expense_cents": prev["expense_cents"],
            "saved_cents": prev["income_cents"] - prev["expense_cents"], "until": prev_end.isoformat(),
        } if has_prev else None,
        "months": months,
        "best_month": best and {"month": best["month"], "label": best["label"], "saldo_cents": best["saldo_cents"]},
        "worst_month": worst and {"month": worst["month"], "label": worst["label"], "saldo_cents": worst["saldo_cents"]},
        "categories": categories,
        "moved": moved[:4],
        "biggest": [{"name": (e.get("counterparty") or e.get("purpose") or "Ohne Empfänger")[:60],
                     "amount_cents": e["amount_cents"], "date": e["booking_date"]} for e in cur["singles"]],
    }
