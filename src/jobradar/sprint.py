"""The owner's job-search sprint, set by the desktop app (`jobradar sprint` reads it from stdin).

- never set: the bot works as without sprints;
- active: vacancies are sent as usual; the sprint may replace the topic words and add exclusions;
- inactive: vacancies are collected and filtered, but stay in the queue until the next sprint.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

from .preferences import Preferences
from .storage import Database
from .storage.db import now_iso

KEY = "sprint"


def get_sprint(db: Database) -> dict | None:
    return db.get_setting(KEY)


def on_hold(db: Database) -> bool:
    sprint = get_sprint(db)
    return bool(sprint) and not sprint["active"]


def parse_sprint(data: object) -> dict:
    """Validate the JSON sent by the app. Raises ValueError."""
    if not isinstance(data, dict) or not isinstance(data.get("active"), bool):
        raise ValueError("expected an object with a boolean 'active'")
    out: dict = {"active": data["active"]}
    for key in ("id", "name"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ValueError(f"'{key}' must be a non-empty string")
        out[key] = data[key].strip()[:200]
    for key in ("include", "exclude"):
        words = data.get(key, [])
        if not isinstance(words, list) or not all(isinstance(w, str) for w in words):
            raise ValueError(f"'{key}' must be a list of strings")
        out[key] = [w.strip().lower() for w in words if w.strip()]
    return out


def set_sprint(db: Database, data: object) -> int:
    """Store the sprint. When one starts, vacancies skipped during the pause (at least the last
    3 days) are checked again with its words. Returns how many were queued."""
    from .pipeline import load_prefs, refilter_recent

    new, old = parse_sprint(data), get_sprint(db)
    same = old is not None and all(old.get(k) == v for k, v in new.items())
    if same:
        return 0
    new["changed_at"] = now_iso()
    db.set_setting(KEY, new)
    if not new["active"]:
        return 0
    days = 3
    if old and not old["active"]:
        days = max(days, (datetime.now(UTC) - datetime.fromisoformat(old["changed_at"])).days + 1)
    return refilter_recent(db, load_prefs(db), days)


def with_sprint(db: Database, prefs: Preferences) -> Preferences:
    """Filter settings in force now. A copy: sprint words are never saved into the settings."""
    sprint = get_sprint(db)
    if not sprint or not sprint["active"]:
        return prefs
    return replace(prefs, include=list(sprint["include"] or prefs.include), exclude=[*prefs.exclude, *sprint["exclude"]])
