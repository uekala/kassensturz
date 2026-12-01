"""Löschen in der Oberfläche: nie mit dem ersten Tipp und nie über ein Browserfenster."""
import re
from pathlib import Path

JS = Path(__file__).resolve().parent.parent / "kassensturz" / "app" / "kassensturz" / "static" / "js"
SOURCES = {f.name: f.read_text(encoding="utf-8") for f in sorted(JS.glob("*.js"))}


def test_no_browser_dialogs():
    for name, text in SOURCES.items():
        assert not re.search(r"\b(?:window\.)?(?:confirm|alert|prompt)\(", text), name


def test_these_buttons_ask_twice():
    """Die vier Stellen, die bis 0.3.93 sofort gelöscht haben."""
    settings, transactions, contracts = SOURCES["einstellungen.js"], SOURCES["umsaetze.js"], SOURCES["vertraege.js"]
    assert re.search(r'\$\$\("\[data-rdel\]", view\)\.forEach\(\(button\) => confirmButton\(', settings)
    assert re.search(r'\$\$\("\[data-ldel\]", view\)\.forEach\(\(button\) => confirmButton\(', settings)
    assert re.search(r'\$\$\("\[data-rcpt-del\]", box\)\.forEach\(\(b\) => confirmButton\(', transactions)
    assert 'if (c.manual) confirmButton($("#c-hide", sh.el)' in contracts


def test_missing_input_marks_the_field():
    core = SOURCES["core.js"]
    assert "export function fieldError(" in core and 'setAttribute("aria-invalid", "true")' in core
    # Eine fehlende Eingabe ist nie nur eine neutrale Meldung.
    for name, text in SOURCES.items():
        assert not re.search(r'toast\("Bitte [^"]*(?:eintragen|wählen)"\)', text), name
