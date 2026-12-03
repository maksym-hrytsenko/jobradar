"""Bot texts. Ukrainian is the main interface language; English is the optional second one (/ui en)."""

from __future__ import annotations

TEXTS: dict[str, dict[str, str]] = {
    "uk": {
        "start": (
            "👋 Привіт! Я <b>Job Radar</b> — шукаю вакансії на чеських сайтах і надсилаю ті, що підходять.\n\n"
            "Зараз стартовий профіль: AI/ML Engineer, MLOps, Data, DevOps, Python, стажування й junior.\n"
            "Режим: {mode}. Налаштування: /settings, усі команди: /help.\n"
            "Перевірити фільтри й вигляд повідомлень без реальних сайтів: /test"
        ),
        "help": (
            "<b>Пошук</b>\n"
            "/keywords — слова для пошуку й виключення\n"
            "/include слово, фраза — додати слова теми (шукаються в назві)\n"
            "/roles слово — додати слова ролі (engineer, vývojář…)\n"
            "/stack слово — додати слова стеку; /stack 3 — скільки треба\n"
            "/exclude слово, фраза — додати виключення\n"
            "/remove слово — прибрати слово з усіх списків\n"
            "/levels intern junior mid — рівні (ще: senior lead unknown)\n"
            "/cities Praha, Brno — міста; /cities all — будь-яке місто\n"
            "/remote any|only|exclude — віддалена робота\n"
            "/vlang cs en — мова вакансій (cs, en, unknown)\n"
            "/description on|off — шукати слова також в описі\n\n"
            "<b>Доставка</b>\n"
            "/mode digest|instant — дайджест раз на день або одразу\n"
            "/digest 09:00 — час дайджесту\n"
            "/quiet 22:00-08:00 — тихі години; /quiet off\n"
            "/format full|short — розширений чи короткий формат\n"
            "/translate uk — мова перекладу (uk, en, cs, ru, de, pl)\n"
            "/ui uk|en — мова інтерфейсу\n"
            "/pause, /resume — призупинити чи відновити надсилання\n\n"
            "<b>Інше</b>\n"
            "/settings — усі налаштування\n"
            "/status — джерела й статистика\n"
            "/now — перевірити джерела зараз\n"
            "/send — надіслати накопичене зараз\n"
            "/liked — вакансії з позначкою «цікавить»\n"
            "/test — тестові вакансії (симуляція)\n"
            "/reset — повернути стартові налаштування"
        ),
        "settings": (
            "<b>Налаштування</b>\n"
            "🔎 Тема в назві: {include}\n"
            "👷 Роль у назві: {roles}\n"
            "🧰 Стек (від {stack_min}): {stack}\n"
            "🚫 Виключаю: {exclude}\n"
            "📄 Пошук в описі: {desc}\n"
            "🎚 Рівні: {levels}\n"
            "📍 Міста: {cities}\n"
            "🏠 Віддалено: {remote}\n"
            "🗣 Мова вакансій: {vlang}\n"
            "📬 Режим: {mode}, дайджест о {digest}\n"
            "🌙 Тихі години: {quiet}\n"
            "🧾 Формат: {format}\n"
            "🌐 Переклад на: {translate} ({provider})\n"
            "💬 Інтерфейс: {ui}\n"
            "{paused}"
        ),
        "any": "будь-які",
        "any_city": "будь-яке",
        "on": "так",
        "off": "ні",
        "none": "—",
        "mode_digest": "дайджест",
        "mode_instant": "одразу",
        "remote_any": "так, разом з офісом",
        "remote_only": "лише віддалено",
        "remote_exclude": "без віддалених",
        "format_full": "розширений",
        "format_short": "короткий",
        "paused_line": "⏸ Надсилання призупинено (/resume)",
        "saved": "✅ Збережено.",
        "added": "✅ Додано: {words}",
        "removed": "✅ Прибрано: {words}",
        "not_found": "Такого слова немає в списках: {words}",
        "keywords": (
            "🔎 <b>Тема в назві</b>: {include}\n"
            "👷 <b>Роль у назві</b>: {roles}\n"
            "🧰 <b>Стек</b> (потрібно слів: {stack_min}): {stack}\n"
            "🚫 <b>Виключаю</b>: {exclude}\n\n"
            "Вакансія проходить, якщо в назві є роль і тема, або роль і щонайменше {stack_min} слова стеку "
            "в навичках чи описі."
        ),
        "usage": "Формат: {usage}",
        "bad_levels": "Невідомі рівні: {bad}. Доступні: intern junior mid senior lead unknown",
        "bad_time": "Не розумію час. Приклад: 09:00",
        "bad_quiet": "Приклад: /quiet 22:00-08:00 або /quiet off",
        "bad_lang": "Невідома мова: {bad}. Доступні: {allowed}",
        "paused": "⏸ Надсилання призупинено. Вакансії збираються, /resume — відновити.",
        "resumed": "▶️ Надсилання відновлено.",
        "reset": "↩️ Налаштування повернуто до стартових.",
        "checking": "🔄 Перевіряю джерела…",
        "checked": "Готово: нових вакансій {new}, з них підходять {matched}.",
        "nothing_pending": "Нових вакансій для надсилання немає.",
        "digest_header": "📬 <b>Дайджест</b>: {count} нових вакансій",
        "instant_header": "",
        "overflow_header": "Ще {count} вакансій (короткий список, ліміт дайджесту {limit}):",
        "test_intro": "🧪 Симуляція: {total} тестових вакансій, з них {dups} дублікатів, під фільтри підходять {matched}. "
                      "Ось вони:",
        "test_skipped": "Відфільтровано: {items}",
        "status_head": "<b>Стан</b>\nВакансій у базі: {jobs}\nНадіслано: {sent}, в черзі: {pending}, "
                       "відфільтровано: {skipped}\nПереклад: {provider}\n\n<b>Джерела</b>",
        "status_line": "{icon} {title}: {when}, отримано {fetched}, нових {new}{error}",
        "status_never": "ще не запускалося",
        "status_disabled": "⚪️ {title}: вимкнено ({reason})",
        "btn_translate": "🌐 Переклад",
        "btn_like": "👍 Цікавить",
        "btn_dislike": "👎 Не цікавить",
        "btn_liked": "✅ Цікавить",
        "btn_disliked": "✖️ Не цікавить",
        "liked_saved": "Збережено: цікавить",
        "disliked_saved": "Збережено: не цікавить",
        "disliked_removed": "Прибрано: не цікавить",
        "liked_list": "👍 <b>Цікавлять</b> (останні {count}):",
        "liked_empty": "Поки немає вакансій з позначкою «цікавить».",
        "translating": "Перекладаю…",
        "translation_head": "🌐 <b>Переклад</b> ({provider}):",
        "no_description": "У цієї вакансії немає опису для перекладу. Відкрийте посилання.",
        "job_missing": "Вакансію не знайдено в базі.",
        "unknown_command": "Не знаю такої команди. /help — список команд.",
        # job card labels
        "lbl_company": "🏢",
        "lbl_location": "📍",
        "lbl_level": "🎚",
        "lbl_skills": "🧩",
        "lbl_salary": "💰",
        "lbl_employment": "📄",
        "lbl_lang": "🗣",
        "lbl_source": "🔗",
        "also_on": "також: {sources}",
        "posted": "опубліковано {date}",
        "mode_onsite": "офіс",
        "mode_hybrid": "гібрид",
        "mode_remote": "віддалено",
        "mode_unknown": "",
        "level_intern": "стажування",
        "level_junior": "junior",
        "level_mid": "mid",
        "level_senior": "senior",
        "level_lead": "lead",
        "level_unknown": "",
        "emp_full_time": "повна зайнятість",
        "emp_part_time": "часткова",
        "emp_contract": "контракт/IČO",
        "emp_internship": "стажування",
        "emp_temporary": "DPP/DPČ",
        "lang_cs": "чеська",
        "lang_en": "англійська",
        "lang_unknown": "",
        "period_month": "/міс",
        "period_year": "/рік",
        "period_hour": "/год",
        "period_day": "/день",
        "from": "від",
        "to": "до",
        "open": "Відкрити",
    },
    "en": {
        "start": (
            "👋 Hi! I'm <b>Job Radar</b>: I watch Czech job sites and send the vacancies that fit.\n\n"
            "Starting profile: AI/ML Engineer, MLOps, Data, DevOps, Python, internships and junior roles.\n"
            "Mode: {mode}. Settings: /settings, all commands: /help.\n"
            "Try filters and message format without real sites: /test"
        ),
        "help": (
            "<b>Search</b>\n"
            "/keywords — search and exclude words\n"
            "/include word, phrase — add topic words (searched in the title)\n"
            "/roles word — add role words (engineer, developer…)\n"
            "/stack word — add stack words; /stack 3 — how many are needed\n"
            "/exclude word, phrase — add exclusions\n"
            "/remove word — remove a word from all lists\n"
            "/levels intern junior mid — levels (also: senior lead unknown)\n"
            "/cities Praha, Brno — cities; /cities all — any city\n"
            "/remote any|only|exclude — remote work\n"
            "/vlang cs en — vacancy language (cs, en, unknown)\n"
            "/description on|off — also search words in the description\n\n"
            "<b>Delivery</b>\n"
            "/mode digest|instant — daily digest or right away\n"
            "/digest 09:00 — digest time\n"
            "/quiet 22:00-08:00 — quiet hours; /quiet off\n"
            "/format full|short — full or short messages\n"
            "/translate uk — translation language (uk, en, cs, ru, de, pl)\n"
            "/ui uk|en — interface language\n"
            "/pause, /resume — pause or resume sending\n\n"
            "<b>Other</b>\n"
            "/settings — all settings\n"
            "/status — sources and statistics\n"
            "/now — check sources now\n"
            "/send — send what is queued now\n"
            "/liked — vacancies marked as interesting\n"
            "/test — test vacancies (simulation)\n"
            "/reset — restore the starting settings"
        ),
        "settings": (
            "<b>Settings</b>\n"
            "🔎 Topic in title: {include}\n"
            "👷 Role in title: {roles}\n"
            "🧰 Stack (at least {stack_min}): {stack}\n"
            "🚫 Excluding: {exclude}\n"
            "📄 Search in description: {desc}\n"
            "🎚 Levels: {levels}\n"
            "📍 Cities: {cities}\n"
            "🏠 Remote: {remote}\n"
            "🗣 Vacancy language: {vlang}\n"
            "📬 Mode: {mode}, digest at {digest}\n"
            "🌙 Quiet hours: {quiet}\n"
            "🧾 Format: {format}\n"
            "🌐 Translate to: {translate} ({provider})\n"
            "💬 Interface: {ui}\n"
            "{paused}"
        ),
        "any": "any",
        "any_city": "any",
        "on": "yes",
        "off": "no",
        "none": "—",
        "mode_digest": "digest",
        "mode_instant": "instant",
        "remote_any": "yes, together with office jobs",
        "remote_only": "remote only",
        "remote_exclude": "no remote jobs",
        "format_full": "full",
        "format_short": "short",
        "paused_line": "⏸ Sending is paused (/resume)",
        "saved": "✅ Saved.",
        "added": "✅ Added: {words}",
        "removed": "✅ Removed: {words}",
        "not_found": "Not in the lists: {words}",
        "keywords": (
            "🔎 <b>Topic in title</b>: {include}\n"
            "👷 <b>Role in title</b>: {roles}\n"
            "🧰 <b>Stack</b> (words needed: {stack_min}): {stack}\n"
            "🚫 <b>Excluding</b>: {exclude}\n\n"
            "A vacancy matches when its title has a role and a topic, or a role and at least {stack_min} "
            "stack words in its skills or description."
        ),
        "usage": "Usage: {usage}",
        "bad_levels": "Unknown levels: {bad}. Available: intern junior mid senior lead unknown",
        "bad_time": "Can't read the time. Example: 09:00",
        "bad_quiet": "Example: /quiet 22:00-08:00 or /quiet off",
        "bad_lang": "Unknown language: {bad}. Available: {allowed}",
        "paused": "⏸ Sending paused. Vacancies are still collected; /resume to continue.",
        "resumed": "▶️ Sending resumed.",
        "reset": "↩️ Settings restored to the starting profile.",
        "checking": "🔄 Checking sources…",
        "checked": "Done: {new} new vacancies, {matched} of them match.",
        "nothing_pending": "Nothing new to send.",
        "digest_header": "📬 <b>Digest</b>: {count} new vacancies",
        "instant_header": "",
        "overflow_header": "{count} more (short list, digest limit {limit}):",
        "test_intro": "🧪 Simulation: {total} test vacancies, {dups} duplicates, {matched} match the filters. Here they are:",
        "test_skipped": "Filtered out: {items}",
        "status_head": "<b>Status</b>\nVacancies stored: {jobs}\nSent: {sent}, queued: {pending}, filtered out: {skipped}\n"
                       "Translation: {provider}\n\n<b>Sources</b>",
        "status_line": "{icon} {title}: {when}, fetched {fetched}, new {new}{error}",
        "status_never": "not run yet",
        "status_disabled": "⚪️ {title}: disabled ({reason})",
        "btn_translate": "🌐 Translate",
        "btn_like": "👍 Interested",
        "btn_dislike": "👎 Not interested",
        "btn_liked": "✅ Interested",
        "btn_disliked": "✖️ Not interested",
        "liked_saved": "Saved: interested",
        "disliked_saved": "Saved: not interested",
        "disliked_removed": "Removed: not interested",
        "liked_list": "👍 <b>Interesting</b> (last {count}):",
        "liked_empty": "No vacancies marked as interesting yet.",
        "translating": "Translating…",
        "translation_head": "🌐 <b>Translation</b> ({provider}):",
        "no_description": "This vacancy has no description to translate. Open the link.",
        "job_missing": "Vacancy not found in the database.",
        "unknown_command": "Unknown command. /help lists the commands.",
        "lbl_company": "🏢",
        "lbl_location": "📍",
        "lbl_level": "🎚",
        "lbl_skills": "🧩",
        "lbl_salary": "💰",
        "lbl_employment": "📄",
        "lbl_lang": "🗣",
        "lbl_source": "🔗",
        "also_on": "also: {sources}",
        "posted": "posted {date}",
        "mode_onsite": "office",
        "mode_hybrid": "hybrid",
        "mode_remote": "remote",
        "mode_unknown": "",
        "level_intern": "internship",
        "level_junior": "junior",
        "level_mid": "mid",
        "level_senior": "senior",
        "level_lead": "lead",
        "level_unknown": "",
        "emp_full_time": "full-time",
        "emp_part_time": "part-time",
        "emp_contract": "contract",
        "emp_internship": "internship",
        "emp_temporary": "DPP/DPČ",
        "lang_cs": "Czech",
        "lang_en": "English",
        "lang_unknown": "",
        "period_month": "/mo",
        "period_year": "/yr",
        "period_hour": "/h",
        "period_day": "/day",
        "from": "from",
        "to": "up to",
        "open": "Open",
    },
}

COMMANDS = {
    "uk": [
        ("settings", "Налаштування"),
        ("keywords", "Слова для пошуку й виключення"),
        ("include", "Додати слова теми"),
        ("roles", "Додати слова ролі"),
        ("stack", "Додати слова стеку"),
        ("exclude", "Додати виключення"),
        ("remove", "Прибрати слово"),
        ("levels", "Рівні: intern junior mid…"),
        ("cities", "Міста або all"),
        ("remote", "Віддалена робота: any, only, exclude"),
        ("mode", "Дайджест чи одразу"),
        ("digest", "Час дайджесту"),
        ("quiet", "Тихі години"),
        ("format", "Формат повідомлень"),
        ("status", "Джерела й статистика"),
        ("now", "Перевірити джерела зараз"),
        ("send", "Надіслати накопичене"),
        ("liked", "Вакансії «цікавить»"),
        ("test", "Тестові вакансії"),
        ("help", "Усі команди"),
    ],
    "en": [
        ("settings", "Settings"),
        ("keywords", "Search and exclude words"),
        ("include", "Add topic words"),
        ("roles", "Add role words"),
        ("stack", "Add stack words"),
        ("exclude", "Add exclusions"),
        ("remove", "Remove a word"),
        ("levels", "Levels: intern junior mid…"),
        ("cities", "Cities or all"),
        ("remote", "Remote work: any, only, exclude"),
        ("mode", "Digest or instant"),
        ("digest", "Digest time"),
        ("quiet", "Quiet hours"),
        ("format", "Message format"),
        ("status", "Sources and statistics"),
        ("now", "Check sources now"),
        ("send", "Send what is queued"),
        ("liked", "Interesting vacancies"),
        ("test", "Test vacancies"),
        ("help", "All commands"),
    ],
}


def t(lang: str, key: str, **kwargs) -> str:
    table = TEXTS.get(lang) or TEXTS["uk"]
    template = table.get(key, TEXTS["uk"].get(key, key))
    return template.format(**kwargs) if kwargs else template
