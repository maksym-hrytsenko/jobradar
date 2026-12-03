"""The owner's settings: what to look for and how to deliver it. Stored as JSON in the database."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field, fields

from .models import Level, WorkMode

DEFAULT_INCLUDE = [
    "ai engineer", "ml engineer", "machine learning", "mlops", "llm", "genai", "data engineer",
    "data scientist", "devops", "python", "internship", "trainee", "junior",
]
DEFAULT_EXCLUDE = ["senior", "lead", "head of", "principal", "sales", "obchodní", "account manager"]


@dataclass
class Preferences:
    include: list[str] = field(default_factory=lambda: list(DEFAULT_INCLUDE))
    exclude: list[str] = field(default_factory=lambda: list(DEFAULT_EXCLUDE))
    search_description: bool = False  # include-keywords also match the description text
    levels: list[str] = field(
        default_factory=lambda: [Level.INTERN, Level.JUNIOR, Level.MID, Level.UNKNOWN]
    )
    cities: list[str] = field(default_factory=list)  # empty = any city
    remote: str = "any"  # any | only | exclude
    vacancy_languages: list[str] = field(default_factory=lambda: ["cs", "en", "unknown"])
    ui_language: str = "uk"  # uk | en
    translate_to: str = "uk"
    mode: str = "digest"  # digest | instant
    digest_time: str = "09:00"
    quiet_start: str = "22:00"  # "" disables quiet hours
    quiet_end: str = "08:00"
    format: str = "full"  # full | short
    digest_limit: int = 40  # more than this in one digest -> the rest as a compact list
    paused: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> Preferences:
        known = {f.name for f in fields(cls)}
        prefs = cls(**{k: v for k, v in data.items() if k in known})
        prefs.levels = [str(x) for x in prefs.levels]
        return prefs

    @property
    def quiet_enabled(self) -> bool:
        return bool(self.quiet_start and self.quiet_end and self.quiet_start != self.quiet_end)


_TIME = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def parse_time(value: str) -> str | None:
    """'9:00' -> '09:00'; None when invalid."""
    match = _TIME.match(value.strip())
    if not match:
        return None
    return f"{int(match.group(1)):02d}:{match.group(2)}"


def minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def in_quiet_hours(prefs: Preferences, now_minutes: int) -> bool:
    if not prefs.quiet_enabled:
        return False
    start, end = minutes(prefs.quiet_start), minutes(prefs.quiet_end)
    if start < end:
        return start <= now_minutes < end
    return now_minutes >= start or now_minutes < end  # wraps midnight


VALID_LEVELS = [lvl.value for lvl in Level]
VALID_WORK_MODES = [m.value for m in WorkMode]
