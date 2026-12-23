# Формат даних

## Нормалізована вакансія (`models.Job`)

| Поле | Тип | Приклад | Звідки |
|---|---|---|---|
| `title` | текст | `Junior ML Engineer` | джерело; HTML-сутності розкодовані |
| `company` | текст | `Neuronka s.r.o.` | джерело |
| `city` | текст або `""` | `Praha` | одне з 13 міст за словником (`normalize/fields.py: CITIES`); Prague → Praha |
| `location` | текст | `Praha – Karlín` | як у джерелі, для показу |
| `work_mode` | `onsite` / `hybrid` / `remote` / `unknown` | `hybrid` | структуровані дані джерела, інакше слова в заголовку, локації й описі |
| `level` | `intern` / `junior` / `mid` / `senior` / `lead` / `unknown` | `junior` | заголовок; далі рівень, прямо названий в описі («As a senior engineer, you…», «Career Level: Senior», «hledáme zkušeného…»); далі позначка сайту; слова intern і junior в описі |
| `employment` | список: `full_time`, `part_time`, `contract`, `internship`, `temporary` | `["full_time"]` | schema.org `employmentType`, коди Úřad práce, слова (HPP, IČO, DPP…) |
| `skills` | список, до 12 | `["Python", "PyTorch"]` | словник `normalize/skills.py` + навички від джерела |
| `salary` | `{min, max, currency, period}` або немає | `{55000, 75000, "CZK", "month"}` | структуровані дані або текст «45 000 – 65 000 Kč / měsíc» |
| `language` | `cs` / `en` / `unknown` | `cs` | частота службових слів і чеських літер |
| `posted_at` | дата або немає | `2026-11-30` | джерело |
| `url` | адреса | | джерело |
| `source`, `source_id` | | `startupjobs`, `95223` | |
| `description` | простий текст, до 20 000 символів | | HTML перетворено на текст |
| `dedup_key` | `компанія\|заголовок` | `neuronka\|junior ml engineer` | `dedup.py` |
| `extra` | JSON | `{"isco": "25121"}` | службові дані джерела |

Значення `source`: `mpsv`, `startupjobs`, `jobstack`, `ats`, `jooble`, `hiringly`, `jobscz`, `linkedin`, `simulator`.

## База даних (`data/jobradar.db`, SQLite)

| Таблиця | Ключ | Вміст |
|---|---|---|
| `jobs` | `id`; `dedup_key` унікальний | одна унікальна вакансія, усі поля вище; `first_seen`, `last_seen` |
| `job_links` | `(source, source_id)` | кожне оголошення на кожному сайті → `job_id`; дублікати з інших сайтів |
| `deliveries` | `job_id` | `status` (`pending`, `sent`, `skipped`), `reason` (чому відфільтровано), `matched` (слова, що збіглися), `sent_at`, `message_id` |
| `decisions` | `job_id` | `interested` / `not_interested`, `decided_at` |
| `translations` | `(job_id, lang)` | текст перекладу, провайдер |
| `settings` | `key` | JSON: `preferences`, `telegram_offset`, `last_digest_slot` (останній оголошений час, `2026-12-04 13:00`), `announce_message_id` (повідомлення з кількістю, яке замінюється), `heartbeat` |
| `source_runs` | `source` | останній запуск, останній успіх, помилка, скільки отримано й нових |
| `ai_usage` | `(day, provider)` | символи (DeepL) або токени (Claude), вартість у USD, кількість викликів |

Причини в `deliveries.reason`: `match`, `exclude:<слово>`, `level:<рівень>`, `experience:<N>y` (вакансія вимагає більше років досвіду, ніж `max_years`), `city:<місто>`, `remote-only:<формат>`, `remote-excluded`, `language:<мова>`, `no-include-match`, `level-word-only` (збіг лише за словом рівня, без технічних навичок), `requeued`, `at-send:<причина>`.

Схема змінюється лише новою міграцією в `storage/db.py: SCHEMA` (номер у `PRAGMA user_version`).

Міграції: v1 — усі таблиці; v2 — посилання вакансій Úřad práce (`mpsv`) у `jobs.url` і `job_links.url` переписано на нову адресу порталу `up.gov.cz/volna-mista-v-cr#/volna-mista-detail/<id>`.

Корисні запити:

```sql
-- чому вакансії відфільтровано за останню добу
SELECT reason, COUNT(*) FROM deliveries WHERE queued_at > datetime('now','-1 day') GROUP BY 1 ORDER BY 2 DESC;
-- вакансії з кількох сайтів
SELECT j.title, GROUP_CONCAT(l.source) FROM jobs j JOIN job_links l ON l.job_id = j.id GROUP BY j.id HAVING COUNT(*) > 1;
```

## Експорт (`jobradar export`)

Друкує JSON у stdout; базу відкриває лише для читання, тож команду можна запускати під час роботи бота.

```json
{"version": 2, "exported_at": "2026-12-08T12:00:00+00:00",
 "sprint": {"id": "…", "name": "…", "active": true, "include": [], "exclude": [], "changed_at": "…"},
 "vacancies": [{
  "id": 17, "title": "…", "company": "…", "city": "Praha", "location": "…", "work_mode": "hybrid",
  "level": "junior", "language": "en", "posted_at": null, "url": "https://…", "source": "startupjobs",
  "description": "…", "decided_at": "2026-12-08T09:12:00+00:00",
  "employment": ["full_time"], "skills": ["Python"],
  "salary": {"min": 50000, "max": 70000, "currency": "CZK", "period": "month"},
  "links": [{"source": "startupjobs", "url": "https://…"}]}],
 "found": [{"id": 17, "title": "…", "company": "…", "source": "startupjobs", "level": "junior", "language": "en",
  "url": "https://…", "found_at": "…", "decision": "interested", "decided_at": "…", "seniority": null}]}
```

- `vacancies`: лише «цікавить», повні дані. `description` може бути порожнім.
- `found`: усе, що пройшло фільтр; `decision`: `interested`, `not_interested` або `null`. `seniority`: чому вакансія вища за рівень власника за поточними налаштуваннями: `level:mid`, `level:senior`, `level:lead` або `experience:<N>y` (вимагає більше ніж `max_years` років досвіду); рахується щоразу заново за чинними правилами, також для вакансій, збережених раніше; `null`, якщо не вища. За цим полем Vidhuk переносить такі вакансії в «Не цікавить».
- `sprint`: `null`, якщо спринт ніколи не задавали.
- `version` зростає, коли поле зникає чи змінює зміст.

## Спринт (`jobradar sprint`)

Читає з stdin JSON `{"id", "name", "active", "include": [], "exclude": []}` і зберігає в `settings.sprint`.

- Спринт не задано: бот працює як звичайно.
- `active: true`: вакансії надсилаються. `include` (якщо не порожній) замінює слова теми, `exclude` додається до виключень; збережені налаштування бота не змінюються.
- `active: false`: вакансії збираються й лишаються в черзі. `/send` показує їх вручну.
- На старті спринту відфільтроване за час паузи (щонайменше за 3 дні) перевіряється знову з його словами.

## Рішення (`jobradar decide`)

Читає з stdin JSON `[{"id": 123, "decision": "interested"}]`; `decision`: `interested`, `not_interested` або `null` (рішення скасовано). Так застосунок передає рішення, змінені в ньому. Кнопки бота пишуть у ту саму таблицю, тож діє остання зміна. Невідомі `id` пропускаються; друкує `{"stored": N}`.
