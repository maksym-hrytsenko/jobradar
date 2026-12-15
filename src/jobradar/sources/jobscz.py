"""Jobs.cz search results (server-rendered HTML). ON by the owner's decision.

robots.txt allows /prace/, but the terms of use (Alma Career) could not be read and verified
automatically, see docs/SOURCES.md. Per search phrase it reads the first page for the whole country
(remote jobs) and up to `pages` pages for `region`. A card has no text, so the pipeline opens the
page of a new vacancy that may fit before the filter decides (`reads_descriptions`).
"""

from __future__ import annotations

import html as htmllib
import re
from urllib.parse import quote

from ..models import RawJob, WorkMode
from ..normalize.fields import parse_salary_text
from ..normalize.text import html_to_text
from .base import Source, SourceContext, register

SEARCH_URL = "https://www.jobs.cz/prace/{region}?q%5B%5D={query}"
PAGE_SIZE = 30
INTERVAL = 8  # seconds between requests
# Employer-branded pages draw the ad in the browser; what is left of them is only the frame.
MIN_TEXT = 600

_CARD = re.compile(r'<article\s[^>]*class="SearchResultCard"[^>]*>(.*?)</article>', re.S)
_TITLE = re.compile(r'data-test-ad-title="([^"]*)"')
_LINK = re.compile(r'data-jobad-id="(\d+)"[^>]*?href="([^"]+)"', re.S)
_FOOTER = re.compile(r'class="SearchResultCard__footerItem"[^>]*>(.*?)</li>', re.S)
_FRAME = re.compile(r"<(script|style|noscript|svg|head|header|footer|nav|form)\b.*?</\1>", re.S | re.I)
# The site's own design: buttons come before these headings, the employer and legal text after.
_START = re.compile(r"^(?:Úvodní představení|Pracovní nabídka|Introduction|Job offer)$", re.M)
_END = re.compile(r"^(?:Zadavatel|Employer|© Alma Career\b.*)$", re.M)
_TAG = re.compile(r'<span[^>]*class="Tag[^"]*"[^>]*>(.*?)</span>', re.S)


def _clean(fragment: str) -> str:
    fragment = re.sub(r"<svg.*?</svg>", " ", fragment, flags=re.S)
    return " ".join(htmllib.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def parse_search(page: str) -> list[RawJob]:
    out: list[RawJob] = []
    for card in _CARD.findall(page):
        title = _TITLE.search(card)
        link = _LINK.search(card)
        if not title or not link:
            continue
        footer = [_clean(x) for x in _FOOTER.findall(card)]
        footer = [x for x in footer if x and "hodnocení" not in x]
        tags = [_clean(t) for t in _TAG.findall(card)]
        salary = next((parse_salary_text(t) for t in tags if "Kč" in t or "EUR" in t), None)
        mode = None
        if any("z domova" in t.lower() or "home office" in t.lower() for t in tags):
            mode = WorkMode.HYBRID
        if any("na dálku" in t.lower() or "remote" in t.lower() for t in tags):
            mode = WorkMode.REMOTE
        url = htmllib.unescape(link.group(2)).split("?")[0]
        out.append(RawJob(
            source="jobscz",
            source_id=link.group(1),
            url=url,
            title=htmllib.unescape(title.group(1)),
            company=footer[0] if footer else "",
            location=footer[1] if len(footer) > 1 else "",
            description=" · ".join(t for t in tags if t),
            salary=salary,
            work_mode=mode,
        ))
    return out


def parse_detail(page: str) -> str:
    """The text of an ad page. Employers use their own page designs, so everything but the frame is kept."""
    text = html_to_text(_FRAME.sub(" ", page))
    if len(text) < MIN_TEXT:
        return ""
    start, end = _START.search(text), _END.search(text)
    return text[start.start() if start else 0:end.start() if end else None].strip()


@register
class JobsCzSource(Source):
    name = "jobscz"
    title = "Jobs.cz"
    default_interval_min = 360
    reads_descriptions = True

    async def fetch(self, ctx: SourceContext) -> list[RawJob]:
        queries = list(self.options.get("queries") or ctx.keywords)[: int(self.options.get("max_queries", 8))]
        region, pages = str(self.options.get("region", "")).strip("/"), int(self.options.get("pages", 4))
        searches = [("", 1)] + ([(region + "/", pages)] if region else [])
        seen: dict[str, RawJob] = {}
        for query in queries:
            for path, limit in searches:
                for number in range(1, limit + 1):
                    url = SEARCH_URL.format(region=path, query=quote(query)) + (f"&page={number}" if number > 1 else "")
                    found = parse_search((await ctx.http.get(url, interval=INTERVAL)).text)
                    for job in found:
                        seen.setdefault(job.source_id, job)
                    if len(found) < PAGE_SIZE:
                        break
        return list(seen.values())

    async def fetch_description(self, ctx: SourceContext, url: str) -> str:
        return parse_detail((await ctx.http.get(url, interval=INTERVAL)).text)
