#!/usr/bin/env python3
"""Den Changelog-Abschnitt einer Version ausgeben, für GitHub-Release-Notes.

Mit einem zweiten Changelog als Rückfall (für die App: der des Add-ons) gilt: Fehlt die Version im ersten,
kommen die Abschnitte des zweiten, die „App <Version>“ nennen. Findet sich auch dort nichts, steht ein kurzer
Hinweis in den Notizen. Ein fehlender Abschnitt soll das Release mit der APK nicht verhindern.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path


def section(text: str, version: str) -> str | None:
    match = re.search(
        rf"^##[ \t]+{re.escape(version)}(?![\d.])[^\n]*\n(.*?)(?=^##\s|\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    return match.group(1).strip() + "\n" if match else None


def mentioning(text: str, version: str) -> str | None:
    """Abschnitte, in denen „App <Version>“ steht, mit ihrer Überschrift."""
    out = []
    for match in re.finditer(r"^##[ \t]+([^\n]+)\n(.*?)(?=^##\s|\Z)", text, re.MULTILINE | re.DOTALL):
        if re.search(rf"\bApp {re.escape(version)}(?!\.?\d)", match.group(2)):
            out.append(f"Mit Kassensturz {match.group(1).strip()}:\n\n{match.group(2).strip()}")
    return "\n\n".join(out) + "\n" if out else None


def notes(text: str, version: str, fallback: str | None = None) -> str:
    found = section(text, version)
    if found is None and fallback is not None:
        found = mentioning(fallback, version)
    return found or f"Kassensturz Mobile {version}. Die Änderungen stehen im Changelog des Add-ons.\n"


def main(argv: list[str]) -> str:
    if len(argv) not in (3, 4):
        raise SystemExit("usage: changelog_section.py CHANGELOG.md VERSION [FALLBACK_CHANGELOG.md]")
    fallback = Path(argv[3]).read_text(encoding="utf-8") if len(argv) == 4 else None
    text = Path(argv[1]).read_text(encoding="utf-8")
    if fallback is None:
        found = section(text, argv[2])
        if found is None:
            raise SystemExit(f"No changelog section for version {argv[2]}")
        return found
    return notes(text, argv[2], fallback)


if __name__ == "__main__":
    sys.stdout.write(main(sys.argv))
