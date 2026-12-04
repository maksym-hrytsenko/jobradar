"""Polite HTTP fetching for sources.

Rules (see docs/SOURCES.md): honest User-Agent, robots.txt is checked before every page,
at most one request per host every `min_interval` seconds, Retry-After is honored, and a
403/401 or a CAPTCHA page stops the source instead of being worked around.
"""

from __future__ import annotations

import asyncio
import logging
import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

log = logging.getLogger(__name__)

ROBOTS_TTL = 24 * 3600
ROBOTS_RETRY_DELAY = 2.0  # seconds; grows with each retry


def make_http_client(proxy_url: str = "", proxy_hosts: list[str] | None = None) -> httpx.AsyncClient:
    """The app's HTTP client. Requests to `proxy_hosts` and their subdomains go through `proxy_url`;
    on the server that is a local Cloudflare WARP proxy, because Jobs.cz refuses data-centre IPs.
    Everything else (Telegram, other sites) goes direct."""
    mounts: dict[str, httpx.AsyncBaseTransport] = {}
    if proxy_url:
        for host in proxy_hosts or []:
            mounts[f"all://{host}"] = httpx.AsyncHTTPTransport(proxy=proxy_url)
            mounts[f"all://*.{host}"] = httpx.AsyncHTTPTransport(proxy=proxy_url)
    return httpx.AsyncClient(follow_redirects=True, mounts=mounts)


class FetchError(RuntimeError):
    """A request failed in a way the source should report (not retry immediately)."""


class Blocked(FetchError):
    """The site refused us (403/401/CAPTCHA) or robots.txt disallows the URL. Never bypassed."""


class PoliteClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        user_agent: str,
        *,
        min_interval: float = 3.0,
        respect_robots: bool = True,
    ):
        self._http = http
        self._ua = user_agent
        self._min_interval = min_interval
        self._respect_robots = respect_robots
        self._last_request: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._robots: dict[str, tuple[float, RobotFileParser | None]] = {}

    @property
    def raw(self) -> httpx.AsyncClient:
        return self._http

    def _lock(self, host: str) -> asyncio.Lock:
        return self._locks.setdefault(host, asyncio.Lock())

    async def _wait_turn(self, host: str, interval: float) -> None:
        last = self._last_request.get(host, 0.0)
        delay = last + interval - time.monotonic()
        if delay > 0:
            await asyncio.sleep(delay)
        self._last_request[host] = time.monotonic()

    async def allowed(self, url: str) -> bool:
        if not self._respect_robots:
            return True
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        cached = self._robots.get(origin)
        ttl = ROBOTS_TTL if cached and cached[1] is not None else 3600  # retry unknown robots hourly
        if cached is None or time.monotonic() - cached[0] > ttl:
            parser: RobotFileParser | None = RobotFileParser()
            try:
                for attempt in range(3):  # a proxy or network hiccup must not read as "disallowed"
                    try:
                        resp = await self._http.get(origin + "/robots.txt", headers={"User-Agent": self._ua}, timeout=20)
                        break
                    except httpx.TransportError:
                        if attempt == 2:
                            raise
                        await asyncio.sleep(ROBOTS_RETRY_DELAY * (attempt + 1))
                if resp.status_code in (401, 403):
                    parser.disallow_all = True  # the site keeps robots out entirely
                elif resp.status_code >= 500:
                    parser = None  # unknown right now: be conservative below
                elif resp.status_code >= 400:
                    parser.allow_all = True  # no robots.txt means no restrictions
                else:
                    parser.parse(resp.text.splitlines())
            except httpx.HTTPError as exc:
                log.warning("robots.txt unavailable", extra={"origin": origin, "error": type(exc).__name__})
                parser = None  # unknown: be conservative below
            self._robots[origin] = (time.monotonic(), parser)
            cached = self._robots[origin]
        parser = cached[1]
        if parser is None:
            return False
        return parser.can_fetch(self._ua, url)

    async def _check_robots(self, url: str) -> None:
        if await self.allowed(url):
            return
        origin = "{0.scheme}://{0.netloc}".format(urlsplit(url))
        if self._robots.get(origin, (0, None))[1] is None:
            raise FetchError(f"robots.txt of {origin} is unavailable right now; retrying later")
        raise Blocked(f"robots.txt disallows {url}")

    async def request(
        self,
        method: str,
        url: str,
        *,
        check_robots: bool = True,
        interval: float | None = None,
        timeout: float = 30.0,
        **kwargs,
    ) -> httpx.Response:
        if check_robots:
            await self._check_robots(url)
        host = urlsplit(url).netloc
        headers = {"User-Agent": self._ua, **kwargs.pop("headers", {})}
        async with self._lock(host):
            for attempt in range(3):
                await self._wait_turn(host, self._min_interval if interval is None else interval)
                try:
                    resp = await self._http.request(method, url, headers=headers, timeout=timeout, **kwargs)
                except httpx.TransportError as exc:
                    if attempt == 2:
                        raise FetchError(f"{type(exc).__name__} for {host}") from None
                    await asyncio.sleep(5 * (attempt + 1))
                    continue
                if resp.status_code in (401, 403):
                    raise Blocked(f"HTTP {resp.status_code} from {host}")
                if resp.status_code == 429 or resp.status_code >= 500:
                    if attempt == 2:
                        raise FetchError(f"HTTP {resp.status_code} from {host}")
                    retry_after = resp.headers.get("Retry-After", "")
                    wait = int(retry_after) if retry_after.isdigit() else 30 * (attempt + 1)
                    if wait > 600:
                        raise FetchError(f"HTTP {resp.status_code} from {host}, retry after {wait}s")
                    await asyncio.sleep(wait)
                    continue
                if resp.status_code >= 400:
                    raise FetchError(f"HTTP {resp.status_code} for {url}")
                if _looks_like_captcha(resp):
                    raise Blocked(f"CAPTCHA/bot check from {host}")
                return resp
        raise FetchError(f"too many retries for {host}")

    async def download(self, url: str, path, *, timeout: float = 300.0) -> int:
        """Stream a large file to disk (robots.txt checked). Returns the number of bytes."""
        await self._check_robots(url)
        host = urlsplit(url).netloc
        size = 0
        async with self._lock(host):
            await self._wait_turn(host, self._min_interval)
            try:
                async with self._http.stream("GET", url, headers={"User-Agent": self._ua}, timeout=timeout) as resp:
                    if resp.status_code in (401, 403):
                        raise Blocked(f"HTTP {resp.status_code} from {host}")
                    if resp.status_code >= 400:
                        raise FetchError(f"HTTP {resp.status_code} for {url}")
                    with open(path, "wb") as fh:
                        # Raw bytes: a .gz file must stay compressed even if the server also sets
                        # Content-Encoding (httpx would otherwise inflate 17 MB into 180 MB on disk).
                        async for part in resp.aiter_raw(1 << 16):
                            fh.write(part)
                            size += len(part)
            except httpx.TransportError as exc:
                raise FetchError(f"{type(exc).__name__} for {host}") from None
        return size

    async def get(self, url: str, **kwargs) -> httpx.Response:
        return await self.request("GET", url, **kwargs)

    async def post(self, url: str, **kwargs) -> httpx.Response:
        return await self.request("POST", url, **kwargs)


def _looks_like_captcha(resp: httpx.Response) -> bool:
    ctype = resp.headers.get("content-type", "")
    if "html" not in ctype:
        return False
    head = resp.text[:4000].lower()
    return any(marker in head for marker in ("g-recaptcha", "hcaptcha", "cf-challenge", "captcha-delivery"))
