"""Wires everything together and runs two loops: Telegram long polling and the scheduler."""

from __future__ import annotations

import asyncio
import logging
import signal
from datetime import UTC, datetime

import httpx

from .bot.handlers import BotHandlers
from .bot.texts import COMMANDS
from .config import Config, load_sources_config
from .delivery.notifier import Notifier
from .delivery.telegram import TelegramClient, TelegramError
from .http import PoliteClient, make_http_client
from .pipeline import Pipeline, load_prefs
from .sources import build_sources
from .sources.simulator import SimulatorSource
from .storage import Database
from .translate import build_translator

log = logging.getLogger(__name__)

TICK_SECONDS = 60


def build_pipeline(cfg: Config, db: Database, http: httpx.AsyncClient) -> Pipeline:
    sources_cfg = load_sources_config(cfg.sources_file)
    defaults = sources_cfg.get("http", {})
    polite = PoliteClient(http, cfg.user_agent, min_interval=float(defaults.get("min_interval", 3)))
    sources = build_sources(sources_cfg)
    if cfg.simulate:
        sources = [SimulatorSource({"interval_min": 60})]
    return Pipeline(db, polite, sources, {"jooble": cfg.jooble_api_key})


class App:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.db = Database(cfg.db_path)
        self.http = make_http_client(cfg.proxy_url, cfg.proxy_hosts)
        self.tg = TelegramClient(cfg.telegram_token, self.http)
        self.pipeline = build_pipeline(cfg, self.db, self.http)
        self.translator = build_translator(cfg, self.db, self.http)
        self.notifier = Notifier(self.db, self.tg, cfg.owner_id, cfg.timezone,
                                 translate_enabled=self.translator.enabled)
        self.handlers = BotHandlers(self.db, self.tg, cfg.owner_id, self.pipeline, self.notifier, self.translator)
        self._stop = asyncio.Event()

    async def poll_loop(self) -> None:
        offset = self.db.get_setting("telegram_offset")
        while not self._stop.is_set():
            try:
                updates = await self.tg.get_updates(offset, timeout=50)
            except TelegramError as exc:
                log.warning("getUpdates failed", extra={"error": str(exc)})
                await asyncio.sleep(10)
                continue
            for update in updates:
                offset = update["update_id"] + 1
                self.db.set_setting("telegram_offset", offset)
                try:
                    await self.handlers.handle_update(update)
                except TelegramError as exc:
                    log.warning("reply failed", extra={"error": str(exc)})
                except Exception:
                    log.exception("update handling failed")

    async def scheduler_loop(self) -> None:
        while not self._stop.is_set():
            self.db.set_setting("heartbeat", datetime.now(UTC).isoformat(timespec="seconds"))
            try:
                await self.pipeline.run_due()
                await self.notifier.tick(load_prefs(self.db))
            except TelegramError as exc:
                log.warning("delivery failed, will retry", extra={"error": str(exc)})
            except Exception:
                log.exception("scheduler tick failed")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=TICK_SECONDS)
            except TimeoutError:
                pass

    async def run(self) -> None:
        me = await self.tg.get_me()
        log.info("bot started", extra={"username": me.get("username"), "sources": [s.name for s in self.pipeline.sources],
                                       "translator": self.translator.provider_name, "simulate": self.cfg.simulate})
        for lang in ("uk", "en"):
            await self.tg.set_my_commands(COMMANDS[lang], language_code="" if lang == "uk" else lang)
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, self._stop.set)
        tasks = [asyncio.create_task(self.poll_loop()), asyncio.create_task(self.scheduler_loop())]
        await self._stop.wait()
        log.info("stopping")
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.http.aclose()
        self.db.close()
