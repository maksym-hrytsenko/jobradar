import io
import json

import pytest

from jobradar.__main__ import main
from jobradar.decisions import apply_decisions
from jobradar.export import export
from jobradar.pipeline import ingest
from jobradar.preferences import Preferences
from jobradar.sources.simulator import simulated_jobs
from jobradar.storage import Database


def test_app_changes_decisions(tmp_path):
    db = Database(tmp_path / "jobradar.db")
    ingest(db, simulated_jobs(), Preferences())
    first, second = db.pending()[:2]
    db.set_decision(first, "interested")
    stored = apply_decisions(db, [
        {"id": first, "decision": "not_interested"},
        {"id": second, "decision": "interested"},
        {"id": 999999, "decision": "interested"},
    ])
    assert stored == 2
    assert (db.get_decision(first), db.get_decision(second)) == ("not_interested", "interested")
    apply_decisions(db, [{"id": second, "decision": None}])
    assert db.get_decision(second) is None
    db.close()
    found = {row["id"]: row["decision"] for row in export(tmp_path / "jobradar.db")["found"]}
    assert (found[first], found[second]) == ("not_interested", None)


def test_bad_decisions_change_nothing(db):
    ingest(db, simulated_jobs(), Preferences())
    job = db.pending()[0]
    for bad in ({}, [{"id": "1", "decision": "interested"}], [{"id": job, "decision": "maybe"}], [{"id": job}],
                [{"id": job, "decision": "interested"}, {"id": True, "decision": None}]):
        with pytest.raises(ValueError):
            apply_decisions(db, bad)
    assert db.get_decision(job) is None


def test_decide_command(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    db = Database(tmp_path / "jobradar.db")
    ingest(db, simulated_jobs(), Preferences())
    job = db.pending()[0]
    db.close()
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps([{"id": job, "decision": "interested"}])))
    assert main(["decide"]) == 0
    assert json.loads(capsys.readouterr().out) == {"stored": 1}
    monkeypatch.setattr("sys.stdin", io.StringIO("[1]"))
    assert main(["decide"]) == 1
    db = Database(tmp_path / "jobradar.db")
    assert db.get_decision(job) == "interested"
    db.close()
