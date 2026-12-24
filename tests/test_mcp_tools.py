import asyncio
import json
import subprocess
import sys
from pathlib import Path

import pytest

from daneel.mcp_tools import _run_sync, build_domain_bridge
from daneel.storage import SessionStore


def _call(bridge, name: str, arguments: dict) -> str:
    response = bridge.dispatch(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
    )
    return str(response["result"]["content"][0]["text"])


def test_bridge_lists_all_domain_tools(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "sessions.sqlite3")
    bridge = build_domain_bridge(store, tmp_path)

    response = bridge.dispatch(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    )
    names = {tool["name"] for tool in response["result"]["tools"]}

    assert {
        "add_note",
        "list_notes",
        "search_log",
        "summarize_log",
        "search_doc",
        "summarize_doc",
        "draft_email",
    } <= names
    assert all(
        tool["inputSchema"]["type"] == "object"
        for tool in response["result"]["tools"]
    )
    store.close()


def test_bridge_runs_note_and_corp_tools(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "sessions.sqlite3")
    (tmp_path / "notes.md").write_text("# Plan\n- [x] done\n", encoding="utf-8")
    bridge = build_domain_bridge(store, tmp_path)

    note_result = _call(bridge, "add_note", {"title": "Idea", "content": "use MCP"})
    assert "Note #1 saved" in note_result
    assert "use MCP" in _call(bridge, "list_notes", {})

    doc_result = _call(bridge, "summarize_doc", {"path": "notes.md"})
    assert "Headings: 1" in doc_result
    assert "Tasks: 1 done of 1" in doc_result

    draft_result = _call(
        bridge,
        "draft_email",
        {
            "subject": "Status",
            "recipient": "team@example.com",
            "purpose": "Share the plan",
            "source_path": "notes.md",
        },
    )
    assert "Draft saved:" in draft_result
    assert (tmp_path / "drafts" / "Status.md").exists()
    store.close()


def test_run_sync_rejects_awaiting_coroutine() -> None:
    async def awaiting() -> str:
        await asyncio.sleep(0)
        return "never"

    with pytest.raises(RuntimeError, match="must be synchronous"):
        _run_sync(awaiting())


def test_stdio_mcp_preserves_cyrillic(tmp_path: Path) -> None:
    db = tmp_path / "sessions.sqlite3"
    requests = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "add_note",
                "arguments": {"title": "Проверка MCP", "content": "Кириллица"},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "list_notes", "arguments": {}},
        },
    ]
    payload = "\n".join(json.dumps(r, ensure_ascii=False) for r in requests) + "\n"
    result = subprocess.run(
        [sys.executable, "-m", "daneel.mcp_stdio", str(db), str(tmp_path)],
        input=payload,
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=30,
        check=True,
    )
    responses = [json.loads(line) for line in result.stdout.splitlines()]
    assert responses[1]["result"]["content"][0]["text"] == (
        "#1 Проверка MCP — Кириллица"
    )


def test_bridge_tool_respects_workspace_boundary(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "sessions.sqlite3")
    bridge = build_domain_bridge(store, tmp_path)

    result = _call(
        bridge,
        "summarize_doc",
        {"path": str(tmp_path.parent / "outside.md")},
    )

    assert "Path outside workspace:" in result
    store.close()
