"""Úřad práce ČR open data (data.mpsv.cz): all vacancies in Czechia, one JSON file updated daily.

The file is ~180 MB of JSON (~17 MB gzip), so it is downloaded gzip-compressed to a temporary
file and parsed object by object (json.JSONDecoder.raw_decode) without loading it whole.
Only IT professions (CZ-ISCO 25xx, 35xx, 2120) are kept; the owner's filters run later.
"""

from __future__ import annotations

import asyncio
import gzip
import json
import logging
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import IO

from ..models import Employment, RawJob, Salary
from .base import Source, SourceContext, register
from .jsonld import parse_date

log = logging.getLogger(__name__)

DATA_URL = "https://data.mpsv.cz/od/soubory/volna-mista/volna-mista.json.gz"
# Public detail page of a vacancy on the Úřad práce portal (single-page app, hash route).
DETAIL_URL = "https://www.uradprace.cz/web/cz/volna-mista-v-cr#/volne-misto/{portal_id}"

IT_ISCO_PREFIXES = ("25", "35", "2120")

# RÚIAN codes of the biggest towns and of regions (kraj) -> display name.
OBEC = {
    "554782": "Praha", "582786": "Brno", "554821": "Ostrava", "554791": "Plzeň", "500496": "Olomouc",
    "563889": "Liberec", "544256": "České Budějovice", "569810": "Hradec Králové", "555134": "Pardubice",
    "585068": "Zlín", "554804": "Ústí nad Labem", "586846": "Jihlava", "554961": "Karlovy Vary",
}
KRAJ = {
    "19": "Praha", "27": "Středočeský kraj", "35": "Jihočeský kraj", "43": "Plzeňský kraj",
    "51": "Karlovarský kraj", "60": "Ústecký kraj", "78": "Liberecký kraj", "86": "Královéhradecký kraj",
    "94": "Pardubický kraj", "108": "Kraj Vysočina", "116": "Jihomoravský kraj", "124": "Olomoucký kraj",
    "132": "Moravskoslezský kraj", "141": "Zlínský kraj",
}
EMPLOYMENT = {
    "plny": Employment.FULL_TIME,
    "zkraceny": Employment.PART_TIME,
    "dpp": Employment.TEMPORARY,
    "dpc": Employment.TEMPORARY,
}


def iter_items(stream: IO[str], chunk: int = 1 << 20) -> Iterator[dict]:
    """Yield objects of the top-level "polozky" array one by one."""
    decoder = json.JSONDecoder()
    buf = stream.read(chunk)
    start = buf.find('"polozky"')
    while start < 0:
        more = stream.read(chunk)
        if not more:
            return
        buf += more
        start = buf.find('"polozky"')
    pos = buf.index("[", start) + 1
    while True:
        while pos < len(buf) and buf[pos] in " \r\n\t,":
            pos += 1
        if pos >= len(buf):
            more = stream.read(chunk)
            if not more:
                return
            buf, pos = buf[pos:] + more, 0
            continue
        if buf[pos] == "]":
            return
        try:
            obj, end = decoder.raw_decode(buf, pos)
        except json.JSONDecodeError:
            more = stream.read(chunk)
            if not more:
                raise
            buf, pos = buf[pos:] + more, 0
            continue
        pos = end
        yield obj


def _id(ref) -> str:
    return str((ref or {}).get("id", "")).rsplit("/", 1)[-1] if isinstance(ref, dict) else ""


def _place(item: dict) -> str:
    place = item.get("mistoVykonuPrace") or {}
    if _id(place.get("typMistaVykonuPrace")) == "celaCR":
        return "Celá ČR"
    towns: list[str] = []
    candidates = [place.get("obec")] + [
        (p.get("adresa") or {}).get("obec") for p in (place.get("pracoviste") or []) if isinstance(p, dict)
    ]
    for ref in candidates:
        name = OBEC.get(_id(ref))
        if name and name not in towns:
            towns.append(name)
    if towns:
        return ", ".join(towns)
    for p in place.get("pracoviste") or []:
        name = KRAJ.get(_id((p.get("adresa") or {}).get("kraj")))
        if name:
            return name
    return ""


def _text(value) -> str:
    if isinstance(value, dict):
        return str(value.get("cs") or value.get("en") or "")
    return str(value or "")


def item_to_raw(item: dict) -> RawJob | None:
    isco = _id(item.get("profeseCzIsco"))
    if not isco.startswith(IT_ISCO_PREFIXES):
        return None
    portal_id = str(item.get("portalId") or _id({"id": item.get("id")}))
    employer = item.get("zamestnavatel") or {}
    salary = None
    if _id(item.get("typMzdy")) in ("mesic", "") and (item.get("mesicniMzdaOd") or item.get("mesicniMzdaDo")):
        salary = Salary(item.get("mesicniMzdaOd"), item.get("mesicniMzdaDo"), "CZK", "month")
    elif _id(item.get("typMzdy")) == "hodina" and (item.get("mesicniMzdaOd") or item.get("mesicniMzdaDo")):
        salary = Salary(item.get("mesicniMzdaOd"), item.get("mesicniMzdaDo"), "CZK", "hour")
    employment = []
    for rel in item.get("pracovnePravniVztahy") or []:
        kind = EMPLOYMENT.get(_id(rel))
        if kind and kind not in employment:
            employment.append(kind)
    langs = [_id(x.get("jazyk")) for x in item.get("pozadovanaJazykovaZnalost") or [] if isinstance(x, dict)]
    description = _text(item.get("upresnujiciInformace"))
    if langs:
        description += "\n\nJazyky: " + ", ".join(langs)
    return RawJob(
        source="mpsv",
        source_id=portal_id,
        url=DETAIL_URL.format(portal_id=portal_id),
        title=_text(item.get("pozadovanaProfese")),
        company=str(employer.get("nazev") or ""),
        location=_place(item),
        description=description,
        posted_at=parse_date(item.get("datumVlozeni")),
        salary=salary,
        employment=employment,
        # Úřad práce ads are written in Czech; English titles exist but the posting language is Czech.
        language="en" if "anJ" in langs and not description.strip() else None,
        extra={"isco": isco, "employer_url": item.get("urlAdresa"), "positions": item.get("pocetMist")},
    )


def parse_file(path: Path) -> list[RawJob]:
    jobs: list[RawJob] = []
    with path.open("rb") as fh:
        compressed = fh.read(2) == b"\x1f\x8b"
    opener = gzip.open if compressed else open
    with opener(path, "rt", encoding="utf-8") as stream:
        for item in iter_items(stream):
            raw = item_to_raw(item)
            if raw:
                jobs.append(raw)
    return jobs


@register
class MpsvSource(Source):
    name = "mpsv"
    title = "Úřad práce ČR (data.mpsv.cz)"
    default_interval_min = 24 * 60

    async def fetch(self, ctx: SourceContext) -> list[RawJob]:
        url = self.options.get("url", DATA_URL)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "volna-mista.json.gz"
            await ctx.http.download(url, path)
            # ~1 s of CPU for the whole country: keep the event loop (Telegram polling) free.
            jobs = await asyncio.to_thread(parse_file, path)
        log.info("mpsv parsed", extra={"it_jobs": len(jobs)})
        return jobs
