"""Wie alt die Zahlen sind.

Jede Summe in der Übersicht ist nur so aktuell wie das älteste Konto darin. Hier steht je Konto der
Tag, bis zu dem Kassensturz Bescheid weiß, und was daraus folgt:

- eine Zeile unter dem Kontostand, die alte Konten beim Namen nennt,
- ein Hinweis, wenn eine Bank nicht mehr von selbst abgerufen wird,
- ein Hinweis, wenn ein von Hand gepflegtes Konto länger als einen Abrechnungsmonat nichts bekommen hat.

Gerechnet wird nur für Konten, die in Kontostand und Prognose zählen.
"""
from __future__ import annotations

from datetime import date, timedelta

from . import banksync
from .db import Database

# Ein Konto mit Bankabruf gilt nach so vielen Tagen ohne Abruf als alt (wie der Stand des Abrufs).
LINKED_STALE_DAYS = banksync.STALE_AFTER_DAYS
# Ein Konto ohne Bankabruf: ab hier steht es unter dem Kontostand …
MANUAL_STALE_DAYS = 7
# … und ab hier kommt ein Hinweis. Eine Monatsabrechnung darf gut einen Monat alt sein.
MANUAL_ALERT_DAYS = 35
# Ohne gespeicherte PIN ruft man selbst ab; daran erinnert Kassensturz erst nach zwei Wochen.
NO_PIN_ALERT_DAYS = 14
# Ein Konto ohne Guthaben, auf dem so lange nichts gebucht wurde, ruht. Es wird nicht mehr genannt.
DORMANT_DAYS = 90
# Bargeld und Taschengeld haben keinen Stand bei einer Bank.
UNTRACKED_KINDS = ("bargeld", "taschengeld")


def _day(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d.%m.")


def _sources_by_account(db: Database) -> dict[int, dict]:
    """Zu jedem Konto mit Bankabruf die Quelle aus dem Stand des Abrufs."""
    sources = {s["id"]: s for s in banksync.sources(db)}
    out = {}
    for a in db.query("SELECT id, connection_id, eb_session_id FROM accounts WHERE archived = 0"):
        source = None
        if a.get("eb_session_id") is not None:
            source = sources.get(f"eb:{a['eb_session_id']}")
        if source is None and a.get("connection_id") is not None:
            source = sources.get(f"fints:{a['connection_id']}")
        if source is not None:
            out[a["id"]] = source
    return out


def account_state(account: dict, source: dict | None, today: date) -> dict | None:
    """Bis wann Kassensturz über ein Konto Bescheid weiß; None für Konten, die hier nicht zählen."""
    if not account.get("in_forecast") or account.get("archived") or account.get("kind") in UNTRACKED_KINDS:
        return None
    known = [d[:10] for d in (account.get("balance_date"), account.get("last_date")) if d]
    # Ein gelungener Abruf ohne neue Buchung ist auch ein Stand.
    if source and source.get("last_sync") and source["state"] == "ok":
        known.append(str(source["last_sync"])[:10])
    if not known:
        return None
    # Vorgemerkte Buchungen können ein Datum in der Zukunft tragen.
    stand = min(max(known), today.isoformat())
    days = (today - date.fromisoformat(stand)).days
    last_tx = account.get("last_date")
    quiet = last_tx is None or (today - date.fromisoformat(last_tx[:10])).days >= DORMANT_DAYS
    dormant = source is None and not account.get("balance_now") and quiet
    limit = LINKED_STALE_DAYS if source else MANUAL_STALE_DAYS
    return {"account_id": account["id"], "name": account["name"], "date": stand, "days": days,
            "linked": source is not None, "source": source["id"] if source else None,
            "source_state": source["state"] if source else None,
            "stale": days >= limit and not dormant, "dormant": dormant}


def summary(db: Database, accounts: list[dict], today: date | None = None) -> dict:
    """Stand je Konto und die alten Konten, das älteste zuerst."""
    today = today or date.today()
    sources = _sources_by_account(db)
    items = [s for s in (account_state(a, sources.get(a["id"]), today) for a in accounts) if s]
    stale = sorted((i for i in items if i["stale"]), key=lambda i: (-i["days"], i["name"]))
    live = [i["date"] for i in items if not i["dormant"]]
    return {"oldest": min(live) if live else None, "accounts": items, "stale": stale}


def _week(today: date) -> str:
    year, week, _ = today.isocalendar()
    return f"{year}-{week:02d}"


def _names(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " und " + names[-1]


def alerts(db: Database, state: dict, today: date | None = None) -> list[dict]:
    """Hinweise zum Abruf und zu alten Ständen. ``state`` kommt aus summary()."""
    today = today or date.today()
    week = _week(today)
    out = []
    sources = banksync.sources(db)
    by_source: dict[str, list[dict]] = {}
    for item in state["accounts"]:
        if item["source"]:
            by_source.setdefault(item["source"], []).append(item)

    # Alle Banken ohne Schlüssel in einem Hinweis: Es fehlt eine Datei, nicht jede Bank einzeln.
    no_key = [s["name"] for s in sources if s["state"] == "no_key"]
    if no_key:
        out.append({"key": f"sync:no-key:{week}", "level": "warning", "sync": "eb",
                    "title": "Bankabruf steht: Schlüssel fehlt",
                    "text": f"Ohne den privaten Schlüssel von Enable Banking ruft Kassensturz {_names(no_key)} nicht ab. "
                            "Lade die .pem-Datei unter Konten → Open Banking wieder hoch; die Freigaben der Banken bleiben."})
    for s in sources:
        if s["state"] in ("no_key", "no_accounts", "expired", "duplicate"):
            continue  # „expired“ meldet die Übersicht schon mit dem Knopf zum Erneuern
        linked = by_source.get(s["id"], [])
        # Wie lange ohne Abruf: am Stand der Konten gemessen, sonst am letzten gelungenen Abruf.
        days = max((i["days"] for i in linked), default=None)
        if days is None and s["last_sync"]:
            days = (today - date.fromisoformat(str(s["last_sync"])[:10])).days
        since = f" Der letzte Stand ist vom {_day((today - timedelta(days=days)).isoformat())}." if days else ""
        base = {"level": "warning", "sync": s["id"].split(":")[0]}
        if s["id"].startswith("fints:") and s["state"] == "error" and not s["automatic"]:
            out.append({**base, "key": f"sync:rejected:{s['id']}:{week}",
                        "title": f"{s['name']} wird nicht mehr abgerufen",
                        "text": "Die Bank hat die letzte Anmeldung abgelehnt. Damit sie den Zugang nicht sperrt, versucht "
                                f"Kassensturz es nicht von selbst wieder.{since} Prüfe Anmeldename und PIN und starte den "
                                "Abruf einmal von Hand unter Konten → Bankzugänge per FinTS."})
        elif s["state"] == "needs_pin":
            if days is not None and days >= NO_PIN_ALERT_DAYS:
                out.append({**base, "level": "info", "key": f"sync:no-pin:{s['id']}:{week}",
                            "title": f"{s['name']}: seit {days} Tagen kein Abruf",
                            "text": "Ohne gespeicherte PIN ruft Kassensturz diese Bank nicht von selbst ab. Starte den Abruf "
                                    "unter Konten → Bankzugänge per FinTS; dort lässt sich die PIN auch speichern."})
        elif days is not None and days >= LINKED_STALE_DAYS:
            why = "Der Abruf scheitert" if s["state"] == "error" else "Der tägliche Abruf ist nicht gelaufen"
            out.append({**base, "key": f"sync:stale:{s['id']}:{week}",
                        "title": f"{s['name']}: seit {days} Tagen kein Abruf",
                        "text": f"{why}.{since} Kontostand und Prognose rechnen so lange mit dem alten Stand. "
                                "Unter Konten steht beim Bankzugang der Grund."})
    for item in state["stale"]:
        if item["linked"] or item["days"] < MANUAL_ALERT_DAYS:
            continue
        out.append({"key": f"stand:{item['account_id']}:{item['date']}", "level": "info", "account": item["account_id"],
                    "title": f"{item['name']}: Stand vom {_day(item['date'])}",
                    "text": f"Seit {item['days']} Tagen ist nichts dazugekommen. Importiere einen neuen Auszug, verbinde die "
                            "Bank oder trag den Stand ein; sonst rechnen Kontostand und Prognose mit dem alten."})
    return out
