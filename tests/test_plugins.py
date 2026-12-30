from pathlib import Path
from typing import Any

from opencode import MCPToolBridge

from daneel.plugins import PluginManager, daneel_tool


def test_daneel_tool_decorator_forms() -> None:
    @daneel_tool
    def bare(value: str) -> str:
        """Echo value."""
        return value

    @daneel_tool(name="custom_echo", description="Echo text")
    def named(value: str) -> str:
        return value

    assert bare.__daneel_tool__["name"] == "bare"
    assert bare.__daneel_tool__["description"] == "Echo value."
    assert named.__daneel_tool__["name"] == "custom_echo"
    assert named.__daneel_tool__["description"] == "Echo text"
    assert bare("ok") == "ok"


def test_plugin_manager_loads_and_hot_reloads(tmp_path: Path) -> None:
    manager = PluginManager(tmp_path / "plugins")
    assert manager.ensure_dir().is_dir()
    plugin = manager.directory / "demo.py"
    plugin.write_text(
        "from daneel.plugins import daneel_tool\n\n"
        "@daneel_tool(description='Add numbers')\n"
        "def add(a: int, b: int) -> int:\n"
        "    return a + b\n",
        encoding="utf-8",
    )

    bridge = MCPToolBridge("daneel")
    assert manager.sync_bridge(bridge) == []
    names = [
        tool["name"]
        for tool in bridge.dispatch({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})[
            "result"
        ]["tools"]
    ]
    assert "add" in names
    result: Any = bridge.dispatch(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "add", "arguments": {"a": 2, "b": 3}},
        }
    )
    assert result["result"]["content"][0]["text"] == "5"

    plugin.write_text(
        "from daneel.plugins import daneel_tool\n\n"
        "@daneel_tool(name='mul')\n"
        "def mul(a: int, b: int) -> int:\n"
        "    return a * b\n",
        encoding="utf-8",
    )
    assert manager.sync_bridge(bridge) == []
    names = [
        tool["name"]
        for tool in bridge.dispatch({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})[
            "result"
        ]["tools"]
    ]
    assert "mul" in names and "add" not in names

    plugin.unlink()
    assert manager.sync_bridge(bridge) == []
    assert "mul" not in manager.collect_tools()


def test_broken_plugin_is_isolated(tmp_path: Path) -> None:
    manager = PluginManager(tmp_path)
    (tmp_path / "bad.py").write_text("raise RuntimeError('broken')\n", encoding="utf-8")
    (tmp_path / "good.py").write_text(
        "from daneel.plugins import daneel_tool\n\n"
        "@daneel_tool\ndef ping() -> str:\n"
        "    return 'pong'\n",
        encoding="utf-8",
    )

    tools = manager.collect_tools()

    assert "ping" in tools
    assert any("broken" in error for error in manager.errors)
