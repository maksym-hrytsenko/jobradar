import json

from jobradar.__main__ import main
from jobradar.export import EXPORT_VERSION, export_liked
from jobradar.pipeline import ingest
from jobradar.preferences import Preferences
from jobradar.sources.simulator import simulated_jobs
from jobradar.storage import Database


def _database(path):
    db = Database(path)
    ingest(db, simulated_jobs(), Preferences())
    return db


def test_export_contains_only_liked_vacancies(tmp_path):
    db = _database(tmp_path / "jobradar.db")
    liked, disliked = db.pending()[:2]
    db.set_decision(liked, "interested")
    db.set_decision(disliked, "not_interested")
    job = db.get_job(liked)
    data = export_liked(tmp_path / "jobradar.db")  # works while the bot has the database open
    db.close()

    assert data["version"] == EXPORT_VERSION
    [vacancy] = data["vacancies"]
    assert (vacancy["id"], vacancy["title"], vacancy["company"]) == (liked, job.title, job.company)
    assert vacancy["skills"] == job.skills
    assert vacancy["description"] == job.description
    assert vacancy["url"] in [link["url"] for link in vacancy["links"]]
    assert vacancy["decided_at"]


def test_export_command_prints_json(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    assert main(["export-liked"]) == 1  # no database: fails and does not create one
    assert list(tmp_path.iterdir()) == []
    capsys.readouterr()
    _database(tmp_path / "jobradar.db").close()
    assert main(["export-liked"]) == 0
    assert json.loads(capsys.readouterr().out)["vacancies"] == []
