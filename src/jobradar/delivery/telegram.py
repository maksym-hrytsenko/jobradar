"""Minimal Telegram Bot API client over httpx: long polling, messages, inline keyboards."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

log = logging.getLogger(__name__)

MAX_TEXT = 4096


class TelegramError(RuntimeError):
    def __init__(self, method: str, description: str, code: int | None = None):
        super().__init__(f"{method}: {description}")
        self.code = code
        self.description = description


class TelegramClient:
    def __init__(self, token: str, http: httpx.AsyncClient, *, base_url: str = "https://api.telegram.org"):
        self._url = f"{base_url}/bot{token}/"
        self._http = http

    async def call(self, method: str, payload: dict[str, Any] | None = None, *, timeout: float = 30.0) -> Any:
        for attempt in range(4):
            try:
                response = await self._http.post(self._url + method, json=payload or {}, timeout=timeout)
            except httpx.TransportError as exc:
                if attempt == 3:
                    raise TelegramError(method, f"network error: {type(exc).__name__}") from None
                await asyncio.sleep(2**attempt)
                continue
            data = response.json()
            if data.get("ok"):
                return data.get("result")
            code = data.get("error_code")
            if code == 429:
                retry_after = int(data.get("parameters", {}).get("retry_after", 5))
                log.warning("telegram flood limit", extra={"method": method, "retry_after": retry_after})
                await asyncio.sleep(retry_after + 1)
                continue
            if code and code >= 500 and attempt < 3:
                await asyncio.sleep(2**attempt)
                continue
            raise TelegramError(method, data.get("description", "unknown error"), code)
        raise TelegramError(method, "too many retries")

    async def send_message(
        self,
        chat_id: int,
        text: str,
        *,
        silent: bool = False,
        reply_markup: dict | None = None,
        reply_to: int | None = None,
    ) -> dict:
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text[:MAX_TEXT],
            "parse_mode": "HTML",
            "disable_notification": silent,
            "link_preview_options": {"is_disabled": True},
        }
        if reply_markup:
            payload["reply_markup"] = reply_markup
        if reply_to:
            payload["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
        return await self.call("sendMessage", payload)

    async def edit_reply_markup(self, chat_id: int, message_id: int, reply_markup: dict) -> Any:
        try:
            return await self.call(
                "editMessageReplyMarkup", {"chat_id": chat_id, "message_id": message_id, "reply_markup": reply_markup}
            )
        except TelegramError as exc:
            if "message is not modified" in exc.description:
                return None
            raise

    async def edit_message(self, chat_id: int, message_id: int, text: str, reply_markup: dict | None = None) -> Any:
        payload: dict[str, Any] = {"chat_id": chat_id, "message_id": message_id, "text": text[:MAX_TEXT],
                                   "parse_mode": "HTML", "link_preview_options": {"is_disabled": True}}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        try:
            return await self.call("editMessageText", payload)
        except TelegramError as exc:
            if "message is not modified" in exc.description:
                return None
            raise

    async def delete_message(self, chat_id: int, message_id: int) -> bool:
        """False when Telegram refuses (e.g. the message is older than 48 hours)."""
        try:
            await self.call("deleteMessage", {"chat_id": chat_id, "message_id": message_id})
        except TelegramError as exc:
            log.info("delete refused", extra={"message_id": message_id, "error": exc.description})
            return False
        return True

    async def answer_callback(self, callback_id: str, text: str = "") -> Any:
        return await self.call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text[:200]})

    async def get_updates(self, offset: int | None, timeout: int = 50) -> list[dict]:
        payload: dict[str, Any] = {"timeout": timeout, "allowed_updates": ["message", "callback_query"]}
        if offset is not None:
            payload["offset"] = offset
        return await self.call("getUpdates", payload, timeout=timeout + 10)

    async def get_me(self) -> dict:
        return await self.call("getMe")

    async def set_my_commands(self, commands: list[tuple[str, str]], language_code: str = "") -> Any:
        payload: dict[str, Any] = {"commands": [{"command": c, "description": d} for c, d in commands]}
        if language_code:
            payload["language_code"] = language_code
        return await self.call("setMyCommands", payload)


def split_text(text: str, limit: int = MAX_TEXT - 96) -> list[str]:
    """Split a long text at paragraph/line boundaries into Telegram-sized parts."""
    parts: list[str] = []
    rest = text
    while len(rest) > limit:
        cut = rest.rfind("\n\n", 0, limit)
        if cut < limit // 2:
            cut = rest.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = rest.rfind(" ", 0, limit)
        if cut <= 0:
            cut = limit
        parts.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip()
    if rest:
        parts.append(rest)
    return parts
