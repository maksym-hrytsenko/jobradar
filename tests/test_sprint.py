import asyncio
import io
import json
from datetime import UTC, datetime, timedelta

import pytest
from test_delivery import at, notifier

from jobradar.__main__ import main
from jobradar.models import RawJob
from jobradar.pipeline import ingest, load_prefs
from jobradar.preferences import Preferences
from jobradar.sprint import KEY, get_sprint, set_sprint, with_sprint
from jobradar.storage import Database


def sprint(active=True, **extra):
    return {"id": "s1", "name": "First job", "active": active, **extra}


def job(title, n=1):
    return RawJob(source="simulator", source_id=str(n), url=f"https://e/{n}", title=title, company=f"Firma {n}", location="Praha")


def test_vacancies_wait_in_the_queue_between_sprints(db, tg):
    set_sprint(db, sprint(active=False))
    ingest(db, [job("AI Engineer")], Preferences())
    assert asyncio.run(notifier(db, tg, at(9)).tick(load_prefs(db))) == 0
    assert tg.sent == [] and len(db.pending()) == 1
    set_sprint(db, sprint())
    assert asyncio.run(notifier(db, tg, at(9, 1)).tick(load_prefs(db))) == 1


def test_sprint_words_apply_only_while_active_and_are_not_saved(db):
    prefs = Preferences()
    set_sprint(db, sprint(include=["Robotics"], exclude=["intern"]))
    active = with_sprint(db, prefs)
    assert active.include == ["robotics"] and "intern" in active.exclude
    assert "intern" not in prefs.exclude and load_prefs(db).include == Preferences().include
    ingest(db, [job("Robotics Engineer"), job("AI Engineer", 2)], prefs)
    assert [db.get_job(i).title for i in db.pending()] == ["Robotics Engineer"]
    set_sprint(db, sprint(active=False))
    assert with_sprint(db, prefs) is prefs


def test_new_sprint_rechecks_what_was_skipped_during_the_pause(db):
    set_sprint(db, sprint(active=False))
    ingest(db, [job("Robotics Engineer")], Preferences())
    old = (datetime.now(UTC) - timedelta(days=20)).isoformat(timespec="seconds")
    db.conn.execute("UPDATE deliveries SET queued_at=?", (old,))
    db.set_setting(KEY, {**get_sprint(db), "changed_at": old})
    assert set_sprint(db, {**sprint(include=["robotics"]), "id": "s2"}) == 1


def test_bad_sprint_is_refused(db):
    for bad in ([], {"active": "yes"}, {"active": True, "id": "", "name": "x"}, sprint(include="ai")):
        with pytest.raises(ValueError):
            set_sprint(db, bad)
    assert get_sprint(db) is None


def test_sprint_command(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    Database(tmp_path / "jobradar.db").close()
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(sprint())))
    assert main(["sprint"]) == 0
    monkeypatch.setattr("sys.stdin", io.StringIO("not json"))
    assert main(["sprint"]) == 1
    db = Database(tmp_path / "jobradar.db")
    assert get_sprint(db)["name"] == "First job"
    db.close()
