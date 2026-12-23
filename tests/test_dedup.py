from jobradar.dedup import dedup_key, is_fuzzy_duplicate, normalize_company, normalize_title
from jobradar.models import RawJob
from jobradar.normalize import normalize


def test_company_normalization():
    assert normalize_company("Neuronka s.r.o.") == normalize_company("Neuronka, s. r. o.") == "neuronka"
    assert normalize_company("Datapivo a.s.") == "datapivo"
    assert normalize_company("Example Czech Republic, s.r.o.") == "example"
    assert normalize_company("Seznam.cz, a.s.") == "seznam"


def test_title_normalization():
    assert normalize_title("Junior ML Engineer (m/ž)") == "junior ml engineer"
    assert normalize_title("🧠 AI Engineer") == "ai engineer"
    assert normalize_title("Hledáme: Python vývojář/ka (M/Ž/N)") == "python vyvojar ka"
    assert normalize_title("C++ Developer") == "c++ developer"


def test_exact_key_across_sites():
    assert dedup_key("Neuronka s.r.o.", "Junior ML Engineer") == dedup_key("Neuronka, s.r.o.", "Junior ML Engineer (m/ž)")


def test_fuzzy():
    assert is_fuzzy_duplicate("ML Engineer – Computer Vision", "Computer Vision ML Engineer")
    assert is_fuzzy_duplicate("Systémový administrátor IT junior (i začínající) (vhodné pro OZP)",
                              "Systémový administrátor IT junior (i začínající)")
    assert not is_fuzzy_duplicate("Python Developer (Junior)", "Python Developer (Senior)")
    assert not is_fuzzy_duplicate("Data Engineer", "Data Analyst")


def _job(source, sid, title, company="Firma s.r.o.", **kw):
    return normalize(RawJob(source=source, source_id=sid, url=f"https://{source}/{sid}", title=title,
                            company=company, **kw))


def test_storage_merges_same_job_from_two_sources(db):
    first, new1 = db.upsert_job(_job("startupjobs", "1", "Junior ML Engineer", location="Praha"))
    second, new2 = db.upsert_job(_job("jobscz", "a", "Junior ML Engineer (m/ž)", company="Firma, s. r. o."))
    third, new3 = db.upsert_job(_job("ats", "z", "ML Engineer Junior"))  # fuzzy
    assert new1 and not new2 and not new3
    assert first == second == third
    job = db.get_job(first)
    assert job.other_sources == ["jobscz", "ats"]


def test_storage_same_listing_seen_again_is_not_new(db):
    job_id, new = db.upsert_job(_job("mpsv", "1", "Python vývojář"))
    again, new_again = db.upsert_job(_job("mpsv", "1", "Python vývojář"))
    assert new and not new_again and job_id == again


def test_storage_merge_fills_missing_salary(db):
    from jobradar.models import Salary

    job_id, _ = db.upsert_job(_job("jobstack", "1", "Data Engineer"))
    db.upsert_job(_job("startupjobs", "2", "Data Engineer", salary=Salary(50000, 60000)))
    assert db.get_job(job_id).salary.min == 50000


def test_different_companies_are_not_merged(db):
    a, _ = db.upsert_job(_job("x", "1", "Data Engineer", company="Alfa"))
    b, new = db.upsert_job(_job("x", "2", "Data Engineer", company="Beta"))
    assert a != b and new


def test_a_full_text_replaces_a_snippet(db):
    snippet, full = "Seniorní..." * 25, "Celý text. " * 80
    job_id, _ = db.upsert_job(_job("jooble", "s", "AI Engineer | práce", company="", description=snippet))
    again, new = db.upsert_job(_job("hiringly", "f", "AI Engineer | práce", company="", description=full))
    assert again == job_id and not new
    assert db.get_job(job_id).description == full.strip()


def test_migration_moves_old_up_links_to_the_new_portal(tmp_path):
    import sqlite3
    from contextlib import closing

    from jobradar.storage import Database
    from jobradar.storage.db import SCHEMA

    path = tmp_path / "old.db"
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript(f"{SCHEMA[0]}; PRAGMA user_version = 1;")
        old = "https://www.uradprace.cz/web/cz/volna-mista-v-cr#/volne-misto/67158679"
        for source, sid, url in [("mpsv", "67158679", old), ("jobscz", "7", "https://jobs.cz/rpd/7/")]:
            conn.execute(
                """INSERT INTO jobs(dedup_key, company_norm, source, source_id, url, title, company, city, location,
                       work_mode, level, employment, skills, language, description, extra, first_seen, last_seen)
                   VALUES (?, 'x', ?, ?, ?, 'T', 'X', '', '', 'unknown', 'unknown', '[]', '[]', 'cs', '', '{}',
                           '2026-12-01', '2026-12-01')""",
                (f"x|{sid}", source, sid, url),
            )
            conn.execute("INSERT INTO job_links VALUES (?, ?, last_insert_rowid(), ?, '2026-12-01', '2026-12-01')",
                         (source, sid, url))
        conn.commit()
    db = Database(path)
    try:
        new = "https://up.gov.cz/volna-mista-v-cr#/volna-mista-detail/67158679"
        assert [r[0] for r in db.conn.execute("SELECT url FROM jobs ORDER BY id")] == [new, "https://jobs.cz/rpd/7/"]
        assert db.conn.execute("SELECT url FROM job_links WHERE source='mpsv'").fetchone()[0] == new
    finally:
        db.close()
