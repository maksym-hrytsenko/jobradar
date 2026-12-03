"""Jobs.cz search results (server-rendered HTML). DISABLED by default.

robots.txt allows /prace/, but the terms of use (Alma Career) could not be read and verified
automatically, see docs/SOURCES.md. Enable only after reading the terms yourself. When enabled,
it makes one search request per include-word, at most `max_queries` per run.
"""

from __future__ import annotations

import html as htmllib
import re
from urllib.parse import quote

from ..models import RawJob, WorkMode
from ..normalize.fields import parse_salary_text
from .base import Source, SourceContext, register

SEARCH_URL = "https://www.jobs.cz/prace/?q%5B%5D={query}"

_CARD = re.compile(r'<article\s[^>]*class="SearchResultCard"[^>]*>(.*?)</article>', re.S)
_TITLE = re.compile(r'data-test-ad-title="([^"]*)"')
_LINK = re.compile(r'data-jobad-id="(\d+)"[^>]*?href="([^"]+)"', re.S)
_FOOTER = re.compile(r'class="SearchResultCard__footerItem"[^>]*>(.*?)</li>', re.S)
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


@register
class JobsCzSource(Source):
    name = "jobscz"
    title = "Jobs.cz"
    default_interval_min = 360

    async def fetch(self, ctx: SourceContext) -> list[RawJob]:
        queries = list(self.options.get("queries") or ctx.keywords)[: int(self.options.get("max_queries", 8))]
        seen: dict[str, RawJob] = {}
        for query in queries:
            page = (await ctx.http.get(SEARCH_URL.format(query=quote(query)), interval=8)).text
            for job in parse_search(page):
                seen.setdefault(job.source_id, job)
        return list(seen.values())
