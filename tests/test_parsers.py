import asyncio
import gzip
import json
from pathlib import Path

import httpx

from jobradar.http import PoliteClient
from jobradar.models import Employment, Level, WorkMode
from jobradar.sources import ats, jobscz, jobstack, jooble, linkedin, mpsv, startupjobs
from jobradar.sources.base import SourceContext
from jobradar.sources.jsonld import find_job_postings

FIX = Path(__file__).parent / "fixtures"


def test_startupjobs_sitemap_and_slug_filter():
    xml = """<urlset>
      <url><loc>https://www.startupjobs.cz/nabidka/99001/ai-engineer-llm</loc></url>
      <url><loc>https://www.startupjobs.cz/nabidka/99002/obchodni-zastupce</loc></url>
    </urlset>"""
    offers = startupjobs.parse_sitemap(xml)
    assert offers == [
        ("https://www.startupjobs.cz/nabidka/99001/ai-engineer-llm", "99001", "ai-engineer-llm"),
        ("https://www.startupjobs.cz/nabidka/99002/obchodni-zastupce", "99002", "obchodni-zastupce"),
    ]
    assert startupjobs.slug_matches("ai-engineer-llm", ["ai engineer"])
    assert not startupjobs.slug_matches("obchodni-zastupce", ["ai engineer", "python"])


def test_startupjobs_offer_jsonld():
    html = (FIX / "startupjobs_offer.html").read_text()
    raw = startupjobs.parse_offer(html, "https://www.startupjobs.cz/nabidka/99001/ai-engineer-llm", "99001")
    assert raw.title == "🧠 AI Engineer (LLM)"
    assert raw.company == "Pokusný Startup s.r.o."
    assert raw.location == "Praha"
    assert raw.salary.min == 60000 and raw.salary.max == 90000 and raw.salary.period == "month"
    assert raw.employment == [Employment.FULL_TIME, Employment.CONTRACT]
    assert "Python" in raw.skills
    assert raw.posted_at.year == 2026


def test_jsonld_ignores_broken_scripts():
    html = '<script type="application/ld+json">{broken</script>'
    assert find_job_postings(html) == []


def test_mpsv_stream_parser_keeps_only_it(tmp_path):
    data = (FIX / "mpsv_sample.json").read_bytes()
    path = tmp_path / "vm.json.gz"
    path.write_bytes(gzip.compress(data))
    jobs = mpsv.parse_file(path)
    assert [j.source_id for j in jobs] == ["90000001", "90000003"]  # 9412 (warehouse) dropped
    first, second = jobs
    assert first.title == "Junior Python vývojář"
    assert first.company == "Testovací Software s.r.o."
    assert first.location == "Brno"
    assert first.salary.min == 50000 and first.salary.max == 70000
    assert first.employment == [Employment.FULL_TIME]
    assert first.url.endswith("/90000001")
    assert second.location == "Moravskoslezský kraj"  # unknown town -> region
    assert second.employment == [Employment.TEMPORARY]


def test_mpsv_parser_reads_plain_json_too(tmp_path):
    path = tmp_path / "vm.json"
    path.write_bytes((FIX / "mpsv_sample.json").read_bytes())
    assert len(mpsv.parse_file(path)) == 2


def test_mpsv_iter_items_across_small_chunks():
    import io

    text = json.dumps({"polozky": [{"a": i, "s": "x" * 50} for i in range(30)]})
    items = list(mpsv.iter_items(io.StringIO(text), chunk=64))
    assert [i["a"] for i in items] == list(range(30))


def test_jobstack_listing():
    jobs = jobstack.parse_listing((FIX / "jobstack_listing.html").read_text())
    assert len(jobs) == 2
    first, second = jobs
    assert first.title == "Junior ML Engineer & Data"
    assert first.company == "Fiktivní Data s.r.o."
    assert first.location == "Brno"
    assert first.url == "https://www.jobstack.it/it-job/ml-engineer/7aa11bb22cc33"
    assert first.salary.min == 45000 and first.salary.max == 65000
    assert first.work_mode is WorkMode.HYBRID
    assert second.work_mode is WorkMode.REMOTE
    assert second.location == ""


def test_jobstack_detail():
    page = '<div class="wysiwyg-content pt-20"><p>Budete <b>vyvíjet</b> modely.</p></div>'
    assert jobstack.parse_detail(page) == "Budete vyvíjet modely."


def test_jobscz_search_cards():
    jobs = jobscz.parse_search((FIX / "jobscz_search.html").read_text())
    assert len(jobs) == 1
    job = jobs[0]
    assert job.source_id == "2000000001"
    assert job.url == "https://www.jobs.cz/rpd/2000000001/"
    assert job.title == "Junior Data Engineer (m/ž)"
    assert job.company == "Vymyšlená Analytika s.r.o."
    assert job.location == "Praha – Karlín"
    assert job.salary.min == 50000 and job.salary.max == 70000
    assert job.work_mode is WorkMode.HYBRID


def test_greenhouse_lever_and_location_filter():
    gh = ats.parse_greenhouse(
        {"jobs": [
            {"id": 1, "title": "ML Engineer", "absolute_url": "https://x/1", "location": {"name": "Prague, Czechia"},
             "content": "&lt;p&gt;PyTorch&lt;/p&gt;", "first_published": "2026-11-01T10:00:00Z"},
            {"id": 2, "title": "ML Engineer", "absolute_url": "https://x/2", "location": {"name": "Austin, TX"}},
        ]},
        "Example Corp",
    )
    words = ats.DEFAULT_LOCATION_WORDS
    kept = [j for j in gh if ats._keep(j, words)]
    assert [j.source_id for j in kept] == ["greenhouse:1"]

    lv = ats.parse_lever(
        [{"id": "abc", "text": "Data Engineer", "hostedUrl": "https://jobs.lever.co/x/abc",
          "categories": {"location": "Remote - Europe", "commitment": "Full-time"}, "workplaceType": "remote",
          "descriptionPlain": "Spark", "createdAt": 1767225600000}],
        "Example Corp",
    )
    assert lv[0].work_mode is WorkMode.REMOTE
    assert ats._keep(lv[0], words)  # remote, open to Europe
    assert lv[0].employment == [Employment.FULL_TIME]


def test_jooble_response():
    jobs = jooble.parse_response({"totalCount": 1, "jobs": [
        {"id": 77, "title": "Python Developer", "location": "Praha", "snippet": "Django", "salary": "60 000 Kč",
         "source": "example.cz", "type": "Full-time", "link": "https://jooble.org/desc/77", "company": "Firma",
         "updated": "2026-11-30T12:00:00.0000000"}]})
    assert jobs[0].source_id == "77"
    assert jobs[0].salary.min == 60000
    assert jobs[0].extra["via"] == "example.cz"


def test_mpsv_isolated_parse_matches_in_process(tmp_path):
    import asyncio

    path = tmp_path / "vm.json.gz"
    path.write_bytes(gzip.compress((FIX / "mpsv_sample.json").read_bytes()))
    child = asyncio.run(mpsv.parse_file_isolated(path))
    direct = mpsv.parse_file(path)
    assert [(j.source_id, j.title, j.salary, j.employment, j.location) for j in child] == [
        (j.source_id, j.title, j.salary, j.employment, j.location) for j in direct
    ]


def test_linkedin_search_cards():
    jobs = linkedin.parse_search((FIX / "linkedin_search.html").read_text())
    assert [j.source_id for j in jobs] == ["4000000001", "4000000002"]
    job = jobs[0]
    assert job.url == "https://www.linkedin.com/jobs/view/4000000001/"
    assert job.title == "Junior MLOps Engineer"
    assert job.company == "Vymyšlená AI & Data s.r.o."
    assert job.location == "Prague, Prague, Czechia"
    assert job.posted_at.date().isoformat() == "2026-12-02"
    assert jobs[1].company == "Smyšlená Firma a.s." and jobs[1].posted_at is None


def test_linkedin_detail_fills_description_level_employment():
    job = linkedin.parse_search((FIX / "linkedin_search.html").read_text())[0]
    linkedin.parse_detail((FIX / "linkedin_detail.html").read_text(), job)
    assert "MLflow a Kubernetes" in job.description
    assert job.level is Level.JUNIOR
    assert job.employment == [Employment.FULL_TIME]


def test_linkedin_fetch_skips_robots_and_details_only_new():
    search = (FIX / "linkedin_search.html").read_text()
    detail = (FIX / "linkedin_detail.html").read_text()
    requested = []

    def handler(request):
        requested.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /\n")
        if "seeMoreJobPostings" in request.url.path:
            return httpx.Response(200, text=search)
        return httpx.Response(200, text=detail)

    http = PoliteClient(httpx.AsyncClient(transport=httpx.MockTransport(handler)), "jobradar-test", min_interval=0)
    source = linkedin.LinkedInSource({"queries": ["MLOps"], "min_interval": 0})
    ctx = SourceContext(http=http, known_ids={"4000000002"})
    jobs = asyncio.run(source.fetch(ctx))
    assert {j.source_id for j in jobs} == {"4000000001", "4000000002"}
    assert "/robots.txt" not in requested
    assert [p for p in requested if "jobPosting" in p] == ["/jobs-guest/jobs/api/jobPosting/4000000001"]
    assert asyncio.run(source.fetch_description(
        ctx, "https://cz.linkedin.com/jobs/view/junior-mlops-engineer-at-x-4000000001?position=1")).startswith("<p>")
