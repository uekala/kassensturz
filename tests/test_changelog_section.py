"""Release-Notizen der App: ohne eigenen Abschnitt kein Abbruch mehr."""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("changelog_section", Path(__file__).resolve().parents[1] / "tools" / "changelog_section.py")
cs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cs)

APP = "# App\n\n## 0.3.2\n\n- Neu in der App.\n"
ADDON = "# Add-on\n\n## 1.0.5\n\n- Etwas.\n- App 0.3.3.\n\n## 1.0.4\n\n- App 0.3.30: anderes.\n"


def test_own_section_first():
    assert cs.notes(APP, "0.3.2", ADDON) == "- Neu in der App.\n"


def test_falls_back_to_addon_section_naming_the_app_version():
    got = cs.notes(APP, "0.3.3", ADDON)
    assert got.startswith("Mit Kassensturz 1.0.5:") and "- App 0.3.3." in got and "0.3.30" not in got


def test_never_empty():
    assert "0.3.9" in cs.notes(APP, "0.3.9", ADDON)


def test_without_fallback_missing_section_still_fails(tmp_path):
    f = tmp_path / "C.md"
    f.write_text(APP, encoding="utf-8")
    try:
        cs.main(["x", str(f), "0.3.9"])
    except SystemExit as exc:
        assert "No changelog section" in str(exc)
    else:
        raise AssertionError("SystemExit erwartet")
