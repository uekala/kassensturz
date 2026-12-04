"""Beträge, wie die Oberfläche sie aus Eingabefeldern liest (parseMoney in core.js)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parent.parent / "kassensturz" / "app" / "kassensturz" / "static" / "js" / "core.js"


def _parse(inputs: list[str]) -> list:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node fehlt")
    script = ("globalThis.localStorage = { getItem: () => null, setItem() {} };"
              f"const {{ parseMoney }} = await import({json.dumps(CORE.as_uri())});"
              f"console.log(JSON.stringify({json.dumps(inputs)}.map(parseMoney)));")
    out = subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_thousands_dot_is_not_a_decimal_point():
    """„1.200“ als Budget sind 1.200 €; bisher wurden daraus 1,20 €, und das Budget schien nicht gespeichert."""
    cases = {"1.200": 120000, "12.000": 1200000, "1.200.000": 120000000, "-1.200": -120000,
             "1.234,56": 123456, "400": 40000, "400,5": 40050, "19.99": 1999, "12.5": 1250, "1,20": 120, "": None}
    assert dict(zip(cases, _parse(list(cases)), strict=True)) == cases
