"""hiringly.ai: ad URLs from the public sitemap, details from each ad's JobPosting JSON-LD.

About half of the ads Jooble returns for Prague come from here, but Jooble gives only ~270 characters
of each. robots.txt allows /cs/positions/<slug> and announces the sitemap (docs/SOURCES.md). The
employer is not named, so `company` stays empty and the ad merges with its Jooble copy by title.
Only new ads whose slug fits are opened, at most `max_details` per run.
"""

from __future__ import annotations

import logging
import re

from ..http import Blocked, FetchError
from ..models import RawJob
from .base import Source, SourceContext, register
from .jsonld import find_job_postings, posting_to_raw
from .startupjobs import slug_matches

log = logging.getLogger(__name__)

SITEMAP_URL = "https://hiringly.ai/sitemap.xml"
_POSITIONS = re.compile(r"<loc>(https://hiringly\.ai/sitemaps/positions-\d+\.xml)</loc>")
_AD = re.compile(
    r"<loc>(https://hiringly\.ai/cs/positions/([^<]+)-([a-z0-9]+))</loc>.*?<lastmod>([^<]*)</lastmod>", re.S
)


def parse_sitemap(xml: str) -> list[tuple[str, str, str, str]]:
    """-> [(url, ad_id, slug, changed)]"""
    return [(m.group(1), m.group(3), m.group(2), m.group(4)) for m in _AD.finditer(xml)]


def parse_ad(html: str, url: str, ad_id: str) -> RawJob | None:
    postings = find_job_postings(html)
    if not postings:
        return None
    raw = posting_to_raw(postings[0], source="hiringly", source_id=ad_id, url=url)
    if raw:
        raw.company = ""  # the markup names the site itself
    return raw


@register
class HiringlySource(Source):
    name = "hiringly"
    title = "Hiringly"
    default_interval_min = 360

    async def fetch(self, ctx: SourceContext) -> list[RawJob]:
        interval = float(self.options.get("min_interval", 4))
        max_details = int(self.options.get("max_details", 60))
        index = (await ctx.http.get(SITEMAP_URL, interval=interval)).text
        ads: list[tuple[str, str, str, str]] = []
        for url in _POSITIONS.findall(index):
            ads += parse_sitemap((await ctx.http.get(url, interval=interval)).text)
        words = list(ctx.keywords) + list(self.options.get("extra_slug_words", []))
        skip = list(self.options.get("skip_slug_words", []))
        todo = [ad for ad in ads if ad[1] not in ctx.known_ids
                and slug_matches(ad[2], words) and not (skip and slug_matches(ad[2], skip))]
        if len(todo) > max_details:
            log.info("hiringly: capped detail pages", extra={"candidates": len(todo), "max": max_details})
        # AI ads first, then the engineering ones that may fit by stack; newest first within each.
        todo.sort(key=lambda ad: ad[3], reverse=True)
        todo.sort(key=lambda ad: not slug_matches(ad[2], ctx.keywords))
        jobs: list[RawJob] = []
        for url, ad_id, _slug, _changed in todo[:max_details]:
            try:
                raw = parse_ad((await ctx.http.get(url, interval=interval)).text, url, ad_id)
            except Blocked:
                raise
            except FetchError as exc:  # taken down since the sitemap was built
                log.info("hiringly: ad page failed", extra={"error": str(exc)})
                continue
            if raw:
                jobs.append(raw)
        return jobs
