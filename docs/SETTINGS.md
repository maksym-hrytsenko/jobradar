# Налаштування

Налаштування пошуку й доставки змінюються командами бота й зберігаються в базі (`settings.preferences`). Змінні процесу — у `.env`. Які джерела працюють і як часто — у `config/sources.toml` (після зміни перезапустити бота).

## Стартовий профіль

| Налаштування | Значення за замовчуванням |
|---|---|
| Тема в назві (`/include`) | ai, ml, mlops, ml ops, llmops, llm, genai, gen ai, generative ai, generativní ai, machine learning, deep learning, strojové učení, umělá inteligence, umělou inteligenci, umělé inteligence, rag, agentic, nlp |
| Роль у назві (`/roles`) | engineer, engineers, engineering, developer, developers, inženýr, inženýrka, inženýři, vývojář, vývojářka, vývojáři, programátor, programátorka, builder, intern, internship, trainee, stážista, stážistka, stáž, student, studentka |
| Стек (`/stack`), потрібно 2 слова | llm, rag, langchain, langgraph, llamaindex, pytorch, tensorflow, hugging face, mlflow, kubeflow, sagemaker, vertex ai, azure ml, vector database, embeddings, openai, claude, gemini, ai agents, agentic, prompt engineering, fine-tuning, mcp, vllm, mlops, machine learning |
| Виключення (`/exclude`) | senior, sr, lead, head of, principal, staff, architect, architekt, expert, director, manager, vice president, sales, obchodní, obchodník, account manager, marketing, recruiter, ai ok, php, laravel, security, cybersecurity, cyber, secops, devsecops, kyberbezpečnost, kybernetické, kybernetická, bezpečnost, bezpečnosti, bezpečnostní, computer vision, vision, perception, data engineer, data engineers, data engineering, datový inženýr, datová inženýrka, data analyst, data analytics, analyst, analytics, analytik, analytička, business intelligence, bi developer, databricks |
| Рівні | intern, junior, unknown |
| Досвід (`max_years`) | до 1 року: вакансії, що вимагають 2+ років досвіду («2+ years of experience», «3 roky praxe»), не проходять (`experience:<N>y`) |
| Міста | Praha (віддалені й без міста проходять завжди) |
| Віддалено | так, разом з офісом (`any`) |
| Мова вакансій | cs, en, unknown |
| Пошук в описі | ні |
| Режим | дайджест: о 09:00, 13:00 і 18:00 (час Праги) повідомлення з кількістю нових вакансій і кнопками |
| Тихі години | 22:00–08:00 |
| Формат | розширений |
| Переклад на | українську |
| Інтерфейс | українська |
| Кнопка «Переглянути N» | 10 вакансій |

`/reset` повертає цей профіль (мова інтерфейсу зберігається).

### Звідки цей профіль

Профіль націлено на AI Engineer, MLOps і прикладну LLM-інженерію (junior і без указаного рівня). Його перевірено 3.12.2026 на 884 унікальних чеських вакансіях (Jobs.cz за цільовими запитами, StartupJobs, сайти компаній, Úřad práce):

- проходить 51 вакансія, майже всі за темою: AI Engineer / MLOps, Junior AI Engineer, AI Platform Engineer, GenAI/LLM Application Developer, Python Developer для RAG-команди, QA & AI Engineer;
- правило стеку додає інженерні ролі без «AI» в назві, але з відповідним стеком в описі (Back-end/DevOps Engineer з LLM, LangChain і OpenAI);
- відсіюються senior, lead і architect, продажі й маркетинг, «AI OK» (дозвіл користуватися AI, а не робота з AI), аналітики, консультанти й «Specialist» без інженерної ролі;
- 4.12.2026 за побажанням власника додано: лише Прага, без кібербезпеки (security, kyberbezpečnost…) і комп'ютерного зору; на тих самих даних проходить 45 вакансій;
- в описах AI-вакансій найчастіше згадуються: LLM (33 %), Python (30 %), Claude (25 %), RAG, агенти, AWS/Azure, CI/CD, Docker/Kubernetes, LangChain, MLflow.

## Як працює фільтр

Порядок перевірок (`filters.py`), перша невдала зупиняє:

1. **Виключення** шукаються лише в заголовку (в описах часто пишуть «senior colleagues»). Посади з даними (Data Engineer, Data Analytics, Analyst, BI) виключено з 5.12.2026: у них ШІ лише інструмент, а не суть роботи. Профіль, збережений раніше, отримує ці слова автоматично (`profile_version`); `/remove` прибирає будь-яке з них.
2. **Рівень** вакансії має бути серед вибраних. `unknown` — рівень не вказано; прибирати його не радимо, бо так зникне більшість вакансій. Рівень визначається за порядком (з 15.12.2026): заголовок (також «Engineer II» — medior, «Engineer III» — senior, «Supervisor»); рівень, який опис прямо називає для цієї роботи («As a Senior Engineer, you…», «Career Level: Senior», «Hledáme zkušeného vývojáře», «are you an experienced engineer»); позначка самого сайту (StartupJobs, Jobstack, LinkedIn); слова junior чи стажування в описі. Просте «senior» в описі нічого не означає: «budeš pracovat se seniorním kolegou» пишуть і для junior.
   **Досвід.** Якщо в описі вимагають більше `max_years` років досвіду (за замовчуванням 1, тобто «2+ years of experience», «min. 3 roky praxe» не проходять), вакансія не проходить (`experience:<N>y`). Роки рахуються поруч зі словом про досвід або як нижня межа («10+ let», «aspoň 4 roky»); «několik let praxe» і «several years of experience» рахуються як 3. Не заважають «20 years on the market», «within 2 years», «maximálně 3 roky», «nemusíš mít roky praxe». Medior (`mid`) прибрано з рівнів 11.12.2026: збережений раніше профіль утрачає його автоматично (`profile_version` 3); `/levels` повертає його. Вакансії в черзі на надсилання перевіряються ще раз перед надсиланням.
3. **Віддалено:** `only` — лише віддалені, `exclude` — без віддалених, `any` — усі.
4. **Міста.** Віддалені вакансії проходять незалежно від міста; вакансії з невідомим містом теж проходять (краще зайве повідомлення, ніж пропущена вакансія).
5. **Мова вакансії** (`cs`, `en`, `unknown`).
6. **Роль.** У заголовку має бути слово ролі (`/roles`: engineer, developer, vývojář, intern…): так «AI Governance Specialist» чи «AI Sales Manager» не проходять. Порожній список ролей вимикає цю перевірку.
7. **Тема.** Вакансія проходить, якщо в заголовку є слово теми (`/include`: ai, ml, mlops, llm, rag…). З `/description on` слова теми шукаються ще й в описі. Регістр, діакритика й дефіси не важливі: «ml engineer» знайде «ML-Engineer», «stazista» знайде «Stážista».
8. **Стек.** Якщо слова теми в заголовку немає, вакансія все одно проходить, коли в її навичках і описі є щонайменше `stack_min` слів стеку (`/stack`, за замовчуванням 2): «Python Developer», що будує RAG на LangChain і OpenAI. Але якщо інструментів даних (Spark, ETL, Airflow, dbt, Databricks, Snowflake, Kafka, Power BI…) в описі не менше, ніж слів стеку, вакансія не проходить (`data-stack`): це робота з даними, де ШІ лише інструмент.
9. Якщо збіглися лише слова рівня (junior, internship, …), а технічних навичок у вакансії не знайдено, вона не проходить.

Після зміни слів, рівнів, міст чи мови бот повертає в чергу вакансії за останні 3 дні, які тепер підходять.

## Команди

| Команда | Значення | Приклад |
|---|---|---|
| `/include` | слова теми через кому; слово переноситься з виключень, якщо було там | `/include computer vision, nlp` |
| `/roles` | слова ролі в заголовку | `/roles analyst` |
| `/stack` | слова стеку; число — скільки їх потрібно | `/stack dvc, feast`, `/stack 3` |
| `/exclude` | виключення (у заголовку) | `/exclude senior, sap` |
| `/remove` | прибирає слово з усіх списків | `/remove nlp` |
| `/keywords` | показати всі списки | |
| `/levels` | `intern junior mid senior lead unknown` | `/levels intern junior unknown` |
| `/cities` | міста через кому або `all` | `/cities Praha, Brno` |
| `/remote` | `any` / `only` / `exclude` | `/remote any` |
| `/vlang` | `cs en unknown` | `/vlang en unknown` |
| `/description` | `on` / `off` | |
| `/mode` | `digest` / `instant` | |
| `/digest` | один або кілька часів `ГГ:ХХ` (і вмикає режим дайджесту) | `/digest 09:00, 13:00, 18:00` |
| `/quiet` | `ГГ:ХХ-ГГ:ХХ` або `off` | `/quiet 23:00-07:30` |
| `/format` | `full` / `short` | |
| `/translate` | `uk en cs ru de pl` | `/translate uk` |
| `/ui` | `uk` / `en` | |
| `/pause`, `/resume` | вакансії збираються, але не надсилаються | |
| `/stats` | скільки вакансій дав кожен сайт: надіслано, у черзі, зібрано, відсіяно за рівнем чи досвідом, «цікавить» і «не цікавить»; за 30 днів, за вказану кількість днів або `all` | `/stats 7` |
| `/skills` | у скількох вакансіях згадано кожну навичку: серед «Цікавить» і серед усіх, що пройшли фільтр; число — скільки рядків показати (30). Рахується з текстів щоразу, за словником `normalize/skills.py`; вакансії, від яких відомий лише уривок, не враховуються | `/skills 50` |

**Дайджест** — у кожен із вказаних часів бот надсилає одне повідомлення «🆕 Нових вакансій: N» з кнопками «👀 Переглянути 10» і «📋 Переглянути все». Самі картки приходять лише після натискання; якщо після «Переглянути 10» лишилися ще, з'являється нове повідомлення з рештою. Попереднє повідомлення з кількістю бот видаляє, тож у чаті завжди одне актуальне. Час, що припадає на тихі години, пропускається. Те саме повідомлення можна викликати будь-коли: кнопка «🆕 Нові вакансії» або `/send`. **Одразу** (`instant`): нові вакансії надсилаються протягом хвилини після перевірки джерела; у тихі години чекають їхнього кінця.

## Меню

Під полем введення завжди є меню (як в інших ботах власника); кожен розділ має свої кнопки й «🏠 Головне меню» для повернення (`bot/menu.py`):

| Розділ | Кнопки |
|---|---|
| Головне | 🆕 Нові вакансії · ⭐ Цікаві · 🔎 Фільтри · ⏰ Розклад · 📊 Стан · 📈 Сайти · 🔄 Перевірити зараз · ⚙️ Налаштування · 🧠 Навички · ❓ Довідка |
| 🔎 Фільтри | 🔎 Слова пошуку · 📍 Міста · 🎚 Рівні · 🌍 Віддалено · 🗣 Мова вакансій · 📋 Усі налаштування |
| ⚙️ Налаштування | 📬 Режим · 🧾 Формат · 🌐 Переклад · 💬 Мова бота · ⏸ Пауза · ▶️ Продовжити · ♻️ Скинути · 🧪 Тест |

Налаштування з кількома варіантами (віддалено, режим, формат, мова бота, мова перекладу) відкривають повідомлення з кнопкою на кожен варіант; рівні й мова вакансій — перемикачі ✅/▫️; міста — «Лише Прага» або «Будь-яке місто». Слова пошуку, інші міста й час розсилки змінюються командами, які бот показує поруч. «♻️ Скинути» спершу перепитує.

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
| `PROXY_URL` | ні | проксі для сайтів із `PROXY_HOSTS`; на сервері `http://127.0.0.1:40000` (Cloudflare WARP) |
| `PROXY_HOSTS` | ні | сайти через кому, разом із піддоменами; на сервері `jobs.cz` |

## `config/sources.toml`

Для кожного джерела: `enabled`, `interval_min` (хвилини між запусками) і власні параметри: `max_details` і `extra_slug_words` для StartupJobs, `companies` і `location_words` для сайтів компаній, `host`, `location`, `max_queries` для Jooble, `queries`, `max_queries` для Jobs.cz. Секція `[http]`: `min_interval` — мінімальна пауза між запитами до одного сайту.
