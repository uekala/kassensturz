"""Ähnliche Empfänger zusammenfassen: „REWE Markt GmbH 1234“ und „REWE MARKT GMBH Duisburg“ sind derselbe.

Grundlage ist der normierte Name aus :func:`util.counterparty_key` (ohne Rechtsform, Ziffern, Satzzeichen).
Darauf fassen drei vorsichtige Regeln zusammen, nicht eine bloße Zeichenähnlichkeit:

* Gleich bis auf Leerzeichen: „rewe markt“ und „rewemarkt“.
* Ein Name ist der Anfang des anderen, Wort für Wort: „rewe markt“ und „rewe markt duisburg“. Beginnt der
  kürzere mit einem allgemeinen Wort wie „Stadt“, „Sparkasse“ oder „Finanzamt“, gilt das nicht: Bei „Stadt
  Duisburg“ und „Stadt Krefeld“ unterscheidet erst das zweite Wort, wer zahlt. Zahlungsdienste wie PayPal
  oder SumUp fassen ebenfalls nichts zusammen: „PayPal *Spotify“ bleibt Spotify und nicht PayPal.
* Gleich viele Wörter, alle gleich bis auf eines, und dieses eine ist zu mindestens ``Schwelle`` Prozent
  gleich (Tippfehler, Kürzel der Bank): „lidl dienstleistung“ und „lidl dienstleistunq“. Kurze Wörter wie
  „Schmidt“ und „Schmitt“ erreichen 90 % nicht.

Was falsch zusammengefasst wurde, lässt sich trennen: Der normierte Name kommt in die Liste
``payee_separate`` und steht danach für sich. Die Schwelle steht in ``payee_similarity`` (Prozent,
0 = nicht zusammenfassen).

Gilt für die Empfänger-Seite der App, „An wen am meisten“ in der Übersicht, „Woher kommt das Mehr“ in der
Auswertung, das Erkennen großer Einzelausgaben und „Für alle Buchungen“ beim Zuordnen. Hat ein Name selbst
keine Kategorie, übernimmt er die gelernte seiner Gruppe. Verträge und Einkommen bleiben beim genauen Namen,
damit dort nichts Bestehendes umspringt.
"""
from __future__ import annotations

import bisect
import hashlib
import threading
from difflib import SequenceMatcher

from .categorize import GENERIC_PAYEES, payee_key
from .util import counterparty_key

SIMILARITY_KEY = "payee_similarity"
SEPARATE_KEY = "payee_separate"
DEFAULT_SIMILARITY = 90
MIN_SIMILARITY = 80
MIN_PREFIX_LENGTH = 4
MIN_FUZZY_WORD = 6
MAX_SEPARATE = 500

# Wörter, nach denen erst das nächste Wort sagt, wer gemeint ist. Ein Name, der nur aus ihnen (und
# Füllwörtern) besteht oder mit ihnen beginnt, wird nicht als Anfang eines längeren Namens gewertet.
GENERIC_FIRST = frozenset({
    "stadt", "stadtkasse", "stadtverwaltung", "stadtwerke", "gemeinde", "kreis", "landkreis", "kreisverwaltung",
    "land", "bezirk", "bezirksamt", "amt", "amtsgericht", "landesamt", "bundesamt", "bundeskasse", "landeskasse",
    "finanzamt", "rundfunk", "jobcenter", "agentur", "arbeitsagentur", "kasse", "krankenkasse", "familienkasse",
    "sparkasse", "stadtsparkasse", "kreissparkasse", "volksbank", "raiffeisenbank", "vr", "bank", "deutsche",
    "universitaet", "uni", "hochschule", "schule", "kita", "kindergarten", "verein", "foerderverein", "praxis",
    "zahnarztpraxis", "apotheke", "klinik", "klinikum", "krankenhaus", "dr", "prof", "herr", "frau", "familie",
    "fam", "hotel", "restaurant", "autohaus", "evangelische", "katholische", "ev", "kath", "kirchengemeinde",
    "landeshauptstadt", "hansestadt", "der", "die", "das",
})

_LOCK = threading.Lock()
_CACHE: dict[str, Groups] = {}


def similarity(db) -> int:
    """Eingestellte Schwelle in Prozent; 0 heißt: nichts zusammenfassen."""
    value = db.get_setting(SIMILARITY_KEY, DEFAULT_SIMILARITY)
    try:
        value = int(value)
    except (TypeError, ValueError):
        return DEFAULT_SIMILARITY
    if value <= 0:
        return 0
    return max(MIN_SIMILARITY, min(100, value))


def set_similarity(db, value) -> int:
    try:
        value = int(value)
    except (TypeError, ValueError) as err:
        raise ValueError("similarity") from err
    if value != 0 and not MIN_SIMILARITY <= value <= 100:
        raise ValueError("similarity")
    db.set_setting(SIMILARITY_KEY, value)
    return value


def separate_keys(db) -> list[str]:
    value = db.get_setting(SEPARATE_KEY, [])
    if not isinstance(value, list):
        return []
    return [v for v in value if isinstance(v, str) and v][:MAX_SEPARATE]


def set_separate(db, name: str, separate: bool) -> str | None:
    """Einen Empfänger aus seiner Gruppe lösen (``separate``) oder wieder zusammenfassen lassen."""
    key = counterparty_key(name)
    if len(key) < 2:
        return None
    items = [k for k in separate_keys(db) if k != key]
    if separate:
        items.append(key)
    db.set_setting(SEPARATE_KEY, items[-MAX_SEPARATE:])
    return key


def _payment_service(key: str) -> bool:
    """PayPal, Klarna, SumUp …: Dahinter stehen viele Händler, der Name allein fasst nichts zusammen."""
    return any(key == g or key.startswith(g + " ") for g in GENERIC_PAYEES)


def _generic(key: str) -> bool:
    words = key.split()
    return not words or words[0] in GENERIC_FIRST or _payment_service(key)


def _close(a: str, b: str, threshold: float) -> bool:
    """Gleich viele Wörter, alle gleich bis auf eines, das lang genug und ähnlich genug ist."""
    wa, wb = a.split(), b.split()
    if len(wa) != len(wb) or _payment_service(a) or _payment_service(b):
        return False
    diff = [(x, y) for x, y in zip(wa, wb, strict=True) if x != y]
    if len(diff) != 1:
        return False
    x, y = diff[0]
    if min(len(x), len(y)) < MIN_FUZZY_WORD:
        return False
    # Beim ersten Wort eines allgemeinen Namens („stadt …“) unterscheidet das Wort selbst.
    if wa[0] in GENERIC_FIRST and len(wa) > 1 and x in GENERIC_FIRST:
        return False
    return SequenceMatcher(None, x, y, autojunk=False).ratio() >= threshold


class Groups:
    """Welche normierten Namen zusammengehören. ``canon`` ist je Gruppe der kürzeste Name."""

    def __init__(self, keys, threshold: int, separate) -> None:
        keys = sorted({k for k in keys if k})
        self.separate = set(separate)
        parent = {k: k for k in keys}

        def find(k: str) -> str:
            while parent[k] != k:
                parent[k] = parent[parent[k]]
                k = parent[k]
            return k

        def union(a: str, b: str) -> None:
            if a in self.separate or b in self.separate:
                return
            ra, rb = find(a), find(b)
            if ra != rb:
                # Der kürzere (bei Gleichstand der alphabetisch erste) Name trägt die Gruppe.
                if (len(rb), rb) < (len(ra), ra):
                    ra, rb = rb, ra
                parent[rb] = ra

        if threshold > 0:
            by_compact: dict[str, str] = {}
            for k in keys:
                c = k.replace(" ", "")
                if c in by_compact:
                    union(by_compact[c], k)
                else:
                    by_compact[c] = k
            for k in keys:
                if len(k) < MIN_PREFIX_LENGTH or _generic(k):
                    continue
                start = k + " "
                i = bisect.bisect_left(keys, start)
                while i < len(keys) and keys[i].startswith(start):
                    union(k, keys[i])
                    i += 1
            ratio = threshold / 100
            buckets: dict[tuple, list[str]] = {}
            for k in keys:
                words = k.split()
                buckets.setdefault((len(words), words[0][:2]), []).append(k)
            for items in buckets.values():
                if len(items) > 400:
                    continue  # Schutz vor sehr großen Gruppen gleicher Anfänge
                for i, a in enumerate(items):
                    for b in items[i + 1:]:
                        if _close(a, b, ratio):
                            union(a, b)
        self._canon = {k: find(k) for k in keys}
        self._members: dict[str, list[str]] = {}
        for k, c in self._canon.items():
            self._members.setdefault(c, []).append(k)

    def canon(self, key: str) -> str:
        """Gruppenschlüssel zu einem normierten Namen; unbekannte Namen stehen für sich."""
        return self._canon.get(key, key)

    def of(self, name: str | None) -> str:
        """Gruppenschlüssel zu einem Empfängernamen, wie er gebucht ist."""
        return self.canon(counterparty_key(name))

    def members(self, key: str) -> list[str]:
        return list(self._members.get(self.canon(key), [key]))


def groups(db) -> Groups:
    """Die Gruppen für alle Empfänger in ``db``; zwischengespeichert, solange sich Namen und Einstellungen nicht ändern."""
    rows = db.query("SELECT DISTINCT counterparty FROM transactions WHERE counterparty IS NOT NULL AND counterparty != ''")
    return _cached(db, {counterparty_key(r["counterparty"]) for r in rows})


def category_groups(db) -> Groups:
    """Wie :func:`groups`, aber mit den Namen, unter denen Kategorien gelernt werden: ohne Kartenwörter davor
    („VISA REWE“) und samt allem, was schon gelernt ist."""
    rows = db.query("SELECT DISTINCT counterparty FROM transactions WHERE counterparty IS NOT NULL AND counterparty != ''")
    keys = {payee_key(r) for r in rows}
    keys |= {r["key"] for r in db.query("SELECT key FROM learned_categories") if ":" not in r["key"]}
    return _cached(db, keys)


def _cached(db, keys: set[str]) -> Groups:
    threshold = similarity(db)
    separate = separate_keys(db)
    keys.discard("")
    digest = hashlib.sha1(
        f"{threshold}|{'|'.join(sorted(separate))}|{'|'.join(sorted(keys))}".encode()).hexdigest()
    with _LOCK:
        cached = _CACHE.get(digest)
        if cached is not None:
            return cached
    result = Groups(keys, threshold, separate)
    with _LOCK:
        if len(_CACHE) > 8:
            _CACHE.clear()
        _CACHE[digest] = result
    return result


def overview(db, limit: int = 200) -> dict:
    """Für die Einstellungen: Schwelle, zusammengefasste Gruppen mit ihren Schreibweisen, getrennte Namen."""
    rows = db.query("SELECT counterparty, COUNT(*) AS n FROM transactions WHERE counterparty IS NOT NULL "
                    "AND counterparty != '' GROUP BY counterparty")
    g = groups(db)
    spelled: dict[str, dict[str, int]] = {}
    for r in rows:
        key = counterparty_key(r["counterparty"])
        if key:
            names = spelled.setdefault(key, {})
            names[" ".join(r["counterparty"].split())[:80]] = names.get(" ".join(r["counterparty"].split())[:80], 0) + r["n"]
    by_group: dict[str, list[dict]] = {}
    for key, names in spelled.items():
        shown = max(names.items(), key=lambda kv: kv[1])[0]
        by_group.setdefault(g.canon(key), []).append({"key": key, "name": shown, "count": sum(names.values())})
    merged = []
    for canon, variants in by_group.items():
        if len(variants) < 2:
            continue
        variants.sort(key=lambda v: -v["count"])
        merged.append({"key": canon, "name": variants[0]["name"], "count": sum(v["count"] for v in variants),
                       "variants": variants})
    merged.sort(key=lambda m: (-len(m["variants"]), -m["count"]))
    separate = []
    for key in separate_keys(db):
        names = spelled.get(key)
        shown = max(names.items(), key=lambda kv: kv[1])[0] if names else key
        separate.append({"key": key, "name": shown})
    return {"similarity": similarity(db), "groups": merged[:limit], "group_count": len(merged), "separate": separate}
