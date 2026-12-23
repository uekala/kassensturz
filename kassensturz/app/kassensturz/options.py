"""App-Optionen aus /data/options.json (von Home Assistant gepflegt)."""
from __future__ import annotations

import contextlib
import json
import os

from .db import DATA_DIR

DEFAULTS = {
    "fints_product_id": "",
    "sync_time": "06:30",
    "syncs_per_day": 3,
    "sensors": True,
    "sensor_assets": False,
    "notify_service": "",
    "notify_new_transactions": True,
    "notify_month_review": True,
    "notify_week_review": True,
    "events": True,
    "large_transaction": 500,
    "warn_threshold": 200,
    "cancellation_reminder_days": "45,21,7",
    "import_folder": "/share/kassensturz",
    "trusted_proxies": "",
    "mobile_client_networks": "",
    "mobile_server_url": "",
    "mobile_server_url_intern": "",
    "web_pin_reset": False,
    "backup_folder": "",
    "backup_password": "",
}

VERSION = "0.3.194"

# Viele Banken erlauben vier Abrufe am Tag, ohne dass jemand davorsitzt; einer bleibt als Reserve.
MAX_SYNCS = 3
SYNC_HOURS = 6


def load() -> dict:
    opts = dict(DEFAULTS)
    with contextlib.suppress(OSError, ValueError):
        opts.update(json.loads((DATA_DIR / "options.json").read_text("utf-8")))
    if os.environ.get("KASSENSTURZ_FINTS_PRODUCT_ID"):
        opts["fints_product_id"] = os.environ["KASSENSTURZ_FINTS_PRODUCT_ID"]
    for name, env in (("backup_folder", "KASSENSTURZ_BACKUP_DIR"), ("backup_password", "KASSENSTURZ_BACKUP_PASSWORD")):
        if os.environ.get(env):
            opts[name] = os.environ[env]
    return opts


def sync_slots(opts: dict | None = None) -> list[str]:
    """Uhrzeiten des automatischen Abrufs: die eingestellte und alle sechs Stunden eine weitere bis Mitternacht."""
    opts = opts or load()
    try:
        hour, minute = (int(part) for part in str(opts.get("sync_time") or "06:30").split(":"))
        count = min(MAX_SYNCS, max(1, int(opts.get("syncs_per_day") or 1)))
    except (TypeError, ValueError):
        hour, minute, count = 6, 30, 1
    return [f"{h:02d}:{minute:02d}" for h in range(hour, 24, SYNC_HOURS)][:count]


def network_security_settings() -> dict[str, str]:
    """Proxy- und Client-CIDRs aus den Optionen der HA-App oder der Umgebung im eigenständigen Betrieb lesen."""
    opts = load()
    settings: dict[str, str] = {}
    for option_name, env_name in (
        ("trusted_proxies", "KASSENSTURZ_TRUSTED_PROXIES"),
        ("mobile_client_networks", "KASSENSTURZ_MOBILE_CLIENT_NETWORKS"),
    ):
        value = os.environ[env_name] if env_name in os.environ else opts.get(option_name, "")
        if not isinstance(value, str):
            raise ValueError(f"{option_name} must be a comma-separated string of IPs/CIDRs.")
        settings[option_name] = value
    return settings


def cancellation_reminder_days() -> list[int]:
    """Die eingestellten Erinnerungsabstände zurückgeben, mit sicherem Rückfall auf die Standards."""
    raw = load().get("cancellation_reminder_days", DEFAULTS["cancellation_reminder_days"])
    if not isinstance(raw, str):
        return [7, 21, 45]
    try:
        values = [int(part.strip()) for part in raw.split(",")]
    except (TypeError, ValueError):
        return [7, 21, 45]
    values = sorted({value for value in values if 1 <= value <= 365})
    return values if values else [7, 21, 45]
