"""Unraid-Vorlage: dieselbe Sicherheitsgrenze wie deploy/standalone."""
import xml.etree.ElementTree as ET
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "deploy" / "unraid" / "kassensturz.xml"


def _template():
    return ET.parse(TEMPLATE).getroot()


def _variables(root):
    return {c.get("Target"): (c.text or c.get("Default") or "") for c in root.findall("Config")
            if c.get("Type") == "Variable"}


def test_host_network_and_loopback_only():
    root = _template()
    assert root.findtext("Network") == "host"
    assert root.findtext("Privileged") == "false"
    assert _variables(root)["KASSENSTURZ_HOST"] == "127.0.0.1"
    assert not [c for c in root.findall("Config") if c.get("Type") == "Port"]


def test_hardened_container():
    extra = _template().findtext("ExtraParams")
    for flag in ("--read-only", "--cap-drop=ALL", "no-new-privileges:true", "--user 99:100"):
        assert flag in extra


def test_secrets_are_masked_and_not_prefilled():
    root = _template()
    for config in root.findall("Config"):
        if config.get("Target") in ("KASSENSTURZ_WEB_PASSWORD", "KASSENSTURZ_MASTER_KEY", "KASSENSTURZ_HA_TOKEN",
                                    "KASSENSTURZ_BACKUP_PASSWORD"):
            assert config.get("Mask") == "true"
            assert not (config.text or config.get("Default"))


def test_paths_match_the_app():
    root = _template()
    targets = {c.get("Target") for c in root.findall("Config") if c.get("Type") == "Path"}
    assert targets == {"/data", "/share/kassensturz", "/sicherung"}
    assert _variables(root)["KASSENSTURZ_DATA"] == "/data"


def test_fints_product_id_is_offered_masked_and_empty():
    root = _template()
    configs = [c for c in root.findall("Config") if c.get("Target") == "KASSENSTURZ_FINTS_PRODUCT_ID"]
    assert len(configs) == 1
    assert configs[0].get("Type") == "Variable" and configs[0].get("Mask") == "true"
    assert not (configs[0].text or configs[0].get("Default"))
