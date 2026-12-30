from __future__ import annotations

from pathlib import Path
from typing import Any

from opencode import MCPToolBridge

from daneel.core import Conversation, Message
from daneel.opencode_brain import OpencodeBrain, opencode_settings
from daneel.profiles import load_profiles
from daneel.tui import DaneelApp
from tests.test_opencode_brain import FakeOpendcode, _events


def test_embedded_profiles_exist_without_workspace_files() -> None:
    root = Path(__file__).resolve().parent.parent
    assert not (root / ".opencode/agents").exists()
    profiles = load_profiles()
    assert {"general", "home", "corp", "python-backend"} <= set(profiles)
    for name, profile in profiles.items():
        path = root / "daneel/profiles_data" / f"{name}.md"
        assert path.exists()
        assert profile.system in path.read_text(encoding="utf-8")


def test_opencode_settings_include_agents_with_least_privilege(
    monkeypatch: Any,
) -> None:
    monkeypatch.setattr("daneel.opencode_brain._ollama_models", lambda base: {})
    settings = opencode_settings("http://localhost:11434")

    assert settings["default_agent"] == "general"
    assert {"general", "home", "corp", "python-backend"} <= set(settings["agents"])
    assert "R. Daneel Olivaw" in settings["agents"]["general"]["system"]
    assert "Reply in the same language" in settings["agents"]["home"]["system"]
    for role in ("home", "corp"):
        rules = settings["agents"][role]["permissions"]
        assert {"action": "edit", "resource": "*", "effect": "deny"} in rules
        assert {"action": "shell", "resource": "*", "effect": "deny"} in rules
        assert {"action": "daneel_*", "resource": "*", "effect": "allow"} in rules
    assert "model" not in settings["agents"]["general"]

    workflow_settings = OpencodeBrain(
        model="qwen3.5:4b", opencode_factory=lambda: None
    ).workflow_settings()
    assert "agents" not in workflow_settings
    assert "default_agent" not in workflow_settings


async def test_conversation_routes_open_code_agent_without_changing_model() -> None:
    fake = FakeOpendcode(["ollama/qwen3.5:4b"], _events())
    brain = OpencodeBrain(
        model="qwen3.5:4b", opencode_factory=lambda: fake
    )
    conversation = Conversation(brain)

    conversation.select_model("запомни встречу")
    assert brain.agent == "home"
    assert brain.model == "qwen3.5:4b"

    conversation.select_model("найди ошибки в app.log")
    assert brain.agent == "corp"
    assert brain.model == "qwen3.5:4b"

    [e async for e in brain.chat_stream([Message("user", "найди ошибки в app.log")])]
    assert fake.sessions[0].agent == "corp"
    assert brain.last_agent == "build"  # reported by session.step.started

    conversation.select_model("запомни ещё")
    [e async for e in brain.chat_stream([Message("user", "запомни ещё"), Message("assistant", "ok"), Message("user", "запомни ещё")])]
    assert fake.client.switched_agent == "home"
    assert brain.model == "qwen3.5:4b"
    await brain.aclose()


async def test_in_process_bridge_passed_to_opencode_without_stdio_config(
    monkeypatch: Any, tmp_path: Path
) -> None:
    captured: dict[str, Any] = {}

    class FakeAI:
        async def __aenter__(self) -> FakeAI:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

    def factory() -> FakeAI:
        return FakeAI()

    bridge = MCPToolBridge("daneel")
    monkeypatch.setattr(
        "daneel.opencode_brain.AsyncOpencode",
        lambda **kwargs: captured.update(kwargs) or FakeAI(),
    )
    brain = OpencodeBrain(
        model="qwen3.5:4b",
        workspace=tmp_path,
        profile="python-backend",
        mcp_bridge=bridge,
    )

    await brain.start()

    assert captured["mcp_servers"] == {"daneel": bridge}
    assert "mcp" not in captured["config"]
    assert captured["config"]["default_agent"] == "python-backend"
    assert "python-backend" in captured["config"]["agents"]
    assert brain.agent == "python-backend"
    assert not (tmp_path / ".opencode").exists()


async def test_status_line_shows_agent_from_open_code_event() -> None:
    brain = OpencodeBrain(model="qwen3.5:4b", opencode_factory=lambda: None)
    app = DaneelApp(Conversation(brain))

    async with app.run_test():
        assert "general" in str(app.query_one("#mode-status").content)
        brain.last_agent = "corp"
        app._render_status()
        assert "corp" in str(app.query_one("#mode-status").content)
        assert "general" not in str(app.query_one("#mode-status").content)
