"""HTTP-Routen: Kategorien, Budgets, Regeln, Änderungsprotokoll. Aus main.py ausgelagert; main.py bindet sie ein."""
from __future__ import annotations

import re
from datetime import date

from fastapi import APIRouter, Body

from . import analytics, audit, budget_strategy, categorize, household, kategorien, periods
from .db import get_db, now_iso
from .util import euro
from .web import _changed, _err

router = APIRouter()

# --- Kategorien, Budgets, Regeln ------------------------------------------------------

@router.get("/api/categories")
def categories():
    return get_db().query("SELECT * FROM categories ORDER BY sort, name")


@router.post("/api/categories")
def create_category(body: dict = Body(...)):
    db = get_db()
    name = (body.get("name") or "").strip()
    if not name:
        _err(400, "Name fehlt.")
    parent = body.get("parent_id")
    kind = body.get("kind") or "expense"
    if parent:
        p = db.one("SELECT kind, sort FROM categories WHERE id = ?", (parent,))
        kind = p["kind"] if p else kind
    sort = (db.scalar("SELECT MAX(sort) FROM categories") or 0) + 10
    cid = db.insert("categories", {"name": name[:60], "parent_id": parent, "kind": kind, "sort": sort})
    audit.subject(name[:60])
    return db.one("SELECT * FROM categories WHERE id = ?", (cid,))


def _budget_bp(value):
    """Basispunkte 0 bis 10000, oder None zum Löschen."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 10_000:
        _err(400, "Das Prozent-Budget muss eine ganze Zahl von 0 bis 10000 sein.")
    return value


@router.patch("/api/categories/{cid}")
def update_category(cid: int, body: dict = Body(...)):
    db = get_db()
    data = {}
    if "name" in body and (body["name"] or "").strip():
        data["name"] = body["name"].strip()[:60]
    if "budget_cents" in body:
        b = body["budget_cents"]
        data["budget_cents"] = int(b) if b not in (None, "", 0) else None
        if data["budget_cents"]:
            # Festbetrag ersetzt einen Anteil, sonst bliebe der Anteil in der Summe wirksam.
            data.setdefault("budget_bp", None)
            problem = budget_strategy.fixed_error(get_db(), cid, data["budget_cents"])
            if problem:
                _err(400, problem)
    if "budget_bp" in body:
        data["budget_bp"] = _budget_bp(body["budget_bp"])
        if data["budget_bp"]:
            problem = budget_strategy.share_error(get_db(), cid, data["budget_bp"])
            if problem:
                _err(400, problem)
    if "brake" in body:
        if not isinstance(body["brake"], bool):
            _err(400, "Ungültige Angabe.")
        data["brake"] = int(body["brake"])
    if "budget_group" in body:
        group = body["budget_group"]
        if group is not None and group not in budget_strategy.GROUPS:
            _err(400, "Unbekannte Gruppe.")
        data["budget_group"] = group
    if "parent_id" in body:
        try:
            data["parent_id"] = kategorien.check_parent(db, cid, body["parent_id"])
        except kategorien.CategoryError as error:
            _err(400, str(error))
    before = db.one("SELECT name, parent_id, budget_cents, budget_bp, brake FROM categories WHERE id = ?", (cid,))
    db.update("categories", "id", cid, data)
    if before:
        _note_category(before, data)
    _changed()
    return db.one("SELECT * FROM categories WHERE id = ?", (cid,))


def _note_category(before: dict, data: dict) -> None:
    parts = []
    if "name" in data and data["name"] != before["name"]:
        parts.append(f"Kategorie „{before['name']}“ heißt jetzt „{data['name']}“")
    if "parent_id" in data and data["parent_id"] != before["parent_id"]:
        parts.append(kategorien.moved_text(get_db(), data.get("name") or before["name"], data["parent_id"]))
    if "budget_cents" in data and data["budget_cents"] != before["budget_cents"]:
        name = data.get("name") or before["name"]
        if data["budget_cents"] is None:
            parts.append(f"Budget „{name}“ entfernt (vorher {euro(before['budget_cents'])})")
        elif before["budget_cents"] is None:
            parts.append(f"Budget „{name}“ festgelegt: {euro(data['budget_cents'])}")
        else:
            parts.append(f"Budget „{name}“: {euro(data['budget_cents'])} statt {euro(before['budget_cents'])}")
    if "budget_bp" in data and data["budget_bp"] != before["budget_bp"]:
        name = data.get("name") or before["name"]
        if data["budget_bp"] is None:
            parts.append(f"Prozent-Budget „{name}“ entfernt")
        else:
            whole, frac = divmod(int(data["budget_bp"]), 100)
            parts.append(f"Prozent-Budget „{name}“: {whole},{frac:02d} %")
    if "brake" in data and data["brake"] != before["brake"]:
        parts.append(f"Rest nach jedem Kauf melden, „{data.get('name') or before['name']}“: {'an' if data['brake'] else 'aus'}")
    for text in parts:
        audit.note(text)
    if not parts:
        audit.skip()


@router.delete("/api/categories/{cid}")
def delete_category(cid: int):
    db = get_db()
    if not db.one("SELECT id FROM categories WHERE id = ?", (cid,)):
        _err(404, "Kategorie nicht gefunden.")
    try:
        audit.subject(kategorien.delete(db, cid)["name"])
    except kategorien.CategoryError as error:
        _err(400, str(error))
    _changed()
    return {"ok": True}


@router.get("/api/budget-strategy")
def get_budget_strategy(month: str = ""):
    label = month if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month or "") else None
    return budget_strategy.overview(get_db(), label)


@router.post("/api/budget-strategy/notgroschen")
def post_emergency_goal():
    try:
        gid = budget_strategy.add_emergency_goal(get_db())
    except budget_strategy.StrategyError as error:
        _err(400, str(error))
    audit.note("Sparziel „Notgroschen“ angelegt oder angepasst")
    _changed()
    return {"ok": True, "id": gid}


@router.post("/api/budget-strategy")
def post_budget_strategy(body: dict = Body(...)):
    """Vorschlag für eine Aufteilung; mit apply=true werden die Prozent-Budgets gesetzt."""
    db = get_db()
    template = body.get("template")
    shares = budget_strategy.TEMPLATES[template]["shares"] if template in budget_strategy.TEMPLATES \
        else body.get("shares")
    keep = body.get("keep_fixed", True) is not False
    try:
        if body.get("apply") is True:
            result = budget_strategy.apply(db, shares, template, keep_fixed=keep)
            audit.note(f"Budget-Strategie {'/'.join(str(v // 100) for v in result['shares'].values())} angewandt")
            _changed()
            return result
        audit.skip()
        return budget_strategy.plan(db, shares, keep_fixed=keep)
    except budget_strategy.StrategyError as error:
        _err(400, str(error))


@router.get("/api/budgets")
def get_budgets(month: str = "", person: int | None = None):
    """Budgets des Haushalts oder, mit ``person``, die eigenen einer Person auf ihren eigenen Konten."""
    db = get_db()
    today = date.today()
    label = month if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month or "") else periods.month_of(db, today)
    on = today if label == periods.month_of(db, today) else periods.bounds(db, label)[1]
    if person is not None:
        if not household.person_exists(db, person):
            _err(404, "Diese Person gibt es nicht.")
        own = db.part("own", person)
        return {"budgets": household.own_budgets(db, person, on), "stats": analytics.month_stats(own, label),
                "limits": household.own_budget_limits(db, person)}
    shared = db.part("shared")
    rows = analytics.budgets(shared, on)
    # Einkommen haushaltsweit (Gehalt kann privat liegen); Verbrauch der Budgets bleibt gemeinsam.
    plan = analytics.budget_plan(rows, analytics.period_income(analytics._budget_income_db(shared), on))
    return {"budgets": rows, "stats": analytics.month_stats(db, label),
            "plan": plan, "plan_text": analytics.budget_plan_text(plan) if plan and plan["over_cents"] else None,
            # Vorschläge aus den letzten vollen Monaten, wie in der App
            "suggestions": analytics.budget_suggestions(shared)}


@router.get("/api/rules")
def rules():
    db = get_db()
    return db.query("SELECT r.*, c.name AS category_name FROM rules r LEFT JOIN categories c ON c.id = r.category_id ORDER BY r.priority, r.id")


@router.get("/api/learned")
def learned_categories():
    return get_db().query(
        "SELECT l.id, l.label, l.sign, l.category_id, c.name AS category_name FROM learned_categories l "
        "LEFT JOIN categories c ON c.id = l.category_id WHERE l.parent_id IS NULL ORDER BY l.label COLLATE NOCASE")


@router.delete("/api/learned/{lid}")
def forget_learned(lid: int):
    db = get_db()
    categorize.forget(db, lid)
    changed = categorize.recategorize(db)
    _changed()
    return {"ok": True, "recategorized": changed}


@router.post("/api/rules")
def create_rule(body: dict = Body(...)):
    db = get_db()
    pattern = (body.get("pattern") or "").strip()
    if not pattern:
        _err(400, "Suchbegriff fehlt.")
    cat = db.one("SELECT * FROM categories WHERE id = ?", (body.get("category_id"),)) if body.get("category_id") else None
    audit.subject(f"„{pattern[:40]}“ → " + ("Umbuchung" if body.get("mark_transfer") or (cat and cat["kind"] == "transfer")
                                               else (cat["name"] if cat else "keine Kategorie")))
    rid = db.insert("rules", {"pattern": pattern, "field": body.get("field") or "any", "sign": body.get("sign") or "any",
                              "category_id": cat["id"] if cat else None,
                              "mark_transfer": 1 if (body.get("mark_transfer") or (cat and cat["kind"] == "transfer")) else 0,
                              "priority": int(body.get("priority") or 100), "enabled": 1, "created": now_iso()})
    n = categorize.recategorize(db)
    _changed()
    return {"id": rid, "recategorized": n}


@router.patch("/api/rules/{rid}")
def update_rule(rid: int, body: dict = Body(...)):
    db = get_db()
    data = {k: body[k] for k in ("pattern", "field", "sign", "category_id", "priority", "enabled", "mark_transfer") if k in body}
    db.update("rules", "id", rid, data)
    n = categorize.recategorize(db)
    _changed()
    return {"ok": True, "recategorized": n}


@router.delete("/api/rules/{rid}")
def delete_rule(rid: int):
    db = get_db()
    pattern = db.scalar("SELECT pattern FROM rules WHERE id = ?", (rid,))
    audit.subject(f"„{pattern[:40]}“" if pattern else None)
    db.execute("DELETE FROM rules WHERE id = ?", (rid,))
    n = categorize.recategorize(db)
    _changed()
    return {"ok": True, "recategorized": n}


@router.post("/api/recategorize")
def recategorize_all():
    n = categorize.recategorize(get_db())
    _changed()
    return {"recategorized": n}
