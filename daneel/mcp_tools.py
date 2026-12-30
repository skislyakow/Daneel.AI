"""Expose Daneel's domain, filesystem and plugin tools via one MCPToolBridge."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from opencode import MCPToolBridge

from .agents.corp import create_corp_tools
from .agents.home import create_home_tools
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


def register_tool(bridge: MCPToolBridge, tool: FunctionTool) -> None:
    """Register a FunctionTool as an MCP tool with its original JSON schema."""

    def handler(**arguments: object) -> str:
        return _run_sync(tool.run(arguments))

    bridge.add_tool(
        tool.name,
        handler,
        description=tool.description,
        input_schema=tool.parameters,
    )


def register_plugin_tools(
    bridge: MCPToolBridge, tools: dict[str, Callable[..., Any]]
) -> None:
    """Register plugin callables with the bridge, replacing same-named entries."""
    for name, handler in tools.items():
        bridge.add_tool(name, handler, description=f"Plugin tool: {name}")


def build_domain_bridge(
    store: SessionStore,
    workspace: Path,
    *,
    enable_write_tools: bool = False,
    plugin_tools: dict[str, Callable[..., Any]] | None = None,
) -> MCPToolBridge:
    """Build the in-process MCP bridge with workspace-bounded tools."""
    bridge = MCPToolBridge(
        "daneel",
        config_overrides={"protocol": "legacy", "codemode": False},
    )
    tools: list[FunctionTool] = [
        *create_home_tools(store),
        *create_corp_tools(workspace),
        *create_filesystem_tools(workspace),
    ]
    if enable_write_tools:
        tools.extend(create_write_tools(workspace))
    for tool in tools:
        register_tool(bridge, tool)
    if plugin_tools:
        register_plugin_tools(bridge, plugin_tools)
    return bridge
