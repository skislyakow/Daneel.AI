"""Async bridge between Daneel's Conversation and the opencode-py SDK."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Callable, Sequence
from pathlib import Path
from typing import Any, Literal

import httpx
from opencode import (
    AsyncOpencode,
    ExecutionFailure,
    MCPToolBridge,
    OpencodeError,
    ToolCallEvent,
    ToolExecutor,
    classify_failure,
    iter_tool_events,
)

from . import config
from .config import AgentMode, resolve_mode
from .core import Message, OllamaError, TextChunk, ToolResultEvent
from .i18n import DEFAULT_REPLY_LANGUAGE, build_system_prompt
from .model_policy import FAILURE_KINDS, ModelCandidate, ModelPolicy, _as_dict
from .profiles import DEFAULT_PROFILE, load_profiles, profile_config, resolve_profile

PermissionDecision = Literal["once", "always", "reject"]
PermissionCallback = Callable[[str, dict[str, Any]], Any]
PERMISSION_DECISIONS = frozenset({"once", "always", "reject"})

# Build allows every action; Plan asks for mutating actions so the UI can
# reject them immediately with a chat notice instead of a blocking prompt.
BUILD_PERMISSIONS: dict[str, str] = {
    "shell": "allow",
    "bash": "allow",
    "write": "allow",
    "edit": "allow",
    "patch": "allow",
    "read": "allow",
    "glob": "allow",
    "grep": "allow",
}
PLAN_PERMISSIONS: dict[str, str] = {
    **BUILD_PERMISSIONS,
    "shell": "ask",
    "bash": "ask",
    "write": "ask",
    "edit": "ask",
    "patch": "ask",
}
PERMISSIONS_BY_MODE: dict[AgentMode, dict[str, str]] = {
    "build": BUILD_PERMISSIONS,
    "plan": PLAN_PERMISSIONS,
}
DEFAULT_PERMISSIONS: dict[str, str] = PLAN_PERMISSIONS
MODE_INSTRUCTIONS: dict[AgentMode, str] = {
    "build": "[Mode: Build — all actions are allowed.]",
    "plan": (
        "[Mode: Plan — read-only. Do not create, edit or delete files and do not "
        "run shell commands. Present a plan and tell the user to press Tab to "
        "switch to Build mode before applying changes.]"
    ),
}
DISCOVERY_TIMEOUT = 30.0
DISCOVERY_INTERVAL = 0.5
OpencodeFactory = Callable[[], AsyncOpencode]


def _ollama_v1(base_url: str) -> str:
    """Normalize Ollama's base URL for OpenCode discovery (IPv4 on Windows)."""
    value = base_url.rstrip("/").replace("localhost", "127.0.0.1", 1)
    return value if value.endswith("/v1") else f"{value}/v1"


def _ollama_models(base_url: str) -> dict[str, dict[str, Any]]:
    """Read installed Ollama models so OpenCode sees them without async discovery."""
    native_url = _ollama_v1(base_url).removesuffix("/v1")
    try:
        response = httpx.get(f"{native_url}/api/tags", timeout=10.0)
        response.raise_for_status()
        models = response.json().get("models", [])
    except (httpx.HTTPError, ValueError):
        return {}
    result: dict[str, dict[str, Any]] = {}
    for item in models:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        details = item.get("details") or {}
        raw_context = details.get("context_length") if isinstance(details, dict) else None
        context = min(int(raw_context), 32768) if isinstance(raw_context, int) else 32768
        result[str(item["name"])] = {
            "package": "@opencode/ai/providers/openai-compatible",
            "limit": {"context": max(context, 4096), "output": 8192},
        }
    return result


def opencode_settings(
    ollama_base_url: str,
    mcp_command: list[str] | None = None,
    ask_actions: tuple[str, ...] = ("shell", "bash", "write", "edit", "patch"),
    include_agents: bool = True,
    profile: str = DEFAULT_PROFILE,
) -> dict[str, Any]:
    """Build the OpenCode server config with explicit ask-permissions."""
    ollama: dict[str, Any] = {
        "settings": {"baseURL": _ollama_v1(ollama_base_url)},
        "body": {"options": {"num_ctx": 32768}},
    }
    models = _ollama_models(ollama_base_url)
    if models:
        ollama["models"] = models
    settings: dict[str, Any] = {
        "update": "disable",
        "providers": {"ollama": ollama},
    }
    if ask_actions:
        settings["permissions"] = [
            {"action": action, "resource": "*", "effect": "ask"}
            for action in ask_actions
        ]
    if include_agents:
        settings.update(profile_config(profile))
    if mcp_command:
        settings["mcp"] = {
            "servers": {
                "daneel": {
                    "type": "local",
                    "command": mcp_command,
                    "protocol": "legacy",
                    "codemode": False,
                }
            }
        }
    return settings


def _default_factory(
    workspace: Path,
    offline: bool,
    ollama_base_url: str,
    mcp_servers: dict[str, MCPToolBridge] | None = None,
    mcp_command: list[str] | None = None,
    profile: str = DEFAULT_PROFILE,
) -> OpencodeFactory:
    """Build the SDK entry point with in-process MCP bridges and profiles."""
    settings = opencode_settings(
        ollama_base_url,
        None if mcp_servers else mcp_command,
        profile=profile,
    )

    def factory() -> AsyncOpencode:
        return AsyncOpencode(
            directory=str(workspace),
            config=settings,
            offline=offline,
            mcp_servers=mcp_servers,
        )

    return factory


def _kind_from_error(error: Any, detail: str) -> str:
    """Translate an SDK error or exception text into a failover kind."""
    if isinstance(error, ExecutionFailure) and error.kind in FAILURE_KINDS:
        return error.kind
    lowered = detail.lower()
    if "429" in lowered or "rate" in lowered:
        return "rate_limit"
    if "402" in lowered or "quota" in lowered or "credit" in lowered:
        return "quota"
    if "401" in lowered or "auth" in lowered:
        return "auth"
    if "unavailable" in lowered or "no model" in lowered:
        return "unavailable"
    return "unknown"


class OpencodeBrain:
    """Client-compatible adapter that runs conversations through OpenCode."""

    def __init__(
        self,
        model: str | None = None,
        system_prompt: str | None = None,
        *,
        workspace: Path | None = None,
        ollama_base_url: str | None = None,
        tools: Sequence[dict[str, Any]] | None = None,
        think: bool = config.DEFAULT_THINK,
        offline: bool = False,
        permissions: dict[str, str] | None = None,
        policy: ModelPolicy | None = None,
        confirm: PermissionCallback | None = None,
        mode: AgentMode | str = config.DEFAULT_MODE,
        mcp_servers: dict[str, MCPToolBridge] | None = None,
        mcp_command: list[str] | None = None,
        mcp_bridge: MCPToolBridge | None = None,
        profile: str | None = None,
        opencode_factory: OpencodeFactory | None = None,
    ) -> None:
        self.model = model or config.DEFAULT_MODEL
        self.system_prompt = system_prompt or build_system_prompt(DEFAULT_REPLY_LANGUAGE)
        self.tools = list(tools or [])
        self.think = think
        self.force_heavy_for_roles = False
        self.uses_model_router = False
        self.num_ctx = config.DEFAULT_NUM_CTX
        self.num_predict = config.DEFAULT_NUM_PREDICT
        self.temperature = config.DEFAULT_TEMPERATURE
        self.keep_alive = config.DEFAULT_KEEP_ALIVE
        self.workspace = workspace or Path.cwd()
        self.offline = offline
        self.ollama_base_url = ollama_base_url or config.DEFAULT_BASE_URL
        self.mcp_command = mcp_command
        self.mcp_bridge = mcp_bridge
        self.mode: AgentMode = resolve_mode(mode)
        self._custom_permissions = permissions
        self.permissions = dict(permissions or PERMISSIONS_BY_MODE[self.mode])
        self.policy = policy or ModelPolicy(local_model=config.DEFAULT_MODEL)
        self.confirm = confirm
        self.default_profile: str = resolve_profile(profile)
        self.agent: str = self.default_profile
        self._session_agent: str = ""
        bridges = dict(mcp_servers or {})
        if mcp_bridge is not None:
            bridges.setdefault("daneel", mcp_bridge)
        self._factory = opencode_factory or _default_factory(
            self.workspace,
            offline,
            ollama_base_url or config.DEFAULT_BASE_URL,
            bridges or None,
            None if bridges else mcp_command,
            self.default_profile,
        )
        self._ai: AsyncOpencode | None = None
        self._session: Any = None
        self._last_history_len = 0
        self.active_model: str = ""
        self.failover_reason: str = ""
        self.last_failure: ExecutionFailure | None = None
        self.last_agent: str = ""
        self.last_output_tokens: int = 0
        self.last_answer_seconds: float = 0.0
        self._model_names: dict[str, str] = {}
        self._plan_prompt_sent = False

    def workflow_settings(self) -> dict[str, Any]:
        """Server config for workflow sessions without global ask-permission races."""
        return opencode_settings(
            self.ollama_base_url,
            self.mcp_command,
            ask_actions=(),
            include_agents=False,
        )

    def set_profile(self, name: str) -> str:
        """Select the default agent profile without writing anything to workspace."""
        self.default_profile = resolve_profile(name)
        self.agent = self.default_profile
        self.last_agent = self.default_profile
        return self.default_profile

    def set_agent(self, name: str) -> str:
        """Select the OpenCode agent role without changing the active model."""
        profiles = load_profiles()
        chosen = self.default_profile if name == "general" else name
        if chosen in profiles:
            self.agent = chosen
            self.last_agent = chosen
        return self.agent

    def set_mode(self, mode: AgentMode | str) -> AgentMode:
        """Switch between Build and Plan permissions."""
        self.mode = resolve_mode(mode)
        if self._custom_permissions is None:
            self.permissions = dict(PERMISSIONS_BY_MODE[self.mode])
        return self.mode

    @property
    def display_model(self) -> str:
        """Return the human-readable name of the active model."""
        model_id = self.active_model or self._opencode_model()
        name = self._model_names.get(model_id)
        if name:
            return name
        return model_id.rsplit("/", 1)[-1]

    def _cache_model_names(self, models: Sequence[Any]) -> None:
        for item in models:
            data = _as_dict(item)
            provider = data.get("providerID") or ""
            model = data.get("modelID") or data.get("id") or ""
            name = data.get("name")
            if provider and model and isinstance(name, str) and name.strip():
                self._model_names[f"{provider}/{model}"] = name.strip()

    def _opencode_model(self) -> str:
        """Translate a Daneel model name into an OpenCode provider/model id."""
        name = self.model.strip()
        return name if "/" in name else f"{self.policy.local_provider}/{name}"

    async def start(self) -> AsyncOpencode:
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
        self.reset()

    def reset(self) -> None:
        """Forget the OpenCode session; the next message starts a new one."""
        self._session = None
        self._last_history_len = 0
        self.active_model = ""
        self.failover_reason = ""
        self.last_output_tokens = 0
        self.last_answer_seconds = 0.0
        self.last_agent = self.agent
        self._session_agent = ""
        self._plan_prompt_sent = False

    async def _catalog(self, ai: AsyncOpencode, target: ModelCandidate) -> None:
        """Wait until provider discovery exposes the chosen model."""
        deadline = asyncio.get_running_loop().time() + DISCOVERY_TIMEOUT
        while True:
            try:
                models = await ai.client.model_list()
            except OpencodeError:
                models = []
            found = any(
                _as_dict(item).get("providerID") == target.provider
                and _as_dict(item).get("id") == target.model
                for item in models
            )
            if found:
                return
            if asyncio.get_running_loop().time() >= deadline:
                raise OllamaError(f"Model unavailable: {target.id}")
            await asyncio.sleep(DISCOVERY_INTERVAL)

    async def _ensure_session(
        self, ai: AsyncOpencode, candidate: ModelCandidate
    ) -> Any:
        """Create or switch the OpenCode session to the selected model and agent."""
        if self._session is None:
            await self._catalog(ai, candidate)
            self._session = await ai.create_session(
                model=candidate.id, agent=self.agent
            )
            self._session_agent = self.agent
        elif candidate.id != self.active_model:
            await self._session.use_model(candidate.id)
        if self._session_agent != self.agent:
            await ai.client.session_switch_agent(self._session.id, self.agent)
            self._session_agent = self.agent
        self.active_model = candidate.id
        return self._session

    async def list_models(self) -> list[str]:
        """Return available provider/model identifiers."""
        ai = await self.start()
        try:
            models = await ai.client.model_list()
        except OpencodeError as exc:
            raise OllamaError(str(exc)) from exc
        self._cache_model_names(models)
        return [
            f"{getattr(item, 'providerID', '')}/{getattr(item, 'id', '')}"
            for item in models
            if getattr(item, "id", None)
        ]

    async def _run_once(
        self, session: Any, prompt: str
    ) -> tuple[list[TextChunk], list[Any], str | None, str]:
        """Execute one prompt attempt and return chunks, tool events and failure."""
        chunks: list[TextChunk] = []
        self.last_failure = None
        response: Any = None
        failure: BaseException | None = None
        output_tokens = 0
        started = time.monotonic()

        async def on_event(event: Any) -> None:
            nonlocal output_tokens
            props = getattr(event, "properties", None) or {}
            event_type = getattr(event, "type", "")
            if event_type == "session.text.delta":
                delta = props.get("delta", "")
                if delta:
                    chunks.append(TextChunk(str(delta)))
            elif event_type == "session.execution.failed":
                self.last_failure = classify_failure(props.get("error"))
            elif event_type == "session.step.started":
                self.last_agent = str(props.get("agent") or "")
            elif event_type == "session.step.ended":
                tokens = props.get("tokens") or {}
                if isinstance(tokens, dict):
                    value = tokens.get("output")
                    if isinstance(value, (int, float)):
                        output_tokens += int(value)

        async def sdk_confirm(action: str, request: dict[str, Any]) -> str:
            """Bridge OpenCode permission requests to Daneel's decision callback."""
            if self.confirm is None:
                return "reject"
            decision = await self.confirm(action, request)
            if isinstance(decision, str):
                return decision if decision in PERMISSION_DECISIONS else "reject"
            return "once" if decision else "reject"

        try:
            response = await session.prompt(
                prompt,
                collect=True,
                tool_executor=ToolExecutor(
                    permissions=self.permissions, confirm=sdk_confirm
                ),
                on_event=on_event,
            )
        except OpencodeError as exc:
            failure = OllamaError(str(exc))
        except Exception as exc:  # noqa: BLE001 - forwarded to the caller
            failure = exc

        kind = _kind_from_error(self.last_failure, str(failure or ""))
        if failure is not None:
            return chunks, [], str(failure), kind
        events = getattr(response, "events", None) or []
        elapsed = max(time.monotonic() - started, 0.05)
        text_length = sum(len(chunk.text) for chunk in chunks)
        self.last_output_tokens = output_tokens or max(1, round(text_length / 4))
        self.last_answer_seconds = elapsed
        return chunks, list(iter_tool_events(events)), None, "unknown"

    async def chat_stream(self, history: Sequence[Message]) -> AsyncIterator[Any]:
        """Stream text and tool results, failing over across providers if needed."""
        prompt = next(
            (message.content for message in reversed(history) if message.role == "user"),
            "",
        )
        if not prompt:
            return
        if self.mode == "plan":
            prompt = f"{MODE_INSTRUCTIONS['plan']}\n\n{prompt}"
            self._plan_prompt_sent = True
        elif self._plan_prompt_sent:
            prompt = f"{MODE_INSTRUCTIONS['build']}\n\n{prompt}"
            self._plan_prompt_sent = False
        ai = await self.start()
        if len(history) <= self._last_history_len:
            self.reset()
        self._last_history_len = len(history)

        try:
            models = await ai.client.model_list()
        except OpencodeError as exc:
            raise OllamaError(str(exc)) from exc
        self._cache_model_names(models)
        chain = self.policy.plan(self._opencode_model(), models)
        candidate = self.policy.next_available(chain)
        if candidate is None:
            raise OllamaError(f"No model available: {self._opencode_model()}")
        if candidate.id != chain[0].id:
            self.failover_reason = f"cooldown/budget: {chain[0].id} -> {candidate.id}"
            self.model = candidate.id

        session = await self._ensure_session(ai, candidate)
        self.policy.record_usage(candidate.id)

        tried: set[str] = set()
        for _ in range(len(chain) + 1):
            tried.add(candidate.id)
            chunks, tool_items, error, kind = await self._run_once(session, prompt)
            if error is None:
                for chunk in chunks:
                    yield chunk
                for item in tool_items:
                    if isinstance(item, ToolCallEvent):
                        continue
                    text = item.output or (str(item.error) if item.error else "")
                    yield ToolResultEvent(item.tool, str(text))
                return

            self.policy.record_failure(candidate.id, kind)
            nxt = self.policy.next_available(chain, exclude=tuple(tried))
            if nxt is None or nxt.id in tried:
                raise OllamaError(error)
            self.failover_reason = f"{kind}: {candidate.id} -> {nxt.id}"
            candidate = nxt
            self.model = candidate.id
            await self._ensure_session(ai, candidate)
            self.policy.record_usage(candidate.id)
