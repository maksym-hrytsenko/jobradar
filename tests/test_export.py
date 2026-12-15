import json

from jobradar.__main__ import main
from jobradar.export import EXPORT_VERSION, export
from jobradar.pipeline import ingest
from jobradar.preferences import Preferences
from jobradar.sources.simulator import simulated_jobs
from jobradar.storage import Database


def _database(path):
    db = Database(path)
    ingest(db, simulated_jobs(), Preferences())
    return db


def test_export_has_liked_in_full_and_everything_found(tmp_path):
    db = _database(tmp_path / "jobradar.db")
    pending = db.pending()
    liked, disliked = pending[:2]
    db.set_decision(liked, "interested")
    db.set_decision(disliked, "not_interested")
    job = db.get_job(liked)
    data = export(tmp_path / "jobradar.db")  # works while the bot has the database open
    db.close()

    assert data["version"] == EXPORT_VERSION
    assert data["sprint"] is None
    [vacancy] = data["vacancies"]
    assert (vacancy["id"], vacancy["title"], vacancy["description"]) == (liked, job.title, job.description)
    assert vacancy["url"] in [link["url"] for link in vacancy["links"]]
    assert [row["id"] for row in data["found"]] == sorted(pending)  # filtered-out vacancies are not "found"
    decisions = {row["id"]: row["decision"] for row in data["found"]}
    assert (decisions[liked], decisions[disliked]) == ("interested", "not_interested")


def test_export_command_prints_json(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    assert main(["export"]) == 1  # no database: fails and does not create one
    assert list(tmp_path.iterdir()) == []
    capsys.readouterr()
    _database(tmp_path / "jobradar.db").close()
    assert main(["export"]) == 0
    assert json.loads(capsys.readouterr().out)["vacancies"] == []


def test_found_rows_say_why_a_vacancy_is_above_the_level():
    from jobradar.filters import seniority
    assert seniority("AI Engineer", "mid", "", 1) == "level:mid"
    assert seniority("AI Engineer", "senior", "", 1) == "level:senior"
    assert seniority("AI Engineer", "junior", "Requirements: 2 years of experience with Python", 1) == "experience:2y"
    assert seniority("AI Engineer", "junior", "Requirements: 2 years of experience with Python", 2) is None
    assert seniority("AI Engineer", "unknown", "Great team", 1) is None


def test_export_found_rows_carry_seniority(tmp_path):
    db = _database(tmp_path / "jobradar.db")
    db.close()
    data = export(tmp_path / "jobradar.db")
    assert data["found"] and all("seniority" in row and "description" not in row for row in data["found"])
