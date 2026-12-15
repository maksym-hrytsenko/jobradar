# Job Radar

[English version](README.md)

Особистий Telegram-бот, який збирає вакансії з чеських сайтів і надсилає ті, що підходять під профіль: AI Engineer, ML Engineer, MLOps, Data, DevOps, Python, стажування (internship, trainee) і junior-позиції. Telegram: [@jobradar_daily_bot](https://t.me/jobradar_daily_bot).

Бот відповідає лише своєму власнику (`TELEGRAM_OWNER_ID`), іншим не відповідає взагалі.

## Що вміє перша версія

- **Збирає вакансії** з Jobs.cz (і через нього Prace.cz), StartupJobs.cz, Jobstack.it, Jooble, Hiringly, LinkedIn (публічний пошук без акаунта, за рішенням власника), кар'єрних сторінок компаній через публічні API (Greenhouse, Lever, Workable, Recruitee, SmartRecruiters). Úřad práce реалізовано, але вимкнено. Чому так і що пропущено: [docs/SOURCES.md](docs/SOURCES.md).
- **Нормалізує** заголовок, компанію, місто, формат роботи (офіс, гібрид, віддалено), навички, рівень, тип зайнятості, зарплату, мову вакансії, дату й джерело.
- **Прибирає дублікати**: та сама вакансія з двох сайтів приходить одним повідомленням з позначкою «також: …».
- **Фільтрує** за темою й роллю в назві (AI Engineer, MLOps, LLM…), стеком в описі (LangChain, PyTorch, MLflow…), виключеннями, рівнями, містами, віддаленою роботою й мовою. Стартовий профіль підібрано на реальних чеських вакансіях ([SETTINGS.md](docs/SETTINGS.md#звідки-цей-профіль)); усе змінюється командами бота.
- **Надсилає** кілька разів на день (09:00, 13:00, 18:00) одне повідомлення з кількістю нових вакансій і кнопками «Переглянути 10» / «Переглянути все», або кожну вакансію одразу. Тихі години, розширений або короткий формат; одна вакансія не приходить двічі.
- **Меню** внизу екрана з розділами «Фільтри» й «Налаштування»; варіанти налаштувань — кнопками.
- **Перекладає опис** за кнопкою «🌐 Переклад» (DeepL Free або Claude Haiku), з кешем.
- **Кнопки «👍 Цікавить» і «👎 Не цікавить»** записують рішення в базу й прибирають картку з чату (Telegram дозволяє це протягом 48 год), тож у чаті лишаються лише неперевірені вакансії. Ті, що цікавлять: `/liked`.
- **Тестовий режим** із вигаданими вакансіями: `/test` у боті, `jobradar simulate` у терміналі або `SIMULATE=1`.

## Швидкий старт (локально)

```sh
git clone https://github.com/maksym-hrytsenko/jobradar.git
cd jobradar
make install                 # .venv + залежності + pytest
cp .env.example .env         # впишіть TELEGRAM_BOT_TOKEN і TELEGRAM_OWNER_ID
make test                    # тести без мережі
.venv/bin/jobradar simulate     # як виглядатимуть повідомлення (без Telegram і сайтів)
.venv/bin/jobradar check-sources  # один прохід по реальних джерелах, нічого не зберігає
make run                     # запуск бота
```

Як створити бота й де взяти кожен ключ: [docs/BOTFATHER.md](docs/BOTFATHER.md). Розгортання на сервері (systemd або Docker): [docs/DEPLOY.md](docs/DEPLOY.md).

## Команди бота

| Команда | Що робить |
|---|---|
| `/settings` | усі налаштування |
| `/keywords` | слова для пошуку й виключення |
| `/include mlops, ml engineer` | додати слова для пошуку |
| `/exclude senior, sales` | додати виключення |
| `/remove nlp` | прибрати слово з усіх списків |
| `/levels intern junior mid unknown` | рівні |
| `/cities Praha, Brno` / `/cities all` | міста |
| `/remote any\|only\|exclude` | віддалена робота |
| `/vlang cs en unknown` | мова вакансій |
| `/description on\|off` | шукати слова також в описі |
| `/mode digest\|instant` | дайджест чи одразу |
| `/digest 09:00, 13:00, 18:00` | коли писати про нові вакансії |
| `/quiet 22:00-08:00` / `/quiet off` | тихі години |
| `/format full\|short` | формат повідомлень |
| `/translate uk` | мова перекладу |
| `/ui uk\|en` | мова інтерфейсу |
| `/pause`, `/resume` | призупинити чи відновити надсилання |
| `/status` | стан джерел і лічильники |
| `/stats 30` | скільки вакансій дав кожен сайт за вказану кількість днів (`all` — за весь час) |
| `/skills` | у скількох вакансіях згадано кожну навичку: серед «Цікавить» і серед усіх |
| `/now` | перевірити джерела зараз |
| `/send` | показати нові вакансії зараз |
| `/menu` | меню внизу екрана |
| `/liked` | вакансії з позначкою «цікавить» |
| `/test` | тестові вакансії |
| `/reset` | стартові налаштування |

Детально про кожне налаштування: [docs/SETTINGS.md](docs/SETTINGS.md).

## Документація

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): модулі, потік даних, як додати джерело, як вбудуються відгуки на вакансії
- [docs/SOURCES.md](docs/SOURCES.md): джерела, robots.txt, умови використання, частота, якість даних
- [docs/DATA_FORMAT.md](docs/DATA_FORMAT.md): поля вакансії й таблиці бази
- [docs/SETTINGS.md](docs/SETTINGS.md): налаштування бота й змінні `.env`
- [docs/DEPLOY.md](docs/DEPLOY.md): деплой, перевірка здоров'я, логи, бекапи
- [docs/COSTS.md](docs/COSTS.md): вартість ШІ й перекладу, навантаження, ліміти Telegram і джерел
- [docs/ROADMAP.md](docs/ROADMAP.md): що далі
- [docs/BOTFATHER.md](docs/BOTFATHER.md): дані для BotFather і ключі
- [CLAUDE.md](CLAUDE.md): правила розробки

## Структура

```
src/jobradar/
  sources/      джерела (один файл на джерело, реєстр @register)
  normalize/    поля: рівень, місто, навички, зарплата, мова
  dedup.py      дублікати між сайтами
  filters.py    відповідність профілю
  pipeline.py   джерело -> нормалізація -> база -> фільтр -> черга
  delivery/     Telegram API, формат повідомлень, дайджест/одразу
  bot/          команди, кнопки, тексти
  translate.py  переклад за кнопкою
  storage/      SQLite
  http.py       ввічливі запити (robots.txt, паузи, без обходу блокувань)
config/sources.toml   які джерела ввімкнені й як часто
deploy/               systemd і скрипт деплою
tests/                тести (без мережі)
```
