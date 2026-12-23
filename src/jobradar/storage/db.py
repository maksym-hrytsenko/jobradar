"""SQLite storage. One file (data/jobradar.db), schema migrations by `PRAGMA user_version`.

Tables:
  jobs          one row per unique vacancy (after deduplication)
  job_links     every (source, source_id) seen, pointing to its job; a job may have several
  deliveries    the delivery queue and history: a job is sent at most once
  decisions     owner's "interested" / "not interested" (input for future scoring and applying)
  translations  cached translations per (job, language)
  settings      key -> JSON (owner preferences, bot state)
  source_runs   last run, result and error per source (for /status and the health check)
  ai_usage      daily spend of paid translation/AI calls (budget)
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ..dedup import is_fuzzy_duplicate, normalize_company
from ..models import Employment, Job, Level, Salary, WorkMode

SCHEMA = [
    # v1
    """
    CREATE TABLE jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        dedup_key TEXT NOT NULL UNIQUE,
        company_norm TEXT NOT NULL,
        source TEXT NOT NULL,
        source_id TEXT NOT NULL,
        url TEXT NOT NULL,
        title TEXT NOT NULL,
        company TEXT NOT NULL,
        city TEXT NOT NULL,
        location TEXT NOT NULL,
        work_mode TEXT NOT NULL,
        level TEXT NOT NULL,
        employment TEXT NOT NULL,
        skills TEXT NOT NULL,
        salary TEXT,
        language TEXT NOT NULL,
        posted_at TEXT,
        description TEXT NOT NULL,
        extra TEXT NOT NULL,
        first_seen TEXT NOT NULL,
        last_seen TEXT NOT NULL
    );
    CREATE INDEX jobs_company ON jobs(company_norm, first_seen);
    CREATE TABLE job_links (
        source TEXT NOT NULL,
        source_id TEXT NOT NULL,
        job_id INTEGER NOT NULL REFERENCES jobs(id),
        url TEXT NOT NULL,
        first_seen TEXT NOT NULL,
        last_seen TEXT NOT NULL,
        PRIMARY KEY (source, source_id)
    );
    CREATE INDEX job_links_job ON job_links(job_id);
    CREATE TABLE deliveries (
        job_id INTEGER PRIMARY KEY REFERENCES jobs(id),
        status TEXT NOT NULL,          -- pending | sent | skipped
        reason TEXT NOT NULL DEFAULT '',
        matched TEXT NOT NULL DEFAULT '[]',
        queued_at TEXT NOT NULL,
        sent_at TEXT,
        message_id INTEGER
    );
    CREATE INDEX deliveries_status ON deliveries(status, queued_at);
    CREATE TABLE decisions (
        job_id INTEGER PRIMARY KEY REFERENCES jobs(id),
        decision TEXT NOT NULL,        -- interested | not_interested
        decided_at TEXT NOT NULL
    );
    CREATE TABLE translations (
        job_id INTEGER NOT NULL REFERENCES jobs(id),
        lang TEXT NOT NULL,
        provider TEXT NOT NULL,
        text TEXT NOT NULL,
        created_at TEXT NOT NULL,
        PRIMARY KEY (job_id, lang)
    );
    CREATE TABLE settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    CREATE TABLE source_runs (
        source TEXT PRIMARY KEY,
        last_run TEXT,
        last_ok TEXT,
        last_error TEXT NOT NULL DEFAULT '',
        fetched INTEGER NOT NULL DEFAULT 0,
        new_jobs INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE ai_usage (
        day TEXT NOT NULL,
        provider TEXT NOT NULL,
        units INTEGER NOT NULL DEFAULT 0,   -- characters (DeepL) or tokens (Claude)
        cost_usd REAL NOT NULL DEFAULT 0,
        calls INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (day, provider)
    );
    """,
    # v2: Úřad práce moved its portal; old vacancy links open a "page does not exist" screen.
    """
    UPDATE jobs SET url = 'https://up.gov.cz/volna-mista-v-cr#/volna-mista-detail/' || source_id
        WHERE source = 'mpsv';
    UPDATE job_links SET url = 'https://up.gov.cz/volna-mista-v-cr#/volna-mista-detail/' || source_id
        WHERE source = 'mpsv';
    """,
]

FUZZY_WINDOW_DAYS = 45
SNIPPET = 400  # a shorter description is a piece of the ad (Jooble gives ~270 characters), not its text


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), isolation_level=None, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._migrate()

    def _migrate(self) -> None:
        version = self.conn.execute("PRAGMA user_version").fetchone()[0]
        for index, script in enumerate(SCHEMA[version:], start=version + 1):
            self.conn.executescript(f"BEGIN; {script}; PRAGMA user_version = {index}; COMMIT;")

    def close(self) -> None:
        self.conn.close()

    # --- jobs ----------------------------------------------------------------------------------

    def upsert_job(self, job: Job) -> tuple[int, bool]:
        """Store a normalized job. Returns (job_id, is_new_vacancy).

        Known (source, source_id) -> refresh last_seen. A new listing of a vacancy we already
        have (exact or fuzzy duplicate) -> add a link and fill missing fields, not new.
        """
        ts = now_iso()
        cur = self.conn.cursor()
        cur.execute("BEGIN IMMEDIATE")
        try:
            row = cur.execute(
                "SELECT job_id FROM job_links WHERE source=? AND source_id=?", (job.source, job.source_id)
            ).fetchone()
            if row:
                cur.execute("UPDATE job_links SET last_seen=? WHERE source=? AND source_id=?",
                            (ts, job.source, job.source_id))
                cur.execute("UPDATE jobs SET last_seen=? WHERE id=?", (ts, row[0]))
                cur.execute("COMMIT")
                return row[0], False

            existing = self._find_duplicate(cur, job)
            if existing is not None:
                self._merge_into(cur, existing, job, ts)
                cur.execute(
                    "INSERT INTO job_links(source, source_id, job_id, url, first_seen, last_seen) VALUES (?,?,?,?,?,?)",
                    (job.source, job.source_id, existing, job.url, ts, ts),
                )
                cur.execute("COMMIT")
                return existing, False

            cur.execute(
                """INSERT INTO jobs(dedup_key, company_norm, source, source_id, url, title, company, city, location,
                       work_mode, level, employment, skills, salary, language, posted_at, description, extra,
                       first_seen, last_seen)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    job.dedup_key, normalize_company(job.company), job.source, job.source_id, job.url, job.title,
                    job.company, job.city, job.location, job.work_mode.value, job.level.value,
                    json.dumps([e.value for e in job.employment]), json.dumps(job.skills, ensure_ascii=False),
                    _salary_json(job.salary), job.language,
                    job.posted_at.isoformat() if job.posted_at else None,
                    job.description, json.dumps(job.extra, ensure_ascii=False, default=str), ts, ts,
                ),
            )
            job_id = cur.lastrowid
            cur.execute(
                "INSERT INTO job_links(source, source_id, job_id, url, first_seen, last_seen) VALUES (?,?,?,?,?,?)",
                (job.source, job.source_id, job_id, job.url, ts, ts),
            )
            cur.execute("COMMIT")
            return job_id, True
        except Exception:
            cur.execute("ROLLBACK")
            raise

    def _find_duplicate(self, cur: sqlite3.Cursor, job: Job) -> int | None:
        row = cur.execute("SELECT id FROM jobs WHERE dedup_key=?", (job.dedup_key,)).fetchone()
        if row:
            return row[0]
        company = normalize_company(job.company)
        if not company:
            return None
        since = (datetime.now(UTC) - timedelta(days=FUZZY_WINDOW_DAYS)).isoformat(timespec="seconds")
        for cand in cur.execute(
            "SELECT id, title FROM jobs WHERE company_norm=? AND first_seen>=?", (company, since)
        ):
            if is_fuzzy_duplicate(cand["title"], job.title):
                return cand["id"]
        return None

    def _merge_into(self, cur: sqlite3.Cursor, job_id: int, job: Job, ts: str) -> None:
        """Fill fields the stored copy lacks (salary, city, description, skills)."""
        row = cur.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        updates: dict[str, object] = {"last_seen": ts}
        if not row["salary"] and job.salary:
            updates["salary"] = _salary_json(job.salary)
        if not row["city"] and job.city:
            updates["city"] = job.city
        if len(row["description"]) < SNIPPET and len(job.description) > len(row["description"]):
            updates["description"] = job.description
        skills = json.loads(row["skills"])
        merged = skills + [s for s in job.skills if s not in skills]
        if merged != skills:
            updates["skills"] = json.dumps(merged[:15], ensure_ascii=False)
        if row["work_mode"] == WorkMode.UNKNOWN.value and job.work_mode is not WorkMode.UNKNOWN:
            updates["work_mode"] = job.work_mode.value
        if row["level"] == Level.UNKNOWN.value and job.level is not Level.UNKNOWN:
            updates["level"] = job.level.value
        sets = ", ".join(f"{k}=?" for k in updates)
        cur.execute(f"UPDATE jobs SET {sets} WHERE id=?", (*updates.values(), job_id))

    def get_job(self, job_id: int) -> Job | None:
        row = self.conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not row:
            return None
        job = _row_to_job(row)
        job.other_sources = [
            r["source"] for r in self.conn.execute(
                "SELECT source FROM job_links WHERE job_id=? AND source<>? ORDER BY first_seen", (job_id, row["source"])
            )
        ]
        return job

    def known_source_ids(self, source: str) -> set[str]:
        return {r[0] for r in self.conn.execute("SELECT source_id FROM job_links WHERE source=?", (source,))}

    def skill_texts(self, liked: bool) -> list[tuple[str, str, list[str]]]:
        """(title, description, skills) of the vacancies marked "interested", or of all that passed the filter."""
        where = ("JOIN decisions d ON d.job_id = j.id WHERE d.decision = 'interested'" if liked else
                 "JOIN deliveries q ON q.job_id = j.id WHERE q.status IN ('pending', 'sent')")
        return [(r[0], r[1], json.loads(r[2])) for r in
                self.conn.execute(f"SELECT j.title, j.description, j.skills FROM jobs j {where}")]

    def set_description(self, job_id: int, text: str) -> None:
        self.conn.execute("UPDATE jobs SET description=? WHERE id=?", (text, job_id))

    def count_jobs(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]

    # --- deliveries ----------------------------------------------------------------------------

    def queue(self, job_id: int, ok: bool, reason: str, matched: list[str]) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO deliveries(job_id, status, reason, matched, queued_at) VALUES (?,?,?,?,?)",
            (job_id, "pending" if ok else "skipped", reason, json.dumps(matched, ensure_ascii=False), now_iso()),
        )

    def pending(self, limit: int = 500) -> list[int]:
        return [r[0] for r in self.conn.execute(
            "SELECT job_id FROM deliveries WHERE status='pending' ORDER BY queued_at, job_id LIMIT ?", (limit,)
        )]

    def mark_sent(self, job_id: int, message_id: int | None) -> None:
        self.conn.execute(
            "UPDATE deliveries SET status='sent', sent_at=?, message_id=? WHERE job_id=?",
            (now_iso(), message_id, job_id),
        )

    def mark_skipped(self, job_id: int, reason: str) -> None:
        self.conn.execute("UPDATE deliveries SET status='skipped', reason=? WHERE job_id=?", (reason, job_id))

    def matched_words(self, job_id: int) -> list[str]:
        row = self.conn.execute("SELECT matched FROM deliveries WHERE job_id=?", (job_id,)).fetchone()
        return json.loads(row[0]) if row else []

    def delivery_counts(self) -> dict[str, int]:
        return {r[0]: r[1] for r in self.conn.execute("SELECT status, COUNT(*) FROM deliveries GROUP BY status")}

    def skipped_since(self, since_iso: str) -> list[tuple[int, str]]:
        return [(r[0], r[1]) for r in self.conn.execute(
            "SELECT job_id, reason FROM deliveries WHERE status='skipped' AND queued_at>=? ORDER BY queued_at DESC",
            (since_iso,),
        )]

    def requeue_skipped(self, job_ids: list[int]) -> None:
        self.conn.executemany(
            "UPDATE deliveries SET status='pending', reason='requeued' WHERE job_id=? AND status='skipped'",
            [(i,) for i in job_ids],
        )

    # --- decisions -----------------------------------------------------------------------------

    def set_decision(self, job_id: int, decision: str) -> None:
        self.conn.execute(
            "INSERT INTO decisions(job_id, decision, decided_at) VALUES (?,?,?) "
            "ON CONFLICT(job_id) DO UPDATE SET decision=excluded.decision, decided_at=excluded.decided_at",
            (job_id, decision, now_iso()),
        )

    def clear_decision(self, job_id: int) -> None:
        self.conn.execute("DELETE FROM decisions WHERE job_id=?", (job_id,))

    def get_decision(self, job_id: int) -> str | None:
        row = self.conn.execute("SELECT decision FROM decisions WHERE job_id=?", (job_id,)).fetchone()
        return row[0] if row else None

    def decisions(self, decision: str, limit: int = 20) -> list[int]:
        return [r[0] for r in self.conn.execute(
            "SELECT job_id FROM decisions WHERE decision=? ORDER BY decided_at DESC LIMIT ?", (decision, limit)
        )]

    # --- translations --------------------------------------------------------------------------

    def get_translation(self, job_id: int, lang: str) -> str | None:
        row = self.conn.execute("SELECT text FROM translations WHERE job_id=? AND lang=?", (job_id, lang)).fetchone()
        return row[0] if row else None

    def save_translation(self, job_id: int, lang: str, provider: str, text: str) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO translations(job_id, lang, provider, text, created_at) VALUES (?,?,?,?,?)",
            (job_id, lang, provider, text, now_iso()),
        )

    # --- settings ------------------------------------------------------------------------------

    def get_setting(self, key: str, default=None):
        row = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set_setting(self, key: str, value) -> None:
        self.conn.execute(
            "INSERT INTO settings(key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, json.dumps(value, ensure_ascii=False)),
        )

    # --- source runs ---------------------------------------------------------------------------

    def record_run(self, source: str, *, ok: bool, fetched: int = 0, new_jobs: int = 0, error: str = "") -> None:
        ts = now_iso()
        self.conn.execute(
            """INSERT INTO source_runs(source, last_run, last_ok, last_error, fetched, new_jobs)
               VALUES (?,?,?,?,?,?)
               ON CONFLICT(source) DO UPDATE SET last_run=excluded.last_run,
                   last_ok=COALESCE(excluded.last_ok, source_runs.last_ok),
                   last_error=excluded.last_error, fetched=excluded.fetched, new_jobs=excluded.new_jobs""",
            (source, ts, ts if ok else None, error[:500], fetched, new_jobs),
        )

    def source_runs(self) -> dict[str, sqlite3.Row]:
        return {r["source"]: r for r in self.conn.execute("SELECT * FROM source_runs")}

    def source_stats(self, since_iso: str = "") -> list[sqlite3.Row]:
        """Per site, for vacancies first seen since then: collected, passed the filter (sent or queued),
        dropped for the level or experience, and the owner's decisions. A vacancy found on several
        sites counts for the first one."""
        return self.conn.execute(
            """SELECT j.source, COUNT(*) AS collected,
                      SUM(q.status = 'sent') AS sent,
                      SUM(q.status = 'pending') AS pending,
                      SUM(q.status = 'skipped' AND (q.reason LIKE '%level:%' OR q.reason LIKE '%experience:%')) AS above_level,
                      SUM(d.decision = 'interested') AS interested,
                      SUM(d.decision = 'not_interested') AS not_interested
               FROM jobs j LEFT JOIN deliveries q ON q.job_id = j.id LEFT JOIN decisions d ON d.job_id = j.id
               WHERE j.first_seen >= ? GROUP BY j.source ORDER BY sent DESC, collected DESC""",
            (since_iso,),
        ).fetchall()

    # --- AI / translation budget ---------------------------------------------------------------

    def add_usage(self, provider: str, units: int, cost_usd: float) -> None:
        day = datetime.now(UTC).date().isoformat()
        self.conn.execute(
            """INSERT INTO ai_usage(day, provider, units, cost_usd, calls) VALUES (?,?,?,?,1)
               ON CONFLICT(day, provider) DO UPDATE SET units=units+excluded.units,
                   cost_usd=cost_usd+excluded.cost_usd, calls=calls+1""",
            (day, provider, units, cost_usd),
        )

    def usage_today(self, provider: str) -> tuple[int, float]:
        day = datetime.now(UTC).date().isoformat()
        row = self.conn.execute(
            "SELECT units, cost_usd FROM ai_usage WHERE day=? AND provider=?", (day, provider)
        ).fetchone()
        return (row[0], row[1]) if row else (0, 0.0)

    def usage_month(self, provider: str) -> int:
        month = datetime.now(UTC).strftime("%Y-%m")
        row = self.conn.execute(
            "SELECT COALESCE(SUM(units),0) FROM ai_usage WHERE day LIKE ? AND provider=?", (f"{month}%", provider)
        ).fetchone()
        return row[0]


def _salary_json(salary: Salary | None) -> str | None:
    if not salary or salary.is_empty():
        return None
    return json.dumps({"min": salary.min, "max": salary.max, "currency": salary.currency, "period": salary.period})


def _row_to_job(row: sqlite3.Row) -> Job:
    salary = None
    if row["salary"]:
        s = json.loads(row["salary"])
        salary = Salary(s.get("min"), s.get("max"), s.get("currency", "CZK"), s.get("period", "month"))
    return Job(
        id=row["id"],
        source=row["source"],
        source_id=row["source_id"],
        url=row["url"],
        title=row["title"],
        company=row["company"],
        city=row["city"],
        location=row["location"],
        work_mode=WorkMode(row["work_mode"]),
        level=Level(row["level"]),
        employment=[Employment(e) for e in json.loads(row["employment"])],
        skills=json.loads(row["skills"]),
        salary=salary,
        language=row["language"],
        posted_at=datetime.fromisoformat(row["posted_at"]) if row["posted_at"] else None,
        description=row["description"],
        dedup_key=row["dedup_key"],
        extra=json.loads(row["extra"]),
    )
