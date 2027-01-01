from pathlib import Path
from typing import Any

import httpx
import pytest

from daneel.telegram import TelegramGateway


def _make_client(updates: list[dict[str, Any]], sent: list[dict[str, Any]]) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/getUpdates"):
            return httpx.Response(200, json={"ok": True, "result": updates})
        if request.url.path.endswith("/sendMessage"):
            import json

            sent.append(json.loads(request.content))
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(404)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_gateway_requires_token_and_allowlist() -> None:
    with pytest.raises(RuntimeError):
        TelegramGateway("", {1})
    with pytest.raises(RuntimeError):
        TelegramGateway("token", set())


async def test_telegram_filters_unauthorized_users() -> None:
    sent: list[dict[str, Any]] = []
    updates = [
        {
            "update_id": 1,
            "message": {
                "text": "/status",
                "from": {"id": 999},
                "chat": {"id": 999},
            },
        }
    ]
    client = _make_client(updates, sent)
    handled: list[str] = []

    async def fake_handler(user_id: int, text: str) -> str:
        handled.append(text)
        return "secret"

    gateway = TelegramGateway("token", {100}, client=client, handler=fake_handler)
    offset = await gateway.poll_once()

    assert offset == 2
    assert handled == []
    assert sent == []
    assert not gateway.is_allowed("999")
    assert gateway.is_allowed(100)
    await client.aclose()


async def test_telegram_serves_allowed_user_and_truncates() -> None:
    sent: list[dict[str, Any]] = []
    updates = [
        {
            "update_id": 7,
            "message": {
                "text": "привет",
                "from": {"id": 100},
                "chat": {"id": 42},
            },
        }
    ]
    client = _make_client(updates, sent)

    async def fake_handler(user_id: int, text: str) -> str:
        return "x" * 5000

    gateway = TelegramGateway("token", {100}, client=client, handler=fake_handler)
    await gateway.poll_once()

    assert len(sent) == 1
    assert sent[0]["chat_id"] == 42
    assert len(sent[0]["text"]) == 4000
    await client.aclose()


async def test_default_handler_status_and_memory(tmp_path: Path) -> None:
    gateway = TelegramGateway("token", {100})
    status = await gateway._default_handler(100, "/status")
    assert "mode: plan" in status
    assert "profile:" in status
