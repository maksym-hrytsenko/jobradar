# Налаштування

Налаштування пошуку й доставки змінюються командами бота й зберігаються в базі (`settings.preferences`). Змінні процесу — у `.env`. Які джерела працюють і як часто — у `config/sources.toml` (після зміни перезапустити бота).

## Стартовий профіль

| Налаштування | Значення за замовчуванням |
|---|---|
| Слова для пошуку | ai engineer, ml engineer, machine learning, mlops, llm, genai, data engineer, data scientist, devops, python, internship, trainee, junior |
| Виключення | senior, lead, head of, principal, sales, obchodní, account manager |
| Рівні | intern, junior, mid, unknown |
| Міста | будь-яке |
| Віддалено | так, разом з офісом (`any`) |
| Мова вакансій | cs, en, unknown |
| Пошук в описі | ні |
| Режим | дайджест о 09:00 (час Праги) |
| Тихі години | 22:00–08:00 |
| Формат | розширений |
| Переклад на | українську |
| Інтерфейс | українська |
| Ліміт дайджесту | 40 повних карток, решта коротким списком |

`/reset` повертає цей профіль (мова інтерфейсу зберігається).

## Як працює фільтр

Порядок перевірок (`filters.py`), перша невдала зупиняє:

1. **Виключення** шукаються лише в заголовку (в описах часто пишуть «senior colleagues»).
2. **Рівень** вакансії має бути серед вибраних. `unknown` — рівень не вказано; прибирати його не радимо, бо так зникне більшість вакансій.
3. **Віддалено:** `only` — лише віддалені, `exclude` — без віддалених, `any` — усі.
4. **Міста.** Віддалені вакансії проходять незалежно від міста; вакансії з невідомим містом теж проходять (краще зайве повідомлення, ніж пропущена вакансія).
5. **Мова вакансії** (`cs`, `en`, `unknown`).
6. **Слова для пошуку** шукаються в заголовку й навичках (навички витягуються також з опису). З `/description on` — ще й у тексті опису. Регістр, діакритика й дефіси не важливі: «ml engineer» знайде «ML-Engineer», «stazista» знайде «Stážista».
7. Якщо збіглися лише слова рівня (junior, internship, trainee, …), а технічних навичок у вакансії не знайдено, вона не проходить: так «Junior Marketing Specialist» не потрапляє в добірку.

Після зміни слів, рівнів, міст чи мови бот повертає в чергу вакансії за останні 3 дні, які тепер підходять.

## Команди

| Команда | Значення | Приклад |
|---|---|---|
| `/include` | слова або фрази через кому; слово переноситься з виключень, якщо було там | `/include computer vision, nlp` |
| `/exclude` | так само для виключень | `/exclude senior, sap` |
| `/remove` | прибирає з обох списків | `/remove python` |
| `/keywords` | показати обидва списки | |
| `/levels` | `intern junior mid senior lead unknown` | `/levels intern junior unknown` |
| `/cities` | міста через кому або `all` | `/cities Praha, Brno` |
| `/remote` | `any` / `only` / `exclude` | `/remote any` |
| `/vlang` | `cs en unknown` | `/vlang en unknown` |
| `/description` | `on` / `off` | |
| `/mode` | `digest` / `instant` | |
| `/digest` | час `ГГ:ХХ` (і вмикає режим дайджесту) | `/digest 08:30` |
| `/quiet` | `ГГ:ХХ-ГГ:ХХ` або `off` | `/quiet 23:00-07:30` |
| `/format` | `full` / `short` | |
| `/translate` | `uk en cs ru de pl` | `/translate uk` |
| `/ui` | `uk` / `en` | |
| `/pause`, `/resume` | вакансії збираються, але не надсилаються | |

**Дайджест** приходить раз на день у вказаний час: заголовок «📬 Дайджест» зі звуком, картки — без звуку. Якщо час дайджесту припадає на тихі години, усе приходить без звуку. **Одразу** (`instant`): нові вакансії надсилаються протягом хвилини після перевірки джерела; у тихі години чекають їхнього кінця.

## Змінні середовища (`.env`)

| Змінна | Обов'язкова | Значення |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | так | токен від @BotFather |
| `TELEGRAM_OWNER_ID` | так | ваш числовий Telegram ID; бот відповідає лише йому |
| `TRANSLATOR` | ні | `auto` (за замовчуванням), `deepl`, `claude`, `none` |
| `DEEPL_API_KEY` | ні | ключ DeepL API Free (закінчується на `:fx`) або Pro |
| `ANTHROPIC_API_KEY` | ні | лише для `TRANSLATOR=claude`; потрібна опція `pip install -e .[ai]` |
| `CLAUDE_MODEL` | ні | `claude-haiku-5-5` |
| `AI_DAILY_BUDGET_USD` | ні | жорсткий денний ліміт платних викликів, `0.20` |
| `JOOBLE_API_KEY` | ні | вмикає джерело Jooble |
| `TZ_NAME` | ні | `Europe/Prague`; час дайджесту й тихих годин |
| `LOG_LEVEL` | ні | `INFO` |
| `LOG_FORMAT` | ні | `text` або `json` |
| `HTTP_USER_AGENT` | ні | User-Agent для сайтів |
| `DATA_DIR` | ні | тека бази, `./data` |
| `SOURCES_FILE` | ні | `./config/sources.toml` |
| `SIMULATE` | ні | `1` — замість реальних сайтів вигадані вакансії |

## `config/sources.toml`

Для кожного джерела: `enabled`, `interval_min` (хвилини між запусками) і власні параметри: `max_details` і `extra_slug_words` для StartupJobs, `companies` і `location_words` для сайтів компаній, `host`, `location`, `max_queries` для Jooble, `queries`, `max_queries` для Jobs.cz. Секція `[http]`: `min_interval` — мінімальна пауза між запитами до одного сайту.
