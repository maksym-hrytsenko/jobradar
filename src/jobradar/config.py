"""Process configuration from environment variables (.env). Secrets live only there."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_USER_AGENT = "jobradar/0.1 (personal job alerts bot)"


def _load_dotenv(path: Path) -> None:
    """Minimal .env reader: KEY=VALUE lines; real environment variables win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), value)


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    return int(raw) if raw else default


def _float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    return float(raw) if raw else default


@dataclass(slots=True)
class Config:
    telegram_token: str
    owner_id: int
    data_dir: Path
    sources_file: Path
    timezone: str = "Europe/Prague"
    log_level: str = "INFO"
    log_format: str = "text"  # text | json
    user_agent: str = DEFAULT_USER_AGENT
    translator: str = "auto"  # auto | deepl | claude | none
    deepl_api_key: str = ""
    anthropic_api_key: str = ""
    claude_model: str = "claude-haiku-5-5"
    ai_daily_budget_usd: float = 0.20
    jooble_api_key: str = ""
    simulate: bool = False
    proxy_url: str = ""  # e.g. a local Cloudflare WARP proxy: http://127.0.0.1:40000
    proxy_hosts: list[str] = field(default_factory=list)  # sites (and subdomains) reached through it
    secrets: list[str] = field(default_factory=list)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "jobradar.db"

    @classmethod
    def from_env(cls, *, require_telegram: bool = True) -> Config:
        _load_dotenv(ROOT / ".env")
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        owner = os.environ.get("TELEGRAM_OWNER_ID", "").strip()
        if require_telegram and (not token or not owner.isdigit()):
            raise SystemExit(
                "TELEGRAM_BOT_TOKEN and TELEGRAM_OWNER_ID must be set in .env (see .env.example)"
            )
        data_dir = Path(os.environ.get("DATA_DIR", ROOT / "data")).expanduser()
        cfg = cls(
            telegram_token=token,
            owner_id=int(owner) if owner.isdigit() else 0,
            data_dir=data_dir,
            sources_file=Path(os.environ.get("SOURCES_FILE", ROOT / "config" / "sources.toml")),
            timezone=os.environ.get("TZ_NAME", "Europe/Prague"),
            log_level=os.environ.get("LOG_LEVEL", "INFO").upper(),
            log_format=os.environ.get("LOG_FORMAT", "text"),
            user_agent=os.environ.get("HTTP_USER_AGENT", "").strip() or DEFAULT_USER_AGENT,
            translator=os.environ.get("TRANSLATOR", "auto").strip().lower(),
            deepl_api_key=os.environ.get("DEEPL_API_KEY", "").strip(),
            anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", "").strip(),
            claude_model=os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5").strip(),
            ai_daily_budget_usd=_float("AI_DAILY_BUDGET_USD", 0.20),
            jooble_api_key=os.environ.get("JOOBLE_API_KEY", "").strip(),
            simulate=os.environ.get("SIMULATE", "").strip().lower() in ("1", "true", "yes"),
            proxy_url=os.environ.get("PROXY_URL", "").strip(),
            proxy_hosts=[h.strip().lower() for h in os.environ.get("PROXY_HOSTS", "").split(",") if h.strip()],
        )
        cfg.secrets = [s for s in (token, cfg.deepl_api_key, cfg.anthropic_api_key, cfg.jooble_api_key) if s]
        return cfg


def load_sources_config(path: Path) -> dict:
    """config/sources.toml: which sources run, how often, and their options."""
    if not path.is_file():
        return {}
    with path.open("rb") as fh:
        return tomllib.load(fh)
