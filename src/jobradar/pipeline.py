"""Fetch -> normalize -> deduplicate/store -> filter -> delivery queue."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from .filters import match, may_fit
from .http import Blocked, FetchError, PoliteClient
from .models import RawJob
from .normalize import normalize
from .preferences import Preferences
from .sources import Source, SourceContext
from .sprint import with_sprint
from .storage import Database

log = logging.getLogger(__name__)


@dataclass(slots=True)
class IngestResult:
    fetched: int = 0
    new: int = 0
    duplicates: int = 0
    matched: int = 0


def load_prefs(db: Database) -> Preferences:
    data = db.get_setting("preferences")
    return Preferences.from_dict(data) if data else Preferences()


def save_prefs(db: Database, prefs: Preferences) -> None:
    db.set_setting("preferences", prefs.to_dict())


def ingest(db: Database, raws: list[RawJob], prefs: Preferences) -> IngestResult:
    prefs = with_sprint(db, prefs)
    result = IngestResult(fetched=len(raws))
    for raw in raws:
        if not raw.title or not raw.url:
            continue
        job = normalize(raw)
        job_id, is_new = db.upsert_job(job)
        if not is_new:
            continue
        result.new += 1
        verdict = match(job, prefs)
        db.queue(job_id, verdict.ok, verdict.reason, verdict.matched)
        if verdict.ok:
            result.matched += 1
    result.duplicates = result.fetched - result.new
    return result


def refilter_recent(db: Database, prefs: Preferences, days: int = 3) -> int:
    """After the owner changes filters: queue recent jobs that now match. Returns how many."""
    prefs = with_sprint(db, prefs)
    since = (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds")
    newly = []
    for job_id, _reason in db.skipped_since(since):
        job = db.get_job(job_id)
        if job and match(job, prefs).ok:
            newly.append(job_id)
    db.requeue_skipped(newly)
    return len(newly)


class Pipeline:
    def __init__(self, db: Database, http: PoliteClient, sources: list[Source], secrets: dict[str, str]):
        self.db = db
        self.http = http
        self.sources = sources
        self.secrets = secrets

    def context(self, source: Source, prefs: Preferences) -> SourceContext:
        return SourceContext(
            http=self.http,
            keywords=list(with_sprint(self.db, prefs).include),
            known_ids=self.db.known_source_ids(source.name),
            secrets=self.secrets,
        )

    def unavailable_reason(self, source: Source) -> str | None:
        return source.available(SourceContext(http=self.http, secrets=self.secrets))

    def due(self, now: datetime | None = None) -> list[Source]:
        now = now or datetime.now(UTC)
        runs = self.db.source_runs()
        out = []
        for source in self.sources:
            if self.unavailable_reason(source):
                continue
            run = runs.get(source.name)
            if not run or not run["last_run"]:
                out.append(source)
                continue
            last = datetime.fromisoformat(run["last_run"])
            if now - last >= timedelta(minutes=source.interval_min):
                out.append(source)
        return out

    async def run_source(self, source: Source) -> IngestResult:
        prefs = load_prefs(self.db)
        started = datetime.now(UTC)
        try:
            ctx = self.context(source, prefs)
            raws = await source.fetch(ctx)
            if source.reads_descriptions:
                raws = await self.read_descriptions(source, ctx, raws, prefs)
        except Blocked as exc:
            log.warning("source blocked, skipping", extra={"source": source.name, "error": str(exc)})
            self.db.record_run(source.name, ok=False, error=f"blocked: {exc}")
            return IngestResult()
        except (FetchError, ValueError, KeyError) as exc:
            log.warning("source failed", extra={"source": source.name, "error": str(exc)})
            self.db.record_run(source.name, ok=False, error=str(exc))
            return IngestResult()
        except Exception as exc:  # a parser bug must not stop other sources
            log.exception("source crashed", extra={"source": source.name})
            self.db.record_run(source.name, ok=False, error=f"{type(exc).__name__}: {exc}")
            return IngestResult()
        result = ingest(self.db, raws, prefs)
        self.db.record_run(source.name, ok=True, fetched=result.fetched, new_jobs=result.new)
        log.info(
            "source done",
            extra={"source": source.name, "fetched": result.fetched, "new": result.new,
                   "matched": result.matched, "seconds": round((datetime.now(UTC) - started).total_seconds(), 1)},
        )
        return result

    async def read_descriptions(self, source: Source, ctx: SourceContext, raws: list[RawJob],
                                prefs: Preferences) -> list[RawJob]:
        """Fill the text of new vacancies that fit by title, or may fit by stack, so that the filter sees
        the required level and experience. Those over `max_details` wait for the next run."""
        prefs = with_sprint(self.db, prefs)
        limit, opened, out = int(source.options.get("max_details", 40)), 0, []
        blocked = False
        for raw in raws:
            if raw.source_id in ctx.known_ids or blocked or not may_fit(normalize(raw), prefs):
                out.append(raw)
                continue
            if opened >= limit:
                continue
            opened += 1
            try:
                text = await source.fetch_description(ctx, raw.url)
            except Blocked as exc:  # judge the rest by the listing, as before
                log.warning("ad pages blocked", extra={"source": source.name, "error": str(exc)})
                blocked, text = True, ""
            except FetchError as exc:  # the ad may be gone
                log.info("ad page failed", extra={"source": source.name, "error": str(exc)})
                text = ""
            if text:
                raw.description = f"{raw.description}\n{text}".strip()
            out.append(raw)
        if len(out) < len(raws):
            log.info("ad pages capped", extra={"source": source.name, "left": len(raws) - len(out), "max": limit})
        return out

    async def run_due(self, *, force: bool = False) -> IngestResult:
        total = IngestResult()
        targets = [s for s in self.sources if not self.unavailable_reason(s)] if force else self.due()
        for source in targets:
            r = await self.run_source(source)
            total.fetched += r.fetched
            total.new += r.new
            total.matched += r.matched
            total.duplicates += r.duplicates
        return total

    def source_by_name(self, name: str) -> Source | None:
        return next((s for s in self.sources if s.name == name), None)
