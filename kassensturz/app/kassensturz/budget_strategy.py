"""Budget-Strategie: das Einkommen nach einer Faustregel wie 50/30/20 auf die Budgets verteilen.

Drei Gruppen – Bedarf, Wünsche, Sparen. Jede Kategorie gehört zu einer Gruppe (Vorgabe nach der
Standardkategorie, änderbar). Der Anteil einer Gruppe wird auf ihre Kategorien im Verhältnis zu
den Ausgaben der letzten drei Monate verteilt und als Prozent-Budget (budget_bp) gesetzt.
Hat eine Kategorie Unterkategorien aus verschiedenen Gruppen (Finanzen: Steuern und Sparen),
bekommen die Unterkategorien die Budgets statt der Oberkategorie.
"""
from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import date, timedelta

from . import analytics, periods, salary_rules, savings, sharing
from .db import Database
from .util import euro

GROUPS = {"bedarf": "Bedarf", "wuensche": "Wünsche", "sparen": "Sparen & Investieren"}
TEMPLATES = {
    "ausgewogen": {"name": "Ausgewogen", "shares": {"bedarf": 5000, "wuensche": 3000, "sparen": 2000}},
    "sparfokus": {"name": "Sparfokus", "shares": {"bedarf": 5000, "wuensche": 1500, "sparen": 3500}},
    "geniesser": {"name": "Genießer", "shares": {"bedarf": 5000, "wuensche": 4000, "sparen": 1000}},
}
SETTING = "budget_strategy"
# Höchste Buchungs-ID, bis zu der ein automatisches Aufteilen nach Hauptgehalt schon geprüft wurde.
SALARY_TX_KEY = "budget_strategy_salary_tx"
LOOKBACK_DAYS = 90
# Vorgabe je Standardkategorie; eigene Kategorien erben die Gruppe der Oberkategorie, sonst Wünsche.
DEFAULT_GROUP = {
    "wohnen": "bedarf", "lebensmittel": "bedarf", "mobilitaet": "bedarf", "versicherungen": "bedarf",
    "gesundheit": "bedarf", "bildung": "bedarf", "finanzen": "bedarf", "gebuehren": "bedarf",
    "steuern": "bedarf", "kredite": "bedarf", "bargeld": "wuensche", "sparen": "sparen",
    "abos": "wuensche", "shopping": "wuensche", "freizeit": "wuensche", "spenden": "wuensche",
    "sonstiges": "wuensche",
}


class StrategyError(ValueError):
    """Die Angaben zur Strategie passen nicht."""


def _expense_cats(db: Database) -> dict[int, dict]:
    rows = db.query("SELECT id, name, parent_id, kind, builtin_key, budget_group, budget_cents, budget_bp "
                    "FROM categories")
    return {r["id"]: r for r in rows if r["kind"] == "expense"}


def _fixed(cats: dict[int, dict]) -> dict[int, int]:
    """Festbeträge, die von Hand gesetzt sind: Sie bleiben, die Strategie verteilt nur den Rest."""
    return {cid: int(c["budget_cents"]) for cid, c in cats.items()
            if c.get("budget_bp") is None and c.get("budget_cents")}


def _counted(db: Database, category_id: int | None) -> list[dict]:
    """Die Budgets, die gegen das Einkommen zählen, ohne die Kategorie, für die gefragt wird.

    Das Budget einer Oberkategorie enthält die ihrer Unterkategorien, wie in ``analytics.budget_total``: Hat sie eins,
    zählen deren eigene nicht dazu. Gefragt für eine Oberkategorie oder für eine Unterkategorie in so einem Budget,
    bleibt deshalb die ganze Familie außen vor."""
    rows = db.query("SELECT id, parent_id, budget_cents, budget_bp FROM categories WHERE kind = 'expense'")
    parents = {r["id"]: r["parent_id"] for r in rows}
    own = {r["id"] for r in rows if (r["budget_bp"] if r["budget_bp"] is not None else r["budget_cents"])}
    parent = parents.get(category_id)
    family = parent if parent in own else category_id
    return [r for r in rows if r["id"] in own and r["parent_id"] not in own
            and r["id"] != category_id and (family is None or family not in (r["id"], r["parent_id"]))]


def free_share_bp(db: Database, category_id: int | None = None, today: date | None = None) -> int:
    """Wie viel Prozent des Einkommens (Hundertstel) noch frei sind, ohne die Kategorie selbst.

    Belegt sind die Anteile der übrigen Kategorien und ihre Festbeträge, gemessen am Einkommen der Budgets."""
    income = analytics.period_income(analytics._budget_income_db(db), today)["cents"]
    used = 0
    for r in _counted(db, category_id):
        if r["budget_bp"] is not None:
            used += int(r["budget_bp"])
        elif r["budget_cents"] and income:
            used += -(-int(r["budget_cents"]) * 10_000 // income)  # aufrunden
    return max(0, 10_000 - used)


def free_budget_cents(db: Database, category_id: int | None = None, today: date | None = None) -> int | None:
    """Wie viele Cent des Monatseinkommens noch frei verplant werden dürfen, ohne die Kategorie selbst.

    Ohne Einkommensregel (Summe 0): None – dann gibt es keine Grenze in Euro.
    Prozent-Budgets zählen mit ihrem Betrag am aktuellen Einkommen der Periode.
    Das Einkommen kommt von der vollen Datenbank (Gehalt kann auf einem privaten Konto liegen)."""
    income = analytics.period_income(analytics._budget_income_db(db), today)["cents"]
    if not income:
        return None
    used = 0
    for r in _counted(db, category_id):
        if r["budget_bp"] is not None:
            used += income * int(r["budget_bp"]) // 10_000
        elif r["budget_cents"]:
            used += int(r["budget_cents"])
    return max(0, income - used)


def share_error(db: Database, category_id: int, share_bp: int) -> str | None:
    """Fehlertext, wenn der Anteil mehr verplanen würde als das Einkommen; sonst None."""
    free = free_share_bp(db, category_id)
    if share_bp <= free:
        return None
    whole, frac = divmod(free, 100)
    text = f"{whole},{frac:02d}".replace(",00", "")
    return (f"Höchstens {text} % sind noch frei – mit mehr wären die Budgets zusammen höher als das Einkommen. "
            "Andere Budgets verkleinern oder automatisch aufteilen.")


def fixed_error(db: Database, category_id: int, limit_cents: int, today: date | None = None) -> str | None:
    """Fehlertext, wenn der Festbetrag die Budgets über das Monatseinkommen treiben würde; sonst None."""
    free = free_budget_cents(db, category_id, today)
    if free is None or limit_cents <= free:
        return None
    return (f"Höchstens {euro(free)} sind noch frei – mit mehr wären die Budgets zusammen höher als das Einkommen. "
            "Andere Budgets verkleinern oder automatisch aufteilen.")


def group_of(cats: dict[int, dict], cid: int) -> str:
    """Gruppe einer Kategorie: eigene Wahl, sonst Vorgabe, sonst die der Oberkategorie."""
    seen = set()
    while cid in cats and cid not in seen:
        seen.add(cid)
        c = cats[cid]
        if c.get("budget_group") in GROUPS:
            return c["budget_group"]
        if c.get("builtin_key") in DEFAULT_GROUP:
            return DEFAULT_GROUP[c["builtin_key"]]
        cid = c.get("parent_id")
    return "wuensche"


def _units(cats: dict[int, dict]) -> list[int]:
    """Kategorien, die ein Budget bekommen: Oberkategorien, oder deren Unterkategorien,
    wenn diese zu verschiedenen Gruppen gehören."""
    children = defaultdict(list)
    for cid, c in cats.items():
        if c.get("parent_id") in cats:
            children[c["parent_id"]].append(cid)
    units = []
    for cid, c in cats.items():
        if c.get("parent_id") in cats:
            continue
        kids = children.get(cid, [])
        if kids and len({group_of(cats, k) for k in kids} | {group_of(cats, cid)}) > 1:
            units.extend(kids)
        else:
            units.append(cid)
    return sorted(units)


def _spending(db: Database, cats: dict[int, dict], units: list[int], today: date) -> dict[int, int]:
    """Durchschnittliche Ausgaben je Einheit und Monat in den letzten drei Monaten."""
    start = today - timedelta(days=LOOKBACK_DAYS)
    _inc, by_cat = analytics.flows(sharing.spending(db, start.isoformat(), (today - timedelta(days=1)).isoformat()))
    unit_set = set(units)
    out: dict[int, int] = defaultdict(int)
    for cid, cents in by_cat.items():
        node = cid
        while node in cats and node not in unit_set:
            node = cats[node].get("parent_id")
        if node in unit_set:
            out[node] += cents
    return {u: out.get(u, 0) * 30 // LOOKBACK_DAYS for u in units}


def _clean_shares(shares) -> dict[str, int]:
    if not isinstance(shares, dict) or set(shares) != set(GROUPS):
        raise StrategyError("Anteile für Bedarf, Wünsche und Sparen angeben.")
    out = {}
    for key, value in shares.items():
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 10_000:
            raise StrategyError("Jeder Anteil muss zwischen 0 und 100 % liegen.")
        out[key] = value
    if sum(out.values()) != 10_000:
        raise StrategyError("Die drei Anteile müssen zusammen 100 % ergeben.")
    return out


def _split(total_bp: int, weights: dict[int, int]) -> dict[int, int]:
    """Verteilt total_bp nach Gewichten; ohne Gewichte gleichmäßig. Rest an den Größten."""
    if not weights:
        return {}
    base = sum(weights.values())
    if base <= 0:
        weights = {k: 1 for k in weights}
        base = len(weights)
    out = {k: total_bp * w // base for k, w in weights.items()}
    rest = total_bp - sum(out.values())
    if rest:
        top = max(weights, key=lambda k: (weights[k], -k))
        out[top] += rest
    return out


def _cap_percent_to_income(income: int, fixed_total: int, shares_by_cat: dict[int, int]) -> dict[int, int]:
    """Kürzt Prozent-Anteile so, dass Festbeträge plus Anteile das Einkommen nicht übersteigen.

    Festbeträge in Basispunkte umzurechnen rundet ab; ohne die Kürzung könnten die restlichen
    Anteile die verplante Summe über das Monatseinkommen treiben (oft nur wenige Cent)."""
    if not income or not shares_by_cat:
        return shares_by_cat
    room = max(0, income - fixed_total)
    # income * max_bp // 10_000 <= room  ⇒  max_bp <= room * 10_000 // income
    max_bp = room * 10_000 // income
    total = sum(shares_by_cat.values())
    if total <= max_bp:
        return shares_by_cat
    return _split(max_bp, shares_by_cat)


def _distribute(cats: dict[int, dict], units: list[int], avg: dict[int, int], fixed: dict[int, int], income: int,
                shares: dict[str, int]) -> tuple[dict, dict, dict, dict, int]:
    """Verteilt, was neben den Festbeträgen bleibt, auf die Einheiten ohne Festbetrag.

    Hat die Oberkategorie selbst einen Festbetrag oder bekommt sie einen Anteil, steckt der Festbetrag ihrer
    Unterkategorie schon darin (wie in ``_counted``) und wird nicht noch einmal abgezogen. Bleibt der Anteil der
    Oberkategorie 0, hat sie am Ende kein Budget: Dann zählt der Festbetrag doch, und es wird neu verteilt."""
    by_group: dict[str, dict[int, int]] = {g: {} for g in GROUPS}
    for u in units:
        if u not in fixed:
            by_group[group_of(cats, u)][u] = avg[u]
    budgeted = set(fixed) | set(units)
    while True:
        counted = {cid: cents for cid, cents in fixed.items() if cats[cid].get("parent_id") not in budgeted}
        fixed_total = sum(counted.values())
        # Festbeträge belegen ihren Teil der Gruppe; verteilt wird, was davon übrig bleibt.
        fixed_bp = {g: 0 for g in GROUPS}
        for cid, cents in counted.items():
            fixed_bp[group_of(cats, cid)] += cents * 10_000 // income if income else 0
        result: dict[int, int] = {}
        left_bp = {g: max(0, shares[g] - fixed_bp[g]) for g in GROUPS}
        # Brauchen Festbeträge mehr als ihre Gruppe, geht das von den anderen Gruppen ab: zusammen nie über 100 %.
        excess = sum(max(0, fixed_bp[g] - shares[g]) for g in GROUPS)
        for g in ("wuensche", "sparen", "bedarf"):
            take = min(excess, left_bp[g])
            left_bp[g] -= take
            excess -= take
        for g, weights in by_group.items():
            # Sparen richtet sich nach dem Ziel, nicht nach dem bisherigen Verhalten.
            result.update(_split(left_bp[g], {k: 0 for k in weights} if g == "sparen" else weights))
        # Abgerundete Festbetrags-Anteile würden sonst die Prozent-Budgets über das Einkommen schieben.
        result = _cap_percent_to_income(income, fixed_total, result)
        empty = {cats[cid].get("parent_id") for cid in fixed} & budgeted - set(fixed)
        empty = {cid for cid in empty if not result.get(cid)}
        if not empty:
            return result, by_group, left_bp, fixed_bp, fixed_total
        budgeted -= empty


def plan(db: Database, shares: dict, today: date | None = None, keep_fixed: bool = True) -> dict:
    """Vorschlag ohne zu speichern: je Kategorie Gruppe, bisherige Ausgaben und neuer Anteil.

    Mit ``keep_fixed=False`` werden auch Festbeträge neu aufgeteilt."""
    shares = _clean_shares(shares)
    today = today or date.today()
    cats = _expense_cats(db)
    units = _units(cats)
    avg = _spending(db, cats, units, today)
    all_fixed = _fixed(cats)
    fixed = all_fixed if keep_fixed else {}
    period = analytics.period_income(db, today)
    income = period["cents"]
    result, by_group, left_bp, fixed_bp, fixed_total = _distribute(cats, units, avg, fixed, income, shares)
    spent_total = sum(avg.values())
    hints = []
    if income and fixed_total > income:
        hints.append(f"Die Festbeträge ({euro(fixed_total)}) liegen über dem Einkommen ({euro(income)}). "
                     "Haken bei „Festbeträge behalten“ entfernen oder die Beträge anpassen.")
    for g in GROUPS:
        if left_bp[g] and not by_group[g]:
            hints.append(f"Für „{GROUPS[g]}“ gibt es keine Kategorie ohne Festbetrag – dieser Anteil bleibt frei.")
        if fixed_bp[g] > shares[g]:
            hints.append(f"Die Festbeträge in „{GROUPS[g]}“ brauchen schon {fixed_bp[g] // 100} % des Einkommens – "
                         f"mehr als die {shares[g] // 100} % der Strategie.")
    if income:
        need = sum(avg[u] for u in units if group_of(cats, u) == "bedarf")
        if need * 10_000 > shares["bedarf"] * income:
            hints.append(f"Dein Bedarf lag zuletzt bei {need * 100 // income} % des Einkommens – mehr als die "
                         f"{shares['bedarf'] // 100} % der Strategie. Die Budgets für Bedarf werden knapp.")
    else:
        hints.append("Ohne Einkommensregel sind Prozent-Budgets 0 € – unter Einstellungen → Einkommen anlegen.")
    rows = []
    for u in units:
        if u in fixed:
            rows.append({"category_id": u, "name": cats[u]["name"], "group": group_of(cats, u),
                         "avg_cents": avg[u], "fixed": True, "budget_cents": fixed[u],
                         "share_bp": fixed[u] * 10_000 // income if income else 0})
        else:
            rows.append({"category_id": u, "name": cats[u]["name"], "group": group_of(cats, u),
                         "avg_cents": avg[u], "fixed": False, "share_bp": result.get(u, 0),
                         "budget_cents": income * result.get(u, 0) // 10_000})
    rows.sort(key=lambda r: (list(GROUPS).index(r["group"]), -r["share_bp"], r["name"]))
    return {"shares": shares, "income_cents": income, "estimated": period["fallback"], "income_mode": period["mode"],
            "fixed_count": len(all_fixed), "keep_fixed": keep_fixed,
            "fixed_over_income": bool(income and fixed_total > income),
            "avg_total_cents": spent_total, "categories": rows, "hints": hints}


def apply(db: Database, shares: dict, template: str | None = None, today: date | None = None,
          keep_fixed: bool = True) -> dict:
    """Setzt die Prozent-Budgets nach dem Vorschlag und merkt sich die Strategie."""
    proposal = plan(db, shares, today, keep_fixed)
    units = {r["category_id"] for r in proposal["categories"]}
    # Prozent-Budgets außerhalb der Einheiten stammen aus einer früheren Aufteilung: entfernen.
    # Festbeträge bleiben unangetastet, außer sie sollen mit aufgeteilt werden.
    for cid in _expense_cats(db):
        if cid not in units:
            db.execute("UPDATE categories SET budget_bp = NULL WHERE id = ? AND budget_bp IS NOT NULL", (cid,))
            if not keep_fixed:
                db.execute("UPDATE categories SET budget_cents = NULL WHERE id = ?", (cid,))
    for row in proposal["categories"]:
        if not row["fixed"]:
            db.update("categories", "id", row["category_id"], {"budget_bp": row["share_bp"] or None})
    db.set_setting(SETTING, {"template": template if template in TEMPLATES else "eigene",
                             "shares": proposal["shares"]})
    return proposal


def maybe_reapply_on_primary_salary(db: Database, today: date | None = None) -> dict | None:
    """Nach neuem Hauptgehalt die gewählte Strategie erneut anwenden, Festbeträge behalten.

    Braucht eine gespeicherte Strategie und eine aktive Hauptgehalts-Regel. Beim ersten Lauf nur
    den Stand merken, damit alte Buchungen nichts auslösen. Ohne Treffer rückt nur der Stand vor."""
    chosen = db.get_setting(SETTING, None) or {}
    raw_shares = chosen.get("shares")
    if not isinstance(raw_shares, dict):
        return None
    try:
        shares = _clean_shares(raw_shares)
    except StrategyError:
        return None
    primary = [r for r in salary_rules.list_rules(db)
               if r.get("active") and int(r.get("is_primary") or 0) == 1]
    if not primary:
        return None
    max_id = int(db.scalar("SELECT COALESCE(MAX(id), 0) FROM transactions") or 0)
    seen = db.get_setting(SALARY_TX_KEY)
    if seen is None:
        db.set_setting(SALARY_TX_KEY, max_id)
        return None
    seen = int(seen)
    if max_id <= seen:
        if max_id < seen:
            db.set_setting(SALARY_TX_KEY, max_id)
        return None
    rows = db.query(
        "SELECT id, account_id, amount_cents, counterparty, counterparty_iban, purpose, is_transfer "
        "FROM transactions WHERE id > ? AND amount_cents > 0 AND COALESCE(is_transfer, 0) = 0 "
        "ORDER BY id",
        (seen,))
    hit = any(salary_rules.match_rule(db, tx, primary) for tx in rows)
    db.set_setting(SALARY_TX_KEY, max_id)
    if not hit:
        return None
    template = chosen.get("template")
    return apply(db, shares, template if template in TEMPLATES else None, today=today, keep_fixed=True)


def set_group(db: Database, category_id: int, group: str | None) -> None:
    if group is not None and group not in GROUPS:
        raise StrategyError("Unbekannte Gruppe.")
    if not db.one("SELECT id FROM categories WHERE id = ? AND kind = 'expense'", (category_id,)):
        raise StrategyError("Kategorie nicht gefunden.")
    db.update("categories", "id", category_id, {"budget_group": group})


def review(db: Database, label: str) -> dict | None:
    """Plan gegen Ist einer Periode je Gruppe: geplanter Anteil, ausgegeben, tatsächlicher Anteil."""
    chosen = db.get_setting(SETTING, None) or {}
    shares = chosen.get("shares")
    if not isinstance(shares, dict):
        return None
    start, end = periods.bounds(db, label)
    cats = _expense_cats(db)
    _inc, by_cat = analytics.flows(sharing.spending(db, start.isoformat(), end.isoformat()))
    spent = {g: 0 for g in GROUPS}
    for cid, cents in by_cat.items():
        if cid in cats:
            spent[group_of(cats, cid)] += cents
    income, _fallback, _rules = analytics._rule_income(db, start, end)
    return {"month": label, "income_cents": income, "groups": [{
        "key": g, "name": name, "plan_bp": int(shares.get(g, 0)), "spent_cents": spent[g],
        "actual_bp": spent[g] * 10_000 // income if income else None,
    } for g, name in GROUPS.items()]}


def savings_plan(db: Database, today: date | None = None) -> dict | None:
    """Wohin der Spar-Anteil dieser Periode fließt: Sparziele nach Reihenfolge, Rest Investieren.

    Ein Ziel mit Datum bekommt seine Monatsrate, eines ohne Datum alles bis zum Ziel."""
    chosen = db.get_setting(SETTING, None) or {}
    shares = chosen.get("shares")
    if not isinstance(shares, dict):
        return None
    today = today or date.today()
    income = analytics.period_income(db, today)["cents"]
    budget = income * int(shares.get("sparen", 0)) // 10_000
    left = budget
    items = []
    for goal in savings.list_goals(db, today):
        if goal["status"] == "done" or left <= 0:
            continue
        need = goal["monthly_cents"] or goal["rest_cents"]
        amount = min(left, need)
        left -= amount
        items.append({"goal_id": goal["id"], "name": goal["name"], "cents": amount,
                      "rest_cents": goal["rest_cents"], "due_date": goal["due_date"]})
    return {"budget_cents": budget, "goals": items, "invest_cents": left}


def emergency_target(db: Database, today: date | None = None, months: int = 3) -> int:
    """Notgroschen: drei typische Monatsausgaben (ohne Sparen).

    Typisch heißt: der Median der letzten drei 30-Tage-Abschnitte, höchstens das regelmäßige Monatseinkommen. Ein Monat mit
    Weihnachtsgeld und großen Einkäufen treibt das Ziel so nicht in die Höhe."""
    today = today or date.today()
    cats = _expense_cats(db)
    monthly = []
    # Drei Abschnitte zu je 30 Tagen; der Median blendet einen Ausreißer-Monat aus.
    for back in (90, 60, 30):
        lo, hi = today - timedelta(days=back), today - timedelta(days=back - 29)
        _inc, by_cat = analytics.flows(sharing.spending(db, lo.isoformat(), hi.isoformat()))
        spent = sum(c for cid, c in by_cat.items() if cid in cats and group_of(cats, cid) != "sparen")
        if spent:
            monthly.append(spent)
    if not monthly:
        return 0
    typical = statistics.median_low(monthly)
    income = analytics.period_income(db, today)
    if income["mode"] == "stabil" and income["cents"]:
        typical = min(typical, income["cents"])
    return typical * months


def add_emergency_goal(db: Database, today: date | None = None) -> int:
    """Legt das Sparziel „Notgroschen“ an erster Stelle an (oder aktualisiert dessen Ziel)."""
    target = emergency_target(db, today)
    if target <= 0:
        raise StrategyError("Für den Notgroschen fehlen noch Ausgaben der letzten drei Monate.")
    existing = db.one("SELECT id FROM goals WHERE name = 'Notgroschen'")
    if existing:
        savings.update_goal(db, existing["id"], {"target_cents": target, "priority": 0})
        return existing["id"]
    return savings.create_goal(db, {"name": "Notgroschen", "target_cents": target, "priority": 0})


def overview(db: Database, label: str | None = None) -> dict:
    chosen = db.get_setting(SETTING, None) or {}
    label = label or periods.month_of(db, date.today())
    return {"templates": {k: {"name": v["name"], "shares": v["shares"]} for k, v in TEMPLATES.items()},
            "groups": GROUPS, "chosen": chosen,
            "has_income_rules": bool(salary_rules.list_rules(db)),
            "review": review(db, label), "savings_plan": savings_plan(db),
            "emergency_target_cents": emergency_target(db),
            "has_emergency_goal": bool(db.one("SELECT id FROM goals WHERE name = 'Notgroschen'"))}
