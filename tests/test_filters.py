from jobradar.filters import match
from jobradar.models import Level, RawJob, WorkMode
from jobradar.normalize import normalize
from jobradar.pipeline import ingest, refilter_recent
from jobradar.preferences import Preferences, in_quiet_hours, parse_time
from jobradar.sources.simulator import simulated_jobs


def job(title, *, description="", location="Praha", company="Firma", **kw):
    return normalize(RawJob(source="t", source_id=title, url="https://e/" + title, title=title,
                            company=company, location=location, description=description, **kw))


def test_default_profile_on_simulated_vacancies(db):
    result = ingest(db, simulated_jobs(), Preferences())
    assert result.fetched == 11 and result.duplicates == 1
    sent_titles = {db.get_job(i).title for i in db.pending()}
    assert "Junior ML Engineer" in sent_titles
    assert "MLOps Engineer" not in sent_titles  # Brno: the starting profile is Prague only
    assert "AI Engineer – LLM aplikace" in sent_titles
    assert "Data Science Intern" not in sent_titles  # data science is outside the AI Engineer / MLOps profile
    assert "Senior Data Engineer" not in sent_titles
    assert "Junior Marketing Specialist" not in sent_titles  # level word only, no tech skills
    assert "Sales Manager – AI Platform" not in sent_titles
    assert "Lead Machine Learning Engineer" not in sent_titles


def test_exclude_beats_include():
    v = match(job("Senior ML Engineer"), Preferences())
    assert not v.ok and v.reason == "exclude:senior"


def test_include_required():
    v = match(job("Účetní"), Preferences())
    assert not v.ok and v.reason == "no-role"
    v = match(job("Java Developer"), Preferences())
    assert not v.ok and v.reason == "no-include-match"


def test_role_required_for_topic_words():
    assert match(job("AI Engineer"), Preferences()).ok
    assert match(job("Junior AI vývojář"), Preferences()).ok
    assert match(job("Python Developer pro RAG tým AI Asistenta"), Preferences()).ok
    assert match(job("AI Intern"), Preferences()).ok
    assert match(job("AI Governance Specialist"), Preferences()).reason == "no-role"
    assert match(job("Sales konzultant pro umělou inteligenci"), Preferences()).reason == "exclude:sales"
    assert match(job("Začátečník vývojář? Pomůžeme vám uspět (AI OK)"), Preferences()).reason == "exclude:ai ok"


def test_stack_rule_for_titles_without_topic_words():
    rag = "Build RAG pipelines with LangChain and OpenAI, deploy with Docker."
    assert match(job("Python Developer", description=rag), Preferences()).reason == "stack"
    one = "Our product uses an LLM somewhere, you will write Java services."
    assert match(job("Java Developer", description=one), Preferences()).reason == "no-include-match"
    assert match(job("Java Developer", description=one), Preferences(stack_min=1)).ok


def test_data_roles_with_ai_as_a_tool_are_excluded():
    # Vacancies the owner rejected on 2026-12-05: the job is data work, AI is only a tool.
    prefs = Preferences()
    assert match(job("Data Engineer - Data Platform & AI Enablement"), prefs).reason == "exclude:data engineer"
    assert match(job("AI & Data Analytics Intern | Part-Time"), prefs).reason == "exclude:data analytics"
    assert match(job("Data Engineer - Azure Databricks / AI & Data Platforms"), prefs).reason == "exclude:data engineer"
    data_job = "Build ETL pipelines in Spark on AWS and GCP, support MLOps for machine learning teams."
    v = match(job("Programátor", description=data_job), prefs)
    assert not v.ok and v.reason == "data-stack"
    # AI stack that outweighs the data tools still passes.
    ai_job = "Build RAG with LangChain and OpenAI, fine-tuning LLM, data from Spark."
    assert match(job("Programátor", description=ai_job), prefs).reason == "stack"
    assert match(job("ML Engineer"), prefs).ok


def test_saved_profile_gets_new_default_words():
    old = Preferences().to_dict()
    del old["profile_version"]
    old["exclude"] = ["senior", "php", "moje slovo"]
    prefs = Preferences.from_dict(old)
    assert "data engineer" in prefs.exclude and "moje slovo" in prefs.exclude
    assert prefs.exclude.count("senior") == 1
    # An up-to-date profile is left as the owner set it.
    prefs.exclude.remove("analyst")
    assert "analyst" not in Preferences.from_dict(prefs.to_dict()).exclude


def test_include_in_description_only_when_enabled():
    # Skills found in the description are always searchable; plain description words only on request.
    j = job("Software Engineer", description="We build recommendation systems")
    assert not match(j, Preferences(include=["recommendation"])).ok
    assert match(j, Preferences(include=["recommendation"], search_description=True)).ok
    # Skills and description words count through the stack rule.
    assert match(job("Software Engineer", description="Kubernetes daily"),
                 Preferences(include=[], stack=["kubernetes"], stack_min=1)).ok


def test_levels():
    prefs = Preferences(include=["engineer"], exclude=[], levels=[Level.JUNIOR])
    assert match(job("Junior Engineer"), prefs).ok
    assert match(job("Medior Engineer"), prefs).reason == "level:mid"


def test_cities_and_remote():
    prefs = Preferences(include=["engineer"], exclude=[], cities=["Brno"])
    assert match(job("ML Engineer", location="Brno"), prefs).ok
    assert match(job("ML Engineer", location="Ostrava"), prefs).reason == "city:Ostrava"
    assert match(job("ML Engineer", location=""), prefs).ok  # unknown city passes
    assert match(job("ML Engineer", location="Remote"), prefs).ok  # remote ignores city
    only = Preferences(include=["engineer"], exclude=[], remote="only")
    assert match(job("ML Engineer", location="Remote"), only).ok
    assert not match(job("ML Engineer", location="Praha"), only).ok
    no_remote = Preferences(include=["engineer"], exclude=[], remote="exclude")
    assert not match(job("ML Engineer", location="Remote", work_mode=WorkMode.REMOTE), no_remote).ok


def test_vacancy_language():
    prefs = Preferences(include=["engineer"], exclude=[], vacancy_languages=["en"])
    assert match(job("ML Engineer", description="You will work with our team and the data"), prefs).ok
    assert not match(job("ML Engineer", description="Hledáme kolegu do týmu, nabízíme práci"), prefs).ok


def test_refilter_after_settings_change(db):
    prefs = Preferences(include=["mlops"], exclude=[])
    ingest(db, [RawJob(source="t", source_id="1", url="https://e/1", title="Data Engineer", company="X")], prefs)
    assert db.pending() == []
    prefs.include.append("data engineer")
    assert refilter_recent(db, prefs) == 1
    assert len(db.pending()) == 1


def test_time_helpers():
    assert parse_time("9:05") == "09:05"
    assert parse_time("25:00") is None
    prefs = Preferences(quiet_start="22:00", quiet_end="08:00")
    assert in_quiet_hours(prefs, 23 * 60)
    assert in_quiet_hours(prefs, 7 * 60)
    assert not in_quiet_hours(prefs, 12 * 60)
    assert not in_quiet_hours(Preferences(quiet_start="", quiet_end=""), 23 * 60)


def test_required_years():
    from jobradar.normalize.fields import required_years
    assert required_years("We expect 2+ years of experience with Python.") == 2
    assert required_years("Minimum 3 roky praxe ve vývoji.") == 3
    assert required_years("Experience: at least two years in backend") == 2
    assert required_years("We are 20 years on the market.") is None
    assert required_years("You will lead the team within 2 years.") is None
    assert required_years("No experience needed.") is None
    # A lower bound is a condition even without the word "experience".
    assert required_years("Hledáme člověka se silným základem (10+ let).") == 10
    assert required_years("Aspoň 4 roky na opravdových produkčních systémech.") == 4
    assert required_years("Around 3+ years of professional software development") == 3
    assert required_years("Máš několik let solidní zkušenosti s backendem.") == 3
    assert required_years("Several years of hands-on experience with Kubernetes") == 3
    # The company, the contract, an upper bound or a waiver is not a condition.
    assert required_years("Jsme firma s 10+ let na trhu.") is None
    assert required_years("Smlouva minimálně na 2 roky spolupráce.") is None
    assert required_years("Máte maximálně 3 roky pracovních zkušeností.") is None
    assert required_years("Nemusíš mít 5 let praxe, důležitější je chuť.") is None
    assert required_years("S klienty pracujeme už několik let a máme zkušenosti.") is None


def test_required_years_in_longer_phrases():
    from jobradar.normalize.fields import required_years
    assert required_years("We're looking for an engineer with 3 to 5 years of professional developer experience, "
                          "including experience working on AI solutions.") == 3
    assert required_years("3–5 years of relevant professional software development experience") == 3
    assert required_years("You bring 3 to 5 years of professional, hands-on developer experience") == 3
    # "We" of the heading is not about the years of the list item after it.
    assert required_years("Who we're looking for:\n• 5+ years building real software") == 5
    assert required_years("- praxe v oboru vývoje informačních systémů min. 5 let\n- znalost business procesů") == 5
    assert required_years("- zkušenost na obdobné pozici nejméně 3 roky (service management)") == 3
    assert required_years("Co bys měl/a mít\n• 2–4 roky v marketingu, ideálně B2B.") == 2
    assert required_years("We bring 10 years of combined hands-on industry knowledge and experience.") is None
    assert required_years("Delivery takes 2-3 years.") is None
    assert required_years("Recharge break - after every 5 years of employment you get 20 days.") is None


def test_experience_above_limit_is_filtered():
    text = "Requirements: 3+ years of experience in Python and machine learning."
    v = match(job("Junior ML Engineer", description=text), Preferences())
    assert not v.ok and v.reason == "experience:3y"
    one = job("Junior ML Engineer", description="1 year of experience with Python is a plus")
    assert match(one, Preferences()).ok
    # A negative limit turns the rule off.
    assert match(job("Junior ML Engineer", description=text), Preferences(max_years=-1)).ok


def test_medior_dropped_from_saved_profile():
    assert "mid" not in Preferences().levels
    old = Preferences().to_dict()
    old["profile_version"] = 2
    old["levels"] = ["intern", "junior", "mid", "unknown"]
    prefs = Preferences.from_dict(old)
    assert prefs.levels == ["intern", "junior", "unknown"] and prefs.max_years == 1
    v = match(job("Medior ML Engineer"), prefs)
    assert not v.ok


def test_level_stated_only_in_the_text_is_filtered():
    v = match(job("AI Engineer", description="As a Senior AI Engineer, you will own the platform."), Preferences())
    assert not v.ok and v.reason == "level:senior"
    assert match(job("AI Engineer", description="You will learn from senior engineers."), Preferences()).ok


def test_may_fit_opens_pages_only_for_possible_matches():
    from jobradar.filters import may_fit
    prefs = Preferences()
    assert may_fit(job("AI Engineer"), prefs)
    assert may_fit(job("Python Developer"), prefs)  # the text may name the AI stack
    assert not may_fit(job("Senior AI Engineer"), prefs)
    assert not may_fit(job("Accountant"), prefs)
