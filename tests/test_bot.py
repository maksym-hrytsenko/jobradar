import asyncio

import httpx
from conftest import OWNER

from jobradar.bot.handlers import BotHandlers
from jobradar.delivery.notifier import Notifier
from jobradar.http import PoliteClient
from jobradar.models import RawJob
from jobradar.pipeline import Pipeline, ingest, load_prefs
from jobradar.preferences import Preferences
from jobradar.translate import Translator


class FakeProvider:
    name = "fake"

    def __init__(self):
        self.calls = 0

    async def translate(self, text, target, db):
        self.calls += 1
        return f"[{target}] {text}"


def make_bot(db, tg, provider=None):
    http = PoliteClient(httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(404))), "test")
    pipeline = Pipeline(db, http, [], {})
    translator = Translator(db, provider)
    notifier = Notifier(db, tg, OWNER, "Europe/Prague", translate_enabled=translator.enabled, send_delay=0)
    return BotHandlers(db, tg, OWNER, pipeline, notifier, translator)


def msg(text, user=OWNER, chat_type="private"):
    return {"update_id": 1, "message": {"text": text, "from": {"id": user}, "chat": {"id": user, "type": chat_type}}}


def run(coro):
    return asyncio.run(coro)


def test_strangers_get_no_answer(db, tg):
    bot = make_bot(db, tg)
    run(bot.handle_update(msg("/start", user=999)))
    run(bot.handle_update(msg("/start", chat_type="group")))
    run(bot.handle_update({"update_id": 2, "callback_query": {"id": "c", "from": {"id": 999}, "data": "like:1",
                                                              "message": {"chat": {"type": "private"}}}}))
    assert tg.sent == [] and tg.callbacks == []


def test_start_and_help(db, tg):
    bot = make_bot(db, tg)
    run(bot.handle_update(msg("/start")))
    run(bot.handle_update(msg("/help")))
    assert "Job Radar" in tg.sent[0]["text"]
    assert "/include" in tg.sent[1]["text"]
    assert db.get_setting("preferences") is not None


def test_include_exclude_remove(db, tg):
    bot = make_bot(db, tg)
    run(bot.handle_update(msg("/include computer vision, Rust")))
    prefs = load_prefs(db)
    assert "computer vision" in prefs.include and "rust" in prefs.include
    run(bot.handle_update(msg("/exclude rust")))
    prefs = load_prefs(db)
    assert "rust" in prefs.exclude and "rust" not in prefs.include  # moved, not duplicated
    run(bot.handle_update(msg("/remove rust, nonexistent")))
    prefs = load_prefs(db)
    assert "rust" not in prefs.exclude
    assert "nonexistent" in tg.sent[-1]["text"]


def test_roles_and_stack_commands(db, tg):
    bot = make_bot(db, tg)
    run(bot.handle_update(msg("/roles analyst")))
    run(bot.handle_update(msg("/stack dvc, feast")))
    run(bot.handle_update(msg("/stack 3")))
    prefs = load_prefs(db)
    assert "analyst" in prefs.roles and {"dvc", "feast"} <= set(prefs.stack) and prefs.stack_min == 3
    run(bot.handle_update(msg("/remove analyst, dvc")))
    prefs = load_prefs(db)
    assert "analyst" not in prefs.roles and "dvc" not in prefs.stack
    run(bot.handle_update(msg("/keywords")))
    assert "Роль у назві" in tg.sent[-1]["text"] and "feast" in tg.sent[-1]["text"]


def test_settings_commands(db, tg):
    bot = make_bot(db, tg)
    for command in ("/levels intern junior", "/cities praha, Brno", "/remote only", "/vlang en",
                    "/mode instant", "/digest 7:30", "/quiet 23:00-07:00", "/format short", "/translate en",
                    "/description on", "/pause"):
        run(bot.handle_update(msg(command)))
    prefs = load_prefs(db)
    assert prefs.levels == ["intern", "junior"]
    assert prefs.cities == ["Praha", "Brno"]
    assert prefs.remote == "only"
    assert prefs.vacancy_languages == ["en"]
    assert prefs.mode == "digest"  # /digest switches back to digest mode
    assert prefs.digest_times == ["07:30"]
    assert (prefs.quiet_start, prefs.quiet_end) == ("23:00", "07:00")
    assert prefs.format == "short" and prefs.translate_to == "en" and prefs.search_description and prefs.paused
    run(bot.handle_update(msg("/settings")))
    assert "07:30" in tg.sent[-1]["text"]


def test_invalid_inputs_are_explained(db, tg):
    bot = make_bot(db, tg)
    run(bot.handle_update(msg("/levels guru")))
    run(bot.handle_update(msg("/digest 25:99")))
    run(bot.handle_update(msg("/nonsense")))
    assert "guru" in tg.sent[0]["text"]
    assert "09:00" in tg.sent[1]["text"]
    assert "/help" in tg.sent[2]["text"]
    assert load_prefs(db).levels == Preferences().levels


def test_ui_language_switch(db, tg):
    bot = make_bot(db, tg)
    run(bot.handle_update(msg("/ui en")))
    run(bot.handle_update(msg("/help")))
    assert "Search" in tg.sent[-1]["text"]


def test_test_command_uses_throwaway_db(db, tg):
    bot = make_bot(db, tg)
    run(bot.handle_update(msg("/test")))
    assert "🧪" in tg.sent[0]["text"]
    assert db.count_jobs() == 0


def _store_job(db):
    ingest(db, [RawJob(source="t", source_id="1", url="https://e/1", title="ML Engineer", company="C",
                       description="Budete vyvíjet modely strojového učení pro naše zákazníky. " * 5)],
           Preferences(include=["engineer"], exclude=[]))
    return db.pending()[0]


def _store_jobs(db, count):
    titles = ["ML Engineer", "Python Engineer", "MLOps Engineer"]
    ingest(db, [RawJob(source="t", source_id=str(i), url=f"https://e/{i}", title=titles[i], company=f"Company {i}",
                       description="Budete vyvíjet modely strojového učení pro naše zákazníky. " * 5)
                for i in range(count)],
           Preferences(include=["engineer"], exclude=[]))
    return db.pending()


def _press(bot, data, message_id, update_id=3):
    cq = {"id": f"c{update_id}", "from": {"id": OWNER}, "data": data,
          "message": {"message_id": message_id, "chat": {"type": "private"}}}
    run(bot.handle_update({"update_id": update_id, "callback_query": cq}))


def test_decision_shrinks_card_and_can_be_changed(db, tg):
    bot = make_bot(db, tg)
    job_id = _store_job(db)
    _press(bot, f"like:{job_id}", 5)
    assert db.get_decision(job_id) == "interested"
    assert tg.deleted == []  # not gone yet: shrunk to one line
    shrunk = tg.edits[-1]
    assert shrunk["message_id"] == 5 and "ML Engineer" in shrunk["text"] and shrunk["text"].startswith("✅")
    data = [b["callback_data"] for row in shrunk["reply_markup"]["inline_keyboard"] for b in row]
    assert data == [f"like:{job_id}", f"dislike:{job_id}", f"undo:{job_id}"]
    assert tg.callbacks[-1][1] == "Збережено: цікавить"
    run(bot.handle_update(msg("/liked")))
    assert "ML Engineer" in tg.sent[-1]["text"]
    _press(bot, f"dislike:{job_id}", 5, update_id=4)  # changing the mind on the same card
    assert db.get_decision(job_id) == "not_interested"
    assert tg.deleted == [] and tg.edits[-1]["text"].startswith("✖️")
    run(bot.handle_update(msg("/liked")))
    assert "Поки немає" in tg.sent[-1]["text"]


def test_next_decision_deletes_the_shrunk_card(db, tg):
    bot = make_bot(db, tg)
    first, second = _store_jobs(db, 2)
    _press(bot, f"like:{first}", 5)
    _press(bot, f"dislike:{second}", 6, update_id=4)
    assert tg.deleted == [5]
    assert db.get_setting("collapsed_card") == {"message_id": 6, "job_id": second}
    assert db.get_decision(first) == "interested"


def test_undo_restores_full_card(db, tg):
    bot = make_bot(db, tg)
    job_id = _store_job(db)
    _press(bot, f"dislike:{job_id}", 5)
    _press(bot, f"undo:{job_id}", 5, update_id=4)
    assert db.get_decision(job_id) is None
    assert db.get_setting("collapsed_card") is None
    restored = tg.edits[-1]
    assert restored["message_id"] == 5 and "🏢" in restored["text"]
    data = [b["callback_data"] for row in restored["reply_markup"]["inline_keyboard"] for b in row]
    assert f"undo:{job_id}" not in data and f"like:{job_id}" in data
    assert tg.callbacks[-1][1] == "Рішення скасовано"


def test_old_shrunk_card_stays_when_telegram_refuses_delete(db, tg):
    bot = make_bot(db, tg)
    first, second = _store_jobs(db, 2)
    _press(bot, f"like:{first}", 5)
    tg.can_delete = False
    _press(bot, f"like:{second}", 6, update_id=4)
    assert tg.deleted == []
    assert db.get_setting("collapsed_card")["message_id"] == 6


def test_translate_button_is_cached(db, tg):
    provider = FakeProvider()
    bot = make_bot(db, tg, provider)
    job_id = _store_job(db)

    async def press():
        await bot.translate(job_id, load_prefs(db), reply_to=5)

    run(press())
    run(press())
    assert provider.calls == 1
    assert "[uk] ML Engineer" in tg.sent[0]["text"]
    assert "(cache)" in tg.sent[-1]["text"]


def test_translate_without_provider_explains(db, tg):
    bot = make_bot(db, tg, None)
    job_id = _store_job(db)
    run(bot.translate(job_id, load_prefs(db), reply_to=None))
    assert "DEEPL_API_KEY" in tg.sent[-1]["text"]


def cq(data, message_id=50):
    return {"update_id": 9, "callback_query": {"id": "c", "from": {"id": OWNER}, "data": data,
                                               "message": {"message_id": message_id, "chat": {"type": "private"}}}}


def test_start_shows_bottom_menu_and_sections(db, tg):
    bot = make_bot(db, tg)
    run(bot.handle_update(msg("/start")))
    labels = [b["text"] for row in tg.sent[-1]["reply_markup"]["keyboard"] for b in row]
    assert "🆕 Нові вакансії" in labels and "🔎 Фільтри" in labels
    run(bot.handle_update(msg("🔎 Фільтри")))
    labels = [b["text"] for row in tg.sent[-1]["reply_markup"]["keyboard"] for b in row]
    assert "📍 Міста" in labels and "🏠 Головне меню" in labels
    run(bot.handle_update(msg("🏠 Головне меню")))
    assert "🆕 Нові вакансії" in [b["text"] for row in tg.sent[-1]["reply_markup"]["keyboard"] for b in row]
    run(bot.handle_update(msg("random text")))
    assert "keyboard" in tg.sent[-1]["reply_markup"]  # unknown text brings the menu back


def test_choice_buttons_change_settings(db, tg):
    bot = make_bot(db, tg)
    run(bot.handle_update(msg("🌍 Віддалено")))
    buttons = [b["callback_data"] for row in tg.sent[-1]["reply_markup"]["inline_keyboard"] for b in row]
    assert buttons == ["set:remote:any", "set:remote:only", "set:remote:exclude"]
    run(bot.handle_update(cq("set:remote:only")))
    assert load_prefs(db).remote == "only"
    assert tg.edits[-1]["reply_markup"]["inline_keyboard"][0][1]["text"].startswith("✅")
    run(bot.handle_update(cq("tg:levels:senior")))
    assert "senior" in load_prefs(db).levels
    run(bot.handle_update(cq("set:cities:all")))
    assert load_prefs(db).cities == []
    run(bot.handle_update(cq("set:ui:en")))
    assert load_prefs(db).ui_language == "en"
    assert "🆕 New vacancies" in [b["text"] for row in tg.sent[-1]["reply_markup"]["keyboard"] for b in row]


def test_reset_asks_first(db, tg):
    bot = make_bot(db, tg)
    run(bot.handle_update(msg("/remote only")))
    run(bot.handle_update(msg("♻️ Скинути")))
    assert load_prefs(db).remote == "only"
    run(bot.handle_update(cq("reset:yes")))
    assert load_prefs(db).remote == "any"


def test_new_vacancies_button_and_show(db, tg):
    bot = make_bot(db, tg)
    run(bot.handle_update(msg("🆕 Нові вакансії")))
    assert "поки немає" in tg.sent[-1]["text"]
    _store_job(db)
    run(bot.handle_update(msg("🆕 Нові вакансії")))
    assert tg.sent[-1]["text"].startswith("🆕")

    async def press_show_all():
        await bot.handle_update(cq("show:all"))
        await asyncio.gather(*bot._background)

    run(press_show_all())
    assert db.pending() == [] and "ML Engineer" in tg.sent[-1]["text"]


def test_stats_count_vacancies_per_site(db, tg):
    bot = make_bot(db, tg)
    raws = [
        RawJob(source="startupjobs", source_id="1", url="u1", title="Junior AI Engineer", company="A", location="Praha"),
        RawJob(source="startupjobs", source_id="2", url="u2", title="AI Engineer", company="B", location="Praha",
               description="As a senior engineer you will lead."),
        RawJob(source="jooble", source_id="3", url="u3", title="ML Engineer", company="C", location="Praha"),
    ]
    ingest(db, raws, Preferences())
    first = db.pending()[0]
    db.mark_sent(first, 1)
    db.set_decision(first, "interested")
    run(bot.handle_update(msg("/stats")))
    text = tg.sent[-1]["text"]
    assert "30" in text
    assert "<b>StartupJobs.cz</b>: надіслано 1, у черзі 0\nзібрано 2, відсіяно за рівнем чи досвідом 1\n⭐ цікавить 1" in text
    assert "<b>Jooble API</b>: надіслано 0, у черзі 1\nзібрано 1" in text
    assert "<b>Разом</b>: надіслано 1, у черзі 1\nзібрано 3" in text
    run(bot.handle_update(msg("📈 Сайти")))
    assert "Звідки вакансії" in tg.sent[-1]["text"]
    run(bot.handle_update(msg("/stats soon")))
    assert "/stats 7" in tg.sent[-1]["text"]


def test_skills_counts_liked_and_found(db, tg):
    bot = make_bot(db, tg)
    run(bot.handle_update(msg("/skills")))
    assert "немає" in tg.sent[-1]["text"]
    text = "Popis práce v týmu. " * 30
    ingest(db, [
        RawJob(source="jooble", source_id="1", url="u1", title="AI Engineer", company="A", location="Praha",
               description="Python a Docker. " + text),
        RawJob(source="jooble", source_id="2", url="u2", title="ML Engineer", company="B", location="Praha",
               description="Python. " + text),
        RawJob(source="jooble", source_id="3", url="u3", title="ML Developer", company="C", location="Praha",
               description="Python..."),
    ], Preferences())
    db.set_decision(db.pending()[0], "interested")
    run(bot.handle_update(msg("🧠 Навички")))
    answer = tg.sent[-1]["text"]
    assert "⭐ «Цікавить»: 1; 📋 усі, що пройшли фільтр: 2" in answer
    assert "<b>Python</b>: ⭐ 1 (100%) · 📋 2" in answer and "<b>Docker</b>: ⭐ 1 (100%) · 📋 1" in answer
    assert "⭐ 0, 📋 1" in answer  # the snippet is not counted
