"""Text helpers: HTML to plain text, diacritics folding, keyword matching."""

from __future__ import annotations

import html
import re
import unicodedata
from functools import lru_cache

_BLOCK_TAGS = re.compile(r"</?(p|div|br|ul|ol|h[1-6]|tr|section|article)\b[^>]*>", re.I)
_TAGS = re.compile(r"<[^>]+>")
_DROP = re.compile(r"<(script|style)\b.*?</\1>", re.I | re.S)


def html_to_text(value: str) -> str:
    if not value:
        return ""
    if "<" not in value and "&" not in value:
        return _squeeze(value)
    text = _DROP.sub(" ", value)
    text = re.sub(r"<li\b[^>]*>", "\n• ", text, flags=re.I)
    text = re.sub(r"</li\s*>", "", text, flags=re.I)
    text = _BLOCK_TAGS.sub("\n", text)
    text = _TAGS.sub(" ", text)
    return _squeeze(html.unescape(text))


def _squeeze(text: str) -> str:
    lines = [re.sub(r"[ \t ]+", " ", line).strip() for line in text.replace("\r", "").split("\n")]
    out: list[str] = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip()


def fold(value: str) -> str:
    """Lowercase without diacritics: 'Stážista' -> 'stazista'."""
    decomposed = unicodedata.normalize("NFKD", value.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


@lru_cache(maxsize=2048)
def word_pattern(word: str) -> re.Pattern[str]:
    """Whole-word, case-insensitive pattern that keeps diacritics ('rust' does not match 'růst')."""
    parts = [re.escape(p) for p in re.split(r"[\s\-_/]+", word.strip().lower()) if p]
    body = r"[\s\-_/]*".join(parts)
    return re.compile(rf"(?<![\w+#.]){body}(?![\w+#])")


def inflected(word: str) -> list[str]:
    """The word and its common Czech case forms: "v Pythonu", "s Dockerem", "o LangChainu"."""
    last = word[-1:].lower()
    if len(word) < 4 or not word.isascii() or not last.isalpha() or last in "aeiouys":
        return [word]
    return [word, word + "u", word + "em"]


def contains_word(lower_text: str, word: str) -> bool:
    return bool(word_pattern(word).search(lower_text))


@lru_cache(maxsize=2048)
def keyword_pattern(keyword: str) -> re.Pattern[str]:
    """Whole-word, case- and diacritics-insensitive pattern for a keyword or phrase.

    'ml engineer' matches 'ML-Engineer' and 'ml  engineer'; 'c++' and '.net' keep their symbols.
    """
    parts = [re.escape(p) for p in re.split(r"[\s\-_/]+", fold(keyword.strip())) if p]
    body = r"[\s\-_/]*".join(parts)
    return re.compile(rf"(?<![\w+#.]){body}(?![\w+#])")


def contains_keyword(folded_text: str, keyword: str) -> bool:
    return bool(keyword_pattern(keyword).search(folded_text))
