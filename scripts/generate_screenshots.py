"""Generate README screenshots from the headless Textual interface."""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

import httpx

from daneel.core import Conversation, OllamaClient
from daneel.memory import MemoryStore
from daneel.storage import SessionStore
from daneel.tui import DaneelApp

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "docs" / "images"
SIZE = (100, 30)


def mock_http() -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.dumps(
            {
                "message": {
                    "role": "assistant",
                    "content": "Hello! I am Daneel, your local agent. Ask me anything.",
                }
            }
        )
        return httpx.Response(200, text=body + "\n")

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def new_app(
    http: httpx.AsyncClient,
    store: SessionStore | None = None,
    memory: MemoryStore | None = None,
) -> DaneelApp:
    return DaneelApp(
        Conversation(OllamaClient(client=http)),
        store=store or SessionStore(":memory:"),
        memory=memory,
        ui_language="en",
        reply_language="auto",
    )


async def save_screenshot(app: DaneelApp, name: str) -> None:
    svg = app.export_screenshot(title=name, simplify=True)
    (OUTPUT / f"{name}.svg").write_text(svg, encoding="utf-8")


async def screenshot_chat(memory: MemoryStore | None = None) -> None:
    http = mock_http()
    app = new_app(http, memory=memory)
    try:
        async with app.run_test(size=SIZE) as pilot:
            await pilot.press(*"What can you do?")
            await pilot.press("enter")
            await pilot.pause(0.3)
            await save_screenshot(app, "chat")
    finally:
        await http.aclose()


async def screenshot_commands(memory: MemoryStore | None = None) -> None:
    http = mock_http()
    app = new_app(http, memory=memory)
    try:
        async with app.run_test(size=SIZE) as pilot:
            await pilot.press(*"/")
            await pilot.pause()
            await save_screenshot(app, "commands")
    finally:
        await http.aclose()


async def screenshot_sessions(memory: MemoryStore | None = None) -> None:
    http = mock_http()
    store = SessionStore(":memory:")
    store.create_session("Project notes", model="qwen3.5:4b", reply_mode="auto")
    store.create_session("Weekend plans", model="qwen3.5:4b", reply_mode="auto")
    app = new_app(http, store, memory)
    try:
        async with app.run_test(size=SIZE) as pilot:
            await pilot.press(*"/sessions")
            await pilot.press("enter")
            await pilot.pause()
            await save_screenshot(app, "sessions")
    finally:
        await http.aclose()


async def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    # Screenshots exercise the legacy core to avoid starting an OpenCode server.
    with tempfile.TemporaryDirectory() as memory_dir:
        memory = MemoryStore(Path(memory_dir))
        await screenshot_chat(memory)
        await screenshot_commands(memory)
        await screenshot_sessions(memory)
        memory.close()


if __name__ == "__main__":
    asyncio.run(main())
