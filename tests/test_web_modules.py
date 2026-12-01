"""Die Oberfläche besteht aus ES-Modulen. Was ein Modul importiert, muss ein anderes exportieren."""
import re
from pathlib import Path

from kassensturz import options

STATIC = Path(__file__).resolve().parent.parent / "kassensturz" / "app" / "kassensturz" / "static"
IMPORT = re.compile(r'^import \{ ([^}]+) \} from "(\./[^"]+)";$', re.M)
EXPORT = re.compile(r"^export (?:async\s+)?(?:function\*?\s+([\w$]+)|(?:const|let|class)\s+([\w$]+))", re.M)


def test_every_import_is_exported_and_every_module_is_used():
    files = [STATIC / "app.js", *sorted((STATIC / "js").glob("*.js"))]
    exports = {f: {a or b for a, b in EXPORT.findall(f.read_text(encoding="utf-8"))} for f in files}
    reached = {STATIC / "app.js"}
    for f in files:
        for names, target in IMPORT.findall(f.read_text(encoding="utf-8")):
            path = (f.parent / target).resolve()
            assert path in exports, f"{f.name} importiert {target}, das gibt es nicht"
            missing = {n.strip() for n in names.split(",")} - exports[path]
            assert not missing, f"{f.name} importiert {missing} aus {target}, dort nicht exportiert"
            reached.add(path)
    assert reached == set(files), "Module, die niemand lädt"
    assert "app.js" in (STATIC / "index.html").read_text(encoding="utf-8")


def test_page_carries_the_current_version_and_static_files_are_revalidated(client):
    page = client.get("/")
    assert page.status_code == 200 and f"app.js?v={options.VERSION}" in page.text and f"app.css?v={options.VERSION}" in page.text
    for path in ("/static/app.js", "/static/js/core.js", "/static/app.css"):
        got = client.get(path)
        assert got.status_code == 200 and got.headers["cache-control"] == "no-cache", path


def test_fonts_may_be_cached_but_nothing_else(client):
    """Schriften ändern sich mit einem Update nicht; alles andere wird weiter bei jedem Aufruf nachgefragt."""
    font = client.get("/static/fonts/inter-400.woff2")
    assert font.status_code == 200 and font.headers["cache-control"] == "public, max-age=2592000"
    assert client.get("/static/fonts/OFL-Inter.txt").headers["cache-control"] == "no-cache"
    missing = client.get("/static/fonts/gibt-es-nicht.woff2")
    assert missing.status_code == 404 and "max-age" not in missing.headers.get("cache-control", "")


def test_hidden_wins_over_display_rules():
    """Die Suche in der Bank- und Kategorienliste blendet per hidden aus; das muss gegen `.cat-list button` gewinnen."""
    from pathlib import Path

    import kassensturz
    css = (Path(kassensturz.__file__).parent / "static" / "app.css").read_text(encoding="utf-8")
    assert "[hidden] { display: none !important; }" in css
