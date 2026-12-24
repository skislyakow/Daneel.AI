"""Expose Daneel's domain tools to OpenCode via an in-process MCP registry."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from opencode import MCPToolBridge

from .agents.corp import create_corp_tools
from .agents.home import create_home_tools
from .storage import SessionStore
from .tools import FunctionTool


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


def build_domain_bridge(store: SessionStore, workspace: Path) -> MCPToolBridge:
    """Build the MCP tool registry with notes, logs, documents and email drafts."""
    bridge = MCPToolBridge(
        "daneel",
        config_overrides={"protocol": "legacy", "codemode": False},
    )
    for tool in [*create_home_tools(store), *create_corp_tools(workspace)]:
        register_tool(bridge, tool)
    return bridge
