"""Cross-project long-term memory: ~/.daneel/MEMORY.md plus SQLite FTS5."""

from __future__ import annotations

import builtins
import json
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import GLOBAL_DB_FILENAME, MEMORY_FILENAME, default_home_dir

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(slots=True)
class MemoryEntry:
    """A durable fact, preference or architectural decision."""

    id: int
    content: str
    tags: list[str] = field(default_factory=list)
    scope: str = "global"
    workspace: str = ""
    created_at: str = ""

    def as_text(self) -> str:
        return f"#{self.id} [{', '.join(self.tags)}] ({self.scope}, {self.workspace or '-'}) {self.content}"


class MemoryStore:
    """Human-readable MEMORY.md mirrored by an FTS5-indexed SQLite database."""

    def __init__(self, home_dir: Path | str | None = None) -> None:
        self.home_dir = (
            Path(home_dir).expanduser()
            if home_dir is not None
            else default_home_dir()
        )
        self.home_dir.mkdir(parents=True, exist_ok=True)
        self.markdown_path = self.home_dir / MEMORY_FILENAME
        self.db_path = self.home_dir / GLOBAL_DB_FILENAME
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._fts_available = True
        self._initialize()
        if not self.markdown_path.exists():
            self.sync_markdown()

    def _initialize(self) -> None:
        with self._conn:
            self._conn.execute("PRAGMA journal_mode = WAL")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memory (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    content     TEXT NOT NULL,
                    tags        TEXT NOT NULL DEFAULT '[]',
                    scope       TEXT NOT NULL DEFAULT 'global',
                    workspace   TEXT NOT NULL DEFAULT '',
                    source_key  TEXT UNIQUE,
                    created_at  TEXT NOT NULL
                )
                """
            )
        try:
            with self._conn:
                self._conn.execute(
                    "CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5("
                    "content, tags, workspace, content='memory', content_rowid='id')"
                )
                self._conn.execute(
                    "CREATE TRIGGER IF NOT EXISTS memory_ai AFTER INSERT ON memory "
                    "BEGIN INSERT INTO memory_fts(rowid, content, tags, workspace) "
                    "VALUES (new.id, new.content, new.tags, new.workspace); END"
                )
                self._conn.execute(
                    "CREATE TRIGGER IF NOT EXISTS memory_ad AFTER DELETE ON memory "
                    "BEGIN INSERT INTO memory_fts(memory_fts, rowid, content, tags, workspace) "
                    "VALUES ('delete', old.id, old.content, old.tags, old.workspace); END"
                )
                self._conn.execute(
                    "CREATE TRIGGER IF NOT EXISTS memory_au AFTER UPDATE ON memory "
                    "BEGIN INSERT INTO memory_fts(memory_fts, rowid, content, tags, workspace) "
                    "VALUES ('delete', old.id, old.content, old.tags, old.workspace); "
                    "INSERT INTO memory_fts(rowid, content, tags, workspace) "
                    "VALUES (new.id, new.content, new.tags, new.workspace); END"
                )
                self._conn.execute("INSERT INTO memory_fts(memory_fts) VALUES ('rebuild')")
        except sqlite3.Error:
            self._fts_available = False

    def close(self) -> None:
        self._conn.close()

    @staticmethod
    def _entry(row: sqlite3.Row) -> MemoryEntry:
        return MemoryEntry(
            id=int(row["id"]),
            content=str(row["content"]),
            tags=list(json.loads(row["tags"] or "[]")),
            scope=str(row["scope"] or "global"),
            workspace=str(row["workspace"] or ""),
            created_at=str(row["created_at"] or ""),
        )

    def save(
        self,
        content: str,
        tags: list[str] | None = None,
        scope: str = "global",
        workspace: str | Path | None = None,
        *,
        source_key: str | None = None,
    ) -> int:
        """Store one fact in SQLite and refresh MEMORY.md."""
        text = content.strip()
        if not text:
            raise ValueError("Memory content must not be empty")
        clean_tags = [str(tag).strip() for tag in (tags or []) if str(tag).strip()]
        with self._conn:
            cursor = self._conn.execute(
                "INSERT OR IGNORE INTO memory(content, tags, scope, workspace, source_key, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    text,
                    json.dumps(clean_tags, ensure_ascii=False),
                    scope.strip() or "global",
                    str(workspace or ""),
                    source_key,
                    _now(),
                ),
            )
            if cursor.rowcount == 0:
                return 0
            entry_id = int(cursor.lastrowid or 0)
        self.sync_markdown()
        return entry_id

    def _rows(self) -> list[sqlite3.Row]:
        return list(
            self._conn.execute("SELECT * FROM memory ORDER BY id DESC").fetchall()
        )

    def list(self, limit: int = 50) -> builtins.list[MemoryEntry]:
        return [self._entry(row) for row in self._rows()[:limit]]

    def search(
        self,
        query: str,
        limit: int = 5,
        workspace: str | Path | None = None,
    ) -> builtins.list[MemoryEntry]:
        """Full-text search across all projects with a LIKE fallback."""
        tokens = _TOKEN_RE.findall(query.lower())
        if not tokens:
            return self.list(limit)
        if self._fts_available:
            fts_query = " OR ".join(f'"{token}"*' for token in tokens[:8])
            try:
                rows = self._conn.execute(
                    "SELECT m.*, bm25(memory_fts) AS rank FROM memory_fts "
                    "JOIN memory m ON m.id = memory_fts.rowid "
                    "WHERE memory_fts MATCH ? ORDER BY rank LIMIT ?",
                    (fts_query, limit * 2),
                ).fetchall()
            except sqlite3.Error:
                rows = []
            if rows:
                entries = [self._entry(row) for row in rows]
                if workspace is not None:
                    target = str(workspace)
                    entries.sort(
                        key=lambda item: (
                            0 if item.workspace in ("", target) else 1,
                            item.scope != "global",
                        )
                    )
                return entries[:limit]
        like = "%" + "%".join(tokens) + "%"
        rows = self._conn.execute(
            "SELECT * FROM memory WHERE content LIKE ? OR tags LIKE ? OR workspace LIKE ? "
            "ORDER BY id DESC LIMIT ?",
            (like, like, like, limit),
        ).fetchall()
        return [self._entry(row) for row in rows]

    def forget(self, query_or_id: str) -> int:
        """Delete a memory by id or by matching text; return removed count."""
        value = query_or_id.strip()
        if not value:
            return 0
        if value.isdigit():
            rows = self._conn.execute(
                "SELECT id FROM memory WHERE id = ?", (int(value),)
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT id FROM memory WHERE content LIKE ? OR tags LIKE ?",
                (f"%{value}%", f"%{value}%"),
            ).fetchall()
        ids = [int(row["id"]) for row in rows]
        if not ids:
            return 0
        with self._conn:
            self._conn.executemany("DELETE FROM memory WHERE id = ?", [(i,) for i in ids])
        self.sync_markdown()
        return len(ids)

    def sync_markdown(self) -> str:
        """Regenerate the human-readable MEMORY.md from SQLite."""
        lines = ["# Daneel Global Memory", ""]
        for row in self._rows():
            entry = self._entry(row)
            lines.append(f"## #{entry.id} · {entry.scope} · {entry.workspace or '-'}")
            lines.append(entry.content)
            if entry.tags:
                lines.append(f"Tags: {', '.join(entry.tags)}")
            lines.append("")
        text = "\n".join(lines)
        self.markdown_path.write_text(text, encoding="utf-8")
        return text

    def import_notes(self, store: Any) -> int:
        """Index personal notes from a SessionStore into global memory once."""
        added = 0
        for note in store.list_notes(limit=100):
            added += bool(
                self.save(
                    f"{note.title}: {note.content}",
                    tags=["note"],
                    source_key=f"note:{note.id}",
                )
            )
        return added
