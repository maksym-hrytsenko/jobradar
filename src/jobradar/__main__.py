"""Command line: jobradar run | simulate | check-sources | healthcheck | export | sprint."""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from datetime import UTC, datetime

import httpx

from . import usage_log
from .config import Config, load_sources_config
from .logging_setup import setup_logging

HEARTBEAT_MAX_AGE = 300


def _plain(html_text: str) -> str:
    text = re.sub(r'<a href="([^"]*)">(.*?)</a>', r"\2 <\1>", html_text)
    return re.sub(r"<[^>]+>", "", text).replace("&amp;", "&").replace("&quot;", '"')


def cmd_run(_args) -> int:
    from .app import App

    cfg = Config.from_env()
    setup_logging(cfg.log_level, cfg.log_format, cfg.secrets)
    usage_log.configure(cfg.data_dir / "usage.jsonl")
    asyncio.run(App(cfg).run())
    return 0


def cmd_simulate(args) -> int:
    """Simulated vacancies through normalization, dedup and the owner's filters; prints messages."""
    from .delivery.formatter import format_job
    from .filters import match
    from .normalize import normalize
    from .pipeline import ingest, load_prefs
    from .preferences import Preferences
    from .sources.simulator import simulated_jobs
    from .storage import Database

    cfg = Config.from_env(require_telegram=False)
    prefs = Preferences()
    if not args.defaults and cfg.db_path.exists():
        saved = Database(cfg.db_path)
        prefs = load_prefs(saved)
        saved.close()
    db = Database(":memory:")
    raws = simulated_jobs()
    result = ingest(db, raws, prefs)
    print(f"{result.fetched} simulated, {result.duplicates} duplicates, {result.matched} match\n")
    for job_id in db.pending():
        print(_plain(format_job(db.get_job(job_id), prefs.ui_language, args.format or prefs.format)))
        print("-" * 60)
    print("\nFiltered out:")
    for raw in raws:
        verdict = match(normalize(raw), prefs)
        if not verdict.ok:
            print(f"  {raw.title}  [{verdict.reason}]")
    db.close()
    return 0


def cmd_check_sources(args) -> int:
    """Fetch every enabled source once (nothing stored) and report counts. Used after deploy."""
    from .http import PoliteClient, make_http_client
    from .models import RawJob
    from .normalize import normalize
    from .preferences import Preferences
    from .sources import build_sources
    from .sources.base import SourceContext

    cfg = Config.from_env(require_telegram=False)
    setup_logging("WARNING", "text", cfg.secrets)
    sources_cfg = load_sources_config(cfg.sources_file)
    sources = build_sources(sources_cfg)
    if args.only:
        sources = [s for s in sources if s.name in args.only]

    async def check() -> int:
        failed = 0
        async with make_http_client(cfg.proxy_url, cfg.proxy_hosts) as http:
            polite = PoliteClient(http, cfg.user_agent, min_interval=3)
            for source in sources:
                ctx = SourceContext(http=polite, keywords=Preferences().include,
                                    secrets={"jooble": cfg.jooble_api_key})
                reason = source.available(ctx)
                if reason:
                    print(f"- {source.name}: skipped ({reason})")
                    continue
                started = datetime.now(UTC)
                try:
                    raws: list[RawJob] = await source.fetch(ctx)
                except Exception as exc:
                    failed += 1
                    print(f"✗ {source.name}: {type(exc).__name__}: {exc}")
                    continue
                secs = (datetime.now(UTC) - started).total_seconds()
                sample = normalize(raws[0]) if raws else None
                print(f"✓ {source.name}: {len(raws)} vacancies in {secs:.0f}s"
                      + (f" — e.g. «{sample.title}» / {sample.company} / {sample.city or sample.location}" if sample else ""))
        return failed

    return 1 if asyncio.run(check()) else 0


def cmd_healthcheck(_args) -> int:
    """Exit 0 if the scheduler wrote a heartbeat in the last 5 minutes."""
    from .storage import Database

    cfg = Config.from_env(require_telegram=False)
    if not cfg.db_path.exists():
        print("no database yet")
        return 1
    db = Database(cfg.db_path)
    beat = db.get_setting("heartbeat")
    runs = db.source_runs()
    db.close()
    if not beat:
        print("no heartbeat yet")
        return 1
    age = (datetime.now(UTC) - datetime.fromisoformat(beat)).total_seconds()
    for name, run in sorted(runs.items()):
        state = "ok" if not run["last_error"] else f"error: {run['last_error'][:80]}"
        print(f"{name}: last run {run['last_run']}, {state}")
    print(f"heartbeat {age:.0f}s ago")
    return 0 if age <= HEARTBEAT_MAX_AGE else 1


def cmd_export(_args) -> int:
    """Print found and liked vacancies as JSON. Opens the database read-only."""
    from .export import export

    cfg = Config.from_env(require_telegram=False)
    if not cfg.db_path.exists():
        print(f"no database at {cfg.db_path}", file=sys.stderr)
        return 1
    print(json.dumps(export(cfg.db_path), ensure_ascii=False))
    return 0


def cmd_sprint(_args) -> int:
    """Read the sprint state as JSON from stdin and store it."""
    from .sprint import set_sprint
    from .storage import Database

    cfg = Config.from_env(require_telegram=False)
    if not cfg.db_path.exists():
        print(f"no database at {cfg.db_path}", file=sys.stderr)
        return 1
    db = Database(cfg.db_path)
    try:
        print(json.dumps({"queued": set_sprint(db, json.load(sys.stdin))}))
    except ValueError as exc:
        print(f"bad sprint: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()
    return 0


def cmd_decide(_args) -> int:
    """Read decisions changed in the desktop app as JSON from stdin and store them."""
    from .decisions import apply_decisions
    from .storage import Database

    cfg = Config.from_env(require_telegram=False)
    if not cfg.db_path.exists():
        print(f"no database at {cfg.db_path}", file=sys.stderr)
        return 1
    db = Database(cfg.db_path)
    try:
        print(json.dumps({"stored": apply_decisions(db, json.load(sys.stdin))}))
    except ValueError as exc:
        print(f"bad decisions: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jobradar", description="Telegram bot with Czech job vacancies")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run", help="run the bot").set_defaults(func=cmd_run)
    sim = sub.add_parser("simulate", help="show what simulated vacancies would look like")
    sim.add_argument("--defaults", action="store_true", help="use the starting profile, not saved settings")
    sim.add_argument("--format", choices=["full", "short"])
    sim.set_defaults(func=cmd_simulate)
    chk = sub.add_parser("check-sources", help="fetch every enabled source once, store nothing")
    chk.add_argument("only", nargs="*", help="source names (default: all enabled)")
    chk.set_defaults(func=cmd_check_sources)
    sub.add_parser("healthcheck", help="exit 0 when the bot is alive").set_defaults(func=cmd_healthcheck)
    sub.add_parser("export", help="print found and liked vacancies as JSON (read-only)").set_defaults(func=cmd_export)
    sub.add_parser("sprint", help="set the job-search sprint from JSON on stdin").set_defaults(func=cmd_sprint)
    sub.add_parser("decide", help="store decisions changed in the desktop app (JSON on stdin)").set_defaults(func=cmd_decide)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
