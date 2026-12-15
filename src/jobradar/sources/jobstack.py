"""Jobstack.it: Czech IT job board. The listing page is server-rendered HTML.

Terms allow use of the site "pouze pro vlastní potřebu" (only for one's own needs): the bot
reads the listing pages (title, company, city, salary, level labels, link) twice a day. The
description page is opened only when the owner presses "Translate".
"""

from __future__ import annotations

import html as htmllib
import re

from ..models import Level, RawJob, WorkMode
from ..normalize.fields import parse_salary_text
from ..normalize.text import html_to_text
from .base import Source, SourceContext, register

BASE = "https://www.jobstack.it"
LIST_URL = BASE + "/it-jobs"

_ITEM = re.compile(r'<li class="jobposts-item">(.*?)</li>', re.S)
_LINK = re.compile(r'<a href="(/it-job/[^"]+/([0-9a-f]+))"')
_TITLE = re.compile(r"<h3>(.*?)</h3>", re.S)
_SECONDARY = re.compile(
    r'custom-profile-label--secondary">\s*<span class="icon (icon--cp-[\w-]+)[^"]*"[^>]*></span>\s*<span>(.*?)</span>', re.S
)
# A label may start with an icon span: <span class="custom-profile-label ..."><span class="icon"></span>Hybrid</span>
_LABEL = re.compile(r'<span class="custom-profile-label[^"]*">\s*(?:<span[^>]*></span>)?([^<]*)</span>', re.S)
_SALARY = re.compile(r'jobposts-item_salary[^>]*>.*?<b>(.*?)</b>', re.S)
_DESC = re.compile(r'<div class="wysiwyg-content[^"]*">(.*?)</div>', re.S)

# An ad may carry several level labels; the lowest one counts.
_LEVELS = [("junior", Level.JUNIOR), ("medior", Level.MID), ("senior", Level.SENIOR), ("expert", Level.SENIOR)]


def _clean(fragment: str) -> str:
    return " ".join(htmllib.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def parse_listing(page: str) -> list[RawJob]:
    out: list[RawJob] = []
    for block in _ITEM.findall(page):
        link = _LINK.search(block)
        title = _TITLE.search(block)
        if not link or not title:
            continue
        company = city = ""
        for icon, value in _SECONDARY.findall(block):
            if "building" in icon:
                company = _clean(value)
            elif "pin" in icon:
                city = _clean(value)
        labels = [_clean(x) for x in _LABEL.findall(block)]
        labels = [x for x in labels if x and x not in (company, city)]
        salary_m = _SALARY.search(block)
        lowered = [x.lower() for x in labels]
        mode = WorkMode.REMOTE if "remote" in lowered else WorkMode.HYBRID if "hybrid" in lowered else None
        out.append(RawJob(
            source="jobstack",
            source_id=link.group(2),
            url=BASE + link.group(1),
            title=_clean(title.group(1)),
            company=company,
            location=city,
            description=" · ".join(labels),  # role, contract and seniority labels
            salary=parse_salary_text(_clean(salary_m.group(1))) if salary_m else None,
            work_mode=mode,
            level=next((level for label, level in _LEVELS if label in lowered), None),
            extra={"labels": labels},
        ))
    return out


def parse_detail(page: str) -> str:
    parts = [html_to_text(m) for m in _DESC.findall(page)]
    return "\n\n".join(p for p in parts if p)


@register
class JobstackSource(Source):
    name = "jobstack"
    title = "Jobstack.it"
    default_interval_min = 240

    async def fetch(self, ctx: SourceContext) -> list[RawJob]:
        seen: dict[str, RawJob] = {}
        for number in range(1, int(self.options.get("pages", 25)) + 1):
            url = LIST_URL + (f"?page={number}" if number > 1 else "")
            found = parse_listing((await ctx.http.get(url, interval=5)).text)
            if not found:
                break
            for job in found:
                seen.setdefault(job.source_id, job)
        return list(seen.values())

    async def fetch_description(self, ctx: SourceContext, url: str) -> str:
        return parse_detail((await ctx.http.get(url, interval=5)).text)
