"""Bot texts. Ukrainian is the main interface language; English is the optional second one (/ui en)."""

from __future__ import annotations

TEXTS: dict[str, dict[str, str]] = {
    "uk": {
        "start": (
            "👋 Привіт! Я <b>Job Radar</b> — шукаю вакансії AI Engineer, MLOps і LLM у Празі.\n\n"
            "О {times} пишу, скільки знайшлося нових вакансій, а ви натискаєте «Переглянути».\n"
            "Меню — кнопки внизу екрана; усі команди: /help."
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
            "/mode digest|instant — кілька разів на день з кнопками або одразу\n"
            "/digest 09:00, 13:00, 18:00 — коли писати про нові вакансії\n"
            "/quiet 22:00-08:00 — тихі години; /quiet off\n"
            "/format full|short — розширений чи короткий формат\n"
            "/translate uk — мова перекладу (uk, en, cs, ru, de, pl)\n"
            "/ui uk|en — мова інтерфейсу\n"
            "/pause, /resume — призупинити чи відновити надсилання\n\n"
            "<b>Інше</b>\n"
            "/settings — усі налаштування\n"
            "/status — джерела: останній запуск і помилки\n"
            "/stats 30 — скільки вакансій дав кожен сайт за 30 днів; /stats all — за весь час\n"
            "/skills — у скількох вакансіях згадано кожну навичку\n"
            "/now — перевірити джерела зараз\n"
            "/send — показати нові вакансії зараз\n"
            "/menu — меню внизу екрана\n"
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
        "no_new": "Нових вакансій поки немає.",
        "announce": "🆕 Нових вакансій: <b>{count}</b>",
        "btn_show_page": "👀 Переглянути {n}",
        "btn_show_all": "📋 Переглянути все ({n})",
        "sending": "Надсилаю…",
        "menu_main": "🏠 Головне меню",
        "menu_filters": "🔎 <b>Фільтри</b>: що бот шукає. Виберіть, що змінити.",
        "menu_settings": "⚙️ <b>Налаштування</b>: як і коли бот надсилає вакансії.",
        "schedule": (
            "⏰ <b>Розклад</b>\n"
            "Режим: {mode}\n"
            "Повідомлення про нові вакансії: {times}\n"
            "Тихі години: {quiet}\n\n"
            "Змінити час: /digest 09:00, 13:00, 18:00\n"
            "Тихі години: /quiet 22:00-08:00 або /quiet off"
        ),
        "reset_ask": "Повернути всі налаштування до стартових? Мова інтерфейсу збережеться.",
        "btn_reset_yes": "♻️ Так, скинути",
        "btn_cancel": "Скасувати",
        "choose_remote": "🌍 <b>Віддалена робота</b>",
        "choose_format": "🧾 <b>Формат карток</b>",
        "choose_mode": "📬 <b>Режим</b>\nДайджест — кілька разів на день повідомлення з кількістю нових вакансій і кнопками «Переглянути». Одразу — кожна вакансія окремо, щойно знайдена.",
        "choose_ui": "💬 <b>Мова бота</b>",
        "choose_translate": "🌐 <b>Мова перекладу</b> (кнопка «Переклад» під вакансією)",
        "choose_levels": "🎚 <b>Рівні</b> (натисніть, щоб увімкнути чи вимкнути)",
        "choose_vacancy_languages": "🗣 <b>Мова вакансій</b> (натисніть, щоб увімкнути чи вимкнути)",
        "v_levels_intern": "intern / стажування",
        "v_levels_junior": "junior",
        "v_levels_mid": "mid / medior",
        "v_levels_senior": "senior",
        "v_levels_lead": "lead",
        "v_levels_unknown": "рівень не вказано",
        "v_vacancy_languages_cs": "чеська",
        "v_vacancy_languages_en": "англійська",
        "v_vacancy_languages_unknown": "не визначено",
        "cities_now": "📍 <b>Міста</b>: {cities}\nВіддалені вакансії й вакансії без міста проходять завжди.\nІнші міста: /cities Praha, Brno",
        "btn_only_prague": "📍 Лише Прага",
        "btn_any_city": "🌍 Будь-яке місто",
        "instant_header": "",
        "test_intro": "🧪 Симуляція: {total} тестових вакансій, з них {dups} дублікатів, під фільтри підходять {matched}. "
                      "Ось вони:",
        "test_skipped": "Відфільтровано: {items}",
        "status_head": "<b>Стан</b>\nВакансій у базі: {jobs}\nНадіслано: {sent}, в черзі: {pending}, "
                       "відфільтровано: {skipped}\nПереклад: {provider}\n\n<b>Джерела</b>",
        "status_line": "{icon} {title}: {when}, отримано {fetched}, нових {new}{error}",
        "sprint_active": "🏃 Спринт: {name}{words}",
        "sprint_hold": "⏸ Спринт «{name}» завершено: вакансії накопичуються в черзі. /send — показати зараз.",
        "status_never": "ще не запускалося",
        "skills_head": "<b>Навички у вакансіях</b>\n⭐ «Цікавить»: {liked}; 📋 усі, що пройшли фільтр: {found}\n",
        "skills_line": "{n}. <b>{name}</b>: ⭐ {liked} ({share}%) · 📋 {found}",
        "skills_short": "\nНе враховано, бо відомий лише уривок тексту: ⭐ {liked}, 📋 {found}.",
        "skills_empty": "Вакансій із повним текстом ще немає.",
        "stats_head": "<b>Звідки вакансії</b> ({period})",
        "stats_line": "<b>{title}</b>: надіслано {sent}, у черзі {pending}\nзібрано {collected}, "
                      "відсіяно за рівнем чи досвідом {above_level}\n⭐ цікавить {interested}, ✖️ не цікавить {not_interested}",
        "stats_total": "Разом",
        "stats_days": "за {days} дн.",
        "stats_all": "за весь час",
        "stats_empty": "Вакансій {period} немає.",
        "stats_usage": "Приклад: /stats 7, /stats 30 або /stats all",
        "status_disabled": "⚪️ {title}: вимкнено ({reason})",
        "btn_translate": "🌐 Переклад",
        "btn_like": "👍 Цікавить",
        "btn_dislike": "👎 Не цікавить",
        "btn_liked": "✅ Цікавить",
        "btn_disliked": "✖️ Не цікавить",
        "liked_saved": "Збережено: цікавить",
        "disliked_saved": "Збережено: не цікавить",
        "disliked_removed": "Прибрано: не цікавить",
        "liked_removed": "Збережено в /liked і прибрано з чату",
        "btn_undo": "↩️ Скасувати рішення",
        "decision_undone": "Рішення скасовано",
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
            "👋 Hi! I'm <b>Job Radar</b>: I look for AI Engineer, MLOps and LLM vacancies in Prague.\n\n"
            "At {times} I tell you how many new vacancies there are; tap \"Show\" to see them.\n"
            "The menu is at the bottom of the screen; all commands: /help."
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
            "/mode digest|instant — a few times a day with buttons, or right away\n"
            "/digest 09:00, 13:00, 18:00 — when to report new vacancies\n"
            "/quiet 22:00-08:00 — quiet hours; /quiet off\n"
            "/format full|short — full or short messages\n"
            "/translate uk — translation language (uk, en, cs, ru, de, pl)\n"
            "/ui uk|en — interface language\n"
            "/pause, /resume — pause or resume sending\n\n"
            "<b>Other</b>\n"
            "/settings — all settings\n"
            "/status — sources: last run and errors\n"
            "/stats 30 — vacancies from each site in 30 days; /stats all — all time\n"
            "/skills — in how many vacancies each skill is named\n"
            "/now — check sources now\n"
            "/send — show new vacancies now\n"
            "/menu — the bottom menu\n"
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
        "no_new": "No new vacancies yet.",
        "announce": "🆕 New vacancies: <b>{count}</b>",
        "btn_show_page": "👀 Show {n}",
        "btn_show_all": "📋 Show all ({n})",
        "sending": "Sending…",
        "menu_main": "🏠 Main menu",
        "menu_filters": "🔎 <b>Filters</b>: what the bot looks for. Pick what to change.",
        "menu_settings": "⚙️ <b>Settings</b>: how and when the bot sends vacancies.",
        "schedule": (
            "⏰ <b>Schedule</b>\n"
            "Mode: {mode}\n"
            "New-vacancy messages at: {times}\n"
            "Quiet hours: {quiet}\n\n"
            "Change the times: /digest 09:00, 13:00, 18:00\n"
            "Quiet hours: /quiet 22:00-08:00 or /quiet off"
        ),
        "reset_ask": "Restore all settings to the starting profile? The interface language stays.",
        "btn_reset_yes": "♻️ Yes, reset",
        "btn_cancel": "Cancel",
        "choose_remote": "🌍 <b>Remote work</b>",
        "choose_format": "🧾 <b>Card format</b>",
        "choose_mode": "📬 <b>Mode</b>\nDigest: a few times a day, one message with the number of new vacancies and \"Show\" buttons. Instant: each vacancy as soon as it is found.",
        "choose_ui": "💬 <b>Bot language</b>",
        "choose_translate": "🌐 <b>Translate to</b> (the \"Translate\" button under a vacancy)",
        "choose_levels": "🎚 <b>Levels</b> (tap to switch on or off)",
        "choose_vacancy_languages": "🗣 <b>Vacancy language</b> (tap to switch on or off)",
        "v_levels_intern": "intern",
        "v_levels_junior": "junior",
        "v_levels_mid": "mid / medior",
        "v_levels_senior": "senior",
        "v_levels_lead": "lead",
        "v_levels_unknown": "level not stated",
        "v_vacancy_languages_cs": "Czech",
        "v_vacancy_languages_en": "English",
        "v_vacancy_languages_unknown": "not detected",
        "cities_now": "📍 <b>Cities</b>: {cities}\nRemote vacancies and ones without a city always pass.\nOther cities: /cities Praha, Brno",
        "btn_only_prague": "📍 Prague only",
        "btn_any_city": "🌍 Any city",
        "instant_header": "",
        "test_intro": "🧪 Simulation: {total} test vacancies, {dups} duplicates, {matched} match the filters. Here they are:",
        "test_skipped": "Filtered out: {items}",
        "status_head": "<b>Status</b>\nVacancies stored: {jobs}\nSent: {sent}, queued: {pending}, filtered out: {skipped}\n"
                       "Translation: {provider}\n\n<b>Sources</b>",
        "status_line": "{icon} {title}: {when}, fetched {fetched}, new {new}{error}",
        "sprint_active": "🏃 Sprint: {name}{words}",
        "sprint_hold": "⏸ Sprint “{name}” is over: vacancies wait in the queue. /send shows them now.",
        "status_never": "not run yet",
        "skills_head": "<b>Skills in vacancies</b>\n⭐ interested: {liked}; 📋 all that passed the filter: {found}\n",
        "skills_line": "{n}. <b>{name}</b>: ⭐ {liked} ({share}%) · 📋 {found}",
        "skills_short": "\nLeft out, only a snippet is known: ⭐ {liked}, 📋 {found}.",
        "skills_empty": "No vacancies with a full text yet.",
        "stats_head": "<b>Vacancies by site</b> ({period})",
        "stats_line": "<b>{title}</b>: sent {sent}, queued {pending}\ncollected {collected}, "
                      "dropped for level or experience {above_level}\n⭐ interested {interested}, ✖️ not interested {not_interested}",
        "stats_total": "Total",
        "stats_days": "{days} days",
        "stats_all": "all time",
        "stats_empty": "No vacancies ({period}).",
        "stats_usage": "Example: /stats 7, /stats 30 or /stats all",
        "status_disabled": "⚪️ {title}: disabled ({reason})",
        "btn_translate": "🌐 Translate",
        "btn_like": "👍 Interested",
        "btn_dislike": "👎 Not interested",
        "btn_liked": "✅ Interested",
        "btn_disliked": "✖️ Not interested",
        "liked_saved": "Saved: interested",
        "disliked_saved": "Saved: not interested",
        "disliked_removed": "Removed: not interested",
        "liked_removed": "Saved to /liked and removed from the chat",
        "btn_undo": "↩️ Undo decision",
        "decision_undone": "Decision undone",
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
        ("menu", "Меню"),
        ("digest", "Коли писати про нові вакансії"),
        ("quiet", "Тихі години"),
        ("format", "Формат повідомлень"),
        ("status", "Джерела: останній запуск"),
        ("stats", "Скільки вакансій дав кожен сайт"),
        ("skills", "Які навички просять найчастіше"),
        ("now", "Перевірити джерела зараз"),
        ("send", "Нові вакансії зараз"),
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
        ("menu", "Menu"),
        ("digest", "When to report new vacancies"),
        ("quiet", "Quiet hours"),
        ("format", "Message format"),
        ("status", "Sources: last run"),
        ("stats", "Vacancies from each site"),
        ("skills", "Most wanted skills"),
        ("now", "Check sources now"),
        ("send", "New vacancies now"),
        ("liked", "Interesting vacancies"),
        ("test", "Test vacancies"),
        ("help", "All commands"),
    ],
}


def t(lang: str, key: str, **kwargs) -> str:
    table = TEXTS.get(lang) or TEXTS["uk"]
    template = table.get(key, TEXTS["uk"].get(key, key))
    return template.format(**kwargs) if kwargs else template
