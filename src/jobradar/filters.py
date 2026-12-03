"""Does a vacancy match the owner's profile? Returns a verdict with the reason (for /why and logs)."""

from __future__ import annotations

from dataclasses import dataclass

from .models import Job, WorkMode
from .normalize.fields import canonical_city
from .normalize.text import contains_keyword, fold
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

    if job.level.value not in prefs.levels:
        return Verdict(False, f"level:{job.level.value}", [])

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

    if not prefs.include:
        return Verdict(True, "no-include-list", [])
    text = _searchable(job, prefs.search_description)
    matched = [word for word in prefs.include if contains_keyword(text, word)]
    if not matched:
        return Verdict(False, "no-include-match", [])
    if all(fold(word) in LEVEL_WORDS for word in matched) and not job.skills:
        # "Junior Marketing Specialist" matches "junior" but is not a tech job.
        return Verdict(False, "level-word-only", matched)
    return Verdict(True, "match", matched)


# Include-words that describe seniority, not a field. Alone they need at least one tech skill.
LEVEL_WORDS = {
    "junior", "jr", "intern", "internship", "trainee", "traineeship", "graduate", "absolvent",
    "staz", "stazista", "student", "entry level", "medior", "mid",
}
