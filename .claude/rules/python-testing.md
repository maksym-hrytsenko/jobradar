---
paths:
  - "**/*.py"
---
# Python testing in Job Radar

Adapted from ECC's `rules/python/testing.md` (MIT, see `.claude/ECC-LICENSE`).

- Only `pytest` is available (`[dev]`). No pytest-asyncio, pytest-cov or pytest-mock: async code is tested with `asyncio.run(...)`, patching with `monkeypatch`.
- `filterwarnings = ["error"]`: every warning fails the run. Close SQLite connections and httpx clients (context managers or fixtures with teardown).
- No network, ever: HTTP through `httpx.MockTransport`, Telegram through `FakeTelegram` (`tests/conftest.py`), Claude through `FakeMessages` (`tests/test_translate_http.py`).
- Source parsing is tested against fixtures in `tests/fixtures`: invented data in the real page structure, with the check date in a comment. Never commit real pages.
- Required new cases: changes to level, work format, skills, dedup or filters go to `test_normalize.py`, `test_dedup.py`, `test_filters.py`, plus `jobradar simulate --defaults` without surprises. A new source needs a fixture and a test.
- No secrets or owner data in tests, fixtures or names. The owner id in tests is `OWNER = 111`.
- While working: `.venv/bin/pytest -q tests/test_<area>.py` for the related tests; `make test` (whole suite) before committing.
