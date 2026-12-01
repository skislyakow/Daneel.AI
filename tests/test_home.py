from pathlib import Path

from daneel.agents.home import create_home_tools
from daneel.storage import SessionStore
from daneel.tools import ToolRegistry


def registry_for(store: SessionStore) -> ToolRegistry:
    return ToolRegistry(create_home_tools(store))


async def test_note_crud_through_registry(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "sessions.sqlite3")
    registry = registry_for(store)

    created = await registry.call(
        "add_note", {"title": "Покупки", "content": "молоко и хлеб"}
    )
    assert "Note #1 saved" in created

    listed = await registry.call("list_notes", {})
    assert "Покупки" in listed

    fetched = await registry.call("get_note", {"id": 1})
    assert "молоко и хлеб" in fetched

    updated = await registry.call("update_note", {"id": 1, "content": "только хлеб"})
    assert "updated" in updated
    assert store.get_note(1).content == "только хлеб"

    deleted = await registry.call("delete_note", {"id": 1})
    assert deleted == "Note deleted"
    assert store.get_note(1) is None
    store.close()


async def test_note_tools_need_no_confirmation(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "sessions.sqlite3")
    tools = create_home_tools(store)
    assert all(not tool.requires_confirmation for tool in tools)

    result = await ToolRegistry(tools).call(
        "add_note", {"title": "Idea", "content": "test"}, None
    )
    assert "saved" in result
    store.close()
