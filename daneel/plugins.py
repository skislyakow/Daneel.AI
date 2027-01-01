"""Hot-reloadable Python plugins from ~/.daneel/plugins/*.py."""

from __future__ import annotations

import importlib.util
import inspect
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from opencode import MCPToolBridge

from .config import default_home_dir
from .mcp_tools import register_plugin_tools

TOOL_ATTRIBUTE = "__daneel_tool__"


def daneel_tool(
    name: str | Callable[..., Any] | None = None,
    *,
    description: str = "",
    input_schema: dict[str, Any] | None = None,
) -> Any:
    """Mark a Python function as an MCP tool exposed to the Daneel agent.

    Usable as ``@daneel_tool`` or ``@daneel_tool(name="...", description="...")``.
    """

    def decorate(function: Callable[..., Any]) -> Callable[..., Any]:
        setattr(
            function,
            TOOL_ATTRIBUTE,
            {
                "name": name if isinstance(name, str) and name else function.__name__,
                "description": description or inspect.getdoc(function) or "",
                "input_schema": input_schema,
            },
        )
        return function

    if callable(name):
        return decorate(name)
    return decorate


def default_plugin_dir() -> Path:
    """Return the user plugin directory (override via DANEEL_PLUGIN_DIR)."""
    override = os.environ.get("DANEEL_PLUGIN_DIR")
    return Path(override).expanduser() if override else default_home_dir() / "plugins"


class PluginManager:
    """Discover, load and hot-reload decorated tools from user plugin files."""

    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory or default_plugin_dir()
        self._snapshots: dict[Path, tuple[int, int]] = {}
        self._tools: dict[str, Callable[..., Any]] = {}
        self._owned: set[str] = set()
        self.errors: list[str] = []

    def ensure_dir(self) -> Path:
        """Create the user plugin directory if it does not exist."""
        self.directory.mkdir(parents=True, exist_ok=True)
        return self.directory

    def collect_tools(self, *, force: bool = False) -> dict[str, Callable[..., Any]]:
        """Reload changed plugin files and return the current tool registry."""
        if not self.directory.is_dir():
            self._tools = {}
            self._snapshots = {}
            self._owned = set()
            return {}
        self.errors = []
        paths = sorted(self.directory.glob("*.py"))
        snapshots = {
            path: (path.stat().st_mtime_ns, path.stat().st_size) for path in paths
        }
        if (
            not force
            and snapshots == self._snapshots
            and set(self._tools) == self._owned
        ):
            return self._tools

        tools: dict[str, Callable[..., Any]] = {}
        for path in paths:
            try:
                module_name = f"daneel_plugin_{path.stem}_{snapshots[path][0]}"
                spec = importlib.util.spec_from_file_location(module_name, path)
                if spec is None or spec.loader is None:
                    raise ImportError(f"Cannot load {path.name}")
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                for value in vars(module).values():
                    meta = getattr(value, TOOL_ATTRIBUTE, None)
                    if not callable(value) or not isinstance(meta, dict):
                        continue
                    tool_name = str(meta.get("name") or value.__name__)
                    tools[tool_name] = value
            except Exception as exc:  # noqa: BLE001 - isolate broken plugin files
                self.errors.append(f"{path.name}: {exc}")
        self._snapshots = snapshots
        self._tools = tools
        return tools

    def sync_bridge(
        self, bridge: MCPToolBridge, *, force: bool = False
    ) -> list[str]:
        """Register current plugin tools in *bridge*, removing stale ones."""
        tools = self.collect_tools(force=force)
        internal = getattr(bridge, "_tools", None)
        if isinstance(internal, dict):
            for name in self._owned - set(tools):
                internal.pop(name, None)
        register_plugin_tools(bridge, tools)
        self._owned = set(tools)
        return list(self.errors)

    def reload(self, bridge: MCPToolBridge | None = None) -> list[str]:
        """Force a reload, optionally refreshing a live MCP bridge."""
        if bridge is not None:
            return self.sync_bridge(bridge, force=True)
        self.collect_tools(force=True)
        return list(self.errors)
