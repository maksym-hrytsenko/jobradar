"""Usage log (usage_log.py): one JSON line per paid call, same format in every project."""

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest

from jobradar import usage_log
from jobradar.translate import ClaudeProvider, DeepLProvider
from test_translate_http import FakeMessages

FIELDS = {"v", "ts", "project", "feature", "provider", "model", "input_tokens", "output_tokens",
          "cache_read_tokens", "cache_write_tokens", "chars", "cost_usd"}


@pytest.fixture
def log_file(tmp_path):
    path = tmp_path / "data" / "usage.jsonl"
    usage_log.configure(path)
    yield path
    usage_log.configure(None)


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_off_by_default(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    usage_log.configure(None)
    usage_log.record("translate", model="claude-haiku-5-5")
    assert not list(tmp_path.rglob("*.jsonl"))


def test_write_failure_does_not_raise(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    usage_log.configure(blocker / "usage.jsonl")
    try:
        usage_log.record("translate", model="claude-haiku-5-5")
    finally:
        usage_log.configure(None)


def test_claude_translation_is_logged(log_file, db):
    pytest.importorskip("anthropic")
    provider = ClaudeProvider("key", "claude-haiku-5-5", 0.20, client=SimpleNamespace(messages=FakeMessages()))
    asyncio.run(provider.translate("Text", "uk", db))
    [entry] = lines(log_file)
    assert set(entry) == FIELDS
    assert (entry["project"], entry["feature"], entry["provider"]) == ("jobradar", "translate", "anthropic")
    assert (entry["input_tokens"], entry["output_tokens"]) == (1000, 1500)
    assert entry["cost_usd"] == pytest.approx(1000 * 0.10 / 1e6 + 1500 * 0.50 / 1e6)


def test_deepl_translation_is_logged_in_characters(log_file, db):
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json={"translations": [{"text": "Привіт"}]}))

    async def go():
        async with httpx.AsyncClient(transport=transport) as http:
            await DeepLProvider(http, "abc:fx").translate("Hello", "uk", db)

    asyncio.run(go())
    [entry] = lines(log_file)
    assert (entry["provider"], entry["model"], entry["chars"]) == ("deepl", "deepl-free", 5)
    assert entry["input_tokens"] == 0 and entry["cost_usd"] == 0
