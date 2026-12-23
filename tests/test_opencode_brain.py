from typing import Any

import pytest

from daneel import opencode_brain
from daneel.config import DEFAULT_BRAIN, resolve_brain
from daneel.core import Message, OllamaError, TextChunk, ToolResultEvent
from daneel.opencode_brain import OpencodeBrain


class FakeEvent:
    def __init__(self, type_: str, properties: dict[str, Any]) -> None:
        self.type = type_
        self.properties = properties


class FakeResponse:
    def __init__(self, events: list[FakeEvent]) -> None:
        self.text = "Hi there"
        self.events = events


class FakeSession:
    def __init__(self, model: str, events: list[FakeEvent]) -> None:
        self.model = model
        self.events = events
        self.prompts: list[str] = []
        self.switches: list[str] = []

    async def use_model(self, model: str) -> None:
        self.switches.append(model)
        self.model = model

    async def prompt(
        self, text: str, *, collect: bool = False, tool_executor: Any = None,
        on_event: Any = None,
    ) -> FakeResponse:
        self.prompts.append(text)
        for event in self.events:
            if event.type == "session.text.delta" and on_event is not None:
                await on_event(event)
        return FakeResponse(self.events)


class FakeClient:
    def __init__(self, models: list[str]) -> None:
        self.models = models

    async def model_list(self) -> list[Any]:
        return [type("Model", (), {"providerID": m.split("/")[0], "id": m.split("/")[1]})()
                for m in self.models]


class FakeOpendcode:
    def __init__(self, models: list[str], events: list[FakeEvent]) -> None:
        self.client = FakeClient(models)
        self._events = events
        self.sessions: list[FakeSession] = []
        self.entered = False
        self.exited = False

    async def __aenter__(self) -> "FakeOpendcode":
        self.entered = True
        return self

    async def __aexit__(self, *args: Any) -> None:
        self.exited = True

    async def create_session(self, model: str) -> FakeSession:
        session = FakeSession(model, self._events)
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


def test_resolve_brain_defaults_to_legacy() -> None:
    assert DEFAULT_BRAIN == "legacy"
    assert resolve_brain(None) == "legacy"
    assert resolve_brain("opencode") == "opencode"
    assert resolve_brain("unknown") == "legacy"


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


async def test_missing_model_raises_ollama_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(opencode_brain, "DISCOVERY_TIMEOUT", 0.0)
    fake = FakeOpendcode(["ollama/qwen3.5:4b"], _events())
    brain = OpencodeBrain(model="qwen2.5:1.5b", opencode_factory=lambda: fake)

    with pytest.raises(OllamaError, match="Model unavailable"):
        [event async for event in brain.chat_stream([Message("user", "hi")])]
    await brain.aclose()
