"""Decisions changed in the desktop app (`jobradar decide` reads them from stdin).

The app may set "interested" / "not interested" or clear the decision. The bot's own buttons
write to the same table, so the last change wins.
"""

from __future__ import annotations

from .storage import Database

VALUES = ("interested", "not_interested", None)


def parse_decisions(data: object) -> list[tuple[int, str | None]]:
    """Validate `[{"id": 1, "decision": "interested" | "not_interested" | null}]`. Raises ValueError."""
    if not isinstance(data, list):
        raise ValueError("a list is expected")
    result = []
    for entry in data:
        if not isinstance(entry, dict) or type(entry.get("id")) is not int or entry.get("decision", 0) not in VALUES:
            raise ValueError(f"bad entry: {entry!r}")
        result.append((entry["id"], entry["decision"]))
    return result


def apply_decisions(db: Database, data: object) -> int:
    """Store the decisions for known vacancies and return how many were stored; unknown ids are skipped."""
    changes = parse_decisions(data)
    stored = 0
    with db.conn:
        for job_id, decision in changes:
            if db.get_job(job_id) is None:
                continue
            if decision is None:
                db.clear_decision(job_id)
            else:
                db.set_decision(job_id, decision)
            stored += 1
    return stored
