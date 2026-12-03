"""Company career pages through their applicant tracking systems' public job-board APIs.

These endpoints exist so that companies can show their openings on any site; no key needed:
  greenhouse      https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true
  lever           https://api.lever.co/v0/postings/{token}?mode=json
  workable        https://apply.workable.com/api/v1/widget/accounts/{token}
  recruitee       https://{token}.recruitee.com/api/offers/
  smartrecruiters https://api.smartrecruiters.com/v1/companies/{token}/postings?country=cz

Companies are listed in config/sources.toml ([[sources.ats.companies]]). Only Czech or
remote-friendly locations are kept (`location_words`).
"""

from __future__ import annotations

import logging

from ..http import FetchError
from ..models import RawJob, WorkMode
from ..normalize.fields import employment_from_schema
from ..normalize.text import contains_keyword, fold
from .base import Source, SourceContext, register
from .jsonld import parse_date

log = logging.getLogger(__name__)

DEFAULT_LOCATION_WORDS = ["praha", "prague", "brno", "ostrava", "czech", "czechia", "cesko", "ceska republika"]


def _located(location: str, words: list[str]) -> bool:
    text = fold(location)
    return any(contains_keyword(text, w) for w in words)


def _keep(job: RawJob, words: list[str]) -> bool:
    """Czech location, or remote open to Europe."""
    if _located(job.location, words):
        return True
    remote = job.work_mode is WorkMode.REMOTE or "remote" in fold(job.location)
    return remote and _located(f"{job.location} {job.description[:500]}", [*words, "europe", "emea"])


def parse_greenhouse(data: dict, company: str) -> list[RawJob]:
    out = []
    for job in data.get("jobs", []):
        location = (job.get("location") or {}).get("name", "")
        out.append(RawJob(
            source="ats", source_id=f"greenhouse:{job['id']}", url=job.get("absolute_url", ""),
            title=job.get("title", ""), company=company, location=location,
            description=job.get("content", ""),  # HTML-escaped HTML; html_to_text handles it
            posted_at=parse_date(job.get("first_published") or job.get("updated_at")),
        ))
    return out


def parse_lever(data: list, company: str) -> list[RawJob]:
    out = []
    for job in data:
        cats = job.get("categories") or {}
        location = cats.get("location") or ", ".join(cats.get("allLocations") or [])
        mode = {"remote": WorkMode.REMOTE, "hybrid": WorkMode.HYBRID, "on-site": WorkMode.ONSITE}.get(
            str(job.get("workplaceType", "")).lower()
        )
        created = job.get("createdAt")
        out.append(RawJob(
            source="ats", source_id=f"lever:{job['id']}", url=job.get("hostedUrl", ""),
            title=job.get("text", ""), company=company, location=location,
            description=job.get("descriptionPlain") or job.get("description", ""),
            posted_at=parse_date(_ms_to_iso(created)) if created else None,
            employment=employment_from_schema(str(cats.get("commitment", "")).upper().replace(" ", "_")),
            work_mode=mode,
        ))
    return out


def parse_workable(data: dict, company: str) -> list[RawJob]:
    out = []
    for job in data.get("jobs", []):
        location = ", ".join(x for x in (job.get("city"), job.get("country")) if x)
        out.append(RawJob(
            source="ats", source_id=f"workable:{job.get('shortcode') or job.get('id')}",
            url=job.get("url") or job.get("shortlink", ""), title=job.get("title", ""), company=company,
            location=location + (", Remote" if job.get("telecommuting") else ""),
            description=job.get("description", ""),
            posted_at=parse_date(job.get("published_on") or job.get("created_at")),
            work_mode=WorkMode.REMOTE if job.get("telecommuting") else None,
            employment=employment_from_schema(str(job.get("employment_type", "")).upper().replace(" ", "_")),
        ))
    return out


def parse_recruitee(data: dict, company: str) -> list[RawJob]:
    out = []
    for job in data.get("offers", []):
        location = ", ".join(x for x in (job.get("city"), job.get("country")) if x)
        remote = bool(job.get("remote"))
        out.append(RawJob(
            source="ats", source_id=f"recruitee:{job['id']}", url=job.get("careers_url", ""),
            title=job.get("title", ""), company=job.get("company_name") or company,
            location=location + (", Remote" if remote else ""),
            description=(job.get("description") or "") + "\n" + (job.get("requirements") or ""),
            posted_at=parse_date(job.get("published_at") or job.get("created_at")),
            work_mode=WorkMode.REMOTE if remote else (WorkMode.HYBRID if job.get("hybrid") else None),
        ))
    return out


def parse_smartrecruiters(data: dict, company: str) -> list[RawJob]:
    out = []
    for job in data.get("content", []):
        loc = job.get("location") or {}
        location = ", ".join(x for x in (loc.get("city"), loc.get("country", "").upper()) if x)
        out.append(RawJob(
            source="ats", source_id=f"smartrecruiters:{job['id']}",
            url=f"https://jobs.smartrecruiters.com/{job.get('company', {}).get('identifier', company)}/{job['id']}",
            title=job.get("name", ""), company=(job.get("company") or {}).get("name") or company,
            location=location + (", Remote" if loc.get("remote") else ""),
            posted_at=parse_date(job.get("releasedDate")),
            work_mode=WorkMode.REMOTE if loc.get("remote") else None,
        ))
    return out


def _ms_to_iso(ms: int) -> str:
    from datetime import UTC, datetime

    return datetime.fromtimestamp(ms / 1000, UTC).isoformat()


KINDS = {
    "greenhouse": ("https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true", parse_greenhouse),
    "lever": ("https://api.lever.co/v0/postings/{token}?mode=json", parse_lever),
    "workable": ("https://apply.workable.com/api/v1/widget/accounts/{token}", parse_workable),
    "recruitee": ("https://{token}.recruitee.com/api/offers/", parse_recruitee),
    "smartrecruiters": ("https://api.smartrecruiters.com/v1/companies/{token}/postings?country=cz&limit=100",
                        parse_smartrecruiters),
}


@register
class AtsSource(Source):
    name = "ats"
    title = "Сайти компаній (Greenhouse, Lever, Workable, Recruitee, SmartRecruiters)"
    default_interval_min = 360

    async def fetch(self, ctx: SourceContext) -> list[RawJob]:
        words = [fold(w) for w in self.options.get("location_words", DEFAULT_LOCATION_WORDS)]
        out: list[RawJob] = []
        errors: list[str] = []
        for company in self.options.get("companies", []):
            kind, token, name = company["kind"], company["token"], company.get("name", company["token"])
            url_tpl, parser = KINDS[kind]
            try:
                data = (await ctx.http.get(url_tpl.format(token=token), interval=2)).json()
            except (FetchError, ValueError) as exc:
                errors.append(f"{name}: {exc}")
                continue
            jobs = parser(data, name)
            out.extend(j for j in jobs if _keep(j, words))
        if errors:
            log.warning("ats: some boards failed", extra={"errors": "; ".join(errors)[:500]})
            if not out and len(errors) == len(self.options.get("companies", [])):
                raise FetchError("all ATS boards failed: " + "; ".join(errors)[:300])
        return out
