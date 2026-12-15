"""Does a vacancy match the owner's profile? Returns a verdict with the reason (for /why and logs)."""

from __future__ import annotations

from dataclasses import dataclass

from .models import Job, WorkMode
from .models import Level
from .normalize.fields import canonical_city, detect_level, required_years
from .normalize.text import contains_keyword, fold, inflected
from .preferences import Preferences


@dataclass(slots=True)
class Verdict:
    ok: bool
    reason: str
    matched: list[str]


def _searchable(job: Job, with_description: bool) -> str:
    parts = [job.title, " ".join(job.skills)]
    if with_description:
        parts.append(job.description[:6000])
    return fold("\n".join(parts))


def match(job: Job, prefs: Preferences) -> Verdict:
    title = fold(job.title)

    for word in prefs.exclude:
        if contains_keyword(title, word):
            return Verdict(False, f"exclude:{word}", [])

    level = detect_level(job.title, job.description, job.level)  # the description may have come after the first check
    if level.value not in prefs.levels:
        return Verdict(False, f"level:{level.value}", [])
    too_much = experience_above(job.description, prefs.max_years)
    if too_much is not None:
        return Verdict(False, f"experience:{too_much}y", [])

    if prefs.remote == "only" and job.work_mode is not WorkMode.REMOTE:
        return Verdict(False, f"remote-only:{job.work_mode.value}", [])
    if prefs.remote == "exclude" and job.work_mode is WorkMode.REMOTE:
        return Verdict(False, "remote-excluded", [])

    if prefs.cities and job.work_mode is not WorkMode.REMOTE:
        wanted = {canonical_city(c) for c in prefs.cities}
        # Unknown city passes: better one extra message than a missed vacancy.
        if job.city and job.city not in wanted:
            return Verdict(False, f"city:{job.city}", [])

    if job.language not in prefs.vacancy_languages:
        return Verdict(False, f"language:{job.language}", [])

    if not prefs.include and not prefs.stack:
        return Verdict(True, "no-include-list", [])
    if prefs.roles and not any(contains_keyword(title, word) for word in prefs.roles):
        # "AI Sales Manager" has a topic word but is not an engineering job.
        return Verdict(False, "no-role", [])

    text = fold(job.title + ("\n" + job.description[:6000] if prefs.search_description else ""))
    matched = [word for word in prefs.include if contains_keyword(text, word)]
    if matched and not (all(fold(word) in LEVEL_WORDS for word in matched) and not job.skills):
        return Verdict(True, "match", matched)

    # An engineering title without topic words still fits when the stack is right:
    # "Python Developer" building RAG with LangChain and OpenAI.
    stack_text = _searchable(job, with_description=True)
    stack = [word for word in prefs.stack if any(contains_keyword(stack_text, form) for form in inflected(word))]
    if prefs.stack and len(stack) >= max(1, prefs.stack_min):
        # A data job that mentions ML on the side ("Programátor": Spark, ETL, MLOps) is not an AI job.
        data = [word for word in DATA_TOOLS if contains_keyword(stack_text, word)]
        if len(data) >= len(stack):
            return Verdict(False, "data-stack", data)
        return Verdict(True, "stack", stack)
    if matched:
        # "Junior Marketing Specialist" matches "junior" but is not a tech job.
        return Verdict(False, "level-word-only", matched)
    return Verdict(False, "no-include-match", stack)


def may_fit(job: Job, prefs: Preferences) -> bool:
    """Is the ad's page worth opening? Yes when the listing passes, or lacks only the stack words of the text."""
    verdict = match(job, prefs)
    return verdict.ok or (verdict.reason == "no-include-match" and bool(prefs.stack))


def experience_above(description: str, max_years: int) -> int | None:
    """The years the vacancy requires when they exceed `max_years` (a negative limit disables the rule)."""
    if max_years < 0:
        return None
    years = required_years(description)
    return years if years is not None and years > max_years else None


def seniority(title: str, level: str, description: str, max_years: int) -> str | None:
    """Why a vacancy is above the owner's level now: `level:<level>` or `experience:<n>y`; None when it is not.

    The level is worked out again, so that vacancies stored under older rules are judged by the current ones."""
    now = detect_level(title, description, Level(level))
    if now in (Level.MID, Level.SENIOR, Level.LEAD):
        return f"level:{now.value}"
    years = experience_above(description, max_years)
    return f"experience:{years}y" if years is not None else None


# Include-words that describe seniority, not a field. Alone they need at least one tech skill.
LEVEL_WORDS = {
    "junior", "jr", "intern", "internship", "trainee", "traineeship", "graduate", "absolvent",
    "staz", "stazista", "student", "entry level", "medior", "mid",
}

# Data-engineering tools. Through the stack rule a vacancy passes only when its AI stack
# outweighs these: otherwise AI is a side tool of a data job.
DATA_TOOLS = [
    "spark", "pyspark", "etl", "elt", "airflow", "dbt", "databricks", "snowflake", "kafka", "hadoop",
    "hive", "bigquery", "redshift", "data warehouse", "data warehousing", "data lake", "power bi",
    "tableau", "looker",
]
