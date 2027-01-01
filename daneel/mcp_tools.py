"""Expose Daneel's domain, filesystem and plugin tools via one MCPToolBridge."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from opencode import MCPToolBridge

from .agents.corp import create_corp_tools
from .agents.home import create_home_tools
from .encoding import repair_arguments
from .memory import MemoryStore
from .storage import SessionStore
from .tools import FunctionTool
from .tools.filesystem import create_filesystem_tools, create_write_tools


def _run_sync(coro: Any) -> str:
    """Run a non-awaiting tool coroutine without creating an event loop."""
    try:
        coro.send(None)
    except StopIteration as stop:
        return str(stop.value)
    finally:
        coro.close()
    raise RuntimeError(f"MCP tool must be synchronous: {coro}")


def _clean_arguments(handler: Callable[..., Any]) -> Callable[..., Any]:
    """Wrap a tool handler so incoming UTF-8/cp1251 mojibake is repaired."""

    def wrapped(**arguments: Any) -> Any:
        return handler(**repair_arguments(arguments))

    return wrapped


def register_tool(bridge: MCPToolBridge, tool: FunctionTool) -> None:
    """Register a FunctionTool as an MCP tool with its original JSON schema."""

    def handler(**arguments: Any) -> str:
        return _run_sync(tool.run(dict(arguments)))

    bridge.add_tool(
        tool.name,
        _clean_arguments(handler),
        description=tool.description,
        input_schema=tool.parameters,
    )


def register_plugin_tools(
    bridge: MCPToolBridge, tools: dict[str, Callable[..., Any]]
) -> None:
    """Register plugin callables with the bridge, replacing same-named entries."""
    for name, handler in tools.items():
        bridge.add_tool(
            name,
            _clean_arguments(handler),
            description=f"Plugin tool: {name}",
        )


def create_memory_tools(memory: MemoryStore, workspace: Path) -> list[FunctionTool]:
    """Build cross-project memory tools backed by MEMORY.md and FTS5."""

    async def memory_save(arguments: dict[str, Any]) -> str:
        content = str(arguments.get("content", "") or "").strip()
        if not content:
            return "Invalid memory: content is required"
        tags = arguments.get("tags") or []
        if isinstance(tags, str):
            tags = [tags]
        scope = str(arguments.get("scope") or "global")
        entry_id = memory.save(content, list(tags), scope, workspace)
        return f"Memory #{entry_id} saved: {content[:80]}"

    async def memory_search(arguments: dict[str, Any]) -> str:
        query = str(arguments.get("query", "") or "").strip()
        try:
            limit = max(1, min(int(arguments.get("limit", 5)), 50))
        except (TypeError, ValueError):
            limit = 5
        entries = memory.search(query, limit, workspace)
        if not entries:
            return "No memories found."
        return "\n".join(entry.as_text() for entry in entries)

    async def memory_forget(arguments: dict[str, Any]) -> str:
        target = str(arguments.get("query_or_id", "") or "").strip()
        if not target:
            return "Invalid memory: query_or_id is required"
        removed = memory.forget(target)
        return f"Forgot {removed} memory entries" if removed else "Nothing found to forget"

    return [
        FunctionTool(
            name="memory_save",
            description="Save a durable fact, preference or decision to global memory.",
            parameters={
                "type": "object",
                "properties": {
                    "content": {"type": "string"},
                    "tags": {"type": "array", "items": {"type": "string"}},
                    "scope": {"type": "string"},
                },
                "required": ["content"],
            },
            runner=memory_save,
            requires_confirmation=False,
        ),
        FunctionTool(
            name="memory_search",
            description="Search long-term memories and past decisions across all projects.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "limit": {"type": "integer"},
                },
                "required": ["query"],
            },
            runner=memory_search,
            requires_confirmation=False,
        ),
        FunctionTool(
            name="memory_forget",
            description="Remove an outdated memory by id or text query.",
            parameters={
                "type": "object",
                "properties": {"query_or_id": {"type": "string"}},
                "required": ["query_or_id"],
            },
            runner=memory_forget,
            requires_confirmation=False,
        ),
    ]


def build_domain_bridge(
    store: SessionStore,
    workspace: Path,
    *,
    enable_write_tools: bool = False,
    plugin_tools: dict[str, Callable[..., Any]] | None = None,
    memory: MemoryStore | None = None,
) -> MCPToolBridge:
    """Build the in-process MCP bridge with workspace-bounded and memory tools."""
    bridge = MCPToolBridge(
        "daneel",
        config_overrides={"protocol": "legacy", "codemode": False},
    )
    memory_store = memory or MemoryStore()
    memory_store.import_notes(store)
    tools: list[FunctionTool] = [
        *create_home_tools(store),
        *create_corp_tools(workspace),
        *create_filesystem_tools(workspace),
        *create_memory_tools(memory_store, workspace),
    ]
    if enable_write_tools:
        tools.extend(create_write_tools(workspace))
    for tool in tools:
        register_tool(bridge, tool)
    if plugin_tools:
        register_plugin_tools(bridge, plugin_tools)
    return bridge
