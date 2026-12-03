"""Simulated vacancies: test filters, deduplication and message format without real sites.

Used by `jobradar simulate` (prints what would be sent), by the bot's /test command and when
SIMULATE=1. All companies and vacancies here are invented.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from ..models import Employment, Level, RawJob, Salary, WorkMode
from .base import Source, SourceContext, register

_NOW = datetime(2026, 1, 1, tzinfo=UTC)

SAMPLES: list[dict] = [
    dict(source="startupjobs", source_id="sim-1", title="Junior ML Engineer", company="Neuronka s.r.o.",
         location="Praha", salary=Salary(55000, 75000),
         description="Hledáme juniorního ML inženýra. Python, PyTorch, Docker, MLflow. Hybridní práce, 2 dny z domova.",
         employment=[Employment.FULL_TIME]),
    dict(source="jobscz", source_id="sim-1b", title="Junior ML Engineer (m/ž)", company="Neuronka, s.r.o.",
         location="Praha – Karlín", description="Duplicate listing of the same job on another site."),
    dict(source="ats", source_id="sim-2", title="MLOps Engineer", company="Datapivo a.s.",
         location="Brno, Czechia", salary=Salary(80000, 110000),
         description="You will build ML pipelines on Kubernetes with Airflow, MLflow and Terraform on AWS. "
                     "We work in English, hybrid in Brno.", employment=[Employment.FULL_TIME]),
    dict(source="mpsv", source_id="sim-3", title="Senior Data Engineer", company="Velká Banka a.s.",
         location="Praha", description="Spark, Kafka, SQL. Seniorní pozice."),
    dict(source="jobstack", source_id="sim-4", title="AI Engineer – LLM aplikace", company="Robotřík s.r.o.",
         location="Remote", work_mode=WorkMode.REMOTE, salary=Salary(None, 120000),
         description="LLM, RAG, LangChain, FastAPI, PostgreSQL + pgvector. Plně remote, IČO i HPP.",
         employment=[Employment.CONTRACT, Employment.FULL_TIME]),
    dict(source="startupjobs", source_id="sim-5", title="Data Science Intern", company="Kvantum Labs",
         location="Praha", level=Level.INTERN, salary=Salary(250, 300, "CZK", "hour"),
         description="Internship for students: Python, pandas, scikit-learn, Jupyter. 20 hours a week.",
         employment=[Employment.INTERNSHIP, Employment.PART_TIME]),
    dict(source="startupjobs", source_id="sim-6", title="Junior Marketing Specialist", company="Kvantum Labs",
         location="Praha", description="Social media, kampaně, copywriting."),
    dict(source="mpsv", source_id="sim-7", title="DevOps inženýr", company="Hrad IT s.r.o.",
         location="Ostrava", salary=Salary(60000, 80000),
         description="Linux, Docker, Kubernetes, Ansible, GitLab CI. Práce v kanceláři v Ostravě."),
    dict(source="ats", source_id="sim-8", title="Sales Manager – AI Platform", company="Datapivo a.s.",
         location="Praha", description="B2B sales of our AI platform."),
    dict(source="jobstack", source_id="sim-9", title="Python Developer (Trainee)", company="Kódovna z.s.",
         location="Plzeň", level=Level.INTERN,
         description="Trainee program: Python, Django, SQL, Git. Mentoring a home office 1 den v týdnu."),
    dict(source="ats", source_id="sim-10", title="Lead Machine Learning Engineer", company="Datapivo a.s.",
         location="Brno", description="Lead a team of 6 ML engineers."),
]


def simulated_jobs() -> list[RawJob]:
    jobs = []
    for i, sample in enumerate(SAMPLES):
        data = dict(sample)
        data.setdefault("url", f"https://example.com/jobs/{data['source_id']}")
        data.setdefault("posted_at", _NOW - timedelta(days=i))
        jobs.append(RawJob(**data))
    return jobs


@register
class SimulatorSource(Source):
    name = "simulator"
    title = "Симуляція (тестові вакансії)"
    default_interval_min = 60

    async def fetch(self, ctx: SourceContext) -> list[RawJob]:
        return simulated_jobs()
