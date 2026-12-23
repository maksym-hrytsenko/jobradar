"""Job -> Telegram HTML message and inline keyboard."""

from __future__ import annotations

from html import escape

from ..bot.texts import t
from ..models import Job, Salary
from ..sources import SOURCE_TITLES

MAX_SKILLS = 8


def _num(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def format_salary(salary: Salary | None, lang: str) -> str:
    if not salary or salary.is_empty():
        return ""
    cur = "Kč" if salary.currency == "CZK" else salary.currency
    period = t(lang, f"period_{salary.period}")
    if salary.min and salary.max and salary.min != salary.max:
        body = f"{_num(salary.min)}–{_num(salary.max)}"
    elif salary.min:
        body = f"{t(lang, 'from')} {_num(salary.min)}" if salary.max is None else _num(salary.min)
    else:
        body = f"{t(lang, 'to')} {_num(salary.max)}"
    return f"{body} {cur}{period}"


def _location_line(job: Job, lang: str) -> str:
    mode = t(lang, f"mode_{job.work_mode.value}")
    place = job.city or job.location
    if job.city and job.location and job.city.lower() not in job.location.lower():
        place = f"{job.city} ({job.location})"
    elif job.location and len(job.location) <= 60:
        place = job.location
    return " · ".join(x for x in (place, mode) if x)


def _source_line(job: Job, lang: str) -> str:
    main = SOURCE_TITLES.get(job.source, job.source)
    line = escape(main)
    if job.other_sources:
        others = sorted({SOURCE_TITLES.get(s, s) for s in job.other_sources} - {main})
        if others:
            line += " · " + t(lang, "also_on", sources=escape(", ".join(others)))
    if job.posted_at:
        line += " · " + t(lang, "posted", date=job.posted_at.strftime("%d.%m.%Y"))
    return line


def format_job(job: Job, lang: str, fmt: str = "full") -> str:
    title = f'<b><a href="{escape(job.url, quote=True)}">{escape(job.title)}</a></b>'
    if fmt == "short":
        company = f" — {escape(job.company)}" if job.company else ""
        return title + company

    lines = [title]
    if job.company:
        lines.append(f"{t(lang, 'lbl_company')} {escape(job.company)}")
    location = _location_line(job, lang)
    if location:
        lines.append(f"{t(lang, 'lbl_location')} {escape(location)}")
    level = t(lang, f"level_{job.level.value}")
    employment = ", ".join(
        t(lang, f"emp_{e.value}") for e in job.employment if t(lang, f"emp_{e.value}") != level
    )
    level_line = " · ".join(x for x in (level, employment) if x)
    if level_line:
        lines.append(f"{t(lang, 'lbl_level')} {escape(level_line)}")
    salary = format_salary(job.salary, lang)
    if salary:
        lines.append(f"{t(lang, 'lbl_salary')} {escape(salary)}")
    if job.skills:
        lines.append(f"{t(lang, 'lbl_skills')} {escape(', '.join(job.skills[:MAX_SKILLS]))}")
    vlang = t(lang, f"lang_{job.language}") if job.language in ("cs", "en") else ""
    if vlang:
        lines.append(f"{t(lang, 'lbl_lang')} {escape(vlang)}")
    lines.append(f"{t(lang, 'lbl_source')} {_source_line(job, lang)}")
    return "\n".join(lines)


def collapsed_card(job: Job, lang: str, decision: str) -> str:
    """A decided card shrunk to one line: the decision mark, then the title and company."""
    mark = t(lang, "btn_liked" if decision == "interested" else "btn_disliked")
    return f"{mark} · {format_job(job, lang, 'short')}"


def collapsed_keyboard(job_id: int, lang: str, decision: str) -> dict:
    """Buttons of a shrunk card: switch the decision, or undo it and get the full card back."""
    rows = job_keyboard(job_id, lang, decision, translate=False)["inline_keyboard"]
    rows.append([{"text": t(lang, "btn_undo"), "callback_data": f"undo:{job_id}"}])
    return {"inline_keyboard": rows}


def format_compact_list(jobs: list[Job]) -> list[tuple[str, list[int]]]:
    """Overflow of a big digest: one line per job, packed into as few messages as possible.

    Returns [(message_text, job_ids_in_it)].
    """
    messages: list[tuple[str, list[int]]] = []
    current, ids = "", []
    for job in jobs:
        line = f'• <a href="{escape(job.url, quote=True)}">{escape(job.title)}</a>'
        if job.company:
            line += f" — {escape(job.company)}"
        if current and len(current) + len(line) + 1 > 3800:
            messages.append((current, ids))
            current, ids = "", []
        current += ("\n" if current else "") + line
        ids.append(job.id)
    if current:
        messages.append((current, ids))
    return messages


def job_keyboard(job_id: int, lang: str, decision: str | None = None, translate: bool = True) -> dict:
    like = t(lang, "btn_liked") if decision == "interested" else t(lang, "btn_like")
    dislike = t(lang, "btn_disliked") if decision == "not_interested" else t(lang, "btn_dislike")
    rows = []
    if translate:
        rows.append([{"text": t(lang, "btn_translate"), "callback_data": f"tr:{job_id}"}])
    rows.append([
        {"text": like, "callback_data": f"like:{job_id}"},
        {"text": dislike, "callback_data": f"dislike:{job_id}"},
    ])
    return {"inline_keyboard": rows}
