from typing import Any

import httpx
from opencode import OpencodeError

from daneel import config, opencode_brain
from daneel.config import DEFAULT_BRAIN, HEAVY_MODEL, LIGHT_MODEL, resolve_brain
from daneel.core import Conversation, Message, OllamaClient, OllamaError, TextChunk, ToolResultEvent
from daneel.opencode_brain import OpencodeBrain, _ollama_v1


class FakeEvent:
    def __init__(self, type_: str, properties: dict[str, Any]) -> None:
        self.type = type_
        self.properties = properties


class FakeResponse:
    def __init__(self, events: list[FakeEvent]) -> None:
        self.text = "Hi there"
        self.events = events


class FakeSession:
    def __init__(
        self,
        model: str,
        events: list[FakeEvent],
        on_prompt: Any = None,
    ) -> None:
        self.id = "ses_test"
        self.model = model
        self.events = events
        self.on_prompt = on_prompt
        self.prompts: list[str] = []
        self.switches: list[str] = []
        self.agent: str | None = None

    async def use_model(self, model: str) -> None:
        self.switches.append(model)
        self.model = model

    async def prompt(
        self,
        text: str,
        *,
        collect: bool = False,
        tool_executor: Any = None,
        on_event: Any = None,
    ) -> FakeResponse:
        self.prompts.append(text)
        if self.on_prompt is not None:
            return await self.on_prompt(
                self, text, on_event, tool_executor=tool_executor
            )
        for event in self.events:
            if on_event is not None:
                await on_event(event)
        return FakeResponse(self.events)


def _catalog_entry(model_id: str, *, free: bool = True) -> dict[str, Any]:
    provider, _, name = model_id.partition("/")
    entry: dict[str, Any] = {
        "id": name,
        "modelID": name,
        "providerID": provider,
        "enabled": True,
        "status": "active",
        "capabilities": {"tools": True},
    }
    if free:
        entry["cost"] = [{"input": 0, "output": 0}]
    return entry


class FakeClient:
    def __init__(self, models: list[str]) -> None:
        self.models = models

    async def session_switch_agent(self, session_id: str, agent: str) -> None:
        self.switched_agent = agent

    async def model_list(self) -> list[dict[str, Any]]:
        return [
            _catalog_entry(m, free=not m.startswith("ollama/"))
            for m in self.models
        ]


class FakeOpendcode:
    def __init__(
        self,
        models: list[str],
        events: list[FakeEvent] | None = None,
        on_prompt: Any = None,
    ) -> None:
        self.client = FakeClient(models)
        self._events = events or []
        self._on_prompt = on_prompt
        self.sessions: list[FakeSession] = []
        self.entered = False
        self.exited = False

    async def __aenter__(self) -> "FakeOpendcode":
        self.entered = True
        return self

    async def __aexit__(self, *args: Any) -> None:
        self.exited = True

    async def create_session(
        self, model: str, agent: str | None = None
    ) -> FakeSession:
        session = FakeSession(model, self._events, self._on_prompt)
        session.agent = agent
        self.sessions.append(session)
        return session


def _events() -> list[FakeEvent]:
    return [
        FakeEvent("session.step.started", {"agent": "build"}),
        FakeEvent("session.text.delta", {"delta": "Hi"}),
        FakeEvent("session.text.delta", {"delta": " there"}),
        FakeEvent("session.tool.called", {"id": "c1", "name": "glob"}),
        FakeEvent("session.tool.success", {"id": "c1", "content": [{"text": "main.py"}]}),
    ]


def test_ollama_base_url_normalization() -> None:
    assert _ollama_v1("http://localhost:11434/") == "http://127.0.0.1:11434/v1"
    assert _ollama_v1("http://127.0.0.1:5678/v1") == "http://127.0.0.1:5678/v1"


def test_opencode_settings_require_permission_for_write_and_shell(
    monkeypatch: Any,
) -> None:
    monkeypatch.setattr(opencode_brain, "_ollama_models", lambda base: {})
    settings = opencode_brain.opencode_settings("http://localhost:11434")

    ask = {
        rule["action"]
        for rule in settings["permissions"]
        if rule["effect"] == "ask"
    }
    assert {"shell", "write", "edit"} <= ask


def test_ollama_models_from_tags(monkeypatch: Any) -> None:
    def fake_get(url: str, timeout: float = 3.0) -> httpx.Response:
        assert url == "http://127.0.0.1:11434/api/tags"
        return httpx.Response(
            200,
            json={
                "models": [
                    {"name": "qwen3.5:4b", "details": {"context_length": 262144}}
                ]
            },
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(opencode_brain.httpx, "get", fake_get)
    assert opencode_brain._ollama_models("http://localhost:11434") == {
        "qwen3.5:4b": {
            "package": "@opencode/ai/providers/openai-compatible",
            "limit": {"context": 32768, "output": 8192},
        }
    }


def test_home_role_does_not_override_opencode_model() -> None:
    brain = OpencodeBrain(
        model="opencode/hy4-flash-free",
        opencode_factory=lambda: FakeOpendcode([]),
    )
    conversation = Conversation(
        brain, auto_route=False, manual_model="opencode/hy4-flash-free"
    )

    conversation.select_model("запомни: проверка MCP в TUI")

    assert conversation.active_agent.name == "home"
    assert brain.model == "opencode/hy4-flash-free"


def test_opencode_runtime_never_switches_model() -> None:
    brain = OpencodeBrain(
        model="opencode/hy4-flash-free",
        opencode_factory=lambda: FakeOpendcode([]),
    )
    conversation = Conversation(
        brain, auto_route=True, manual_model=config.DEFAULT_MODEL
    )

    for text in ("Привет", "запомни: тест", "найди ошибки в app.log"):
        conversation.select_model(text)
        assert brain.model == "opencode/hy4-flash-free"


def test_legacy_home_role_still_forces_heavy_model() -> None:
    client = OllamaClient(model=LIGHT_MODEL)
    conversation = Conversation(client)

    conversation.select_model("запомни: проверка")

    assert conversation.active_agent.name == "home"
    assert client.model == HEAVY_MODEL


def test_resolve_brain_defaults_to_legacy() -> None:
    assert DEFAULT_BRAIN == "opencode"
    assert resolve_brain(None) == "opencode"
    assert resolve_brain("legacy") == "legacy"
    assert resolve_brain("unknown") == "opencode"


async def test_chat_stream_yields_text_and_tool_results() -> None:
    fake = FakeOpendcode(["ollama/qwen2.5:1.5b"], _events())
    brain = OpencodeBrain(model="qwen2.5:1.5b", opencode_factory=lambda: fake)

    events = [event async for event in brain.chat_stream([Message("user", "hello")])]

    assert [(e.text if isinstance(e, TextChunk) else e.result) for e in events] == [
        "Hi", " there", "main.py"
    ]
    assert isinstance(events[-1], ToolResultEvent)
    assert events[-1].name == "glob"
    assert fake.sessions[0].prompts == ["hello"]
    assert fake.sessions[0].model == "ollama/qwen2.5:1.5b"
    await brain.aclose()
    assert fake.exited is True


async def test_model_change_switches_session() -> None:
    fake = FakeOpendcode(["ollama/qwen2.5:1.5b", "ollama/qwen3.5:4b"], _events())
    brain = OpencodeBrain(model="qwen2.5:1.5b", opencode_factory=lambda: fake)

    [e async for e in brain.chat_stream([Message("user", "first")])]
    brain.model = "qwen3.5:4b"
    [
        e async for e in brain.chat_stream(
            [Message("user", "first"), Message("assistant", "Hi"), Message("user", "second")]
        )
    ]

    assert fake.sessions[0].switches == ["ollama/qwen3.5:4b"]
    assert fake.sessions[0].prompts == ["first", "second"]
    await brain.aclose()


async def test_shorter_history_starts_new_session() -> None:
    fake = FakeOpendcode(["ollama/qwen2.5:1.5b"], _events())
    brain = OpencodeBrain(model="qwen2.5:1.5b", opencode_factory=lambda: fake)

    [e async for e in brain.chat_stream([Message("user", "first"), Message("assistant", "Hi")])]
    [e async for e in brain.chat_stream([Message("user", "new")])]

    assert len(fake.sessions) == 2
    assert fake.sessions[1].prompts == ["new"]
    await brain.aclose()


async def test_permission_callback_decides_open_code_ask() -> None:
    decisions: list[str] = []
    seen: list[tuple[str, dict]] = []

    async def on_prompt(session: FakeSession, text: str, on_event: Any = None, **kwargs: Any) -> FakeResponse:
        executor = kwargs["tool_executor"]
        decisions.append(
            await executor.adecide({"action": "shell", "resources": ["echo hi"]})
        )
        return FakeResponse([])

    async def confirm(action: str, request: dict) -> bool:
        seen.append((action, request))
        return action == "shell"

    fake = FakeOpendcode(["ollama/qwen3.5:4b"], on_prompt=on_prompt)
    brain = OpencodeBrain(
        model="qwen3.5:4b",
        permissions={"shell": "ask"},
        confirm=confirm,
        opencode_factory=lambda: fake,
    )

    [e async for e in brain.chat_stream([Message("user", "hi")])]

    assert decisions == ["once"]
    assert seen == [("shell", {"action": "shell", "resources": ["echo hi"]})]
    await brain.aclose()


async def test_permission_callback_supports_always_decision() -> None:
    decisions: list[str] = []

    async def on_prompt(
        session: FakeSession, text: str, on_event: Any = None, **kwargs: Any
    ) -> FakeResponse:
        decisions.append(
            await kwargs["tool_executor"].adecide(
                {"action": "edit", "resources": ["hello.txt"]}
            )
        )
        return FakeResponse([])

    async def confirm(action: str, request: dict) -> str:
        return "always"

    fake = FakeOpendcode(["ollama/qwen3.5:4b"], on_prompt=on_prompt)
    brain = OpencodeBrain(
        model="qwen3.5:4b",
        permissions={"edit": "ask"},
        confirm=confirm,
        opencode_factory=lambda: fake,
    )

    [e async for e in brain.chat_stream([Message("user", "hi")])]

    assert decisions == ["always"]
    await brain.aclose()


async def test_denied_permission_rejects_action() -> None:
    decisions: list[str] = []

    async def on_prompt(session: FakeSession, text: str, on_event: Any = None, **kwargs: Any) -> FakeResponse:
        decisions.append(
            await kwargs["tool_executor"].adecide(
                {"action": "shell", "resources": ["del *"]}
            )
        )
        return FakeResponse([])

    fake = FakeOpendcode(["ollama/qwen3.5:4b"], on_prompt=on_prompt)
    brain = OpencodeBrain(
        model="qwen3.5:4b",
        permissions={"shell": "ask"},
        confirm=None,
        opencode_factory=lambda: fake,
    )

    [e async for e in brain.chat_stream([Message("user", "hi")])]

    assert decisions == ["reject"]
    await brain.aclose()


async def test_web_quota_failure_falls_back_to_local() -> None:
    async def on_prompt(
        session: FakeSession, text: str, on_event: Any, **kwargs: Any
    ) -> FakeResponse:
        if session.model.startswith("opencode/"):
            if on_event is not None:
                await on_event(
                    FakeEvent(
                        "session.execution.failed",
                        {"error": {"code": "rate_limit_exceeded", "message": "429"}},
                    )
                )
            raise OpencodeError("HTTP 429: rate limit")
        if on_event is not None:
            await on_event(FakeEvent("session.text.delta", {"delta": "Local answer"}))
        return FakeResponse([])

    fake = FakeOpendcode(
        ["opencode/hy4-flash-free", "ollama/qwen3.5:4b"],
        on_prompt=on_prompt,
    )
    brain = OpencodeBrain(model="opencode/hy4-flash-free", opencode_factory=lambda: fake)

    events = [event async for event in brain.chat_stream([Message("user", "hello")])]

    assert [e.text for e in events if isinstance(e, TextChunk)] == ["Local answer"]
    assert brain.active_model == "ollama/qwen3.5:4b"
    assert "rate_limit" in brain.failover_reason
    assert fake.sessions[0].switches == ["ollama/qwen3.5:4b"]
    await brain.aclose()


async def test_build_and_plan_mode_permissions() -> None:
    fake = FakeOpendcode(["ollama/qwen3.5:4b"], _events())
    brain = OpencodeBrain(model="qwen3.5:4b", opencode_factory=lambda: fake)

    assert brain.mode == "build"
    assert brain.permissions["shell"] == "allow"
    assert brain.permissions["edit"] == "allow"
    assert brain.permissions["write"] == "allow"

    assert brain.set_mode("plan") == "plan"
    assert brain.permissions["shell"] == "ask"
    assert brain.permissions["edit"] == "ask"
    assert brain.permissions["write"] == "ask"
    assert brain.permissions["read"] == "allow"

    assert brain.set_mode("build") == "build"
    assert brain.permissions["edit"] == "allow"

    custom = FakeOpendcode(["ollama/qwen3.5:4b"], _events())
    pinned = OpencodeBrain(
        model="qwen3.5:4b",
        permissions={"shell": "ask"},
        opencode_factory=lambda: custom,
    )
    assert pinned.set_mode("build") == "build"
    assert pinned.permissions["shell"] == "ask"
    await brain.aclose()
    await pinned.aclose()


async def test_plan_mode_instructs_model_and_tracks_output_tokens() -> None:
    async def on_prompt(
        session: FakeSession, text: str, on_event: Any, **kwargs: Any
    ) -> FakeResponse:
        if on_event is not None:
            await on_event(FakeEvent("session.text.delta", {"delta": "Plan only"}))
            await on_event(
                FakeEvent("session.step.ended", {"tokens": {"output": 42}})
            )
        return FakeResponse([])

    fake = FakeOpendcode(["opencode/hy4-flash-free"], on_prompt=on_prompt)

    async def model_list() -> list[dict[str, Any]]:
        catalog = _catalog_entry("opencode/hy4-flash-free")
        catalog["name"] = "Hy4.1 flash Free"
        return [catalog]

    fake.client.model_list = model_list  # type: ignore[method-assign]
    brain = OpencodeBrain(
        model="opencode/hy4-flash-free", mode="plan", opencode_factory=lambda: fake
    )

    events = [e async for e in brain.chat_stream([Message("user", "создай файл")])]

    assert [e.text for e in events if isinstance(e, TextChunk)] == ["Plan only"]
    assert "Mode: Plan" in fake.sessions[0].prompts[0]
    assert "Tab" in fake.sessions[0].prompts[0]
    brain.set_mode("build")
    [
        e
        async for e in brain.chat_stream(
            [
                Message("user", "создай файл"),
                Message("assistant", "Plan only"),
                Message("user", "создай файл"),
            ]
        )
    ]
    assert "Mode: Build" in fake.sessions[0].prompts[1]
    assert brain.display_model == "Hy4.1 flash Free"
    assert brain.last_output_tokens == 42
    assert brain.last_answer_seconds > 0
    await brain.aclose()
