"""Read-only JSON export for the owner's desktop app (over SSH or locally).

`vacancies`: full data of those marked "interested". `found`: short rows for every vacancy that
passed the filter, with the decision, for statistics, and `seniority`: why the vacancy is above the
owner's level under the current settings (`level:mid`, `experience:3y`) or null. `sprint`: the state
set by `jobradar sprint`.
The format is described in docs/DATA_FORMAT.md; bump EXPORT_VERSION when a field changes its meaning.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .filters import seniority
from .preferences import Preferences
from .storage.db import now_iso

EXPORT_VERSION = 2


def export(db_path: Path) -> dict:
    with closing(sqlite3.connect(f"{Path(db_path).resolve().as_uri()}?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")  # one consistent snapshot while the bot keeps writing
        rows = conn.execute(
            """SELECT j.*, d.decided_at FROM decisions d JOIN jobs j ON j.id = d.job_id
               WHERE d.decision = 'interested' ORDER BY d.decided_at DESC, j.id DESC"""
        ).fetchall()
        vacancies = [_vacancy(conn, row) for row in rows]
        found = conn.execute(
            """SELECT j.id, j.title, j.company, j.source, j.level, j.language, j.url,
                      COALESCE(q.queued_at, j.first_seen) AS found_at, d.decision, d.decided_at, j.description
               FROM jobs j LEFT JOIN deliveries q ON q.job_id = j.id LEFT JOIN decisions d ON d.job_id = j.id
               WHERE q.status IN ('pending', 'sent') OR d.decision IS NOT NULL ORDER BY j.id"""
        ).fetchall()
        sprint = conn.execute("SELECT value FROM settings WHERE key='sprint'").fetchone()
        saved = conn.execute("SELECT value FROM settings WHERE key='preferences'").fetchone()
    prefs = Preferences.from_dict(json.loads(saved[0])) if saved else Preferences()
    return {
        "version": EXPORT_VERSION,
        "exported_at": now_iso(),
        "sprint": json.loads(sprint[0]) if sprint else None,
        "vacancies": vacancies,
        "found": [_found(row, prefs) for row in found],
    }


def _found(row: sqlite3.Row, prefs: Preferences) -> dict:
    data = dict(row)
    data["seniority"] = seniority(data["title"], data["level"], data.pop("description"), prefs.max_years)
    return data


def _vacancy(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    links = conn.execute(
        "SELECT source, url FROM job_links WHERE job_id=? ORDER BY first_seen, source", (row["id"],)
    ).fetchall()
    plain = ("id", "title", "company", "city", "location", "work_mode", "level", "language",
             "posted_at", "url", "source", "description", "decided_at")
    return {
        **{key: row[key] for key in plain},
        "employment": json.loads(row["employment"]),
        "skills": json.loads(row["skills"]),
        "salary": json.loads(row["salary"]) if row["salary"] else None,
        "links": [{"source": link["source"], "url": link["url"]} for link in links],
    }
