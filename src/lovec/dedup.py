"""Duplicate detection: the same vacancy listed on several sites (or reposted on one).

Two levels:
1. `dedup_key` = normalized company + normalized title. Exact match -> same vacancy.
2. Fuzzy: same normalized company and title similarity >= FUZZY_THRESHOLD (storage asks
   `is_fuzzy_duplicate` for recent jobs of that company).
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from .normalize.text import fold

FUZZY_THRESHOLD = 0.88

_LEGAL_SUFFIX = re.compile(
    r"\b(s\.?\s?r\.?\s?o\.?|a\.?\s?s\.?|spol\.?|k\.?\s?s\.?|v\.?\s?o\.?\s?s\.?|z\.?\s?s\.?|o\.?\s?p\.?\s?s\.?"
    r"|se|inc\.?|ltd\.?|llc|gmbh|corp\.?|plc|b\.?v\.?|ag|czech republic|czechia|cz|group)\b"
)
_GENDER = re.compile(r"\(?\b(m\s*/\s*[zžwf](\s*/\s*[nxd])?|[zžwf]\s*/\s*m(\s*/\s*[nxd])?|all genders?)\b\)?", re.I)
_TITLE_NOISE = re.compile(
    r"\b(hledame|hledáme|nabor|nábor|pozice|wanted|we are hiring|hiring|job|prace|práce|nabidka|nabídka)\b"
)


def normalize_company(company: str) -> str:
    text = fold(company)
    text = _LEGAL_SUFFIX.sub(" ", text)
    text = re.sub(r"[^\w]+", " ", text)
    return " ".join(text.split())


def normalize_title(title: str) -> str:
    text = _GENDER.sub(" ", title)
    text = fold(text)
    text = _TITLE_NOISE.sub(" ", text)
    text = re.sub(r"[^\w+#]+", " ", text)  # drops emoji and punctuation, keeps c++ / c#
    return " ".join(text.split())


def dedup_key(company: str, title: str) -> str:
    return f"{normalize_company(company)}|{normalize_title(title)}"


_PARENS = re.compile(r"\([^)]*\)|\[[^\]]*\]")


def title_similarity(a: str, b: str) -> float:
    """0..1. Text in brackets ('(i začínající)', '(vhodné pro OZP)') counts only if it raises the score."""
    full = _similarity(normalize_title(a), normalize_title(b))
    bare = _similarity(normalize_title(_PARENS.sub(" ", a)), normalize_title(_PARENS.sub(" ", b)))
    return max(full, bare)


def _similarity(na: str, nb: str) -> float:
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    # Token-set comparison handles reordered words ("Engineer ML" vs "ML Engineer").
    ta, tb = set(na.split()), set(nb.split())
    jaccard = len(ta & tb) / len(ta | tb)
    seq = SequenceMatcher(None, " ".join(sorted(ta)), " ".join(sorted(tb))).ratio()
    return max(jaccard, seq)


def is_fuzzy_duplicate(title_a: str, title_b: str) -> bool:
    if title_similarity(title_a, title_b) < FUZZY_THRESHOLD:
        return False
    from .normalize.fields import detect_level  # lazy: normalize imports this module

    # "Python Developer (Junior)" and "Python Developer (Senior)" are two different openings.
    return detect_level(title_a) == detect_level(title_b)
