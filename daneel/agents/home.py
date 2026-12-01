"""Tools for Daneel_Worker_Home: personal notes stored in SQLite."""

from __future__ import annotations

from ..storage import SessionStore
from ..tools.base import Arguments, FunctionTool

MAX_NOTE_BYTES = 64_000


def create_home_tools(store: SessionStore) -> list[FunctionTool]:
    """Build note tools backed by the session database."""

    async def add_note(arguments: Arguments) -> str:
        title = str(arguments.get("title", "") or "").strip()
        content = str(arguments.get("content", "") or "").strip()
        if not title or not content:
            return "Invalid note: title and content are required"
        if len(content.encode("utf-8")) > MAX_NOTE_BYTES:
            return f"Note too large: limit {MAX_NOTE_BYTES} bytes"
        note = store.add_note(title, content)
        return f"Note #{note.id} saved: {note.title}"

    async def list_notes(arguments: Arguments) -> str:
        notes = store.list_notes()
        if not notes:
            return "No notes yet."
        lines = [f"#{note.id} {note.title} — {note.content[:80]}" for note in notes]
        return "\n".join(lines)

    async def get_note(arguments: Arguments) -> str:
        try:
            note_id = int(arguments.get("id", 0))
        except (TypeError, ValueError):
            return "Invalid note id"
        note = store.get_note(note_id)
        if note is None:
            return f"Note #{note_id} not found"
        return f"{note.title}:\n{note.content}"

    async def update_note(arguments: Arguments) -> str:
        try:
            note_id = int(arguments.get("id", 0))
        except (TypeError, ValueError):
            return "Invalid note id"
        content = str(arguments.get("content", "") or "").strip()
        if not content:
            return "Invalid note: content is required"
        if len(content.encode("utf-8")) > MAX_NOTE_BYTES:
            return f"Note too large: limit {MAX_NOTE_BYTES} bytes"
        note = store.update_note(note_id, content)
        if note is None:
            return f"Note #{note_id} not found"
        return f"Note #{note.id} updated"

    async def delete_note(arguments: Arguments) -> str:
        try:
            note_id = int(arguments.get("id", 0))
        except (TypeError, ValueError):
            return "Invalid note id"
        return "Note deleted" if store.delete_note(note_id) else f"Note #{note_id} not found"

    text_property = {"type": "string"}
    id_property = {"type": "integer"}

    return [
        FunctionTool(
            name="add_note",
            description="Save a personal note with a title and text.",
            parameters={
                "type": "object",
                "properties": {"title": text_property, "content": text_property},
                "required": ["title", "content"],
            },
            runner=add_note,
            requires_confirmation=False,
        ),
        FunctionTool(
            name="list_notes",
            description="List saved personal notes with their ids.",
            parameters={"type": "object", "properties": {}},
            runner=list_notes,
            requires_confirmation=False,
        ),
        FunctionTool(
            name="get_note",
            description="Read a saved note by id.",
            parameters={
                "type": "object",
                "properties": {"id": id_property},
                "required": ["id"],
            },
            runner=get_note,
            requires_confirmation=False,
        ),
        FunctionTool(
            name="update_note",
            description="Replace the text of a saved note.",
            parameters={
                "type": "object",
                "properties": {"id": id_property, "content": text_property},
                "required": ["id", "content"],
            },
            runner=update_note,
            requires_confirmation=False,
        ),
        FunctionTool(
            name="delete_note",
            description="Delete a saved note by id.",
            parameters={
                "type": "object",
                "properties": {"id": id_property},
                "required": ["id"],
            },
            runner=delete_note,
            requires_confirmation=False,
        ),
    ]
