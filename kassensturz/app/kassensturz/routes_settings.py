"""HTTP-Routen: Auswertung, Sparziele, Einstellungen, Export, Beispieldaten. Aus main.py ausgelagert; main.py bindet sie ein."""
from __future__ import annotations

import csv
import io
import re
import shutil
import tempfile
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import FileResponse, Response
from starlette.background import BackgroundTask

from . import (
    analytics,
    audit,
    contracts,
    demo,
    ha,
    health,
    options,
    payees,
    periods,
    report,
    salary_rules,
    savings,
    services,
    umzug,
)
from . import db as dbmod
from .db import get_db
from .web import _changed, _err

router = APIRouter()

# --- Auswertung, Einstellungen, Export ----------------------------------------------------------

@router.get("/api/stats")
def stats(month: str = ""):
    db = get_db()
    month = month or periods.month_of(db, date.today())
    return {"month": analytics.month_stats(db, month), "history": analytics.monthly_totals(db, 12),
            "review": analytics.month_review(db, month)}


@router.get("/api/report/month.pdf")
def report_month(month: str = ""):
    month = month or periods.month_of(get_db(), date.today())
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        _err(400, "Ungültiger Monat.")
    try:
        data = report.month_pdf(get_db(), month)
    except ValueError:
        _err(400, "Für diesen Monat gibt es keinen Bericht.")
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="kassensturz-{month}.pdf"'})


@router.get("/api/report/year.pdf")
def report_year(year: int = 0):
    year = year or date.today().year
    try:
        data = report.year_pdf(get_db(), year)
    except ValueError:
        _err(400, "Für dieses Jahr gibt es keinen Bericht.")
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="kassensturz-{year}.pdf"'})


@router.get("/api/year")
def year_review(year: int = 0):
    try:
        return analytics.year_review(get_db(), year or date.today().year)
    except ValueError:
        _err(400, "Für dieses Jahr gibt es keinen Rückblick.")


@router.get("/api/afford")
def afford(amount_cents: int = 0):
    if not 0 < amount_cents <= analytics.MAX_AFFORD_CENTS:
        _err(400, "Bitte einen Betrag größer als 0 eingeben.")
    db = get_db()
    threshold = int(options.load().get("warn_threshold") or 0) * 100
    return analytics.afford(analytics.forecast(db), amount_cents, threshold)


@router.get("/api/goals")
def goals():
    db = get_db()
    fc = analytics.forecast(db)
    return {"goals": savings.list_goals(db),
            "reserve": {"items": fc["reserve_items"], "reserved_cents": fc["reserve_cents"],
                        "monthly_cents": fc["reserve_monthly_cents"], "deducted": fc["reserve_deducted"]}}


@router.post("/api/goals")
def create_goal(body: dict = Body(...)):
    try:
        gid = savings.create_goal(get_db(), body)
    except savings.GoalError as error:
        _err(400, str(error))
    audit.subject(get_db().scalar("SELECT name FROM goals WHERE id = ?", (gid,)))
    return {"ok": True, "id": gid}


@router.patch("/api/goals/{gid}")
def update_goal(gid: int, body: dict = Body(...)):
    try:
        found = savings.update_goal(get_db(), gid, body)
    except savings.GoalError as error:
        _err(400, str(error))
    if not found:
        _err(404, "Sparziel nicht gefunden.")
    return {"ok": True}


@router.delete("/api/goals/{gid}")
def delete_goal(gid: int):
    audit.subject(get_db().scalar("SELECT name FROM goals WHERE id = ?", (gid,)))
    get_db().execute("DELETE FROM goals WHERE id = ?", (gid,))
    return {"ok": True}


@router.get("/api/salary-rules")
def get_salary_rules():
    return {"rules": salary_rules.list_rules(get_db())}


@router.post("/api/salary-rules")
def create_salary_rule(body: dict = Body(...)):
    try:
        rid = salary_rules.create_rule(get_db(), body)
    except salary_rules.SalaryRuleError as error:
        _err(400, str(error))
    audit.subject(get_db().scalar("SELECT name FROM salary_rules WHERE id = ?", (rid,)))
    return {"ok": True, "id": rid}


@router.patch("/api/salary-rules/{rid}")
def update_salary_rule(rid: int, body: dict = Body(...)):
    try:
        found = salary_rules.update_rule(get_db(), rid, body)
    except salary_rules.SalaryRuleError as error:
        _err(400, str(error))
    if not found:
        _err(404, "Einkommensregel nicht gefunden.")
    return {"ok": True}


@router.delete("/api/salary-rules/{rid}")
def delete_salary_rule(rid: int):
    name = get_db().scalar("SELECT name FROM salary_rules WHERE id = ?", (rid,))
    if not name:
        _err(404, "Einkommensregel nicht gefunden.")
    audit.subject(name)
    salary_rules.delete_rule(get_db(), rid)
    return {"ok": True}


@router.get("/api/settings")
def get_settings():
    db = get_db()
    opts = options.load()
    return {"profile": db.get_setting("profile", {}) or {}, "buffer_cents": db.get_setting("buffer_cents", 0) or 0,
            "deduct_reserve": bool(db.get_setting("deduct_reserve", False)),
            "forecast_reserve_budgets": bool(db.get_setting("forecast_reserve_budgets", False)),
            "budget_income_mode": analytics.income_mode(db),
            # Wonach gerade gerechnet wird, und was eingestellt ist ("auto" ohne eigene Wahl)
            "month_basis": periods.basis(db), "month_basis_choice": periods.choice(db),
            # Ab wie viel Prozent Ähnlichkeit Empfänger zusammengefasst werden (0 = gar nicht)
            "payee_similarity": payees.similarity(db),
            "options": {**{k: opts.get(k) for k in ("sync_time", "sensors", "notify_service", "warn_threshold", "mobile_server_url")},
                        "sync_slots": options.sync_slots(opts)},
            "product_id": bool((opts.get("fints_product_id") or "").strip()), "ha": ha.available()}


@router.put("/api/settings")
def put_settings(body: dict = Body(...)):
    db = get_db()
    if "profile" in body:
        p = body["profile"] or {}
        db.set_setting("profile", {k: (p.get(k) or "").strip() for k in ("name", "street", "city", "email")})
    if "buffer_cents" in body:
        db.set_setting("buffer_cents", int(body["buffer_cents"] or 0))
    if "deduct_reserve" in body:
        db.set_setting("deduct_reserve", bool(body["deduct_reserve"]))
    if "forecast_reserve_budgets" in body:
        db.set_setting("forecast_reserve_budgets", bool(body["forecast_reserve_budgets"]))
    if "budget_income_mode" in body:
        if body["budget_income_mode"] not in analytics.INCOME_MODES:
            _err(400, "Ungültige Einkommensgrundlage.")
        db.set_setting("budget_income_mode", body["budget_income_mode"])
    if "month_basis" in body:
        try:
            periods.set_basis(db, body["month_basis"])
        except ValueError:
            _err(400, "Ungültige Monatsart.")
    if "payee_similarity" in body:
        try:
            payees.set_similarity(db, body["payee_similarity"])
        except ValueError:
            _err(400, f"Ähnlichkeit bitte 0 (aus) oder {payees.MIN_SIMILARITY} bis 100 Prozent.")
    _changed()
    return get_settings()


@router.get("/api/payees/groups")
def payee_groups():
    """Welche Empfänger als derselbe gelten, mit ihren Schreibweisen, und welche du getrennt hast."""
    return payees.overview(get_db())


@router.post("/api/payees/separate")
def payee_separate(body: dict = Body(...)):
    """Einen Empfänger aus seiner Gruppe lösen oder wieder zusammenfassen lassen."""
    db = get_db()
    name = body.get("name")
    if not isinstance(name, str) or not name.strip() or len(name) > 200 or not isinstance(body.get("separate"), bool):
        _err(400, "Ungültiger Empfänger.")
    key = payees.set_separate(db, name, body["separate"])
    if key is None:
        _err(400, "Diesen Empfänger gibt es nicht.")
    audit.subject(name.strip()[:60])
    _changed()
    return payees.overview(db)


@router.post("/api/demo")
def load_demo():
    db = get_db()
    res = demo.load_demo(db)
    contracts.detect(db)
    services.schedule_refresh()
    return res


@router.delete("/api/demo")
def remove_demo():
    db = get_db()
    demo.remove_demo(db)
    contracts.detect(db)
    services.schedule_refresh()
    return {"ok": True}


@router.post("/api/refresh")
def refresh():
    services.refresh(get_db(), notify=False)
    return {"ok": True}


def _csv_safe_text(value: str | None) -> str:
    """Das Ausführen von Tabellenformeln verhindern, wenn nicht vertrauenswürdiger Text aus einer CSV geöffnet wird."""
    text = str(value or "")
    if text.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


@router.get("/api/umzug/export")
def umzug_export():
    """Vollständige Kopie der Datenbank für den Umzug in eine andere Installation."""
    db = get_db()
    target = Path(tempfile.mkdtemp(prefix="kassensturz-umzug-")) / umzug.FILENAME
    with db.lock:
        if db._depth:
            raise HTTPException(409, "Gerade läuft eine Änderung. Bitte gleich noch einmal versuchen.")
        umzug.write_copy(db.conn, target)
    return FileResponse(
        target, media_type="application/vnd.sqlite3", filename=umzug.FILENAME,
        headers={"Cache-Control": "no-store"},
        background=BackgroundTask(shutil.rmtree, target.parent, ignore_errors=True),
    )


@router.get("/api/umzug/archive")
def umzug_archive():
    """Vollständige Sicherung: Datenbank und Belege in einer ZIP-Datei."""
    db = get_db()
    target = Path(tempfile.mkdtemp(prefix="kassensturz-sicherung-")) / umzug.ARCHIVE
    with db.lock:
        if db._depth:
            raise HTTPException(409, "Gerade läuft eine Änderung. Bitte gleich noch einmal versuchen.")
        umzug.write_archive(db.conn, dbmod.DATA_DIR, target, options.VERSION)
    return FileResponse(
        target, media_type="application/zip", filename=umzug.ARCHIVE,
        headers={"Cache-Control": "no-store"},
        background=BackgroundTask(shutil.rmtree, target.parent, ignore_errors=True),
    )


@router.get("/api/health")
def health_status():
    return health.status(get_db())


@router.post("/api/health/restore-rehearsal")
def health_restore_rehearsal():
    """Probt die Wiederherstellung aus der jüngsten Kopie in einem getrennten Ordner; der Bestand bleibt unberührt."""
    return health.rehearse_restore(get_db())


@router.post("/api/health/backup-check")
def health_backup_check():
    return health.check_newest_backup(get_db())


@router.post("/api/health/external-backup")
def health_external_backup():
    """Schreibt die verschlüsselte Sicherung an den zweiten Ort sofort."""
    return health.back_up_now(get_db())


@router.get("/api/export.csv")
def export_csv():
    return export_csv_response(get_db())


def export_csv_response(db) -> Response:
    """Alle Buchungen, die ``db`` sieht, als CSV; die App gibt hier die Sicht ihres Geräts hinein."""
    rows = db.query("SELECT t.id, t.booking_date, t.value_date, a.name AS konto, t.counterparty, t.counterparty_iban, t.purpose, t.amount_cents, "
                    "c.name AS kategorie, t.is_transfer, t.note FROM transactions t JOIN accounts a ON a.id = t.account_id "
                    "LEFT JOIN categories c ON c.id = t.category_id ORDER BY t.booking_date, t.id")
    split_rows = db.query(
        "SELECT s.tx_id, s.amount_cents, c.name AS category_name FROM splits s "
        "LEFT JOIN categories c ON c.id = s.category_id ORDER BY s.tx_id, s.id"
    )
    splits_by_tx = {}
    for split in split_rows:
        splits_by_tx.setdefault(split["tx_id"], []).append(split)

    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Buchungstag", "Wertstellung", "Konto", "Gegenseite", "IBAN", "Verwendungszweck", "Betrag", "Kategorie", "Umbuchung", "Notiz", "Aufteilungen"])
    for r in rows:
        split_text = " | ".join(
            f"{_csv_safe_text(split['category_name'] or 'Ohne Kategorie')}: "
            f"{split['amount_cents'] / 100:.2f}".replace(".", ",") + " EUR"
            for split in splits_by_tx.get(r["id"], [])
        )
        w.writerow([r["booking_date"], r["value_date"], _csv_safe_text(r["konto"]), _csv_safe_text(r["counterparty"]),
                    _csv_safe_text(r["counterparty_iban"]), _csv_safe_text(r["purpose"]),
                    f"{r['amount_cents'] / 100:.2f}".replace(".", ","), _csv_safe_text(r["kategorie"]),
                    "ja" if r["is_transfer"] else "", _csv_safe_text(r["note"]), _csv_safe_text(split_text)])
    return Response(buf.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="kassensturz-{date.today()}.csv"'})
