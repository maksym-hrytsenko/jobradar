"""LinkedIn public job search, as a signed-out visitor sees it. No account, no login.

ON by the owner's decision (docs/SOURCES.md): LinkedIn's robots.txt disallows everything and its
terms forbid automated access, so this source skips the robots.txt check. It stays polite: an
honest User-Agent, one request per `min_interval` seconds, Retry-After honored, and detail pages
only for ids not stored yet (at most `max_details` per run).

Search: the HTML fragment behind "see more jobs" on linkedin.com/jobs/search (10 cards per page).
Detail: the guest job posting fragment (description + "Seniority level" / "Employment type").
LinkedIn often answers 429 to bursts; the client retries, and a failed run is retried next interval.
"""

from __future__ import annotations

import html as htmllib
import logging
import re
from datetime import datetime, timezone
from urllib.parse import urlencode

from ..http import FetchError
from ..models import Employment, Level, RawJob
from .base import Source, SourceContext, register

log = logging.getLogger(__name__)

SEARCH_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?"
DETAIL_URL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{id}"
VIEW_URL = "https://www.linkedin.com/jobs/view/{id}/"
PAGE_SIZE = 10
ENTRY_LEVELS = "1,2"  # LinkedIn's "Internship" and "Entry level"

_CARD = re.compile(r'data-entity-urn="urn:li:jobPosting:(\d+)"(.*?)</li>', re.S)
_TITLE = re.compile(r'<h3 class="base-search-card__title">(.*?)</h3>', re.S)
_COMPANY = re.compile(r'<h4 class="base-search-card__subtitle">(.*?)</h4>', re.S)
_LOCATION = re.compile(r'<span class="job-search-card__location">(.*?)</span>', re.S)
_DATE = re.compile(r'<time class="job-search-card__listdate[^"]*" datetime="(\d{4}-\d{2}-\d{2})"')
_DESCRIPTION = re.compile(r'<div class="show-more-less-html__markup[^"]*">(.*?)</div>', re.S)
_CRITERIA = re.compile(
    r'description__job-criteria-subheader">\s*(.*?)\s*</h3>\s*<span[^>]*>\s*(.*?)\s*</span>', re.S
)

_LEVELS = {
    "internship": Level.INTERN,
    "entry level": Level.JUNIOR,
    "associate": Level.JUNIOR,
    "director": Level.LEAD,
    "executive": Level.LEAD,
}  # "Mid-Senior level" spans both: the normalizer decides from the title
_EMPLOYMENT = {
    "full-time": Employment.FULL_TIME,
    "part-time": Employment.PART_TIME,
    "contract": Employment.CONTRACT,
    "temporary": Employment.TEMPORARY,
    "internship": Employment.INTERNSHIP,
}


def _text(fragment: str) -> str:
    return " ".join(htmllib.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def parse_search(page: str) -> list[RawJob]:
    out: list[RawJob] = []
    for job_id, card in _CARD.findall(page):
        title = _TITLE.search(card)
        if not title:
            continue
        company = _COMPANY.search(card)
        location = _LOCATION.search(card)
        date = _DATE.search(card)
        out.append(RawJob(
            source="linkedin",
            source_id=job_id,
            url=VIEW_URL.format(id=job_id),
            title=_text(title.group(1)),
            company=_text(company.group(1)) if company else "",
            location=_text(location.group(1)) if location else "",
            posted_at=datetime.fromisoformat(date.group(1)).replace(tzinfo=timezone.utc) if date else None,
        ))
    return out


def parse_detail(page: str, job: RawJob) -> RawJob:
    """Fill the description, level and employment type from a guest job posting fragment."""
    description = _DESCRIPTION.search(page)
    if description:
        job.description = description.group(1).strip()
    criteria = {_text(k).lower(): _text(v).lower() for k, v in _CRITERIA.findall(page)}
    level = _LEVELS.get(criteria.get("seniority level", ""))
    if level:
        job.level = level
    employment = _EMPLOYMENT.get(criteria.get("employment type", ""))
    if employment:
        job.employment = [employment]
    return job


@register
class LinkedInSource(Source):
    name = "linkedin"
    title = "LinkedIn"
    default_interval_min = 360

    def _get(self, ctx: SourceContext, url: str):
        return ctx.http.get(url, check_robots=False, interval=float(self.options.get("min_interval", 6)))

    async def fetch(self, ctx: SourceContext) -> list[RawJob]:
        queries = list(self.options.get("queries") or ctx.keywords)[: int(self.options.get("max_queries", 8))]
        params = {"location": self.options.get("location", "Prague, Czechia")}
        if self.options.get("posted_within_hours"):
            params["f_TPR"] = f"r{int(self.options['posted_within_hours']) * 3600}"
        pages = int(self.options.get("pages", 2))
        # Beginner jobs get searches of their own: in the common ones seniors take most of the few cards shown.
        searches = [(q, {}) for q in queries]
        searches += [(q, {"f_E": ENTRY_LEVELS}) for q in self.options.get("entry_queries", [])]
        seen: dict[str, RawJob] = {}
        try:
            for query, extra in searches:
                for page in range(pages):
                    url = SEARCH_URL + urlencode({"keywords": query, **params, **extra, "start": page * PAGE_SIZE})
                    found = parse_search((await self._get(ctx, url)).text)
                    for job in found:
                        seen.setdefault(job.source_id, job)
                    if len(found) < PAGE_SIZE:
                        break
        except FetchError as exc:  # 429 after a while: what was read is still good
            if not seen:
                raise
            log.warning("linkedin: search cut short", extra={"error": str(exc), "found": len(seen)})
        todo = [j for j in seen.values() if j.source_id not in ctx.known_ids]
        max_details = int(self.options.get("max_details", 25))
        if len(todo) > max_details:
            log.info("linkedin: capped detail pages", extra={"candidates": len(todo), "max": max_details})
        todo.sort(key=lambda j: j.posted_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        read: list[RawJob] = []
        for job in todo[:max_details]:
            try:
                parse_detail((await self._get(ctx, DETAIL_URL.format(id=job.source_id))).text, job)
            except FetchError as exc:  # the rest wait for the next run
                log.warning("linkedin: details cut short", extra={"error": str(exc), "read": len(read)})
                break
            read.append(job)
        # Stored ones come back without details: for a known listing the database only refreshes last_seen.
        known = [j for j in seen.values() if j.source_id in ctx.known_ids]
        return known + read

    async def fetch_description(self, ctx: SourceContext, url: str) -> str:
        match = re.search(r"/jobs/view/(?:[^/]*-)?(\d+)", url)
        if not match:
            return ""
        job = parse_detail((await self._get(ctx, DETAIL_URL.format(id=match.group(1)))).text,
                           RawJob(source="linkedin", source_id=match.group(1), url=url, title=""))
        return job.description
