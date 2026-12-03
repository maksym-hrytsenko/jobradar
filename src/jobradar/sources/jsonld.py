"""schema.org JobPosting (JSON-LD) -> RawJob. Many job sites embed it for search engines."""

from __future__ import annotations

import json
import re
from datetime import datetime

from ..models import RawJob, Salary, WorkMode
from ..normalize.fields import employment_from_schema

_SCRIPT = re.compile(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', re.S | re.I)


def find_job_postings(html: str) -> list[dict]:
    out: list[dict] = []
    for match in _SCRIPT.finditer(html):
        try:
            data = json.loads(match.group(1).strip())
        except json.JSONDecodeError:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            item = stack.pop(0)
            if not isinstance(item, dict):
                continue
            kind = item.get("@type")
            if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind):
                out.append(item)
            graph = item.get("@graph")
            if isinstance(graph, list):
                stack.extend(graph)
    return out


def parse_date(value) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _location(posting: dict) -> str:
    locations = posting.get("jobLocation") or []
    if isinstance(locations, dict):
        locations = [locations]
    parts: list[str] = []
    for loc in locations:
        address = (loc or {}).get("address") or {}
        if isinstance(address, str):
            parts.append(address)
            continue
        city = address.get("addressLocality") or address.get("addressRegion") or ""
        if city and city not in parts:
            parts.append(city)
    return ", ".join(parts)


def _salary(posting: dict) -> Salary | None:
    base = posting.get("baseSalary")
    if not isinstance(base, dict):
        return None
    value = base.get("value") or {}
    if not isinstance(value, dict):
        value = {"value": value}
    lo = value.get("minValue", value.get("value"))
    hi = value.get("maxValue")
    unit = str(value.get("unitText", "MONTH")).upper()
    period = {"MONTH": "month", "YEAR": "year", "HOUR": "hour", "DAY": "day"}.get(unit, "month")
    try:
        lo_i = int(float(lo)) if lo not in (None, "") else None
        hi_i = int(float(hi)) if hi not in (None, "") else None
    except (TypeError, ValueError):
        return None
    if lo_i is None and hi_i is None:
        return None
    return Salary(lo_i, hi_i, str(base.get("currency") or "CZK").upper(), period)


def _split_list(value) -> list[str]:
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, str):
        return [v.strip() for v in value.split(",") if v.strip()]
    return []


def posting_to_raw(posting: dict, *, source: str, source_id: str, url: str) -> RawJob:
    org = posting.get("hiringOrganization") or {}
    location = _location(posting)
    remote = str(posting.get("jobLocationType", "")).upper() == "TELECOMMUTE"
    if remote:
        location = f"{location}, Remote" if location else "Remote"
    return RawJob(
        source=source,
        source_id=source_id,
        url=posting.get("url") or url,
        title=str(posting.get("title") or "").strip(),
        company=str(org.get("name") or "").strip() if isinstance(org, dict) else str(org),
        location=location,
        description=str(posting.get("description") or ""),
        posted_at=parse_date(posting.get("datePosted")),
        salary=_salary(posting),
        skills=_split_list(posting.get("skills")),
        employment=employment_from_schema(posting.get("employmentType")),
        work_mode=WorkMode.REMOTE if remote else None,
        extra={"valid_through": posting.get("validThrough")} if posting.get("validThrough") else {},
    )
