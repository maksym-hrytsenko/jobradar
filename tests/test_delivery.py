import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

from conftest import OWNER

from jobradar.delivery.formatter import format_job, format_salary, job_keyboard
from jobradar.delivery.notifier import Notifier
from jobradar.delivery.telegram import split_text
from jobradar.models import RawJob, Salary
from jobradar.normalize import normalize
from jobradar.pipeline import ingest
from jobradar.preferences import Preferences
from jobradar.sources.simulator import simulated_jobs

TZ = "Europe/Prague"


class FixedNotifier(Notifier):
    def __init__(self, *args, now: datetime, **kw):
        super().__init__(*args, **kw)
        self._now = now

    def local_now(self):
        return self._now


def at(hh, mm=0):
    return datetime(2026, 12, 3, hh, mm, tzinfo=ZoneInfo(TZ))


def notifier(db, tg, now):
    return FixedNotifier(db, tg, OWNER, TZ, translate_enabled=True, send_delay=0, now=now)


def run(coro):
    return asyncio.run(coro)


def test_full_format_contains_all_fields():
    job = normalize(RawJob(source="startupjobs", source_id="1", url="https://e/1?a=1&b=2", title="Junior ML <Engineer>",
                           company="Firma", location="Praha", salary=Salary(50000, 70000),
                           description="Python, PyTorch. Hybridní práce. Hledáme kolegu do týmu."))
    text = format_job(job, "uk", "full")
    assert '<a href="https://e/1?a=1&amp;b=2">Junior ML &lt;Engineer&gt;</a>' in text
    assert "🏢 Firma" in text
    assert "📍 Praha · гібрид" in text
    assert "junior" in text
    assert "50 000–70 000 Kč/міс" in text
    assert "Python" in text and "PyTorch" in text
    assert "StartupJobs" in text


def test_short_format():
    job = normalize(RawJob(source="mpsv", source_id="1", url="https://e/1", title="Data Engineer", company="X"))
    assert format_job(job, "uk", "short") == '<b><a href="https://e/1">Data Engineer</a></b> — X'


def test_salary_format():
    assert format_salary(Salary(None, 120000), "uk") == "до 120 000 Kč/міс"
    assert format_salary(Salary(250, 300, "CZK", "hour"), "en") == "250–300 Kč/h"
    assert format_salary(Salary(55000, None), "uk") == "від 55 000 Kč/міс"


def test_keyboard_has_translate_and_feedback():
    kb = job_keyboard(7, "uk")
    data = [b["callback_data"] for row in kb["inline_keyboard"] for b in row]
    assert data == ["tr:7", "like:7", "dislike:7"]
    assert job_keyboard(7, "uk", "interested")["inline_keyboard"][1][0]["text"].startswith("✅")
    assert all(b["callback_data"] != "tr:7" for row in job_keyboard(7, "uk", translate=False)["inline_keyboard"]
               for b in row)


def test_split_text():
    parts = split_text("a" * 3000 + "\n\n" + "b" * 3000, limit=4000)
    assert parts == ["a" * 3000, "b" * 3000]


def test_digest_announces_count_with_buttons_at_each_time(db, tg):
    prefs = Preferences(mode="digest", digest_times=["09:00", "13:00"], quiet_start="", quiet_end="")
    ingest(db, simulated_jobs(), prefs)
    pending = len(db.pending())
    assert pending > 0
    assert run(notifier(db, tg, at(8, 59)).tick(prefs)) == 0
    assert run(notifier(db, tg, at(9, 0)).tick(prefs)) == pending
    first = tg.sent[-1]
    assert first["text"].startswith("🆕") and str(pending) in first["text"]
    buttons = [b["callback_data"] for row in first["reply_markup"]["inline_keyboard"] for b in row]
    assert buttons == ["show:all"]  # fewer than a page: one button
    assert len(db.pending()) == pending  # nothing sent until a button is pressed
    assert run(notifier(db, tg, at(9, 30)).tick(prefs)) == 0  # this time was announced already
    assert run(notifier(db, tg, at(13, 0)).tick(prefs)) == pending
    assert tg.deleted == [first["message_id"]]  # the old count is replaced, not piled up


def test_show_page_then_rest(db, tg):
    prefs = Preferences(include=["engineer"], exclude=[], roles=[], cities=[], levels=["unknown"], page_size=2)
    raws = [RawJob(source="t", source_id=str(i), url=f"https://e/{i}", title=f"Engineer {i}", company=f"C{i}")
            for i in range(5)]
    ingest(db, raws, prefs)
    n = notifier(db, tg, at(10))
    assert run(n.announce(prefs)) == 5
    buttons = [b["callback_data"] for row in tg.sent[-1]["reply_markup"]["inline_keyboard"] for b in row]
    assert buttons == ["show:2", "show:all"]
    assert run(n.deliver(prefs, 2)) == 2
    assert len(db.pending()) == 3
    assert tg.sent[-1]["text"].startswith("🆕") and "3" in tg.sent[-1]["text"]  # what is left
    assert run(n.deliver(prefs)) == 3
    assert db.pending() == []
    # Same jobs arriving again are not new and are not sent again.
    ingest(db, raws, prefs)
    assert db.pending() == []


def test_digest_time_in_quiet_hours_is_skipped(db, tg):
    prefs = Preferences(mode="digest", digest_times=["07:00"], quiet_start="22:00", quiet_end="08:00")
    ingest(db, simulated_jobs(), prefs)
    assert run(notifier(db, tg, at(7, 0)).tick(prefs)) == 0
    assert run(notifier(db, tg, at(9, 0)).tick(prefs)) == 0  # 07:00 is gone, the next time is tomorrow
    assert tg.sent == []


def test_instant_respects_quiet_hours(db, tg):
    prefs = Preferences(mode="instant", quiet_start="22:00", quiet_end="08:00")
    ingest(db, simulated_jobs(), prefs)
    assert run(notifier(db, tg, at(23, 30)).tick(prefs)) == 0
    assert run(notifier(db, tg, at(8, 1)).tick(prefs)) > 0
    assert not any(m["text"].startswith("🆕") for m in tg.sent)  # cards only, no count message


def test_paused_sends_nothing(db, tg):
    prefs = Preferences(mode="instant", quiet_start="", quiet_end="", paused=True)
    ingest(db, simulated_jobs(), prefs)
    assert run(notifier(db, tg, at(12)).tick(prefs)) == 0


def test_send_time_refilter_skips_jobs_that_no_longer_match(db, tg):
    prefs = Preferences(include=["engineer"], exclude=[])
    ingest(db, [RawJob(source="t", source_id="1", url="https://e/1", title="ML Engineer", company="C")], prefs)
    prefs.exclude.append("ml")
    assert run(notifier(db, tg, at(10)).deliver(prefs)) == 0
    assert db.delivery_counts().get("skipped") == 1
