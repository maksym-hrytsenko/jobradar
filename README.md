# Job Radar

A personal Telegram bot that collects job vacancies from Czech job sites, normalizes and de-duplicates them, filters them against my profile (AI/ML engineering, MLOps, junior and internship roles in Prague) and sends the ones that fit, a few times a day.

[Українська версія](README.uk.md) · Status: in daily use, running on my Linux server since December 2026.

## What it does

- **Collects** vacancies from seven sources: Jobs.cz (and Prace.cz through it), StartupJobs.cz, Jobstack.it, the Jooble API, Hiringly, LinkedIn public job search (signed-out, no account), and company career pages through public ATS APIs (Greenhouse, Lever, Workable, Recruitee, SmartRecruiters).
- **Normalizes** title, company, city, work mode (office / hybrid / remote), skills, seniority, employment type, salary, language and date.
- **De-duplicates** across sites: the same vacancy from two sites arrives as one message marked "also on: …".
- **Filters** by topic and role words in the title, a tech-stack rule for the description, exclusions, levels (also when only the text names them: "As a Senior Engineer, you will…", "10+ years"), cities, remote work and language. Every verdict has a reason (`match`, `exclude:senior`, `data-stack`…), so a wrong decision is easy to trace and turn into a test.
- **Delivers** a digest at set times (or each vacancy at once), with quiet hours; a vacancy is never sent twice.
- **Feedback buttons:** 👍 saves the vacancy to `/liked`, 👎 marks it as not interesting. The card first shrinks to one line where the decision can still be changed or undone; the next decision deletes it, so the chat holds only unchecked vacancies.
- **Statistics per site** (`/stats`): sent, queued, collected, dropped for level or experience, liked and disliked. **Skill ranking** (`/skills`): in how many liked and matching vacancies each skill is named.
- **Translation on demand** (DeepL Free or Claude Haiku) with a cache and a daily cost budget; every paid call is logged.

Example card (English interface):

```
Junior ML Engineer
🏢 Neuronka s.r.o.
📍 Praha · hybrid
🎚 junior · full-time
💰 55 000–75 000 Kč/mo
🧩 Python, Machine Learning, PyTorch, MLflow, Docker
🗣 Czech
🔗 StartupJobs · posted 01.01.2026
[🌐 Translate]  [👍 Interested]  [👎 Not interested]
```

## Architecture

One Python process (asyncio) with two loops: Telegram long polling and a scheduler that runs due sources and deliveries every minute. Storage is a single SQLite file; no queues, cron or external services.

```mermaid
flowchart LR
    S[sources/*.py<br/>PoliteClient] -->|RawJob| N[normalize/]
    N -->|Job| D[(SQLite<br/>jobs, job_links)]
    D --> F{filters.match}
    F -->|pending| Q[deliveries]
    Q --> T[notifier<br/>digest / instant, quiet hours]
    T --> TG[Telegram card<br/>Translate / 👍 / 👎]
    TG --> H[bot handlers<br/>decisions, translations]
```

Key decisions (details in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), in Ukrainian):

- **Polite scraping only:** public pages, sitemaps, schema.org markup and official APIs; robots.txt, per-host pauses of 2–4 s and `Retry-After` are honored; on 401/403/CAPTCHA a source stops instead of retrying with other headers. Terms of use and robots.txt checks per source are recorded in [docs/SOURCES.md](docs/SOURCES.md).
- **Two-step de-duplication:** an exact key (normalized company + title), then a fuzzy title match within the same company over 45 days; different seniority levels never merge.
- **Filter runs twice:** when a vacancy is stored and again before it is sent (settings may have changed).
- **Skills without AI:** a dictionary of ~60 technologies with synonyms, matched without folding diacritics so the Czech "růst" never becomes Rust. Cheap and predictable.
- **Paid AI only on a button press,** cached, with a daily budget.
- **Minimal dependencies:** `httpx`, `tzdata`; the `anthropic` SDK is optional and imported lazily.

## Tech stack

Python 3.11+ (asyncio), httpx, SQLite, Telegram Bot API (own minimal client), Anthropic API (Claude Haiku) or DeepL, pytest, systemd or Docker.

## Run it

```sh
git clone https://github.com/maksym-hrytsenko/jobradar.git
cd jobradar
make install                    # .venv + dependencies + pytest
cp .env.example .env            # TELEGRAM_BOT_TOKEN and TELEGRAM_OWNER_ID
make test                       # offline tests
.venv/bin/jobradar simulate     # sample messages from simulated vacancies (no Telegram, no network)
.venv/bin/jobradar check-sources  # one pass over the real sources, stores nothing
make run                        # start the bot
```

Docker: `docker compose up -d` (see [docker-compose.yml](docker-compose.yml)). Server deployment with systemd, backups and a health check: [docs/DEPLOY.md](docs/DEPLOY.md).

The bot answers only its owner (`TELEGRAM_OWNER_ID`) in a private chat and ignores everyone else.

## Tests

`make test` runs 158 tests without network access: parsers on fixture pages (invented data in the real page structure), normalization, de-duplication, filters, delivery, bot commands and buttons, translation cache and budget. Real APIs are never called in tests (fake clients, `httpx.MockTransport`).

## Project layout

```
src/jobradar/
  sources/      one file per source, @register registry
  normalize/    fields: level, city, skills, salary, language
  dedup.py      cross-site duplicates
  filters.py    profile match with a reason
  pipeline.py   source -> normalize -> database -> filter -> queue
  delivery/     Telegram API client, message format, digest / instant
  bot/          commands, buttons, texts (Ukrainian and English)
  translate.py  on-demand translation
  storage/      SQLite with migrations
  http.py       polite requests
config/sources.toml   which sources are on and how often
deploy/               systemd unit and deploy script
tests/                offline tests
```

## Documentation

In Ukrainian: [architecture](docs/ARCHITECTURE.md), [sources and their terms](docs/SOURCES.md), [data format](docs/DATA_FORMAT.md), [settings and commands](docs/SETTINGS.md), [deployment](docs/DEPLOY.md), [costs](docs/COSTS.md), [roadmap](docs/ROADMAP.md).
