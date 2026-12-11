"""Field normalizers: level, work mode, city, language, employment, salary."""

from __future__ import annotations

import re

from ..models import Employment, Level, Salary, WorkMode
from .text import contains_keyword, fold

# --- Level -----------------------------------------------------------------------------------

_LEVEL_WORDS: list[tuple[Level, tuple[str, ...]]] = [
    (Level.INTERN, ("intern", "internship", "trainee", "traineeship", "staz", "stazista", "stazistka",
                    "praktikant", "praktikantka", "student", "studentka", "werkstudent")),
    (Level.JUNIOR, ("junior", "jr", "juniorni", "absolvent", "absolventka", "graduate", "entry level",
                    "zacatecnik", "zacatecnice", "bez praxe")),
    (Level.SENIOR, ("senior", "sr", "seniorni", "expert", "zkuseny", "zkusena")),
    (Level.LEAD, ("lead", "head of", "principal", "staff engineer", "architect", "architekt", "vedouci",
                  "director", "engineering manager", "cto", "tech lead", "team lead")),
    (Level.MID, ("medior", "mid", "mid-level", "regular", "intermediate")),
]


def detect_level(title: str, description: str = "") -> Level:
    """Title decides; the description only when the title says nothing."""
    folded_title = fold(title)
    for level, words in _LEVEL_WORDS:
        if any(contains_keyword(folded_title, w) for w in words):
            return level
    folded_desc = fold(description[:3000])
    for level in (Level.INTERN, Level.JUNIOR):
        words = dict(_LEVEL_WORDS)[level]
        if any(contains_keyword(folded_desc, w) for w in words if w not in ("student", "studentka")):
            return level
    return Level.UNKNOWN


# --- Required experience -------------------------------------------------------------------

_NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                 "jeden": 1, "jednoho": 1, "dva": 2, "dve": 2, "dvou": 2, "tri": 3, "trech": 3, "ctyri": 4,
                 "ctyr": 4, "pet": 5}
_NUMBER = r"(\d{1,2}|" + "|".join(_NUMBER_WORDS) + r")"
# "2+ years", "2-3 years", "3 roky", "5 let"; the lower bound is what the employer requires.
_YEARS = re.compile(
    rf"(?<![\w.]){_NUMBER}\s*(?:\+|plus)?\s*(?:(?:-|–|to|az)\s*{_NUMBER}\s*\+?\s*)?"
    r"(?:years?|yrs?|roky|roku|rok|let)\b"
)
_EXPERIENCE = re.compile(r"experience|\bexp\b|praxe|praxi|zkusenost|zkusenosti")
# "up to 2 years", "do 2 let", "within 2 years", "2 years old": not a requirement.
_NOT_REQUIRED = re.compile(r"(?:up to|within|do|az|after|po|in the next|behem)\s*$")


def required_years(description: str) -> int | None:
    """Years of experience the vacancy asks for (the largest lower bound), or None when it names none.

    Counts only numbers next to an experience word: "2+ years of experience", "min. 3 roky praxe",
    "alespon 2 roky zkusenosti", "experience: 3 years".
    """
    text = fold(description[:8000])
    found: list[int] = []
    for hit in _YEARS.finditer(text):
        before, after = text[max(0, hit.start() - 50):hit.start()], text[hit.end():hit.end() + 60]
        if _NOT_REQUIRED.search(before) or "old" in after[:5]:
            continue
        # The experience word belongs to the same phrase: no sentence break or comma in between.
        later = _EXPERIENCE.search(after[:40])
        earlier = [m for m in _EXPERIENCE.finditer(before[-35:])]
        near = (later and not re.search(r"[.,;!?]", after[:later.start()])) or \
            (earlier and not re.search(r"[.;!?]", before[-35:][earlier[-1].end():]))
        word = hit.group(1)
        years = int(word) if word.isdigit() else _NUMBER_WORDS[word]
        if near and years <= 15:  # "20 years on the market" is about the company
            found.append(years)
    return max(found) if found else None


# --- Work mode -------------------------------------------------------------------------------

_REMOTE = ("remote", "fully remote", "100% remote", "remote first", "na dalku", "prace na dalku",
           "plne z domova", "100% home office", "home office 100%", "work from anywhere", "telecommute")
_HYBRID = ("hybrid", "hybridni", "hybridne", "home office", "homeoffice", "prace z domova",
           "moznost prace z domova", "moznost obcasne prace z domova", "castecne z domova", "flexibilni misto")


def detect_work_mode(location: str, title: str, description: str, hint: WorkMode | None = None) -> WorkMode:
    if hint and hint is not WorkMode.UNKNOWN:
        return hint
    loc = fold(location)
    head = fold(f"{title}\n{location}")
    if any(contains_keyword(loc, w) for w in _REMOTE) or any(contains_keyword(head, w) for w in _REMOTE[:3]):
        return WorkMode.REMOTE
    if any(contains_keyword(head, w) for w in _HYBRID):
        return WorkMode.HYBRID
    desc = fold(description[:4000])
    if any(contains_keyword(desc, w) for w in ("fully remote", "100% remote", "plne remote", "prace plne na dalku")):
        return WorkMode.REMOTE
    if any(contains_keyword(desc, w) for w in _HYBRID):
        return WorkMode.HYBRID
    return WorkMode.ONSITE if location.strip() else WorkMode.UNKNOWN


# --- City ------------------------------------------------------------------------------------

CITIES: dict[str, tuple[str, ...]] = {
    "Praha": ("praha", "prague", "prag"),
    "Brno": ("brno",),
    "Ostrava": ("ostrava",),
    "Plzeň": ("plzen", "pilsen"),
    "Olomouc": ("olomouc",),
    "Liberec": ("liberec",),
    "České Budějovice": ("ceske budejovice", "budweis"),
    "Hradec Králové": ("hradec kralove",),
    "Pardubice": ("pardubice",),
    "Zlín": ("zlin",),
    "Ústí nad Labem": ("usti nad labem",),
    "Jihlava": ("jihlava",),
    "Karlovy Vary": ("karlovy vary",),
}


def detect_city(location: str) -> str:
    folded = fold(location)
    for city, aliases in CITIES.items():
        if any(contains_keyword(folded, a) for a in aliases):
            return city
    return ""


def canonical_city(name: str) -> str:
    """User input ('praha', 'Prague') -> canonical name; unknown names are kept as typed."""
    found = detect_city(name)
    return found or name.strip().title()


# --- Language --------------------------------------------------------------------------------

_CS_WORDS = {"a", "se", "na", "je", "pro", "v", "ve", "s", "ze", "do", "k", "jako", "nebo", "pozice",
             "zkusenosti", "nabizime", "hledame", "pozadujeme", "prace", "znalost", "tym", "mzda", "firma"}
_EN_WORDS = {"the", "and", "of", "to", "in", "for", "with", "you", "we", "our", "experience", "team",
             "will", "are", "is", "skills", "requirements", "role", "work", "your"}
_CS_CHARS = set("ěščřžýáíéůúťďň")


def detect_language(title: str, description: str, hint: str | None = None) -> str:
    if hint in ("cs", "en"):
        return hint
    text = f"{title}\n{description[:3000]}".lower()
    words = re.findall(r"[a-zá-ž]+", text)
    if not words:
        return "unknown"
    folded = [fold(w) for w in words]
    cs = sum(1 for w in folded if w in _CS_WORDS) + 2 * sum(1 for ch in text if ch in _CS_CHARS) / 10
    en = sum(1 for w in folded if w in _EN_WORDS)
    if cs == en == 0:
        return "unknown"
    return "cs" if cs > en else "en"


# --- Employment ------------------------------------------------------------------------------

_EMPLOYMENT_WORDS: list[tuple[Employment, tuple[str, ...]]] = [
    (Employment.INTERNSHIP, ("internship", "staz", "trainee", "praktikant")),
    (Employment.PART_TIME, ("part time", "part-time", "zkraceny uvazek", "castecny uvazek", "polovicni uvazek")),
    (Employment.CONTRACT, ("ico", "freelance", "freelancer", "contractor", "b2b", "kontrakt", "zivnost")),
    (Employment.TEMPORARY, ("dpp", "dpc", "brigada", "temporary", "fixed term", "na dobu urcitou")),
    (Employment.FULL_TIME, ("full time", "full-time", "hpp", "plny uvazek", "hlavni pracovni pomer")),
]

_SCHEMA_EMPLOYMENT = {
    "FULL_TIME": Employment.FULL_TIME,
    "PART_TIME": Employment.PART_TIME,
    "CONTRACTOR": Employment.CONTRACT,
    "TEMPORARY": Employment.TEMPORARY,
    "INTERN": Employment.INTERNSHIP,
    "INTERNSHIP": Employment.INTERNSHIP,
    "PER_DIEM": Employment.TEMPORARY,
}


def employment_from_schema(values) -> list[Employment]:
    if isinstance(values, str):
        values = [values]
    out: list[Employment] = []
    for value in values or []:
        mapped = _SCHEMA_EMPLOYMENT.get(str(value).upper().replace("-", "_"))
        if mapped and mapped not in out:
            out.append(mapped)
    return out


def detect_employment(title: str, description: str, known: list[Employment]) -> list[Employment]:
    out = list(known)
    text = fold(f"{title}\n{description[:4000]}")
    for kind, words in _EMPLOYMENT_WORDS:
        if kind not in out and any(contains_keyword(text, w) for w in words):
            out.append(kind)
    return out


# --- Salary ----------------------------------------------------------------------------------

_NUM = r"\d{1,3}(?:[  .,]?\d{3})*"


def parse_salary_text(text: str) -> Salary | None:
    """'40 000 – 60 000 Kč / měsíc', 'až 200 000 Kč', 'od 55 000 Kč', '500 Kč/h', '4 000 EUR'."""
    if not text:
        return None
    folded = fold(text)
    currency = "EUR" if ("eur" in folded or "€" in text) else "CZK" if ("kc" in folded or "czk" in folded) else ""
    if not currency:
        return None
    nums = [int(re.sub(r"\D", "", n)) for n in re.findall(_NUM, text)]
    nums = [n for n in nums if n > 0]
    if not nums:
        return None
    period = "month"
    if re.search(r"/\s*h\b|hod|hour", folded):
        period = "hour"
    elif re.search(r"rok|year|annual|rocne", folded):
        period = "year"
    elif re.search(r"\bden\b|/\s*day|denne|md\b", folded):
        period = "day"
    if len(nums) >= 2:
        return Salary(min(nums[:2]), max(nums[:2]), currency, period)
    if re.search(r"\b(az|do|up to)\b", folded):
        return Salary(None, nums[0], currency, period)
    return Salary(nums[0], None, currency, period)
