"""Die fertige Dashboard-Karte: gültiges YAML, nur bekannte Sensoren, gleich in DOCS und Datei."""
import re
from pathlib import Path

import pytest

from kassensturz import ha, services

ROOT = Path(__file__).resolve().parents[1] / "kassensturz"
CARD = ROOT / "dashboard" / "finanzen-karte.yaml"
KNOWN = {"kontostand", "frei_verfuegbar", "prognose_monatsende", "ausgaben_monat", "naechste_zahlung"}


def test_card_is_valid_yaml():
    yaml = pytest.importorskip("yaml")
    card = yaml.safe_load(CARD.read_text(encoding="utf-8"))
    assert card["type"] == "vertical-stack"
    types = [c["type"] for c in card["cards"]]
    assert {"grid", "markdown", "statistics-graph"} <= set(types)


def test_card_uses_only_known_sensors_and_matches_the_docs():
    text = CARD.read_text(encoding="utf-8")
    assert "\t" not in text
    used = set(re.findall(r"sensor\.kassensturz_([a-z_]+)", text))
    assert used - {"budget_"} <= KNOWN, used
    docs = (ROOT / "DOCS.md").read_text(encoding="utf-8")
    assert "```yaml\n" + text + "```" in docs


def test_next_payments_are_a_list_attribute(db, monkeypatch):
    posted = {}
    monkeypatch.setattr(ha, "available", lambda: True)
    monkeypatch.setattr(ha, "_post", lambda path, body: posted.update({path: body}) or True)
    summary = services.build_summary(db)
    upcoming = [{"name": f"Erfundener Vertrag {i}", "date": f"2026-12-{10 + i}", "amount_cents": -1000 - i}
                for i in range(7)] + [{"name": "Erfundenes Gehalt", "date": "2026-12-12", "amount_cents": 250000}]
    summary["forecast"]["upcoming"] = upcoming
    summary["next_payment"] = upcoming[0]
    ha.push_sensors(summary)
    attrs = posted["/states/sensor.kassensturz_naechste_zahlung"]["attributes"]
    assert len(attrs["naechste"]) == 5
    assert attrs["naechste"][0] == {"empfaenger": "Erfundener Vertrag 0", "datum": "2026-12-10", "betrag": 10.0}
    assert all("Gehalt" not in p["empfaenger"] for p in attrs["naechste"])
    summary["next_payment"] = None
    summary["forecast"]["upcoming"] = []
    ha.push_sensors(summary)
    assert posted["/states/sensor.kassensturz_naechste_zahlung"]["attributes"]["naechste"] == []
