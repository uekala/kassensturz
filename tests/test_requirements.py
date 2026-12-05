"""Alle Abhängigkeiten des Add-ons, auch die indirekten, stehen mit fester Version in requirements.txt."""
import re
from importlib import metadata
from pathlib import Path

import pytest

packaging_requirements = pytest.importorskip("packaging.requirements")
packaging_utils = pytest.importorskip("packaging.utils")

REQUIREMENTS = Path(__file__).resolve().parents[1] / "kassensturz" / "app" / "requirements.txt"


def _pinned() -> dict[str, str]:
    pins = {}
    for line in REQUIREMENTS.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        m = re.fullmatch(r"([A-Za-z0-9._-]+)==([A-Za-z0-9.+!-]+)", line)
        assert m, f"Nicht fest angegeben: {line}"
        pins[packaging_utils.canonicalize_name(m.group(1))] = m.group(2)
    return pins


def test_every_line_is_pinned():
    assert _pinned()


def test_indirect_dependencies_are_pinned():
    """Jede Abhängigkeit der festgehaltenen Pakete steht selbst in der Datei."""
    pins = _pinned()
    missing = set()
    for name in pins:
        try:
            requires = metadata.requires(name) or []
        except metadata.PackageNotFoundError:
            pytest.skip(f"{name} ist hier nicht installiert")
        for raw in requires:
            req = packaging_requirements.Requirement(raw)
            if req.marker and not req.marker.evaluate({"extra": ""}):
                continue
            dep = packaging_utils.canonicalize_name(req.name)
            if dep not in pins:
                missing.add(f"{dep} (von {name})")
    assert not missing, "In requirements.txt fehlen: " + ", ".join(sorted(missing))


def test_installed_versions_match_pins():
    """Was installiert ist, entspricht den Pins; sonst passt die Datei nicht zusammen."""
    for name, version in _pinned().items():
        try:
            installed = metadata.version(name)
        except metadata.PackageNotFoundError:
            pytest.skip(f"{name} ist hier nicht installiert")
        assert installed == version, f"{name}: installiert {installed}, festgehalten {version}"
