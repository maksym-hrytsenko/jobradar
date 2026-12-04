"""On-demand translation of a vacancy description ("Translate" button only), cached per job+language.

Providers (TRANSLATOR in .env):
  deepl   DeepL API Free: 500,000 characters/month free (key ends with ":fx"); Pro is paid per character.
  claude  Claude Haiku 5.5 through the Anthropic API: ~$0.001 per description, daily budget enforced.
  auto    deepl if DEEPL_API_KEY is set, else claude if ANTHROPIC_API_KEY is set, else none.
Costs and limits: docs/COSTS.md (keep PRICES below and that file in sync).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

from . import usage_log
from .storage import Database

log = logging.getLogger(__name__)

MAX_CHARS = 6000  # longer descriptions are cut (at a paragraph) before translating
DEEPL_FREE_MONTHLY_CHARS = 500_000
DEEPL_SAFETY_MARGIN = 10_000

# USD per 1M tokens (input, output) — keep in sync with docs/COSTS.md
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.00, 10.00)}

LANG_NAMES = {"uk": "Ukrainian", "en": "English", "cs": "Czech", "ru": "Russian", "de": "German", "pl": "Polish"}
DEEPL_TARGET = {"uk": "UK", "en": "EN-GB", "cs": "CS", "ru": "RU", "de": "DE", "pl": "PL"}


class TranslationError(RuntimeError):
    """Shown to the owner (Ukrainian text)."""


@dataclass(slots=True)
class Translation:
    text: str
    provider: str
    cached: bool


def trim_for_translation(text: str, limit: int = MAX_CHARS) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    cut = text.rfind("\n", 0, limit)
    return text[: cut if cut > limit // 2 else limit].rstrip(), True


class DeepLProvider:
    name = "deepl"

    def __init__(self, http: httpx.AsyncClient, key: str):
        self._http = http
        self._key = key
        self.free = key.endswith(":fx")
        self._url = ("https://api-free.deepl.com" if self.free else "https://api.deepl.com") + "/v2/translate"

    async def translate(self, text: str, target: str, db: Database) -> str:
        if target not in DEEPL_TARGET:
            raise TranslationError(f"DeepL не підтримує мову «{target}» у налаштуваннях бота.")
        if self.free and db.usage_month(self.name) + len(text) > DEEPL_FREE_MONTHLY_CHARS - DEEPL_SAFETY_MARGIN:
            raise TranslationError("Місячний безкоштовний ліміт DeepL (500 000 символів) вичерпано.")
        try:
            resp = await self._http.post(
                self._url,
                headers={"Authorization": f"DeepL-Auth-Key {self._key}"},
                json={"text": [text], "target_lang": DEEPL_TARGET[target]},
                timeout=60,
            )
        except httpx.HTTPError as exc:
            raise TranslationError(f"DeepL недоступний ({type(exc).__name__}).") from None
        if resp.status_code == 456:
            raise TranslationError("Ліміт символів DeepL вичерпано.")
        if resp.status_code >= 400:
            raise TranslationError(f"DeepL повернув помилку {resp.status_code}.")
        db.add_usage(self.name, len(text), 0.0)
        usage_log.record("translate", provider="deepl", model="deepl-free" if self.free else "deepl-pro",
                         chars=len(text))
        return resp.json()["translations"][0]["text"]


class ClaudeProvider:
    name = "claude"

    def __init__(self, key: str, model: str, daily_budget_usd: float, client=None):
        self._key = key
        self._model = model
        self._budget = daily_budget_usd
        self._client = client  # injected in tests

    def _get_client(self):
        if self._client is None:
            import anthropic  # optional dependency: pip install -e .[ai]

            self._client = anthropic.AsyncAnthropic(api_key=self._key, max_retries=2, timeout=90)
        return self._client

    def estimate(self, text: str) -> float:
        price_in, price_out = PRICES.get(self._model, PRICES["claude-haiku-5-5"])
        tokens = len(text) / 3  # Czech/English ~3-4 characters per token
        return (tokens + 200) * price_in / 1e6 + tokens * 1.6 * price_out / 1e6

    async def translate(self, text: str, target: str, db: Database) -> str:
        _, spent = db.usage_today(self.name)
        if spent + self.estimate(text) > self._budget:
            raise TranslationError(f"Денний бюджет ШІ (${self._budget:.2f}) вичерпано, спробуйте завтра.")
        import anthropic

        client = self._get_client()
        language = LANG_NAMES.get(target, target)
        try:
            response = await client.messages.create(
                model=self._model,
                max_tokens=8000,
                output_config={"effort": "low"},
                system=(
                    f"Translate the job description the user sends into {language}. Keep the structure "
                    "(paragraphs, bullet points), keep technology names, company names and salaries as they are. "
                    "Output only the translation."
                ),
                messages=[{"role": "user", "content": text}],
            )
        except anthropic.RateLimitError:
            raise TranslationError("Забагато запитів до Claude, спробуйте за хвилину.") from None
        except anthropic.APIStatusError as exc:
            raise TranslationError(f"Claude повернув помилку {exc.status_code}.") from None
        except anthropic.APIConnectionError:
            raise TranslationError("Claude недоступний (мережа).") from None
        price_in, price_out = PRICES.get(self._model, PRICES["claude-haiku-5-5"])
        usage = response.usage
        cost = usage.input_tokens * price_in / 1e6 + usage.output_tokens * price_out / 1e6
        db.add_usage(self.name, usage.input_tokens + usage.output_tokens, cost)
        usage_log.record("translate", model=self._model, usage=usage, cost_usd=cost)
        if response.stop_reason == "refusal":
            raise TranslationError("Модель відмовилася перекладати цей текст.")
        out = "".join(block.text for block in response.content if block.type == "text").strip()
        if not out:
            raise TranslationError("Модель повернула порожню відповідь.")
        return out


class Translator:
    def __init__(self, db: Database, provider):
        self._db = db
        self._provider = provider

    @property
    def enabled(self) -> bool:
        return self._provider is not None

    @property
    def provider_name(self) -> str:
        return self._provider.name if self._provider else "none"

    async def translate_job(self, job_id: int, text: str, target: str) -> Translation:
        cached = self._db.get_translation(job_id, target)
        if cached:
            return Translation(cached, "cache", True)
        if not self._provider:
            raise TranslationError("Переклад вимкнено: додайте DEEPL_API_KEY або ANTHROPIC_API_KEY у .env.")
        body, trimmed = trim_for_translation(text)
        result = await self._provider.translate(body, target, self._db)
        if trimmed:
            result += "\n\n[…]"
        self._db.save_translation(job_id, target, self._provider.name, result)
        log.info("translated", extra={"job_id": job_id, "provider": self._provider.name, "chars": len(body)})
        return Translation(result, self._provider.name, False)


def build_translator(cfg, db: Database, http: httpx.AsyncClient) -> Translator:
    choice = cfg.translator
    if choice == "auto":
        choice = "deepl" if cfg.deepl_api_key else "claude" if cfg.anthropic_api_key else "none"
    if choice == "deepl" and cfg.deepl_api_key:
        return Translator(db, DeepLProvider(http, cfg.deepl_api_key))
    if choice == "claude" and cfg.anthropic_api_key:
        return Translator(db, ClaudeProvider(cfg.anthropic_api_key, cfg.claude_model, cfg.ai_daily_budget_usd))
    if choice not in ("none", "deepl", "claude"):
        log.warning("unknown TRANSLATOR value, translation disabled", extra={"value": cfg.translator})
    return Translator(db, None)
