"""The owner's settings: what to look for and how to deliver it. Stored as JSON in the database."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field, fields

from .models import Level, WorkMode

# The starting profile targets AI Engineer / MLOps / applied LLM roles. It was tuned on ~1,100 real
# vacancies (Jobs.cz, StartupJobs, company ATS pages, Úřad práce; 2026-12-03): see docs/SETTINGS.md.

# Topic words: the title must contain one of them (whole words; diacritics and case ignored).
DEFAULT_INCLUDE = [
    "ai", "ml", "mlops", "ml ops", "llmops", "llm", "genai", "gen ai", "generative ai", "generativní ai",
    "machine learning", "deep learning", "strojové učení", "umělá inteligence", "umělou inteligenci",
    "umělé inteligence", "rag", "agentic", "nlp",
]
# Role words: the title must also name an engineering role ("AI Engineer", not "AI Sales Manager").
DEFAULT_ROLES = [
    "engineer", "engineers", "engineering", "developer", "developers", "inženýr", "inženýrka", "inženýři",
    "vývojář", "vývojářka", "vývojáři", "programátor", "programátorka", "builder",
    "intern", "internship", "trainee", "stážista", "stážistka", "stáž", "student", "studentka",
]
# Stack words: an engineering title without topic words ("Python Developer", "DevOps Engineer")
# still matches when its skills and description name at least `stack_min` of these.
DEFAULT_STACK = [
    "llm", "rag", "langchain", "langgraph", "llamaindex", "pytorch", "tensorflow", "hugging face",
    "mlflow", "kubeflow", "sagemaker", "vertex ai", "azure ml", "vector database", "embeddings",
    "openai", "claude", "gemini", "ai agents", "agentic", "prompt engineering", "fine-tuning", "mcp",
    "vllm", "mlops", "machine learning",
]
DEFAULT_EXCLUDE = [
    "senior", "sr", "lead", "head of", "principal", "staff", "architect", "architekt", "expert",
    "director", "manager", "vice president", "sales", "obchodní", "obchodník", "account manager",
    "marketing", "recruiter", "ai ok", "php", "laravel",
    # Outside the owner's direction: cybersecurity and computer vision.
    "security", "cybersecurity", "cyber", "secops", "devsecops", "kyberbezpečnost", "kybernetické",
    "kybernetická", "bezpečnost", "bezpečnosti", "bezpečnostní", "computer vision", "vision", "perception",
] + [
    # Data roles where AI is only a tool, not the core of the job (owner's decision, 2026-12-05):
    # "Data Engineer – Data Platform & AI Enablement", "AI & Data Analytics Intern".
    "data engineer", "data engineers", "data engineering", "datový inženýr", "datová inženýrka",
    "data analyst", "data analytics", "analyst", "analytics", "analytik", "analytička",
    "business intelligence", "bi developer", "databricks",
]

# Words added to the default profile after it was first saved. A saved profile older than
# PROFILE_VERSION gets them on load, so the owner does not have to /reset.
PROFILE_VERSION = 4
PROFILE_UPGRADES: dict[int, dict[str, list[str]]] = {
    2: {"exclude": DEFAULT_EXCLUDE[DEFAULT_EXCLUDE.index("data engineer"):]},
    4: {"roles": ["student", "studentka"]},  # working students, the same as "stáž"
}
# Levels taken out of a saved profile by an upgrade: medior is above the owner's level (owner, 2026-12-11).
PROFILE_LEVEL_REMOVALS: dict[int, list[str]] = {3: ["mid"]}


@dataclass
class Preferences:
    include: list[str] = field(default_factory=lambda: list(DEFAULT_INCLUDE))
    exclude: list[str] = field(default_factory=lambda: list(DEFAULT_EXCLUDE))
    roles: list[str] = field(default_factory=lambda: list(DEFAULT_ROLES))  # empty = any title
    stack: list[str] = field(default_factory=lambda: list(DEFAULT_STACK))  # empty = no stack rule
    stack_min: int = 2
    search_description: bool = False  # include-keywords also match the description text
    levels: list[str] = field(
        default_factory=lambda: [Level.INTERN, Level.JUNIOR, Level.UNKNOWN]
    )
    # Vacancies asking for more years of experience than this do not pass ("2+ years", "3 roky praxe").
    # A negative value turns the rule off.
    max_years: int = 1
    cities: list[str] = field(default_factory=lambda: ["Praha"])  # empty = any city
    remote: str = "any"  # any | only | exclude
    vacancy_languages: list[str] = field(default_factory=lambda: ["cs", "en", "unknown"])
    ui_language: str = "uk"  # uk | en
    translate_to: str = "uk"
    mode: str = "digest"  # digest | instant
    digest_times: list[str] = field(default_factory=lambda: ["09:00", "13:00", "18:00"])
    quiet_start: str = "22:00"  # "" disables quiet hours
    quiet_end: str = "08:00"
    format: str = "full"  # full | short
    page_size: int = 10  # the "show 10" button
    paused: bool = False
    profile_version: int = PROFILE_VERSION

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> Preferences:
        known = {f.name for f in fields(cls)}
        if "digest_time" in data and "digest_times" not in data:  # settings saved before 2026-12-04
            data = {**data, "digest_times": [data["digest_time"]]}
        prefs = cls(**{k: v for k, v in data.items() if k in known})
        if "profile_version" not in data:  # saved before versioning: the first profile
            prefs.profile_version = 1
        for version in range(prefs.profile_version + 1, PROFILE_VERSION + 1):
            for name, words in PROFILE_UPGRADES.get(version, {}).items():
                current: list[str] = getattr(prefs, name)
                current.extend(w for w in words if w not in current)
            removed = PROFILE_LEVEL_REMOVALS.get(version, [])
            prefs.levels = [level for level in prefs.levels if str(level) not in removed]
        prefs.profile_version = max(prefs.profile_version, PROFILE_VERSION)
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
