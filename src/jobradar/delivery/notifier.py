"""When and how queued vacancies reach the chat: daily digest or instant, quiet hours, no repeats.

- instant: every tick sends what is queued, except in quiet hours (held until they end).
- digest: once a day at `digest_time` (local time); inside quiet hours it arrives silently.
- Each job is sent once: `deliveries.status` goes pending -> sent before the next job.
- Telegram allows about one message per second in a private chat; we pause SEND_DELAY between messages.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from ..bot.texts import t
from ..filters import match
from ..preferences import Preferences, in_quiet_hours, minutes
from ..storage import Database
from .formatter import format_compact_list, format_job, job_keyboard
from .telegram import TelegramClient

log = logging.getLogger(__name__)

SEND_DELAY = 1.1


class Notifier:
    def __init__(self, db: Database, tg: TelegramClient, owner_id: int, tz: str, *, translate_enabled: bool,
                 send_delay: float = SEND_DELAY):
        self.db = db
        self.tg = tg
        self.owner_id = owner_id
        self.tz = ZoneInfo(tz)
        self.translate_enabled = translate_enabled
        self.send_delay = send_delay
        self._lock = asyncio.Lock()

    def local_now(self) -> datetime:
        return datetime.now(self.tz)

    def digest_due(self, prefs: Preferences, now: datetime) -> bool:
        today = now.date().isoformat()
        if self.db.get_setting("last_digest_date") == today:
            return False
        return now.hour * 60 + now.minute >= minutes(prefs.digest_time)

    async def tick(self, prefs: Preferences) -> int:
        if prefs.paused:
            return 0
        now = self.local_now()
        quiet = in_quiet_hours(prefs, now.hour * 60 + now.minute)
        if prefs.mode == "instant":
            if quiet:
                return 0
            return await self.send_pending(prefs, digest=False)
        if self.digest_due(prefs, now):
            self.db.set_setting("last_digest_date", now.date().isoformat())
            return await self.send_pending(prefs, digest=True, silent=quiet)
        return 0

    async def send_pending(self, prefs: Preferences, *, digest: bool, silent: bool = False) -> int:
        async with self._lock:
            ids = self.db.pending()
            if not ids:
                return 0
            lang = prefs.ui_language
            jobs = []
            for job in (self.db.get_job(i) for i in ids):
                if job is None:
                    continue
                # Filters may have changed since queueing, or a duplicate listing added details
                # (e.g. the level). Check again right before sending.
                verdict = match(job, prefs)
                if verdict.ok:
                    jobs.append(job)
                else:
                    self.db.mark_skipped(job.id, f"at-send:{verdict.reason}")
            if not jobs:
                return 0
            full, overflow = jobs[: prefs.digest_limit], jobs[prefs.digest_limit:]
            if digest:
                await self.tg.send_message(self.owner_id, t(lang, "digest_header", count=len(jobs)), silent=silent)
            sent = 0
            for job in full:
                message = await self.tg.send_message(
                    self.owner_id,
                    format_job(job, lang, prefs.format),
                    silent=silent or digest,  # one notification per digest (its header), not per job
                    reply_markup=job_keyboard(job.id, lang, self.db.get_decision(job.id), self.translate_enabled),
                )
                self.db.mark_sent(job.id, message.get("message_id"))
                sent += 1
                await asyncio.sleep(self.send_delay)
            if overflow:
                await self.tg.send_message(
                    self.owner_id, t(lang, "overflow_header", count=len(overflow), limit=prefs.digest_limit),
                    silent=True,
                )
                for text, job_ids in format_compact_list(overflow):
                    message = await self.tg.send_message(self.owner_id, text, silent=True)
                    for job_id in job_ids:
                        self.db.mark_sent(job_id, message.get("message_id"))
                        sent += 1
                    await asyncio.sleep(self.send_delay)
            log.info("delivered", extra={"sent": sent, "digest": digest})
            return sent
