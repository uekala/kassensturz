"""Anbindung an Home Assistant über die Supervisor-API: Sensoren und Benachrichtigungen."""
from __future__ import annotations

import logging
import os
import re
import time

import requests

from .db import Database, now_iso

log = logging.getLogger("kassensturz.ha")
API = os.environ.get("KASSENSTURZ_HA_API") or "http://supervisor/core/api"


def _token() -> str | None:
    """Als Home-Assistant-App das Token des Supervisors; im eigenständigen Betrieb ein langlebiges
    Zugriffstoken aus KASSENSTURZ_HA_TOKEN (dazu KASSENSTURZ_HA_API auf ``http://<HA>:8123/api``)."""
    return os.environ.get("SUPERVISOR_TOKEN") or os.environ.get("KASSENSTURZ_HA_TOKEN") or None


def available() -> bool:
    return bool(_token())


_down_until = 0.0


def _not_ready(r: requests.Response) -> bool:
    """Home Assistant startet gerade neu oder fährt herunter: Der Supervisor meldet 502 bis 504,
    Home Assistant selbst 400 mit „System is not ready“."""
    return r.status_code in (502, 503, 504) or (r.status_code == 400 and "not ready" in r.text.lower())


def _post(path: str, payload: dict) -> bool:
    global _down_until
    token = _token()
    if not token or time.time() < _down_until:
        return False
    try:
        r = requests.post(f"{API}{path}", json=payload, timeout=8, headers={"Authorization": f"Bearer {token}"})
        if r.status_code >= 400:
            if _not_ready(r):
                # Die übrigen Sensoren würden genauso abgewiesen: einmal melden statt für jeden einzeln.
                _down_until = time.time() + 120
                log.warning("Home Assistant ist gerade nicht bereit (%s), vermutlich ein Neustart; zwei Minuten "
                            "lang keine weiteren Anfragen.", r.status_code)
                return False
            log.warning("Home Assistant antwortet %s auf %s: %s", r.status_code, path, r.text[:200])
            return False
        return True
    except requests.RequestException as exc:
        _down_until = time.time() + 120  # nicht bei jedem Sensor erneut in den Timeout laufen
        log.warning("Home Assistant nicht erreichbar: %s", exc)
        return False


def state(entity_id: str) -> dict | None:
    """Zustand und Attribute einer Entität; ``None``, wenn es sie nicht gibt oder Home Assistant fehlt."""
    global _down_until
    token = _token()
    if not token or time.time() < _down_until:
        return None
    try:
        r = requests.get(f"{API}/states/{entity_id}", timeout=8, headers={"Authorization": f"Bearer {token}"})
    except requests.RequestException as exc:
        _down_until = time.time() + 120
        log.warning("Home Assistant nicht erreichbar: %s", exc)
        return None
    if r.status_code != 200:
        return None
    try:
        data = r.json()
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


SENSOR_PROBE = "sensor.kassensturz_kontostand"
ASSETS_PROBE = "sensor.kassensturz_sachwerte"


def missing(entity_id: str = SENSOR_PROBE) -> bool:
    """True nur, wenn Home Assistant antwortet und die Entität nicht kennt, etwa nach einem Neustart.

    Ist Home Assistant nicht erreichbar, heißt das nicht „fehlt“: Dann wartet Kassensturz, statt zu schreiben."""
    token = _token()
    if not token or time.time() < _down_until:
        return False
    try:
        r = requests.get(f"{API}/states/{entity_id}", timeout=8, headers={"Authorization": f"Bearer {token}"})
    except requests.RequestException:
        return False
    return r.status_code == 404


def slug(text: str) -> str:
    t = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")[:40] or "x"


# So viele kommende Abbuchungen stehen im Attribut naechste von sensor.kassensturz_naechste_zahlung.
NEXT_PAYMENTS = 5


def _euro(cents: int | None):
    return None if cents is None else round(cents / 100, 2)


def _anteil(bp: int | None) -> float | None:
    """Basispunkte als Prozent, zwei Nachkommastellen, nur zur Anzeige."""
    if bp is None:
        return None
    return round(int(bp) / 100, 2)


def _budget_attrs(row: dict) -> dict:
    # prozent bleibt der verbrauchte Anteil: die mitgelieferte Karte sortiert und warnt danach.
    attrs = {
        "art": row.get("budget_basis") or "fest",
        "prozent": round(row["ratio"] * 100),
        "anteil": _anteil(row.get("budget_bp")),
        "budget": _euro(row["budget_cents"]),
        "ausgegeben": _euro(row["spent_cents"]),
    }
    if row.get("budget_hint"):
        attrs["hinweis"] = row["budget_hint"]
    return attrs


def _income_attrs(income: dict) -> dict:
    rules = [{"name": rule["name"], "betrag": _euro(rule["cents"])} for rule in income["rules"]]
    attrs = {"regeln": rules, "rueckfall": bool(income.get("fallback")),
             "hauptgehalt": income.get("primary") or ""}
    if income.get("mode"):
        attrs["grundlage"] = "regelmäßig" if income["mode"] == "stabil" else "Periode"
        attrs["eingegangen"] = _euro(income.get("actual_cents") or 0)
    return attrs


def _sensor(entity: str, cents: int | None, name: str, icon: str, attrs: dict | None = None, stats: bool = False) -> bool:
    attributes = {"unit_of_measurement": "€", "device_class": "monetary", "friendly_name": name, "icon": icon}
    if stats:  # Bestände bekommen eine Langzeitstatistik, Prognosen und Restbeträge nicht
        attributes["state_class"] = "total"
    attributes.update(attrs or {})
    state = "unknown" if cents is None else _euro(cents)
    return _post(f"/states/sensor.kassensturz_{entity}", {"state": state, "attributes": attributes})


def push_assets(assets: list[dict]) -> bool:
    """Sachwerte für eine Schätzung von außen; Zustand ist ihr Wert zusammen (siehe marktwert.py)."""
    total = sum(round((a["wert"] or 0) * 100) for a in assets)
    return _sensor("sachwerte", total if assets else None, "Kassensturz Sachwerte", "mdi:car-estate",
                   {"objekte": assets, "eingabe": "input_text.kassensturz_marktwerte",
                    "format": "id:wert_heute_cent:wert_kreditende_cent:wertverlust_tausendstel_prozent;…"}, stats=True)


def push_sensors(summary: dict) -> int:
    """summary stammt aus services.build_summary()."""
    if not available():
        return 0
    fc = summary["forecast"]
    # Wie alt die Zahlen sind: der Tag des ältesten Kontos und die Konten, die schon zu lange nichts bekommen haben.
    fresh = summary.get("freshness") or {}
    age = {"aeltester_stand": fresh.get("oldest") or "", "veraltete_konten": [i["name"] for i in fresh.get("stale") or []]}
    n = 0
    n += _sensor("kontostand", fc["balance_now"], "Kassensturz Kontostand", "mdi:bank",
                 {"konten": {a["name"]: _euro(a["balance"]) for a in fc["accounts"]}, **age}, stats=True)
    n += _sensor("frei_verfuegbar", fc["free_cents"], "Kassensturz frei verfügbar", "mdi:wallet-outline",
                 {"bis": fc["period_end"], "zeitraum": fc["period_label"],
                  "pro_tag": _euro(fc["free_per_day_cents"]),
                  "prognose_bis": fc.get("forecast_end") or "",
                  "basis": fc.get("forecast_basis") or "",
                  "budgets_reserviert": _euro(fc.get("budgets_reserved_cents")), **age})
    income = summary.get("income_period") or {}
    if income.get("rules"):
        n += _sensor("einkommen_periode", int(income["cents"]), "Kassensturz Einkommen Periode",
                     "mdi:cash-plus", _income_attrs(income))
    ev = fc.get("everyday") or {}
    n += _sensor("prognose_monatsende", fc["month_end_cents"], "Kassensturz Prognose Monatsende", "mdi:chart-timeline-variant",
                 {"alltag_pro_monat": _euro(fc["variable_daily_cents"] * 30),
                  "alltag_monate": {m["month"]: _euro(m["cents"]) for m in ev.get("months") or []},
                  "alltag_kategorien": {c["name"]: _euro(c["month_cents"]) for c in ev.get("categories") or []},
                  "einzelausgaben": ev.get("one_off_count", 0), "ausgenommene_empfaenger": ev.get("excluded_count", 0)})
    n += _sensor("tiefster_stand", fc["low_point"]["cents"], "Kassensturz tiefster Stand (Prognose)", "mdi:arrow-collapse-down",
                 {"datum": fc["low_point"]["date"]})
    n += _sensor("fixkosten_monat", summary["fixed_monthly_cents"], "Kassensturz Fixkosten pro Monat", "mdi:file-document-multiple-outline",
                 {"vertraege": summary["contract_count"]})
    n += _sensor("ausgaben_monat", summary["month"]["expense_cents"], "Kassensturz Ausgaben diesen Monat", "mdi:cart-outline",
                 {"einnahmen": _euro(summary["month"]["income_cents"])})
    nxt = summary.get("next_payment")
    # Die nächsten Abbuchungen als Liste, etwa für eine Markdown-Karte.
    coming = [{"empfaenger": u["name"], "datum": u["date"], "betrag": _euro(-u["amount_cents"])}
              for u in fc.get("upcoming") or [] if u["amount_cents"] < 0][:NEXT_PAYMENTS]
    n += _sensor("naechste_zahlung", nxt["amount_cents"] if nxt else None, "Kassensturz nächste Zahlung", "mdi:calendar-clock",
                 {"empfaenger": nxt["name"], "datum": nxt["date"], "naechste": coming} if nxt else {"naechste": coming})
    for a in summary["accounts"]:
        n += _sensor(f"konto_{slug(a['name'])}", a["balance_now"], f"Kassensturz {a['name']}", "mdi:credit-card-outline",
                     {"iban": a.get("iban") or "", "stand": a.get("last_date") or ""}, stats=True)
    for b in summary["budgets"]:
        n += _sensor(f"budget_{slug(b['name'])}", b["left_cents"], f"Kassensturz Budget {b['name']}", "mdi:target",
                     _budget_attrs(b))
    worth = summary.get("worth")
    if worth:
        g = worth["groups"]
        n += _sensor("vermoegen", worth["total_cents"], "Kassensturz Vermögen", "mdi:scale-balance",
                     {"alltag": _euro(g["alltag"]), "ruecklagen": _euro(g["ruecklagen"]), "depots": _euro(g["depots"]),
                      "immobilien": _euro(g["immobilien"]),
                      "sachwerte": _euro(g["sachwerte"]), "kredite": _euro(g["kredite"])}, stats=True)
        all_balances = summary.get("all_balances", worth)
        balances = all_balances["groups"]
        n += _sensor("ersparnisse", balances["ruecklagen"] + balances["depots"], "Kassensturz Ersparnisse", "mdi:piggy-bank-outline",
                     {"ruecklagen": _euro(balances["ruecklagen"]), "depots": _euro(balances["depots"])}, stats=True)
        n += _sensor("schulden", -balances["kredite"], "Kassensturz Schulden", "mdi:hand-coin-outline",
                     {"kredite": all_balances["loan_count"]}, stats=True)
    n += _sensor("ruecklage_jahreskosten", fc.get("reserve_cents"), "Kassensturz Rücklage für Jahreskosten", "mdi:calendar-sync-outline",
                 {"pro_monat": _euro(fc.get("reserve_monthly_cents")), "abgezogen": bool(fc.get("reserve_deducted"))})
    for goal in summary.get("goals") or []:
        n += _sensor(f"sparziel_{slug(goal['name'])}", goal["saved_cents"], f"Kassensturz Sparziel {goal['name']}", "mdi:flag-checkered",
                     {"ziel": _euro(goal["target_cents"]), "rest": _euro(goal["rest_cents"]), "prozent": round(goal["progress"] * 100),
                      "bis": goal["due_date"] or "", "pro_monat": _euro(goal["monthly_cents"]), "status": goal["status"]})
    if summary.get("assets"):
        n += push_assets(summary["assets"])
    return n


def fire(event: str, data: dict) -> bool:
    """Ereignis auf dem Bus von Home Assistant, als Auslöser für Automationen."""
    if not available():
        return False
    return _post(f"/events/kassensturz_{event}", data)


def fire_once(db: Database, key: str, event: str, data: dict) -> bool:
    """Wie fire(), aber je Schlüssel nur ein einziges Mal."""
    if db.one("SELECT key FROM notices WHERE key = ?", (key,)):
        return False
    db.execute("INSERT OR IGNORE INTO notices(key, created) VALUES(?, ?)", (key, now_iso()))
    return fire(event, data)


def notify(db: Database, key: str, title: str, message: str, service: str | None,
           muted: bool = False) -> bool:
    """Eine Meldung, je Schlüssel einmal. ``muted``: nur merken, weil die App sie selbst zeigt."""
    if db.one("SELECT key FROM notices WHERE key = ?", (key,)):
        return False
    db.execute("INSERT OR IGNORE INTO notices(key, created) VALUES(?, ?)", (key, now_iso()))
    if muted or not available():
        return False
    service = (service or "").strip()
    if service.startswith("notify.") and len(service) > 7:
        return _post(f"/services/notify/{service[7:]}", {"title": title, "message": message})
    return _post("/services/persistent_notification/create",
                 {"title": title, "message": message, "notification_id": f"kassensturz_{slug(key)}"})
