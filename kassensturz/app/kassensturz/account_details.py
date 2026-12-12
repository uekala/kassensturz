"""Gemeinsame Kontoeinstellungen für Web und Handy."""

import base64
import binascii
import hashlib
import sqlite3

from .db import Database

FIELDS = frozenset({"account_category_id", "account_icon", "in_net_worth", "account_image"})
ICONS = frozenset({"wallet", "bank", "card", "savings", "depot", "home", "car", "cash"})
MAX_IMAGE_BYTES = 256 * 1024


class AccountDetailsError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def categories(db: Database) -> list[dict]:
    return db.query("SELECT id, name FROM account_categories ORDER BY name_key")


def create_category(db: Database, value: object) -> dict:
    name = " ".join(value.split()) if isinstance(value, str) else ""
    if not 1 <= len(name) <= 48:
        raise AccountDetailsError("Der Name der Kontokategorie muss 1 bis 48 Zeichen lang sein.")
    try:
        category_id = db.insert("account_categories", {"name": name, "name_key": name.casefold()})
    except sqlite3.IntegrityError:
        raise AccountDetailsError("Diese Kontokategorie gibt es schon.", 409) from None
    return {"id": category_id, "name": name}


def clean(db: Database, payload: dict) -> dict:
    data = {key: payload[key] for key in FIELDS - {"account_image"} if key in payload}
    category_id = data.get("account_category_id")
    if category_id is not None and (type(category_id) is not int or not 1 <= category_id < 2**63
                                    or not db.scalar("SELECT 1 FROM account_categories WHERE id = ?", (category_id,))):
        raise AccountDetailsError("Diese Kontokategorie gibt es nicht.")
    icon = data.get("account_icon")
    if icon is not None and (not isinstance(icon, str) or icon not in ICONS):
        raise AccountDetailsError("Dieses Kontosymbol gibt es nicht.")
    if "in_net_worth" in data:
        if type(data["in_net_worth"]) is not bool:
            raise AccountDetailsError("Bitte wähle, ob das Konto zum Nettovermögen zählt.")
        data["in_net_worth"] = int(data["in_net_worth"])
    return data


def decode_image(value: object) -> tuple[str, bytes] | None:
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > 4 * ((MAX_IMAGE_BYTES + 2) // 3):
        raise AccountDetailsError("Das Kontobild darf höchstens 256 KB groß sein.")
    try:
        data = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise AccountDetailsError("Das Kontobild ist ungültig.") from None
    if len(data) > MAX_IMAGE_BYTES:
        raise AccountDetailsError("Das Kontobild darf höchstens 256 KB groß sein.")
    if data.startswith(b"\x89PNG\r\n\x1a\n") and data[12:16] == b"IHDR":
        return "image/png", data
    if data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"):
        return "image/jpeg", data
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and data[12:16] in (b"VP8 ", b"VP8L", b"VP8X"):
        return "image/webp", data
    raise AccountDetailsError("Wähle ein Bild im Format PNG, JPG oder WebP.")


def save_image(db: Database, account_id: int, image: tuple[str, bytes] | None) -> None:
    if image is None:
        db.execute("DELETE FROM account_images WHERE account_id = ?", (account_id,))
        return
    content_type, data = image
    revision = hashlib.sha256(data).hexdigest()[:16]
    db.execute("INSERT INTO account_images(account_id, content_type, data, revision) VALUES (?, ?, ?, ?) "
               "ON CONFLICT(account_id) DO UPDATE SET content_type = excluded.content_type, "
               "data = excluded.data, revision = excluded.revision", (account_id, content_type, data, revision))


def image(db: Database, account_id: int) -> dict | None:
    return db.one("SELECT i.content_type, i.data FROM account_images i JOIN accounts a ON a.id = i.account_id "
                  "WHERE a.id = ?", (account_id,))


def presentation(account: dict) -> dict:
    return {
        "account_category_id": account.get("account_category_id"),
        "account_category_name": account.get("account_category_name"),
        "account_icon": account.get("account_icon"),
        "account_image_revision": account.get("account_image_revision"),
        "in_net_worth": bool(account.get("in_net_worth", 1)),
    }
