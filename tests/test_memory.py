from pathlib import Path

from daneel.memory import MemoryStore
from daneel.storage import SessionStore


def test_memory_save_search_forget_and_markdown(tmp_path: Path) -> None:
    memory = MemoryStore(tmp_path)
    assert (tmp_path / "MEMORY.md").exists()

    first = memory.save(
        "OpenCode runtime is default", tags=["architecture", "opencode"], scope="global"
    )
    second = memory.save(
        "Use FTS5 for cross-project memory", tags=["sqlite"], scope="decision", workspace="/projects/daneel"
    )
    assert first > 0 and second > 0

    markdown = (tmp_path / "MEMORY.md").read_text(encoding="utf-8")
    assert "OpenCode runtime is default" in markdown
    assert "Tags: architecture, opencode" in markdown

    hits = memory.search("opencode", limit=5)
    assert any(entry.id == first for entry in hits)
    hits = memory.search("FTS5", limit=5)
    assert any(entry.id == second and entry.workspace == "/projects/daneel" for entry in hits)
    assert len(memory.list()) == 2

    assert memory.forget(str(first)) == 1
    assert not any(entry.id == first for entry in memory.list())
    assert "OpenCode runtime is default" not in (tmp_path / "MEMORY.md").read_text(encoding="utf-8")
    assert memory.forget("FTS5") == 1
    assert memory.list() == []
    memory.close()


def test_memory_forget_by_substring_and_import_notes(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "sessions.sqlite3")
    store.add_note("Preference", "User prefers dark themes")
    memory = MemoryStore(tmp_path)
    assert memory.import_notes(store) == 1
    assert memory.import_notes(store) == 0  # idempotent via source_key

    hits = memory.search("dark themes")
    assert hits and "dark themes" in hits[0].content
    assert memory.forget("Preference") == 1
    assert memory.list() == []
    memory.close()
    store.close()
