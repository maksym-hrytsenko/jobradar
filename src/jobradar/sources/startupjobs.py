"""StartupJobs.cz: offer URLs from the public sitemap, details from each offer's JobPosting JSON-LD.

The listing page is rendered in the browser, so it has no data; the sitemap (announced in
robots.txt) lists every live offer with a readable slug. Only new offers whose slug matches
the owner's include-words are opened, at most `max_details` per run, one request every
`min_interval` seconds.
"""

from __future__ import annotations

import logging
import re

from ..models import Level, RawJob
from ..normalize.text import contains_keyword, fold
from .base import Source, SourceContext, register
from .jsonld import find_job_postings, posting_to_raw

log = logging.getLogger(__name__)

SITEMAP_URL = "https://www.startupjobs.cz/sitemap/offers.xml"
_LOC = re.compile(r"<loc>\s*(https://www\.startupjobs\.cz/nabidka/(\d+)/([^<\s]+))\s*</loc>")

_LEVEL_LABEL = re.compile(r'href="/nabidky\?seniorita=(\w+)"')
_LEVELS = [("junior", Level.JUNIOR), ("medior", Level.MID), ("senior", Level.SENIOR)]


def parse_sitemap(xml: str) -> list[tuple[str, str, str]]:
    """-> [(url, offer_id, slug)]"""
    return [(m.group(1), m.group(2), m.group(3)) for m in _LOC.finditer(xml)]


def slug_matches(slug: str, keywords: list[str]) -> bool:
    if not keywords:
        return True
    text = fold(slug.replace("-", " "))
    return any(contains_keyword(text, kw) for kw in keywords)


def page_level(html: str) -> Level | None:
    """The level from the offer's own labels: "Juniorní / Mediorní / Seniorní pozice"; the lowest one counts."""
    labels = set(_LEVEL_LABEL.findall(html))
    return next((level for label, level in _LEVELS if label in labels), None)


def parse_offer(html: str, url: str, offer_id: str) -> RawJob | None:
    postings = find_job_postings(html)
    if not postings:
        return None
    raw = posting_to_raw(postings[0], source="startupjobs", source_id=offer_id, url=url)
    if raw:
        raw.level = page_level(html)
    return raw


@register
class StartupJobsSource(Source):
    name = "startupjobs"
    title = "StartupJobs.cz"
    default_interval_min = 180

    async def fetch(self, ctx: SourceContext) -> list[RawJob]:
        interval = float(self.options.get("min_interval", 4))
        max_details = int(self.options.get("max_details", 40))
        sitemap = (await ctx.http.get(SITEMAP_URL, interval=interval)).text
        offers = parse_sitemap(sitemap)
        # Slugs are titles; the extra words catch ML/AI titles that include-words may phrase differently.
        words = list(ctx.keywords) + list(self.options.get("extra_slug_words", []))
        todo = [o for o in offers if o[1] not in ctx.known_ids and slug_matches(o[2], words)]
        if len(todo) > max_details:
            log.info("startupjobs: capped detail pages", extra={"candidates": len(todo), "max": max_details})
        jobs: list[RawJob] = []
        # Newest offers have the highest ids.
        for url, offer_id, _slug in sorted(todo, key=lambda o: -int(o[1]))[:max_details]:
            html = (await ctx.http.get(url, interval=interval)).text
            raw = parse_offer(html, url, offer_id)
            if raw:
                jobs.append(raw)
        return jobs
