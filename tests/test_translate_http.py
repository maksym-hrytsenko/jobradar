import asyncio
import logging
from types import SimpleNamespace

import httpx
import pytest

from jobradar.http import Blocked, FetchError, PoliteClient
from jobradar.logging_setup import RedactFilter
from jobradar.translate import ClaudeProvider, DeepLProvider, TranslationError, Translator, trim_for_translation


def run(coro):
    return asyncio.run(coro)


# --- translation -----------------------------------------------------------------------------


class FakeMessages:
    def __init__(self):
        self.requests = []

    async def create(self, **kwargs):
        self.requests.append(kwargs)
        return SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text="Переклад")],
            usage=SimpleNamespace(input_tokens=1000, output_tokens=1500),
        )


def test_claude_request_shape_and_cost(db):
    pytest.importorskip("anthropic")
    fake = SimpleNamespace(messages=FakeMessages())
    provider = ClaudeProvider("key", "claude-haiku-5-5", 0.20, client=fake)
    assert run(provider.translate("Text", "uk", db)) == "Переклад"
    request = fake.messages.requests[0]
    assert request["model"] == "claude-haiku-5-5"
    assert "Ukrainian" in request["system"]
    assert "temperature" not in request and "top_p" not in request
    units, cost = db.usage_today("claude")
    assert units == 2500
    assert cost == pytest.approx(1000 * 0.10 / 1e6 + 1500 * 0.50 / 1e6)


def test_claude_budget_blocks_before_calling(db):
    fake = SimpleNamespace(messages=FakeMessages())
    provider = ClaudeProvider("key", "claude-haiku-5-5", 0.0, client=fake)
    with pytest.raises(TranslationError):
        run(provider.translate("Text", "uk", db))
    assert fake.messages.requests == []


def test_deepl_free_endpoint_and_monthly_limit(db):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"translations": [{"text": "Привіт"}]})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = DeepLProvider(http, "abc:fx")
    assert run(provider.translate("Ahoj", "uk", db)) == "Привіт"
    assert seen[0].url.host == "api-free.deepl.com"
    assert seen[0].headers["Authorization"] == "DeepL-Auth-Key abc:fx"
    db.add_usage("deepl", 495_000, 0)
    with pytest.raises(TranslationError):
        run(provider.translate("x" * 10_000, "uk", db))


def test_trim_long_text():
    text = "a" * 5000 + "\n" + "b" * 5000
    trimmed, cut = trim_for_translation(text, 6000)
    assert cut and trimmed == "a" * 5000


def test_translator_cache(db):
    class P:
        name = "p"
        calls = 0

        async def translate(self, text, target, db):
            P.calls += 1
            return text.upper()

    tr = Translator(db, P())
    db.conn.execute("INSERT INTO jobs(id, dedup_key, company_norm, source, source_id, url, title, company, city, "
                    "location, work_mode, level, employment, skills, language, description, extra, first_seen, last_seen)"
                    " VALUES (1,'k','c','s','1','u','t','c','','','unknown','unknown','[]','[]','cs','','{}','x','x')")
    assert run(tr.translate_job(1, "ahoj", "uk")).text == "AHOJ"
    again = run(tr.translate_job(1, "ahoj", "uk"))
    assert again.cached and P.calls == 1


# --- polite HTTP -----------------------------------------------------------------------------


def _client(handler):
    return PoliteClient(httpx.AsyncClient(transport=httpx.MockTransport(handler)), "jobradar-test", min_interval=0)


def test_robots_disallow_is_respected():
    hits = []

    def handler(request):
        hits.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /hledat/\n")
        return httpx.Response(200, text="ok")

    client = _client(handler)
    assert run(client.get("https://example.cz/prace/")).text == "ok"
    with pytest.raises(Blocked):
        run(client.get("https://example.cz/hledat/python"))
    assert "/hledat/python" not in hits


def test_403_is_not_bypassed():
    calls = []

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        calls.append(request)
        return httpx.Response(403)

    with pytest.raises(Blocked):
        run(_client(handler).get("https://example.cz/x"))
    assert len(calls) == 1  # no retries with other headers


def test_captcha_page_stops_source():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, text='<div class="g-recaptcha"></div>', headers={"content-type": "text/html"})

    with pytest.raises(Blocked):
        run(_client(handler).get("https://example.cz/x"))


def test_user_agent_is_sent():
    agents = []

    def handler(request):
        agents.append(request.headers["User-Agent"])
        return httpx.Response(404 if request.url.path == "/robots.txt" else 200)

    run(_client(handler).get("https://example.cz/x"))
    assert set(agents) == {"jobradar-test"}


def test_log_redaction():
    record = logging.LogRecord("x", logging.INFO, "", 0, "POST https://api.telegram.org/bot123456:ABC-def/sendMessage "
                               "key=sekret-key-1", None, None)
    RedactFilter(["sekret-key-1"]).filter(record)
    assert "ABC-def" not in record.msg and "sekret" not in record.msg


def test_proxy_only_for_listed_hosts():
    import asyncio

    from jobradar.http import make_http_client

    async def check():
        async with make_http_client("http://127.0.0.1:40000", ["jobs.cz"]) as client:
            direct = client._transport  # the default, unproxied transport
            for url in ("https://www.jobs.cz/prace/", "https://jobs.cz/robots.txt", "https://o2.jobs.cz/pd/1"):
                assert client._transport_for_url(httpx.URL(url)) is not direct, url
            for url in ("https://api.telegram.org/x", "https://www.startupjobs.cz/", "https://notjobs.cz/"):
                assert client._transport_for_url(httpx.URL(url)) is direct, url
        async with make_http_client() as plain:
            assert plain._transport_for_url(httpx.URL("https://www.jobs.cz/")) is plain._transport

    asyncio.run(check())


def test_robots_hiccup_is_retried(monkeypatch):
    monkeypatch.setattr("jobradar.http.ROBOTS_RETRY_DELAY", 0)
    fails = [1]

    def handler(request):
        if request.url.path == "/robots.txt" and fails:
            fails.pop()
            raise httpx.ProxyError("proxy hiccup")
        return httpx.Response(200, text="User-agent: *\nDisallow: /private/\n")

    assert run(_client(handler).get("https://example.cz/prace/")).status_code == 200


def test_unreachable_robots_is_not_reported_as_disallowed(monkeypatch):
    monkeypatch.setattr("jobradar.http.ROBOTS_RETRY_DELAY", 0)

    def handler(request):
        raise httpx.ProxyError("proxy down")

    with pytest.raises(FetchError) as err:
        run(_client(handler).get("https://example.cz/prace/"))
    assert not isinstance(err.value, Blocked) and "unavailable" in str(err.value)
