"""Async bridge between Daneel's Conversation and the opencode-py SDK."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Sequence
from pathlib import Path
from typing import Any

from opencode import (
    AsyncOpendcode,
    ExecutionFailure,
    OpencodeError,
    ToolCallEvent,
    ToolExecutor,
    classify_failure,
    iter_tool_events,
)

from . import config
from .core import Message, OllamaError, TextChunk, ToolResultEvent
from .i18n import DEFAULT_REPLY_LANGUAGE, build_system_prompt

DEFAULT_PERMISSIONS: dict[str, str] = {
    "shell": "deny",
    "bash": "deny",
    "write": "deny",
    "edit": "deny",
    "read": "allow",
    "glob": "allow",
    "grep": "allow",
}
DISCOVERY_TIMEOUT = 15.0
DISCOVERY_INTERVAL = 0.5
OpencodeFactory = Callable[[], AsyncOpendcode]


def _default_factory(workspace: Path, offline: bool) -> OpencodeFactory:
    """Build the SDK entry point with updates disabled by default."""
    settings: dict[str, Any] = {"update": "disable"}

    def factory() -> AsyncOpendcode:
        return AsyncOpendcode(
            directory=str(workspace),
            config=settings,
            offline=offline,
        )

    return factory


class OpencodeBrain:
    """Client-compatible adapter that runs conversations through OpenCode."""

    def __init__(
        self,
        model: str | None = None,
        system_prompt: str | None = None,
        *,
        workspace: Path | None = None,
        tools: Sequence[dict[str, Any]] | None = None,
        think: bool = config.DEFAULT_THINK,
        offline: bool = False,
        permissions: dict[str, str] | None = None,
        opencode_factory: OpencodeFactory | None = None,
    ) -> None:
        self.model = model or config.DEFAULT_MODEL
        self.system_prompt = system_prompt or build_system_prompt(DEFAULT_REPLY_LANGUAGE)
        self.tools = list(tools or [])
        self.think = think
        self.num_ctx = config.DEFAULT_NUM_CTX
        self.num_predict = config.DEFAULT_NUM_PREDICT
        self.temperature = config.DEFAULT_TEMPERATURE
        self.keep_alive = config.DEFAULT_KEEP_ALIVE
        self.workspace = workspace or Path.cwd()
        self.offline = offline
        self.permissions = dict(permissions or DEFAULT_PERMISSIONS)
        self._factory = opencode_factory or _default_factory(self.workspace, offline)
        self._ai: AsyncOpendcode | None = None
        self._session: Any = None
        self._session_model = ""
        self._last_history_len = 0
        self.last_failure: ExecutionFailure | None = None
        self.last_agent: str = ""

    def _opencode_model(self) -> str:
        """Translate a Daneel model name into an OpenCode provider/model id."""
        name = self.model.strip()
        return name if "/" in name else f"ollama/{name}"

    async def start(self) -> AsyncOpendcode:
        """Start the SDK server on first use."""
        if self._ai is None:
            self._ai = self._factory()
            await self._ai.__aenter__()
        return self._ai

    async def aclose(self) -> None:
        """Stop the SDK server and drop the current session."""
        if self._ai is not None:
            await self._ai.__aexit__(None, None, None)
            self._ai = None
        self._session = None
        self._session_model = ""
        self._last_history_len = 0

    def reset(self) -> None:
        """Forget the OpenCode session; the next message starts a new one."""
        self._session = None
        self._session_model = ""
        self._last_history_len = 0

    async def _wait_for_model(self, ai: AsyncOpendcode, target: str) -> None:
        """Wait until local provider discovery exposes the requested model."""
        provider, _, model_id = target.partition("/")
        deadline = asyncio.get_running_loop().time() + DISCOVERY_TIMEOUT
        while True:
            try:
                models = await ai.client.model_list()
            except OpencodeError:
                models = []
            found = any(
                getattr(item, "providerID", None) == provider
                and getattr(item, "id", None) == model_id
                for item in models
            )
            if found:
                return
            if asyncio.get_running_loop().time() >= deadline:
                raise OllamaError(f"Model unavailable: {target}")
            await asyncio.sleep(DISCOVERY_INTERVAL)

    async def _ensure_session(self, ai: AsyncOpendcode) -> Any:
        """Create or switch the OpenCode session to the requested model."""
        target = self._opencode_model()
        if self._session is None:
            await self._wait_for_model(ai, target)
            self._session = await ai.create_session(model=target)
            self._session_model = target
        elif target != self._session_model:
            await self._session.use_model(target)
            self._session_model = target
        return self._session

    async def list_models(self) -> list[str]:
        """Return available provider/model identifiers."""
        ai = await self.start()
        try:
            models = await ai.client.model_list()
        except OpencodeError as exc:
            raise OllamaError(str(exc)) from exc
        return [
            f"{getattr(item, 'providerID', '')}/{getattr(item, 'id', '')}"
            for item in models
            if getattr(item, "id", None)
        ]

    async def chat_stream(self, history: Sequence[Message]) -> AsyncIterator[Any]:
        """Stream text and tool results from OpenCode for the latest user message."""
        prompt = next(
            (message.content for message in reversed(history) if message.role == "user"),
            "",
        )
        if not prompt:
            return
        ai = await self.start()
        if len(history) <= self._last_history_len:
            self.reset()
        session = await self._ensure_session(ai)
        self._last_history_len = len(history)

        queue: asyncio.Queue[Any] = asyncio.Queue()
        response: Any = None
        failure: BaseException | None = None

        async def on_event(event: Any) -> None:
            props = getattr(event, "properties", None) or {}
            if getattr(event, "type", "") == "session.text.delta":
                delta = props.get("delta", "")
                if delta:
                    queue.put_nowait(TextChunk(str(delta)))
            elif getattr(event, "type", "") == "session.execution.failed":
                self.last_failure = classify_failure(props.get("error"))
            elif getattr(event, "type", "") == "session.step.started":
                self.last_agent = str(props.get("agent") or "")

        async def produce() -> None:
            nonlocal response, failure
            try:
                response = await session.prompt(
                    prompt,
                    collect=True,
                    tool_executor=ToolExecutor(permissions=self.permissions),
                    on_event=on_event,
                )
            except OpencodeError as exc:
                failure = OllamaError(str(exc))
            except Exception as exc:  # noqa: BLE001 - forwarded to the caller
                failure = exc
            finally:
                queue.put_nowait(None)

        worker = asyncio.create_task(produce())
        while True:
            item = await queue.get()
            if item is None:
                break
            yield item
        await worker
        if failure is not None:
            raise failure

        events = getattr(response, "events", None) or []
        for item in iter_tool_events(events):
            if isinstance(item, ToolCallEvent):
                continue
            text = item.output or (str(item.error) if item.error else "")
            yield ToolResultEvent(item.tool, str(text))
