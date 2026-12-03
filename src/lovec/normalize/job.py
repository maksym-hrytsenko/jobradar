"""RawJob (as a source sees it) -> Job (uniform fields for filters, storage and messages)."""

from __future__ import annotations

import html

from ..dedup import dedup_key
from ..models import Job, Level, RawJob
from .fields import (
    detect_city,
    detect_employment,
    detect_language,
    detect_level,
    detect_work_mode,
)
from .skills import extract_skills
from .text import html_to_text

MAX_DESCRIPTION = 20_000


def normalize(raw: RawJob) -> Job:
    # Titles are plain text that may carry HTML entities ("R&amp;D"); "<" in a title is kept as text.
    title = " ".join(html.unescape(raw.title).split())
    description = html_to_text(raw.description)[:MAX_DESCRIPTION]
    company = " ".join(raw.company.split())
    location = " ".join(raw.location.split())
    level = raw.level if raw.level and raw.level is not Level.UNKNOWN else detect_level(title, description)
    salary = raw.salary if raw.salary and not raw.salary.is_empty() else None
    return Job(
        source=raw.source,
        source_id=raw.source_id,
        url=raw.url,
        title=title,
        company=company,
        city=detect_city(location),
        location=location,
        work_mode=detect_work_mode(location, title, description, raw.work_mode),
        level=level,
        employment=detect_employment(title, description, raw.employment),
        skills=extract_skills(title, description, raw.skills),
        salary=salary,
        language=detect_language(title, description, raw.language),
        posted_at=raw.posted_at,
        description=description,
        dedup_key=dedup_key(company, title),
        extra=dict(raw.extra),
    )
