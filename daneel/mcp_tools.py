"""Expose Daneel's domain tools to OpenCode via an in-process MCP bridge."""

from __future__ import annotations

from pathlib import Path

from opencode import MCPToolBridge

from .agents.corp import create_corp_tools
from .agents.home import create_home_tools
from .storage import SessionStore
from .tools import FunctionTool


def register_tool(bridge: MCPToolBridge, tool: FunctionTool) -> None:
    """Register a FunctionTool as an MCP tool with its original JSON schema."""

    async def handler(**arguments: object) -> str:
        return await tool.run(arguments)

    bridge.add_tool(
        tool.name,
        handler,
        description=tool.description,
        input_schema=tool.parameters,
    )


def build_domain_bridge(store: SessionStore, workspace: Path) -> MCPToolBridge:
    """Build the bridge with notes, log/document analysis and email drafts."""
    bridge = MCPToolBridge(
        "daneel",
        config_overrides={"oauth": False, "codemode": False},
    )
    tools = [
        *create_home_tools(store),
        *create_corp_tools(workspace),
    ]
    for tool in tools:
        register_tool(bridge, tool)
    return bridge
