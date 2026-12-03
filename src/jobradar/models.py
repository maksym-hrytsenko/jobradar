"""Core data types shared by sources, normalization, storage and delivery."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class Level(StrEnum):
    INTERN = "intern"
    JUNIOR = "junior"
    MID = "mid"
    SENIOR = "senior"
    LEAD = "lead"
    UNKNOWN = "unknown"


class WorkMode(StrEnum):
    ONSITE = "onsite"
    HYBRID = "hybrid"
    REMOTE = "remote"
    UNKNOWN = "unknown"


class Employment(StrEnum):
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"  # IČO, freelance, contractor
    INTERNSHIP = "internship"
    TEMPORARY = "temporary"  # DPP / DPČ, fixed-term side jobs


@dataclass(slots=True)
class Salary:
    min: int | None = None
    max: int | None = None
    currency: str = "CZK"
    period: str = "month"  # month | year | hour | day

    def is_empty(self) -> bool:
        return self.min is None and self.max is None


@dataclass(slots=True)
class RawJob:
    """What a source returns: whatever it knows, mostly unnormalized.

    Structured fields (salary, level, employment...) may already be filled when the source
    provides them; the normalizer fills the rest from title and description.
    """

    source: str
    source_id: str
    url: str
    title: str
    company: str = ""
    location: str = ""  # free text: "Praha – Chodov", "Prague, Czechia", "Remote"
    description: str = ""  # plain text or HTML
    posted_at: datetime | None = None
    salary: Salary | None = None
    skills: list[str] = field(default_factory=list)
    employment: list[Employment] = field(default_factory=list)
    level: Level | None = None
    work_mode: WorkMode | None = None
    language: str | None = None  # "cs" | "en"
    extra: dict = field(default_factory=dict)


@dataclass(slots=True)
class Job:
    """A normalized vacancy. One Job may be listed on several sources (see `links`)."""

    source: str
    source_id: str
    url: str
    title: str
    company: str
    city: str  # canonical city name or "" when unknown
    location: str  # original location text, for display
    work_mode: WorkMode
    level: Level
    employment: list[Employment]
    skills: list[str]
    salary: Salary | None
    language: str  # "cs" | "en" | "unknown"
    posted_at: datetime | None
    description: str  # plain text
    dedup_key: str
    extra: dict = field(default_factory=dict)
    id: int | None = None  # database id, set after storing
    other_sources: list[str] = field(default_factory=list)  # filled by storage on read
