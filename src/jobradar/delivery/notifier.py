"""When and how queued vacancies reach the chat: announcements with buttons or instant, quiet hours, no repeats.

- digest (default): at each of `digest_times` (local time) the bot posts one message "N new vacancies"
  with the buttons "show 10" and "show all"; the cards arrive only when the owner presses one.
  The previous announcement is deleted, so the chat keeps a single up-to-date count.
  A time that falls inside quiet hours is skipped.
- instant: every tick sends what is queued as cards, except in quiet hours (held until they end).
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
from ..models import Job
from ..preferences import Preferences, in_quiet_hours, minutes
from ..sprint import on_hold, with_sprint
from ..storage import Database
from .formatter import format_job, job_keyboard
from .telegram import TelegramClient

log = logging.getLogger(__name__)

SEND_DELAY = 1.1
ANNOUNCE_KEY = "announce_message_id"
SLOT_KEY = "last_digest_slot"


def announce_keyboard(lang: str, count: int, page_size: int) -> dict:
    row = []
    if count > page_size:
        row.append({"text": t(lang, "btn_show_page", n=page_size), "callback_data": f"show:{page_size}"})
    row.append({"text": t(lang, "btn_show_all", n=count), "callback_data": "show:all"})
    return {"inline_keyboard": [row]}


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

    def due_slot(self, prefs: Preferences, now: datetime) -> str | None:
        """The latest of today's digest times that has passed and was not announced yet."""
        now_min = now.hour * 60 + now.minute
        passed = sorted(x for x in prefs.digest_times if minutes(x) <= now_min)
        if not passed:
            return None
        slot = f"{now.date().isoformat()} {passed[-1]}"
        return None if self.db.get_setting(SLOT_KEY) == slot else slot

    async def tick(self, prefs: Preferences) -> int:
        if prefs.paused or on_hold(self.db):
            return 0
        now = self.local_now()
        quiet = in_quiet_hours(prefs, now.hour * 60 + now.minute)
        if prefs.mode == "instant":
            return 0 if quiet else await self.deliver(prefs)
        slot = self.due_slot(prefs, now)
        if slot is None:
            return 0
        self.db.set_setting(SLOT_KEY, slot)
        if quiet:
            return 0
        return await self.announce(prefs)

    def pending_jobs(self, prefs: Preferences) -> list[Job]:
        """Queued jobs that still pass the filters. Filters may have changed since queueing, or a
        duplicate listing added details (e.g. the level): check again right before sending."""
        prefs = with_sprint(self.db, prefs)
        jobs = []
        for job in (self.db.get_job(i) for i in self.db.pending()):
            if job is None:
                continue
            verdict = match(job, prefs)
            if verdict.ok:
                jobs.append(job)
            else:
                self.db.mark_skipped(job.id, f"at-send:{verdict.reason}")
        return jobs

    async def _drop_announcement(self) -> None:
        old = self.db.get_setting(ANNOUNCE_KEY)
        if old:
            self.db.set_setting(ANNOUNCE_KEY, None)
            await self.tg.delete_message(self.owner_id, int(old))

    async def announce(self, prefs: Preferences, *, silent: bool = False) -> int:
        """Post "N new vacancies" with the show buttons. Returns N (0: nothing posted)."""
        async with self._lock:
            count = len(self.pending_jobs(prefs))
            await self._drop_announcement()
            if not count:
                return 0
            lang = prefs.ui_language
            message = await self.tg.send_message(
                self.owner_id, t(lang, "announce", count=count), silent=silent,
                reply_markup=announce_keyboard(lang, count, prefs.page_size),
            )
            self.db.set_setting(ANNOUNCE_KEY, message.get("message_id"))
            log.info("announced", extra={"pending": count})
            return count

    async def deliver(self, prefs: Preferences, limit: int | None = None) -> int:
        """Send up to `limit` queued jobs (all when None) as cards, oldest first. In digest mode the
        rest, if any, gets a fresh announcement. Returns how many cards were sent."""
        async with self._lock:
            jobs = self.pending_jobs(prefs)
            if not jobs:
                return 0
            await self._drop_announcement()
            batch = jobs if limit is None else jobs[:limit]
            lang = prefs.ui_language
            sent = 0
            for job in batch:
                message = await self.tg.send_message(
                    self.owner_id,
                    format_job(job, lang, prefs.format),
                    silent=sent > 0,  # one notification per batch, not per card
                    reply_markup=job_keyboard(job.id, lang, self.db.get_decision(job.id), self.translate_enabled),
                )
                self.db.mark_sent(job.id, message.get("message_id"))
                sent += 1
                await asyncio.sleep(self.send_delay)
            log.info("delivered", extra={"sent": sent})
            rest = len(jobs) - sent
        if rest and prefs.mode != "instant":
            await self.announce(prefs, silent=True)
        return sent
