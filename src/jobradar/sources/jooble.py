"""Jooble REST API (aggregator; includes many Czech boards). Needs a free key: JOOBLE_API_KEY.

POST https://{host}/api/{key}  {"keywords": "...", "location": "...", "page": 1, "ResultOnPage": 100,
    "datecreatedfrom": "YYYY-MM-DD"}
-> {"totalCount": N, "jobs": [{"id", "title", "location", "snippet", "salary", "source",
    "type", "link", "company", "updated"}]}
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from ..models import RawJob
from ..normalize.fields import employment_from_schema, parse_salary_text
from .base import Source, SourceContext, register
from .jsonld import parse_date

PAGE_SIZE = 100  # the API gives 30 unless asked for more


def parse_response(data: dict) -> list[RawJob]:
    out: list[RawJob] = []
    for job in data.get("jobs", []):
        out.append(RawJob(
            source="jooble",
            source_id=str(job.get("id")),
            url=job.get("link", ""),
            title=job.get("title", ""),
            company=job.get("company", ""),
            location=job.get("location", ""),
            description=job.get("snippet", ""),
            posted_at=parse_date(job.get("updated")),
            salary=parse_salary_text(job.get("salary", "")),
            employment=employment_from_schema(str(job.get("type", "")).upper().replace("-", "_").replace(" ", "_")),
            extra={"via": job.get("source", "")},
        ))
    return out


@register
class JoobleSource(Source):
    name = "jooble"
    title = "Jooble API"
    default_interval_min = 360

    def available(self, ctx: SourceContext) -> str | None:
        return None if ctx.secrets.get("jooble") else "немає JOOBLE_API_KEY"

    async def fetch(self, ctx: SourceContext) -> list[RawJob]:
        host = self.options.get("host", "cz.jooble.org")
        url = f"https://{host}/api/{ctx.secrets['jooble']}"
        queries = list(self.options.get("queries") or ctx.keywords)[: int(self.options.get("max_queries", 8))]
        seen: dict[str, RawJob] = {}
        pages, days = int(self.options.get("pages", 1)), int(self.options.get("posted_within_days", 0))
        body = {"location": self.options.get("location", ""), "ResultOnPage": PAGE_SIZE}
        if days:  # without it the first pages repeat the same old ads and new ones stay further down
            body["datecreatedfrom"] = (datetime.now(UTC) - timedelta(days=days)).date().isoformat()
        for query in queries:
            for page in range(1, pages + 1):
                resp = await ctx.http.post(
                    url, json={"keywords": query, **body, "page": page},
                    check_robots=False, interval=2,  # an API endpoint, not crawled pages
                )
                found = parse_response(resp.json())
                for job in found:
                    seen.setdefault(job.source_id, job)
                if len(found) < PAGE_SIZE:
                    break
        return list(seen.values())
