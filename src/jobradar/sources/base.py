"""Source interface and registry.

A new source = one module in `sources/` with a `Source` subclass decorated by `@register`,
plus a `[sources.<name>]` block in config/sources.toml and a row in docs/SOURCES.md.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import ClassVar

from ..http import PoliteClient
from ..models import RawJob


@dataclass(slots=True)
class SourceContext:
    """What a source may use while fetching."""

    http: PoliteClient
    keywords: list[str] = field(default_factory=list)  # owner's include-words, for search-based sources
    known_ids: set[str] = field(default_factory=set)  # source_ids already stored (skip detail pages)
    secrets: dict[str, str] = field(default_factory=dict)


class Source(ABC):
    name: ClassVar[str]
    title: ClassVar[str]  # human-readable, shown in /status
    default_interval_min: ClassVar[int] = 180
    # True: the listing has no text, so the pipeline calls `fetch_description` for new vacancies that
    # may fit before the filter decides (at most `max_details` per run).
    reads_descriptions: ClassVar[bool] = False

    def __init__(self, options: dict | None = None):
        self.options = options or {}

    @property
    def interval_min(self) -> int:
        return int(self.options.get("interval_min", self.default_interval_min))

    def available(self, ctx: SourceContext) -> str | None:
        """None if the source can run; otherwise the reason (e.g. missing API key)."""
        return None

    @abstractmethod
    async def fetch(self, ctx: SourceContext) -> list[RawJob]:
        """Return current listings. Raise http.Blocked / http.FetchError on failure."""

    async def fetch_description(self, ctx: SourceContext, url: str) -> str:
        """Full description for a stored job that has none (on 'Translate', and see `reads_descriptions`). Optional."""
        return ""


REGISTRY: dict[str, type[Source]] = {}


def register(cls: type[Source]) -> type[Source]:
    REGISTRY[cls.name] = cls
    return cls


def build_sources(config: dict) -> list[Source]:
    """Instantiate enabled sources from the [sources.*] tables of config/sources.toml."""
    out: list[Source] = []
    for name, options in (config.get("sources") or {}).items():
        if not options.get("enabled", False):
            continue
        cls = REGISTRY.get(name)
        if cls is None:
            raise SystemExit(f"Unknown source in config: {name} (known: {', '.join(sorted(REGISTRY))})")
        out.append(cls(options))
    return out
