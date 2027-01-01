"""Isolated Telegram long-polling gateway over Daneel's core (allowlist-only)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from . import config
from .core import Conversation
from .memory import MemoryStore

log = logging.getLogger(__name__)
MAX_REPLY_CHARS = 4000


class TelegramGateway:
    """Expose Daneel in read-only mode to a strict whitelist of Telegram user IDs."""

    def __init__(
        self,
        token: str,
        allowed_users: set[int] | frozenset[int],
        *,
        client: httpx.AsyncClient | None = None,
        handler: Callable[[int, str], Awaitable[str]] | None = None,
        api_base: str = "https://api.telegram.org",
    ) -> None:
        if not token or not allowed_users:
            raise RuntimeError(
                "Telegram requires DANEEL_TELEGRAM_TOKEN and DANEEL_TELEGRAM_ALLOWED_USERS"
            )
        self.token = token
        self.allowed_users = frozenset(int(uid) for uid in allowed_users)
        self._client = client
        self._handler = handler or self._default_handler
        self.api_base = api_base.rstrip("/")

    def is_allowed(self, user_id: Any) -> bool:
        """Return True only when *user_id* is an explicitly allowed integer."""
        try:
            return int(user_id) in self.allowed_users
        except (TypeError, ValueError):
            return False

    async def _request(self, method: str, data: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.api_base}/bot{self.token}/{method}"
        if self._client is not None:
            response = await self._client.post(url, json=data)
        else:
            async with httpx.AsyncClient(timeout=20.0) as client:
                response = await client.post(url, json=data)
        response.raise_for_status()
        payload = response.json()
        return payload if isinstance(payload, dict) else {}

    async def send_message(self, chat_id: int, text: str) -> None:
        await self._request(
            "sendMessage",
            {"chat_id": chat_id, "text": text[:MAX_REPLY_CHARS]},
        )

    async def _default_handler(self, user_id: int, text: str) -> str:
        """Handle /status, /memory and plain questions strictly in Plan mode."""
        stripped = text.strip()
        if stripped.startswith("/status"):
            return (
                f"Daneel · profile: {config.DEFAULT_PROFILE} · "
                f"model: {config.DEFAULT_MODEL} · mode: plan (read-only)"
            )
        if stripped.startswith("/memory"):
            memory = MemoryStore()
            parts = stripped.split(maxsplit=2)
            if len(parts) > 2 and parts[1].lower() in ("search", "find"):
                entries = memory.search(parts[2], limit=5)
            else:
                entries = memory.list(limit=5)
            return "\n".join(entry.as_text() for entry in entries) or "No memories found."
        if stripped.startswith("/review"):
            from .opencode_brain import OpencodeBrain
            from .review import ReviewError, run_code_review

            brain = OpencodeBrain(mode="plan")
            try:
                result = await run_code_review(stripped[len("/review") :].strip(), brain)
            except ReviewError as exc:
                return f"Review error: {exc}"
            finally:
                await brain.aclose()
            verdict = result.verdict
            issues = "; ".join(
                f"[{i.severity}] {i.file}:{i.description}" for i in verdict.issues[:5]
            )
            return f"Approved: {verdict.approved}\n{verdict.summary}\n{issues}".strip()

        brain = OpencodeBrain(mode="plan")
        try:
            chunks: list[str] = []
            async for event in Conversation(brain).stream_answer(stripped):
                chunks.append(event)
            return "".join(chunks).strip() or "No answer."
        finally:
            await brain.aclose()

    async def handle_update(self, update: dict[str, Any]) -> bool:
        """Process one update; return True only if an allowed user was served."""
        message = update.get("message") or {}
        text = str(message.get("text") or "").strip()
        user = message.get("from") or {}
        chat = message.get("chat") or {}
        user_id: Any = user.get("id")
        chat_id = chat.get("id")
        try:
            uid = int(user_id)
        except (TypeError, ValueError):
            return False
        if not text or chat_id is None or not self.is_allowed(uid):
            return False
        answer = await self._handler(uid, text)
        if answer:
            await self.send_message(int(chat_id), answer)
        return True

    async def poll_once(self, offset: int = 0) -> int:
        """Fetch one batch of updates and return the next polling offset."""
        payload = await self._request(
            "getUpdates", {"offset": offset, "timeout": 10, "allowed_updates": ["message"]}
        )
        updates = payload.get("result") or []
        next_offset = offset
        for update in updates:
            if isinstance(update, dict):
                next_offset = max(next_offset, int(update.get("update_id", 0)) + 1)
                await self.handle_update(update)
        return next_offset

    async def run_forever(self) -> None:
        offset = 0
        while True:
            try:
                offset = await self.poll_once(offset)
            except (httpx.HTTPError, ValueError) as exc:
                log.warning("Telegram poll failed: %s", exc)
                await asyncio.sleep(2)
