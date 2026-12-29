"""Shopping-Bremse: Nach einem Kauf sagt das Handy, was vom Budget noch übrig ist und für wie viele Tage.

Gerechnet wird nichts Eigenes: Verbrauch und Rest kommen aus denselben Zeilen wie auf der Budgetseite, die Tage aus
dem Auswertungsmonat. Das Budget des Haushalts zählt die gemeinsamen Konten, das eigene die Konten der Person; genau
so wird ein Kauf dem einen oder dem anderen zugerechnet.

Ob ein Budget bremst, steht an der Kategorie (``analytics.brake_on``). Ohne eigene Wahl tut es Shopping samt
Unterkategorien, sonst nichts.
"""
from __future__ import annotations

from datetime import date

from . import analytics, household, periods
from .util import euro


def _purchases(view, ids: list[int], start: date, end: date) -> list[dict]:
    """Welche dieser Buchungen Käufe im laufenden Zeitraum sind, je mit allen Kategorien, auch aus einer Aufteilung."""
    if not ids:
        return []
    marks = ",".join("?" * len(ids))
    rows = view.query(
        f"SELECT t.id, t.amount_cents, t.counterparty, t.category_id, a.owner_person_id FROM transactions t "
        f"JOIN accounts a ON a.id = t.account_id WHERE t.id IN ({marks}) AND t.amount_cents < 0 AND t.is_transfer = 0 "
        "AND substr(t.booking_date, 1, 10) BETWEEN ? AND ? ORDER BY t.id", (*ids, start.isoformat(), end.isoformat()))
    parts: dict[int, dict[int, int]] = {}
    for s in view.query(f"SELECT tx_id, category_id, amount_cents FROM splits WHERE tx_id IN ({marks})", ids):
        of = parts.setdefault(s["tx_id"], {})
        of[s["category_id"]] = of.get(s["category_id"], 0) + abs(s["amount_cents"])
    for r in rows:
        r["parts"] = parts.get(r["id"]) or {r["category_id"]: -r["amount_cents"]}
    return rows


def _text(budget: dict, bought: list[tuple[dict, int]], end: date, today: date) -> tuple[str, str]:
    left, days = budget["left_cents"], (end - today).days + 1
    span = "heute" if days == 1 else f"{days} Tage"
    if left > 0:
        title = f"{budget['name']}: noch {euro(left)} für {span}"
    elif left == 0:
        title = f"{budget['name']}: Budget aufgebraucht"
    else:
        title = f"{budget['name']}: {euro(-left)} über dem Budget"
    if len(bought) == 1:
        shop = " ".join((bought[0][0]["counterparty"] or "").split())[:40]
        new = f"Neu: {euro(bought[0][1])}" + (f" bei {shop}" if shop else "")
    else:
        new = f"Neu: {len(bought)} Käufe für zusammen {euro(sum(cents for _, cents in bought))}"
    text = f"{new}. Ausgegeben sind {euro(budget['spent_cents'])} von {euro(budget['budget_cents'])}."
    if left > 0 and days > 1 and left // days >= 100:
        text += f" Das reicht für etwa {left // days // 100} € am Tag."
    elif left <= 0 and days > 1:
        text += f" Der Monat geht noch {span}."
    return title, text


def notices(db, person_id: int | None, ids: list[int], today: date | None = None) -> list[dict]:
    """Je gebremstem Budget, in das diese Buchungen fallen, eine Mitteilung für die Person.

    ``covers`` nennt den Hinweis „Budget überschritten“, den die Mitteilung schon enthält."""
    if not ids:
        return []
    today = today or date.today()
    view = household.view(db, person_id)
    month = periods.month_of(view, today)
    start, end = periods.bounds(view, month)
    bought = _purchases(view, ids, start, end)
    if not bought:
        return []
    _cats, top = analytics.category_tree(db)
    split = db.has_private_accounts()
    groups = [("household", analytics.budgets(db.part("shared"), today), [b for b in bought if not split or b["owner_person_id"] is None])]
    if person_id is not None:
        groups.append(("own", household.own_budgets(db, person_id, today), [b for b in bought if b["owner_person_id"] == person_id]))
    out = []
    for kind, budgets, rows in groups:
        for budget in budgets:
            if not budget["brake"] or budget["budget_cents"] <= 0:
                continue
            cid = budget["category_id"]
            hits = [(r, cents) for r in rows
                    if (cents := sum(c for cat, c in r["parts"].items() if cat and cid in (cat, top.get(cat))))]
            if not hits:
                continue
            title, text = _text(budget, hits, end, today)
            over = f"budget:{cid}:{month}" if kind == "household" else f"own-budget:{person_id}:{cid}:{month}"
            out.append({"key": f"brake:{kind}:{cid}:{max(r['id'] for r, _ in hits)}", "title": title, "message": text,
                        "covers": over if budget["state"] == "over" else None})
    return out
