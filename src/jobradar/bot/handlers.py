"""Commands and button presses. Only the owner (TELEGRAM_OWNER_ID) in a private chat is answered."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from html import escape

from ..delivery.formatter import collapsed_card, collapsed_keyboard, format_job, job_keyboard
from ..delivery.notifier import Notifier
from ..delivery.telegram import TelegramClient, TelegramError, split_text
from ..filters import match
from ..normalize import normalize
from ..normalize.fields import canonical_city
from ..normalize.skills import count_skills
from ..pipeline import Pipeline, ingest, load_prefs, refilter_recent, save_prefs
from ..preferences import VALID_LEVELS, Preferences, minutes, parse_time
from ..sources import REGISTRY
from ..sources.base import SourceContext
from ..sources.simulator import simulated_jobs
from ..sprint import get_sprint, on_hold
from ..storage import Database
from ..translate import DEEPL_TARGET, TranslationError, Translator
from . import menu
from .texts import t

COLLAPSED_KEY = "collapsed_card"  # the shrunk card that the next decision deletes

log = logging.getLogger(__name__)

TRANSLATE_LANGS = sorted(DEEPL_TARGET)
VACANCY_LANGS = ["cs", "en", "unknown"]

# One-of settings with a button per value: field -> (values, re-filter queued jobs after a change).
CHOICES: dict[str, tuple[list[str], bool]] = {
    "remote": (["any", "only", "exclude"], True),
    "format": (["full", "short"], False),
    "mode": (["digest", "instant"], False),
    "ui": (["uk", "en"], False),
    "translate": (TRANSLATE_LANGS, False),
}
# Several-of settings with a ✅ button per value.
TOGGLES: dict[str, list[str]] = {"levels": VALID_LEVELS, "vacancy_languages": VACANCY_LANGS}
FIELD = {"ui": "ui_language", "translate": "translate_to"}


def _words(arg: str) -> list[str]:
    """'mlops, ml engineer; python' -> ['mlops', 'ml engineer', 'python']"""
    parts = [p.strip().lower() for chunk in arg.split(";") for p in chunk.split(",")]
    return [p for p in parts if p]


def _list(values: list[str], empty: str) -> str:
    return escape(", ".join(values)) if values else empty


class BotHandlers:
    def __init__(self, db: Database, tg: TelegramClient, owner_id: int, pipeline: Pipeline,
                 notifier: Notifier, translator: Translator):
        self.db = db
        self.tg = tg
        self.owner_id = owner_id
        self.pipeline = pipeline
        self.notifier = notifier
        self.translator = translator
        self._background: set[asyncio.Task] = set()

    # --- dispatch ------------------------------------------------------------------------------

    def _is_owner(self, user: dict | None, chat: dict | None) -> bool:
        return bool(user) and user.get("id") == self.owner_id and (chat or {}).get("type", "private") == "private"

    async def handle_update(self, update: dict) -> None:
        if "callback_query" in update:
            cq = update["callback_query"]
            if not self._is_owner(cq.get("from"), (cq.get("message") or {}).get("chat")):
                return  # strangers get no answer at all
            await self.on_callback(cq)
            return
        message = update.get("message") or {}
        if not self._is_owner(message.get("from"), message.get("chat")):
            return
        text = (message.get("text") or "").strip()
        if not text.startswith("/"):
            prefs = load_prefs(self.db)
            action = menu.action_for(text)
            if action is None:
                await self.reply(t(prefs.ui_language, "unknown_command"),
                                 reply_markup=menu.keyboard(menu.MAIN, prefs.ui_language))
                return
            await self.on_menu(action, prefs)
            return
        command, _, arg = text.partition(" ")
        command = command[1:].split("@", 1)[0].lower()
        await self.on_command(command, arg.strip())

    async def reply(self, text: str, **kwargs) -> dict:
        return await self.tg.send_message(self.owner_id, text, **kwargs)

    async def on_command(self, command: str, arg: str) -> None:
        prefs = load_prefs(self.db)
        lang = prefs.ui_language
        handler = getattr(self, f"cmd_{command}", None)
        if handler is None:
            await self.reply(t(lang, "unknown_command"))
            return
        await handler(prefs, arg)

    def _save(self, prefs: Preferences, *, refilter: bool = False) -> int:
        save_prefs(self.db, prefs)
        return refilter_recent(self.db, prefs) if refilter else 0

    # --- general -------------------------------------------------------------------------------

    async def cmd_start(self, prefs: Preferences, arg: str) -> None:
        if self.db.get_setting("preferences") is None:
            save_prefs(self.db, prefs)  # store the starting profile on first contact
        await self.reply(t(prefs.ui_language, "start", times=", ".join(prefs.digest_times)),
                         reply_markup=menu.keyboard(menu.MAIN, prefs.ui_language))

    async def cmd_menu(self, prefs: Preferences, arg: str) -> None:
        await self.on_menu(f"menu:{menu.MAIN}", prefs)

    async def on_menu(self, action: str, prefs: Preferences) -> None:
        """A bottom-menu button: open a section or run the action behind the button."""
        lang = prefs.ui_language
        if action.startswith("menu:"):
            name = action.partition(":")[2]
            await self.reply(t(lang, f"menu_{name}"), reply_markup=menu.keyboard(name, lang))
        elif action == "new":
            if not await self.notifier.announce(prefs):
                await self.reply(t(lang, "no_new"))
        elif action == "schedule":
            await self.reply(t(lang, "schedule", times=", ".join(prefs.digest_times),
                               mode=t(lang, f"mode_{prefs.mode}"), quiet=self._quiet_text(prefs)))
        elif action == "reset_ask":
            await self.reply(t(lang, "reset_ask"), reply_markup={"inline_keyboard": [[
                {"text": t(lang, "btn_reset_yes"), "callback_data": "reset:yes"},
                {"text": t(lang, "btn_cancel"), "callback_data": "reset:no"},
            ]]})
        else:
            await self.on_command(action, "")

    def _quiet_text(self, prefs: Preferences) -> str:
        return f"{prefs.quiet_start}–{prefs.quiet_end}" if prefs.quiet_enabled else t(prefs.ui_language, "off")

    # --- choice screens (buttons inside the message) -------------------------------------------

    def _choice_screen(self, prefs: Preferences, name: str) -> tuple[str, dict]:
        lang = prefs.ui_language
        field = FIELD.get(name, name)
        current = getattr(prefs, field)
        values, _ = CHOICES[name]
        rows, row = [], []
        for value in values:
            mark = "✅ " if value == current else ""
            row.append({"text": mark + self._value_label(lang, name, value), "callback_data": f"set:{name}:{value}"})
            if len(row) == 3:
                rows.append(row)
                row = []
        if row:
            rows.append(row)
        return t(lang, f"choose_{name}"), {"inline_keyboard": rows}

    def _toggle_screen(self, prefs: Preferences, field: str) -> tuple[str, dict]:
        lang = prefs.ui_language
        chosen = getattr(prefs, field)
        rows = [[{"text": ("✅ " if value in chosen else "▫️ ") + self._value_label(lang, field, value),
                  "callback_data": f"tg:{field}:{value}"}] for value in TOGGLES[field]]
        return t(lang, f"choose_{field}"), {"inline_keyboard": rows}

    def _value_label(self, lang: str, name: str, value: str) -> str:
        if name in ("remote", "format", "mode"):
            return t(lang, f"{name}_{value}")
        if name == "ui":
            return {"uk": "Українська", "en": "English"}[value]
        if name in ("levels", "vacancy_languages"):
            return t(lang, f"v_{name}_{value}")
        return value

    async def _apply_choice(self, prefs: Preferences, name: str, value: str) -> bool:
        values, refilter = CHOICES[name]
        if value not in values:
            return False
        setattr(prefs, FIELD.get(name, name), value)
        self._save(prefs, refilter=refilter)
        return True

    async def cmd_help(self, prefs: Preferences, arg: str) -> None:
        await self.reply(t(prefs.ui_language, "help"))

    async def cmd_settings(self, prefs: Preferences, arg: str) -> None:
        lang = prefs.ui_language
        quiet = f"{prefs.quiet_start}–{prefs.quiet_end}" if prefs.quiet_enabled else t(lang, "off")
        await self.reply(t(
            lang, "settings",
            include=_list(prefs.include, t(lang, "none")),
            roles=_list(prefs.roles, t(lang, "any")),
            stack=_list(prefs.stack, t(lang, "none")),
            stack_min=prefs.stack_min,
            exclude=_list(prefs.exclude, t(lang, "none")),
            desc=t(lang, "on" if prefs.search_description else "off"),
            levels=_list(prefs.levels, t(lang, "any")),
            cities=_list(prefs.cities, t(lang, "any_city")),
            remote=t(lang, f"remote_{prefs.remote}"),
            vlang=_list(prefs.vacancy_languages, t(lang, "any")),
            mode=t(lang, f"mode_{prefs.mode}"),
            digest=", ".join(prefs.digest_times),
            quiet=quiet,
            format=t(lang, f"format_{prefs.format}"),
            translate=prefs.translate_to,
            provider=self.translator.provider_name,
            ui=prefs.ui_language,
            paused=t(lang, "paused_line") if prefs.paused else "",
        ).strip())

    async def cmd_reset(self, prefs: Preferences, arg: str) -> None:
        fresh = Preferences(ui_language=prefs.ui_language)
        self._save(fresh, refilter=True)
        await self.reply(t(fresh.ui_language, "reset"))

    # --- keywords ------------------------------------------------------------------------------

    async def cmd_keywords(self, prefs: Preferences, arg: str) -> None:
        lang = prefs.ui_language
        await self.reply(t(lang, "keywords", include=_list(prefs.include, t(lang, "none")),
                           roles=_list(prefs.roles, t(lang, "any")),
                           stack=_list(prefs.stack, t(lang, "none")), stack_min=prefs.stack_min,
                           exclude=_list(prefs.exclude, t(lang, "none"))))

    async def cmd_include(self, prefs: Preferences, arg: str) -> None:
        await self._add_words(prefs, arg, "include", "/include mlops, ml engineer")

    async def cmd_exclude(self, prefs: Preferences, arg: str) -> None:
        await self._add_words(prefs, arg, "exclude", "/exclude senior, sales")

    async def cmd_roles(self, prefs: Preferences, arg: str) -> None:
        await self._add_words(prefs, arg, "roles", "/roles engineer, vývojář")

    async def cmd_stack(self, prefs: Preferences, arg: str) -> None:
        if arg.strip().isdigit():  # "/stack 3": how many stack words a vacancy needs
            prefs.stack_min = max(1, int(arg.strip()))
            self._save(prefs, refilter=True)
            await self.reply(t(prefs.ui_language, "saved"))
            return
        await self._add_words(prefs, arg, "stack", "/stack langchain, mlflow")

    async def _add_words(self, prefs: Preferences, arg: str, target: str, usage: str) -> None:
        lang = prefs.ui_language
        words = _words(arg)
        if not words:
            await self.reply(t(lang, "usage", usage=usage))
            return
        current: list[str] = getattr(prefs, target)
        added = [w for w in words if w not in current]
        current.extend(added)
        if target in ("include", "exclude"):
            other: list[str] = prefs.exclude if target == "include" else prefs.include
            other[:] = [w for w in other if w not in words]  # a word can't be in both lists
        self._save(prefs, refilter=target != "exclude")
        await self.reply(t(lang, "added", words=escape(", ".join(added) or ", ".join(words))))

    async def cmd_remove(self, prefs: Preferences, arg: str) -> None:
        lang = prefs.ui_language
        words = _words(arg)
        if not words:
            await self.reply(t(lang, "usage", usage="/remove python"))
            return
        lists = ("include", "exclude", "roles", "stack")
        removed = [w for w in words if any(w in getattr(prefs, name) for name in lists)]
        for name in lists:
            setattr(prefs, name, [w for w in getattr(prefs, name) if w not in words])
        self._save(prefs, refilter=True)
        missing = [w for w in words if w not in removed]
        text = t(lang, "removed", words=escape(", ".join(removed))) if removed else ""
        if missing:
            text += ("\n" if text else "") + t(lang, "not_found", words=escape(", ".join(missing)))
        await self.reply(text)

    async def cmd_description(self, prefs: Preferences, arg: str) -> None:
        value = arg.lower()
        if value not in ("on", "off"):
            await self.reply(t(prefs.ui_language, "usage", usage="/description on|off"))
            return
        prefs.search_description = value == "on"
        self._save(prefs, refilter=True)
        await self.reply(t(prefs.ui_language, "saved"))

    # --- filters -------------------------------------------------------------------------------

    async def cmd_levels(self, prefs: Preferences, arg: str) -> None:
        lang = prefs.ui_language
        values = [v for v in arg.replace(",", " ").lower().split() if v]
        if not values:
            text, keyboard = self._toggle_screen(prefs, "levels")
            await self.reply(text, reply_markup=keyboard)
            return
        bad = [v for v in values if v not in VALID_LEVELS]
        if bad:
            await self.reply(t(lang, "bad_levels", bad=escape(" ".join(bad))))
            return
        prefs.levels = list(dict.fromkeys(values))
        self._save(prefs, refilter=True)
        await self.reply(t(lang, "saved"))

    async def cmd_cities(self, prefs: Preferences, arg: str) -> None:
        lang = prefs.ui_language
        if not arg:
            await self.reply(t(lang, "cities_now", cities=escape(", ".join(prefs.cities)) or t(lang, "any_city")),
                             reply_markup={"inline_keyboard": [[
                                 {"text": t(lang, "btn_only_prague"), "callback_data": "set:cities:Praha"},
                                 {"text": t(lang, "btn_any_city"), "callback_data": "set:cities:all"},
                             ]]})
            return
        prefs.cities = [] if arg.strip().lower() in ("all", "any", "всі", "будь-яке") else [
            canonical_city(c) for c in arg.split(",") if c.strip()
        ]
        self._save(prefs, refilter=True)
        await self.reply(t(lang, "saved"))

    async def cmd_remote(self, prefs: Preferences, arg: str) -> None:
        await self._choice_command(prefs, "remote", arg)

    async def cmd_vlang(self, prefs: Preferences, arg: str) -> None:
        lang = prefs.ui_language
        values = [v for v in arg.replace(",", " ").lower().split() if v]
        if not values:
            text, keyboard = self._toggle_screen(prefs, "vacancy_languages")
            await self.reply(text, reply_markup=keyboard)
            return
        bad = [v for v in values if v not in VACANCY_LANGS]
        if bad:
            await self.reply(t(lang, "bad_lang", bad=escape(" ".join(bad) or "—"), allowed=" ".join(VACANCY_LANGS)))
            return
        prefs.vacancy_languages = list(dict.fromkeys(values))
        self._save(prefs, refilter=True)
        await self.reply(t(lang, "saved"))

    # --- delivery ------------------------------------------------------------------------------

    async def cmd_mode(self, prefs: Preferences, arg: str) -> None:
        await self._choice_command(prefs, "mode", arg)

    async def cmd_digest(self, prefs: Preferences, arg: str) -> None:
        values = [parse_time(x) for x in arg.replace(";", ",").replace(" ", ",").split(",") if x.strip()]
        if not values or None in values:
            await self.reply(t(prefs.ui_language, "bad_time"))
            return
        prefs.digest_times = sorted(set(values), key=minutes)
        if prefs.mode != "digest":
            prefs.mode = "digest"
        self._save(prefs)
        await self.reply(t(prefs.ui_language, "saved"))

    async def cmd_quiet(self, prefs: Preferences, arg: str) -> None:
        lang = prefs.ui_language
        if arg.lower() in ("off", "no", "вимк"):
            prefs.quiet_start = prefs.quiet_end = ""
        else:
            start, _, end = arg.replace("–", "-").partition("-")
            start_t, end_t = parse_time(start), parse_time(end)
            if not start_t or not end_t:
                await self.reply(t(lang, "bad_quiet"))
                return
            prefs.quiet_start, prefs.quiet_end = start_t, end_t
        self._save(prefs)
        await self.reply(t(lang, "saved"))

    async def cmd_format(self, prefs: Preferences, arg: str) -> None:
        await self._choice_command(prefs, "format", arg)

    async def cmd_translate(self, prefs: Preferences, arg: str) -> None:
        if arg and arg.lower() not in TRANSLATE_LANGS:
            await self.reply(t(prefs.ui_language, "bad_lang", bad=escape(arg), allowed=" ".join(TRANSLATE_LANGS)))
            return
        await self._choice_command(prefs, "translate", arg)

    async def cmd_ui(self, prefs: Preferences, arg: str) -> None:
        await self._choice_command(prefs, "ui", arg)

    async def _choice_command(self, prefs: Preferences, name: str, arg: str) -> None:
        """`/remote only` sets the value; `/remote` alone shows a button per value."""
        if arg and await self._apply_choice(prefs, name, arg.lower()):
            lang = prefs.ui_language
            keyboard = menu.keyboard(menu.MAIN, lang) if name == "ui" else None
            await self.reply(t(lang, "saved"), reply_markup=keyboard)
            return
        text, keyboard = self._choice_screen(prefs, name)
        await self.reply(text, reply_markup=keyboard)

    async def cmd_pause(self, prefs: Preferences, arg: str) -> None:
        prefs.paused = True
        self._save(prefs)
        await self.reply(t(prefs.ui_language, "paused"))

    async def cmd_resume(self, prefs: Preferences, arg: str) -> None:
        prefs.paused = False
        self._save(prefs)
        await self.reply(t(prefs.ui_language, "resumed"))

    # --- actions -------------------------------------------------------------------------------

    async def cmd_stats(self, prefs: Preferences, arg: str) -> None:
        """How many vacancies each site brought: /stats (30 days), /stats 7, /stats all."""
        lang = prefs.ui_language
        if arg and arg != "all" and not (arg.isdigit() and 0 < int(arg) <= 3650):
            await self.reply(t(lang, "stats_usage"))
            return
        days = None if arg == "all" else int(arg or 30)
        since = (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds") if days else ""
        rows = self.db.source_stats(since)
        period = t(lang, "stats_days", days=days) if days else t(lang, "stats_all")
        if not rows:
            await self.reply(t(lang, "stats_empty", period=period))
            return
        fields = ("collected", "sent", "pending", "above_level", "interested", "not_interested")
        lines = [t(lang, "stats_head", period=period)]
        for row in rows:
            title = REGISTRY[row["source"]].title if row["source"] in REGISTRY else row["source"]
            lines.append(t(lang, "stats_line", title=escape(title), **{f: row[f] or 0 for f in fields}))
        lines.append(t(lang, "stats_line", title=t(lang, "stats_total"),
                       **{f: sum(row[f] or 0 for row in rows) for f in fields}))
        await self.reply("\n\n".join(lines))

    async def cmd_skills(self, prefs: Preferences, arg: str) -> None:
        """How often each skill is named: in the vacancies marked "interested" and in all that passed the filter."""
        lang = prefs.ui_language
        top = int(arg) if arg.isdigit() and int(arg) > 0 else 30
        liked, liked_n, liked_short = count_skills(self.db.skill_texts(liked=True))
        found, found_n, found_short = count_skills(self.db.skill_texts(liked=False))
        if not found_n and not liked_n:
            await self.reply(t(lang, "skills_empty"))
            return
        order = sorted(set(liked) | set(found), key=lambda s: (-liked[s], -found[s], s))[:top]
        lines = [t(lang, "skills_head", liked=liked_n, found=found_n)]
        for number, name in enumerate(order, 1):
            lines.append(t(lang, "skills_line", n=number, name=escape(name), liked=liked[name], found=found[name],
                           share=round(100 * liked[name] / liked_n) if liked_n else 0))
        if liked_short or found_short:
            lines.append(t(lang, "skills_short", liked=liked_short, found=found_short))
        for part in split_text("\n".join(lines)):
            await self.reply(part)

    async def cmd_status(self, prefs: Preferences, arg: str) -> None:
        lang = prefs.ui_language
        counts = self.db.delivery_counts()
        lines = [t(lang, "status_head", jobs=self.db.count_jobs(), sent=counts.get("sent", 0),
                   pending=counts.get("pending", 0), skipped=counts.get("skipped", 0),
                   provider=self.translator.provider_name)]
        if sprint := get_sprint(self.db):
            words = ", ".join(sprint["include"] + [f"-{w}" for w in sprint["exclude"]])
            key = "sprint_active" if sprint["active"] else "sprint_hold"
            lines.insert(0, t(lang, key, name=escape(sprint["name"]), words=f" ({escape(words)})" if words else ""))
        runs = self.db.source_runs()
        for source in self.pipeline.sources:
            reason = self.pipeline.unavailable_reason(source)
            if reason:
                lines.append(t(lang, "status_disabled", title=escape(source.title), reason=escape(reason)))
                continue
            run = runs.get(source.name)
            if not run or not run["last_run"]:
                lines.append(f"⚪️ {escape(source.title)}: {t(lang, 'status_never')}")
                continue
            ok = not run["last_error"]
            when = datetime.fromisoformat(run["last_run"]).astimezone(self.notifier.tz).strftime("%d.%m %H:%M")
            error = f"\n   ⚠️ {escape(run['last_error'][:150])}" if run["last_error"] else ""
            lines.append(t(lang, "status_line", icon="🟢" if ok else "🔴", title=escape(source.title), when=when,
                           fetched=run["fetched"], new=run["new_jobs"], error=error))
        disabled = sorted(set(REGISTRY) - {s.name for s in self.pipeline.sources} - {"simulator"})
        if disabled:
            lines.append("⚪️ " + escape(", ".join(disabled)) + " — вимкнено в config/sources.toml"
                         if lang == "uk" else "⚪️ " + escape(", ".join(disabled)) + " — disabled in config/sources.toml")
        await self.reply("\n".join(lines))

    async def cmd_now(self, prefs: Preferences, arg: str) -> None:
        lang = prefs.ui_language
        await self.reply(t(lang, "checking"))

        async def run() -> None:
            result = await self.pipeline.run_due(force=True)
            await self.reply(t(lang, "checked", new=result.new, matched=result.matched))
            current = load_prefs(self.db)
            if not current.paused and not on_hold(self.db):
                if current.mode == "instant":
                    await self.notifier.deliver(current)
                else:
                    await self.notifier.announce(current)

        self._spawn(run())

    async def cmd_send(self, prefs: Preferences, arg: str) -> None:
        if not await self.notifier.announce(prefs):
            await self.reply(t(prefs.ui_language, "no_new"))

    async def cmd_liked(self, prefs: Preferences, arg: str) -> None:
        lang = prefs.ui_language
        ids = self.db.decisions("interested", limit=20)
        if not ids:
            await self.reply(t(lang, "liked_empty"))
            return
        jobs = [j for j in (self.db.get_job(i) for i in ids) if j]
        text = t(lang, "liked_list", count=len(jobs)) + "\n" + "\n".join(
            "• " + format_job(j, lang, "short") for j in jobs
        )
        await self.reply(text)

    async def cmd_test(self, prefs: Preferences, arg: str) -> None:
        """Run the simulated vacancies through the real pipeline in a throwaway database."""
        lang = prefs.ui_language
        scratch = Database(":memory:")
        try:
            raws = simulated_jobs()
            result = ingest(scratch, raws, prefs)
            await self.reply(t(lang, "test_intro", total=result.fetched, dups=result.duplicates,
                               matched=result.matched))
            for job_id in scratch.pending():
                job = scratch.get_job(job_id)
                # No buttons: these jobs live only in the throwaway database.
                await self.reply(format_job(job, lang, prefs.format))
                await asyncio.sleep(0.5)
            skipped = []
            for raw in raws:
                job = normalize(raw)
                verdict = match(job, prefs)
                if not verdict.ok:
                    skipped.append(f"{job.title} ({verdict.reason})")
            if skipped:
                await self.reply(t(lang, "test_skipped", items=escape("; ".join(dict.fromkeys(skipped)))))
        finally:
            scratch.close()

    # --- buttons -------------------------------------------------------------------------------

    async def on_callback(self, cq: dict) -> None:
        prefs = load_prefs(self.db)
        lang = prefs.ui_language
        data = cq.get("data") or ""
        action, _, raw_id = data.partition(":")
        message = cq.get("message") or {}
        message_id = message.get("message_id")
        if action == "show":  # "show 10" / "show all" under an announcement
            await self.tg.answer_callback(cq["id"], t(lang, "sending"))
            limit = int(raw_id) if raw_id.isdigit() else None
            self._spawn(self._show(prefs, limit))
            return
        if action == "set":
            name, _, value = raw_id.partition(":")
            if name == "cities":
                prefs.cities = [] if value == "all" else [canonical_city(value)]
                self._save(prefs, refilter=True)
                await self.tg.answer_callback(cq["id"], t(lang, "saved"))
                if message_id:
                    await self.tg.edit_message(self.owner_id, message_id, t(
                        lang, "cities_now", cities=escape(", ".join(prefs.cities)) or t(lang, "any_city")))
                return
            if name in CHOICES and await self._apply_choice(prefs, name, value):
                await self.tg.answer_callback(cq["id"], t(prefs.ui_language, "saved"))
                if message_id:
                    text, keyboard = self._choice_screen(prefs, name)
                    await self.tg.edit_message(self.owner_id, message_id, text, keyboard)
                if name == "ui":  # the bottom menu speaks the new language too
                    await self.reply(t(prefs.ui_language, f"menu_{menu.MAIN}"),
                                     reply_markup=menu.keyboard(menu.MAIN, prefs.ui_language))
                return
        if action == "tg":
            field, _, value = raw_id.partition(":")
            if field in TOGGLES and value in TOGGLES[field]:
                chosen: list[str] = getattr(prefs, field)
                if value in chosen and len(chosen) > 1:  # at least one stays on
                    chosen.remove(value)
                elif value not in chosen:
                    chosen.append(value)
                self._save(prefs, refilter=True)
                await self.tg.answer_callback(cq["id"])
                if message_id:
                    text, keyboard = self._toggle_screen(prefs, field)
                    await self.tg.edit_message(self.owner_id, message_id, text, keyboard)
                return
        if action == "reset":
            await self.tg.answer_callback(cq["id"])
            if message_id:
                await self.tg.delete_message(self.owner_id, message_id)
            if raw_id == "yes":
                await self.cmd_reset(prefs, "")
            return
        if not raw_id.isdigit():
            await self.tg.answer_callback(cq["id"])
            return
        job_id = int(raw_id)
        if action in ("like", "dislike"):
            await self._decide(cq, prefs, job_id, "interested" if action == "like" else "not_interested")
            return
        if action == "undo":
            await self._undo(cq, prefs, job_id)
            return
        if action == "tr":
            await self.tg.answer_callback(cq["id"], t(lang, "translating"))
            self._spawn(self.translate(job_id, prefs, message.get("message_id")))
            return
        await self.tg.answer_callback(cq["id"])

    # A decided card first shrinks to one line with buttons to change or undo the decision;
    # the next decision on another card deletes it, so the chat holds only unchecked vacancies.
    # Telegram allows deleting for 48 hours: an older shrunk card simply stays.

    async def _decide(self, cq: dict, prefs: Preferences, job_id: int, decision: str) -> None:
        lang = prefs.ui_language
        self.db.set_decision(job_id, decision)
        message_id = (cq.get("message") or {}).get("message_id")
        collapsed = self.db.get_setting(COLLAPSED_KEY)
        if collapsed and collapsed.get("message_id") != message_id:
            await self.tg.delete_message(self.owner_id, collapsed["message_id"])
            self.db.set_setting(COLLAPSED_KEY, None)
        job = self.db.get_job(job_id)
        if message_id and job is not None:
            await self.tg.edit_message(self.owner_id, message_id, collapsed_card(job, lang, decision),
                                       collapsed_keyboard(job_id, lang, decision))
            self.db.set_setting(COLLAPSED_KEY, {"message_id": message_id, "job_id": job_id})
        await self.tg.answer_callback(cq["id"], t(lang, "liked_saved" if decision == "interested" else "disliked_saved"))

    async def _undo(self, cq: dict, prefs: Preferences, job_id: int) -> None:
        lang = prefs.ui_language
        self.db.clear_decision(job_id)
        message_id = (cq.get("message") or {}).get("message_id")
        collapsed = self.db.get_setting(COLLAPSED_KEY)
        if collapsed and collapsed.get("message_id") == message_id:
            self.db.set_setting(COLLAPSED_KEY, None)
        job = self.db.get_job(job_id)
        if message_id and job is not None:
            await self.tg.edit_message(self.owner_id, message_id, format_job(job, lang, prefs.format),
                                       job_keyboard(job_id, lang, None, self.translator.enabled))
        await self.tg.answer_callback(cq["id"], t(lang, "decision_undone"))

    async def _show(self, prefs: Preferences, limit: int | None) -> None:
        if not await self.notifier.deliver(prefs, limit):
            await self.reply(t(prefs.ui_language, "no_new"))

    async def translate(self, job_id: int, prefs: Preferences, reply_to: int | None) -> None:
        lang = prefs.ui_language
        job = self.db.get_job(job_id)
        if job is None:
            await self.reply(t(lang, "job_missing"), reply_to=reply_to)
            return
        text = job.description
        if len(text) < 200:
            source = self.pipeline.source_by_name(job.source)
            if source is not None:
                try:
                    fetched = await source.fetch_description(SourceContext(http=self.pipeline.http), job.url)
                except Exception as exc:  # the page may be gone; translate what we have
                    log.warning("description fetch failed", extra={"job_id": job_id, "error": str(exc)})
                    fetched = ""
                if fetched:
                    text = fetched
                    self.db.set_description(job_id, fetched)
        if not text.strip():
            await self.reply(t(lang, "no_description"), reply_to=reply_to)
            return
        source_text = f"{job.title}\n\n{text}"
        try:
            result = await self.translator.translate_job(job_id, source_text, prefs.translate_to)
        except TranslationError as exc:
            await self.reply(f"⚠️ {escape(str(exc))}", reply_to=reply_to)
            return
        parts = split_text(result.text)
        for index, part in enumerate(parts):
            head = t(lang, "translation_head", provider=result.provider) + "\n\n" if index == 0 else ""
            await self.reply(head + escape(part), reply_to=reply_to, silent=True)

    # --- helpers -------------------------------------------------------------------------------

    def _spawn(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._background.add(task)

        def done(tk: asyncio.Task) -> None:
            self._background.discard(tk)
            if not tk.cancelled() and tk.exception():
                exc = tk.exception()
                if isinstance(exc, TelegramError):
                    log.warning("telegram error in background task", extra={"error": str(exc)})
                else:
                    log.error("background task failed", exc_info=exc)

        task.add_done_callback(done)
