"""Dispozins einer Bank im Netz suchen: nur Vorschläge mit Quelle, gespeichert wird nichts.

An die Suchmaschine geht allein der Bankname, nie Kontoname, IBAN oder Stand. Vorschläge kommen nur von der
eigenen Website der Bank, denn Vergleichsportale nennen viele Banken auf einer Seite.
"""
from __future__ import annotations

import copy
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import date
from html.parser import HTMLParser
from urllib.parse import urlencode

from . import provider_research

log = logging.getLogger("kassensturz")

# Die App gibt nach 15 Sekunden auf, darum muss alles vorher fertig sein.
TOTAL_SECONDS = 12
MAX_PAGES = 3
MAX_SUGGESTIONS = 6
MAX_LINKS = 4
QUOTE_CHARS = 160
CACHE_SECONDS = 24 * 3600
CACHE_MAX = 50

# Rechtsformen sagen nichts über die Domain. Gattungswörter allein reichen nicht: sparkasse.de ist nicht die
# Sparkasse Krefeld.
LEGAL_FORMS = {"ag", "eg", "se", "gmbh"}
GENERIC = {"sparkasse", "volksbank", "raiffeisenbank", "sparda", "psd", "vr", "deutsche", "bank"}
UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})

PERCENT = re.compile(r"(?<![\d.,])(\d{1,3}(?:[.,]\d{1,3})?)\s*(?:%|Prozent\b(?!punkt))", re.IGNORECASE)
WANTED = re.compile(r"dispo|eingeräumte[nr]?\s+(?:konto)?überziehung|überziehungskredit", re.IGNORECASE)
UNWANTED = re.compile(r"geduldet|überschreitung|effektiv|habenzins|guthaben|tagesgeld|ratenkredit|leitzins", re.IGNORECASE)

_cache: dict[str, tuple[float, dict]] = {}
_lock = threading.Lock()


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower().translate(UMLAUTS))


def own_site(bank: str, host: str) -> bool:
    """Gehört der Host zur Bank? Alle Namensteile stehen in der Hauptdomain, oder der erste ist genau die Domain."""
    labels = (host or "").lower().rstrip(".").split(".")
    if len(labels) < 2:
        return False
    domain = labels[-2]
    parts = domain.split("-")
    words = [w for w in _words(bank) if w not in LEGAL_FORMS]
    if not words:
        return False
    if words[0] == domain and words[0] not in GENERIC:
        return True
    # „Sparkasse“ allein ist keine bestimmte Bank, „Deutsche Bank“ mit beiden Wörtern schon.
    if len(words) == 1 and words[0] in GENERIC:
        return False
    # Kurze Teile nur als ganzes Wort: ing steckt sonst in banking.
    return all(w in parts if len(w) <= 3 else w in domain for w in words)


def rates(text: str) -> list[dict]:
    """Sollzinssätze für die eingeräumte Überziehung. Es zählt nur der Text seit der vorigen Prozentangabe."""
    text = " ".join((text or "").split())
    out: list[dict] = []
    seen: set[int] = set()
    start = 0
    for match in PERCENT.finditer(text):
        before = text[max(start, match.start() - 200):match.start()]
        start = match.end()
        milli = round(float(match.group(1).replace(",", ".")) * 1000)
        if not 1000 <= milli <= 25_000 or milli in seen:
            continue
        if not WANTED.search(before) or UNWANTED.search(before):
            continue
        seen.add(milli)
        out.append({"rate_milli": milli, "quote": f"{before}{match.group(0)}".strip()[-QUOTE_CHARS:].strip()})
    return out


class _Text(HTMLParser):
    """Der sichtbare Text einer Seite, ohne Skripte und Stile."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def _page_text(url: str, timeout: float) -> str:
    parser = _Text()
    parser.feed(provider_research.fetch_public_html(url, timeout)["html"])
    return " ".join(parser.parts)


def _cached(key: str) -> dict | None:
    with _lock:
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
            return copy.deepcopy(hit[1])
        _cache.pop(key, None)
    return None


def _remember(key: str, result: dict) -> None:
    with _lock:
        _cache[key] = (time.monotonic(), copy.deepcopy(result))
        while len(_cache) > CACHE_MAX:
            _cache.pop(next(iter(_cache)))


def suggest(bank: str) -> dict:
    """Vorschläge für den Dispozins dieser Bank, jeder mit Fundstelle und Zitat."""
    bank = " ".join((bank or "").split())
    if not 2 <= len(bank) <= 80:
        raise ValueError("Der Name der Bank braucht 2 bis 80 Zeichen.")
    key = bank.lower()
    known = _cached(key)
    if known:
        return known

    deadline = time.monotonic() + TOTAL_SECONDS
    query = f"{bank} Dispozins Girokonto Sollzinssatz eingeräumte Kontoüberziehung"
    result = {"bank": bank, "status": "nothing", "suggestions": [], "links": [],
              "search_url": "https://duckduckgo.com/?" + urlencode({"q": query}),
              "notice": "Auf der Website der Bank war kein Dispozins zu finden. Er steht im Kontoauszug."}
    pool = ThreadPoolExecutor(max_workers=MAX_PAGES + 1, thread_name_prefix="dispozins")
    try:
        try:
            hits = pool.submit(provider_research.search_public, query).result(TOTAL_SECONDS)
        except Exception as error:  # Netz, Suchmaschine oder Zeit: für den Aufrufer dasselbe
            log.info("Dispozins-Suche nicht erreichbar: %s", type(error).__name__)
            return {**result, "status": "unavailable", "notice": "Die Suche ist gerade nicht erreichbar."}
        pages = [hit for hit in hits if own_site(bank, hit["domain"])]
        result["links"] = [{k: hit[k] for k in ("title", "url", "domain")} for hit in pages[:MAX_LINKS]]
        left = max(deadline - time.monotonic(), 0)
        jobs = [pool.submit(_page_text, hit["url"], min(provider_research.PAGE_TIMEOUT, max(left, 0.1)))
                for hit in pages[:MAX_PAGES]]
        done, _late = wait(jobs, timeout=left)
        seen: set[int] = set()
        for index, hit in enumerate(pages):
            found = rates(hit["title"]) + rates(hit["snippet"])
            if index < len(jobs) and jobs[index] in done and jobs[index].exception() is None:
                found += rates(jobs[index].result())
            for item in found:
                if item["rate_milli"] in seen or len(result["suggestions"]) >= MAX_SUGGESTIONS:
                    continue
                seen.add(item["rate_milli"])
                result["suggestions"].append({**item, "url": hit["url"], "domain": hit["domain"],
                                              "title": hit["title"], "checked_on": date.today().isoformat()})
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    if result["suggestions"]:
        result["status"] = "found"
        result["notice"] = ("Mehrere Sätze gefunden: Er kann vom Kontomodell oder von der Bonität abhängen. Es gilt dein "
                            "Kontoauszug." if len(result["suggestions"]) > 1 else
                            "Bitte mit dem Kontoauszug vergleichen, er gilt.")
        _remember(key, result)
    return result


def for_account(account: dict, bank: str | None) -> dict:
    """Wie suggest, mit der Bank des Kontos als Vorgabe. Ohne Namen fragt die Oberfläche danach."""
    name = (bank or "").strip() or (account.get("bank") or "").strip()
    if not name:
        return {"bank": "", "status": "bank_missing", "suggestions": [], "links": [], "search_url": None,
                "notice": "Trag den Namen deiner Bank ein."}
    return suggest(name)
