"""Dynamic bottom reply-keyboard menus.

Each section has its own set of buttons: the main menu after /start, /menu and when leaving a section,
and the "Filters" and "Settings" sections with their own buttons and a way back. Entering or leaving
a section replaces the keyboard by sending a message with `keyboard(<menu>, lang)`.

A reply-keyboard button sends its label as plain text; `action_for` maps a label in either interface
language to an action: "menu:<name>" opens a section, any other action is a command name
(the handler `cmd_<action>`) or a menu-only action handled in `BotHandlers.on_menu`.
A new section is one more entry in `_MENUS`.
"""

from __future__ import annotations

# (Ukrainian label, English label, action)
Button = tuple[str, str, str]

MAIN = "main"
FILTERS = "filters"
SETTINGS = "settings"

BACK: Button = ("🏠 Головне меню", "🏠 Main menu", f"menu:{MAIN}")

_MENUS: dict[str, list[list[Button]]] = {
    MAIN: [
        [("🆕 Нові вакансії", "🆕 New vacancies", "new"), ("⭐ Цікаві", "⭐ Liked", "liked")],
        [("🔎 Фільтри", "🔎 Filters", f"menu:{FILTERS}"), ("⏰ Розклад", "⏰ Schedule", "schedule")],
        [("📊 Стан", "📊 Status", "status"), ("📈 Сайти", "📈 Sites", "stats")],
        [("🔄 Перевірити зараз", "🔄 Check now", "now"), ("⚙️ Налаштування", "⚙️ Settings", f"menu:{SETTINGS}")],
        [("🧠 Навички", "🧠 Skills", "skills"), ("❓ Довідка", "❓ Help", "help")],
    ],
    FILTERS: [
        [("🔎 Слова пошуку", "🔎 Keywords", "keywords"), ("📍 Міста", "📍 Cities", "cities")],
        [("🎚 Рівні", "🎚 Levels", "levels"), ("🌍 Віддалено", "🌍 Remote", "remote")],
        [("🗣 Мова вакансій", "🗣 Vacancy language", "vlang"), ("📋 Усі налаштування", "📋 All settings", "settings")],
        [BACK],
    ],
    SETTINGS: [
        [("📬 Режим", "📬 Mode", "mode"), ("🧾 Формат", "🧾 Format", "format")],
        [("🌐 Переклад", "🌐 Translation", "translate"), ("💬 Мова бота", "💬 Bot language", "ui")],
        [("⏸ Пауза", "⏸ Pause", "pause"), ("▶️ Продовжити", "▶️ Resume", "resume")],
        [("♻️ Скинути", "♻️ Reset", "reset_ask"), ("🧪 Тест", "🧪 Test", "test")],
        [BACK],
    ],
}

_ACTIONS: dict[str, str] = {
    label: action
    for rows in _MENUS.values()
    for row in rows
    for uk, en, action in row
    for label in (uk, en)
}


def keyboard(name: str, lang: str) -> dict:
    index = 1 if lang == "en" else 0
    return {
        "keyboard": [[{"text": button[index]} for button in row] for row in _MENUS[name]],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def action_for(text: str) -> str | None:
    """The action of a menu button label (either language), None for any other text."""
    return _ACTIONS.get(text.strip())
