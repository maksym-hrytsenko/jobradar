# Розгортання

Два варіанти: **systemd** (як інші боти на сервері: користувач `bot`, тека `/home/bot/<app>`) або **Docker Compose**. Потрібні Python 3.11+ (рекомендовано 3.13), `git`, `sqlite3` (для бекапів), вихід в інтернет. Вхідні порти не потрібні: бот сам опитує Telegram.

Репозиторій приватний, тож серверу потрібен доступ до нього: deploy key (GitHub → репозиторій → *Settings → Deploy keys*, лише читання) з адресою `git@github.com:maksym-hrytsenko/jobradar.git`, або той самий спосіб, що й для інших ботів на сервері.

## Варіант 1: systemd

Перше встановлення (від root):

```sh
sudo -u bot -H git clone https://github.com/maksym-hrytsenko/jobradar.git /home/bot/jobradar
cd /home/bot/jobradar
sudo -u bot -H cp .env.example .env
sudo -u bot -H nano .env          # TELEGRAM_BOT_TOKEN, TELEGRAM_OWNER_ID, за бажання ключі перекладу
chmod 600 .env
bash deploy/deploy.sh             # venv, залежності, перевірка джерел, systemd, health check
```

Оновлення до нової версії: `bash /home/bot/jobradar/deploy/deploy.sh` (або `deploy.sh v0.2.0` для тегу). Скрипт:

1. робить бекап бази `data/jobradar.db` у `data/backups/` (зберігає 7 останніх);
2. перемикає код на `origin/main` (або вказаний тег);
3. встановлює залежності (з опцією `[ai]`, якщо в `.env` стоїть `TRANSLATOR=claude`);
4. запускає `jobradar check-sources` — один прохід по джерелах із сервера, нічого не зберігає;
5. копіює `deploy/jobradar.service` у systemd і перезапускає бота;
6. через хвилину перевіряє `systemctl is-active` і `jobradar healthcheck`; якщо бот нездоровий, показує останні 30 рядків логу й завершується з помилкою.

Unit `deploy/jobradar.service`: користувач `bot`, `Restart=always`, файлова система лише для читання, крім `data/`, `MemoryMax=250M`.

## Варіант 2: Docker Compose

```sh
git clone https://github.com/maksym-hrytsenko/jobradar.git && cd jobradar
cp .env.example .env && nano .env
mkdir -p data && sudo chown 1000:1000 data   # контейнер працює від uid 1000
docker compose up -d --build
docker compose logs -f
```

Для перекладу через Claude: у `docker-compose.yml` встановити `EXTRAS: "[ai]"` і перезібрати. Стан контейнера (`healthy`/`unhealthy`) показує `docker ps`: усередині працює той самий `jobradar healthcheck`.

## Змінні середовища

Повний список: [SETTINGS.md → Змінні середовища](SETTINGS.md#змінні-середовища-env). Приклад без секретів: [`.env.example`](../.env.example). Обов'язкові лише `TELEGRAM_BOT_TOKEN` і `TELEGRAM_OWNER_ID`. Секрети живуть лише в `.env` на сервері (права `600`), не в репозиторії й не в логах: токен і ключі маскуються в логах (`logging_setup.RedactFilter`).

## Перевірка здоров'я

- `jobradar healthcheck` — код 0, якщо планувальник записав «серцебиття» не пізніше ніж 5 хв тому; друкує останній запуск і помилку кожного джерела.
- У боті: `/status` — джерела (🟢 працює, 🔴 помилка з текстом, ⚪️ вимкнено чи ще не запускалося), скільки вакансій у базі, надіслано, у черзі, відфільтровано.
- `jobradar check-sources [назва …]` — ручна перевірка джерел із сервера.

Приклад перевірки за розкладом (cron від root, повідомлення в журнал):

```sh
*/10 * * * * sudo -u bot /home/bot/jobradar/.venv/bin/jobradar healthcheck >/dev/null || systemctl restart jobradar
```

## Логи

- systemd: `journalctl -u jobradar -f`, за добу: `journalctl -u jobradar --since "24 hours ago"`.
- Docker: `docker compose logs -f --tail 200` (ротація 3×10 МБ у `docker-compose.yml`).
- Формат: `LOG_FORMAT=text` (читабельний) або `json` (рядок JSON на подію, зручно для `jq`). Рівень: `LOG_LEVEL=INFO`.
- Що пишеться: старт, кожен запуск джерела (`source done source=mpsv fetched=940 new=12 matched=3 seconds=2.1`), блокування джерела (`source blocked`), доставка (`delivered sent=8`), переклади (без тексту), помилки з трасуванням.

## Дані й бекапи

- Уся інформація в `data/jobradar.db` (SQLite, режим WAL). Росте приблизно на 2–5 МБ на місяць.
- `deploy.sh` робить бекап перед кожним оновленням. Ручний бекап: `sqlite3 data/jobradar.db ".backup data/backups/manual.db"`.
- Перенесення на інший сервер: скопіювати `.env` і `data/jobradar.db`.

## Перший запуск

1. Напишіть боту `/start`: він збереже стартовий профіль.
2. `/test` покаже, як виглядатимуть повідомлення й що відсіють фільтри.
3. Бот одразу запустить усі джерела (StartupJobs перший раз ~3 хв). У режимі дайджесту перша добірка прийде о 09:00; `/send` надішле накопичене одразу.
4. Перший прохід бачить усі поточні вакансії (сотні), тож перший дайджест великий: 40 повних карток, решта коротким списком. Далі приходять лише нові.
