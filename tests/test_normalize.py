import pytest

from jobradar.models import Level, RawJob, WorkMode
from jobradar.normalize import normalize
from jobradar.normalize.fields import (
    canonical_city,
    detect_city,
    detect_language,
    detect_level,
    detect_work_mode,
    parse_salary_text,
)
from jobradar.normalize.skills import extract_skills
from jobradar.normalize.text import contains_keyword, fold, html_to_text


@pytest.mark.parametrize(
    "title, expected",
    [
        ("Junior ML Engineer", Level.JUNIOR),
        ("Stážista/ka v datovém týmu", Level.INTERN),
        ("Data Science Intern", Level.INTERN),
        ("Python Developer (Trainee)", Level.INTERN),
        ("Senior Data Engineer", Level.SENIOR),
        ("Sr. DevOps Engineer", Level.SENIOR),
        ("Lead Machine Learning Engineer", Level.LEAD),
        ("Junior Project Manager", Level.JUNIOR),
        ("Medior Python vývojář", Level.MID),
        ("MLOps Engineer", Level.UNKNOWN),
        ("Absolvent IT", Level.JUNIOR),
        ("Software Engineer III", Level.SENIOR),
        ("Systems Analyst II", Level.MID),
        ("Supervisor, Data Science", Level.LEAD),
        ("Developer v Praze", Level.UNKNOWN),
    ],
)
def test_level_from_title(title, expected):
    assert detect_level(title) is expected


def test_level_from_description_only_intern_or_junior():
    assert detect_level("Data Engineer", "Pozice vhodná i pro absolventy a juniory, junior level") is Level.JUNIOR
    assert detect_level("Data Engineer", "You will work with senior colleagues") is Level.UNKNOWN


@pytest.mark.parametrize(
    "description, expected",
    [
        ("As a Senior Platform Engineer, you will own the roadmap.", Level.SENIOR),
        ("Career Level: Senior · Location: Praha", Level.SENIOR),
        ("Are you an experienced back-end engineer who likes shipping?", Level.SENIOR),
        ("Do našeho týmu hledáme zkušeného vývojáře.", Level.SENIOR),
        ("Hledáme mediorního programátora.", Level.MID),
        ("...Seniorní inženýr v malém týmu bude stavět platformu.", Level.SENIOR),
        ("Seniorní znalost Pythonu je nutná.", Level.SENIOR),
        ("As a senior engineer you will mentor junior colleagues and guide less experienced people.", Level.SENIOR),
        # Seniors around the job say nothing about the job itself.
        ("You will work under guidance from senior engineers.", Level.UNKNOWN),
        ("Budeš pracovat se seniorním vývojářem, který tě povede.", Level.UNKNOWN),
        ("Není nutné být AI senior ani klasický developer.", Level.UNKNOWN),
        ("We are looking for an experienced or junior engineer.", Level.JUNIOR),
        ("Hledáme zkušené i začínající vývojáře.", Level.UNKNOWN),
    ],
)
def test_level_stated_in_description(description, expected):
    assert detect_level("AI Engineer", description) is expected


def test_level_order_title_then_text_then_site_label():
    text = "As a senior engineer you will own the platform."
    assert detect_level("Junior AI Engineer", text) is Level.JUNIOR
    assert detect_level("AI Engineer", text, Level.JUNIOR) is Level.SENIOR  # LinkedIn: "Entry level" on a senior job
    assert detect_level("Medior AI Engineer", "", Level.JUNIOR) is Level.MID
    assert detect_level("AI Engineer", "Great team", Level.JUNIOR) is Level.JUNIOR


def test_work_mode():
    assert detect_work_mode("Remote", "AI Engineer", "") is WorkMode.REMOTE
    assert detect_work_mode("Praha", "Dev", "Možnost práce z domova 2 dny v týdnu") is WorkMode.HYBRID
    assert detect_work_mode("Praha", "Dev", "Práce v kanceláři") is WorkMode.ONSITE
    assert detect_work_mode("", "Dev", "") is WorkMode.UNKNOWN
    assert detect_work_mode("Praha", "Dev", "", WorkMode.REMOTE) is WorkMode.REMOTE


def test_city():
    assert detect_city("Praha – Karlín") == "Praha"
    assert detect_city("Prague, Czechia") == "Praha"
    assert detect_city("Plzeň") == "Plzeň"
    assert detect_city("Remote") == ""
    assert canonical_city("prague") == "Praha"
    assert canonical_city("kolín") == "Kolín"


def test_language():
    assert detect_language("Python vývojář", "Hledáme kolegu do týmu, nabízíme práci na projektech pro banky") == "cs"
    assert detect_language("ML Engineer", "You will build our platform and work with the team") == "en"
    assert detect_language("x", "", hint="en") == "en"


@pytest.mark.parametrize(
    "text, expected",
    [
        ("45 000 – 65 000 Kč / měsíc", (45000, 65000, "CZK", "month")),
        ("až 200 000 Kč / měsíc", (None, 200000, "CZK", "month")),
        ("od 55 000 Kč", (55000, None, "CZK", "month")),
        ("500 Kč/h", (500, None, "CZK", "hour")),
        ("4 000 EUR", (4000, None, "EUR", "month")),
        ("1 200 000 Kč ročně", (1200000, None, "CZK", "year")),
    ],
)
def test_salary_text(text, expected):
    s = parse_salary_text(text)
    assert (s.min, s.max, s.currency, s.period) == expected


def test_salary_text_without_currency():
    assert parse_salary_text("dle dohody") is None


def test_skills_rules():
    skills = extract_skills("MLOps Engineer", "Kubernetes, MLflow, Airflow; Python 3; AWS SageMaker; strojové učení")
    for s in ("MLOps", "MLflow", "Airflow", "Python", "Kubernetes", "AWS", "Machine Learning"):
        assert s in skills


def test_skills_do_not_fold_czech_words():
    # "růst" (growth) must not become the Rust language; "html" is not "ml".
    assert extract_skills("Admin", "Nabízíme kariérní růst, HTML šablony") == []


def test_keyword_matching_is_diacritics_insensitive():
    text = fold("Stážista – Machine-Learning")
    assert contains_keyword(text, "stazista")
    assert contains_keyword(text, "machine learning")
    assert not contains_keyword(fold("Javascript"), "java")
    assert contains_keyword(fold("C++ developer"), "c++")


def test_html_to_text():
    assert html_to_text("<p>Ahoj</p><ul><li>Python</li><li>SQL</li></ul>&amp; víc") == "Ahoj\n\n• Python\n• SQL\n& víc"


def test_normalize_end_to_end():
    job = normalize(RawJob(source="x", source_id="1", url="https://e/1", title="Junior Data &amp; Engineer",
                           company="  Firma  s.r.o. ", location="Brno",
                           description="<p>Spark, Kafka, Python. Hybridní režim.</p>"))
    assert job.title == "Junior Data & Engineer"
    assert job.company == "Firma s.r.o."
    assert job.city == "Brno"
    assert job.level is Level.JUNIOR
    assert job.work_mode is WorkMode.HYBRID
    assert {"Spark", "Kafka", "Python"} <= set(job.skills)
    assert job.dedup_key == "firma|junior data engineer"


def test_skills_in_czech_case_forms():
    skills = extract_skills("Vývojář", "Praxe v Pythonu a JavaScriptu, práce s Dockerem, PyTorchem a v Javě.")
    assert {"Python", "JavaScript", "Docker", "PyTorch", "Java"} <= set(skills)
    assert "Rust" not in extract_skills("Vývojář", "Nabízíme růst a podporu")


def test_count_skills_counts_vacancies_not_mentions():
    from jobradar.normalize.skills import count_skills
    long = "Python, Python, Dockerem. " + "Popis práce. " * 40
    counts, counted, short = count_skills([("A", long, []), ("B", long.replace("Python", "Java"), ["Kubernetes"]),
                                           ("C", "Python...", [])])
    assert (counted, short) == (2, 1)
    assert counts["Python"] == 1 and counts["Docker"] == 2 and counts["Kubernetes"] == 1
