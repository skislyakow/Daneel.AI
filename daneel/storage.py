"""SQLite storage for chat sessions."""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .core import Message

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_FTS_TRIGGERS = ("messages_ai", "messages_ad", "messages_au")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(slots=True)
class Note:
    """A personal note stored for the home agent."""

    id: int
    title: str
    content: str
    created_at: str
    updated_at: str


@dataclass(slots=True)
class SessionInfo:
    """Summary of a stored session for listing."""

    id: int
    title: str
    created_at: str
    updated_at: str
    message_count: int


@dataclass(frozen=True, slots=True)
class SearchHit:
    """A message that matched a full-text search query."""

    session_id: int
    session_title: str
    seq: int
    role: str
    content: str


class SessionStore:
    """A small SQLite-backed store for sessions and their messages."""

    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = Path(path).expanduser() if str(path) != ":memory:" else path
        if isinstance(self.path, Path):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._fts_available = True
        self._initialize()

    def _initialize(self) -> None:
        with self._conn:
            self._conn.execute("PRAGMA foreign_keys = ON")
            if isinstance(self.path, Path):
                self._conn.execute("PRAGMA journal_mode = WAL")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    title       TEXT NOT NULL,
                    created_at  TEXT NOT NULL,
                    updated_at  TEXT NOT NULL,
                    model       TEXT,
                    reply_mode  TEXT
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id      INTEGER NOT NULL
                        REFERENCES sessions(id) ON DELETE CASCADE,
                    seq             INTEGER NOT NULL,
                    role            TEXT NOT NULL,
                    content         TEXT NOT NULL,
                    tool_calls_json TEXT,
                    created_at      TEXT NOT NULL,
                    UNIQUE(session_id, seq)
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_messages_session_seq "
                "ON messages(session_id, seq)"
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS model_usage (
                    provider  TEXT NOT NULL,
                    day       TEXT NOT NULL,
                    requests  INTEGER NOT NULL DEFAULT 0,
                    tokens    INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (provider, day)
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS notes (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    title       TEXT NOT NULL,
                    content     TEXT NOT NULL,
                    created_at  TEXT NOT NULL,
                    updated_at  TEXT NOT NULL
                )
                """
            )
        self._initialize_fts()

    def _initialize_fts(self) -> None:
        """Build the full-text index, falling back to LIKE if unavailable."""
        try:
            with self._conn:
                self._conn.execute(
                    "CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5("
                    "content, content='messages', content_rowid='id')"
                )
                self._conn.execute(
                    "CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages "
                    "BEGIN INSERT INTO messages_fts(rowid, content) "
                    "VALUES (new.id, new.content); END"
                )
                self._conn.execute(
                    "CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages "
                    "BEGIN INSERT INTO messages_fts(messages_fts, rowid, content) "
                    "VALUES ('delete', old.id, old.content); END"
                )
                self._conn.execute(
                    "CREATE TRIGGER IF NOT EXISTS messages_au AFTER UPDATE ON messages "
                    "BEGIN INSERT INTO messages_fts(messages_fts, rowid, content) "
                    "VALUES ('delete', old.id, old.content); "
                    "INSERT INTO messages_fts(rowid, content) "
                    "VALUES (new.id, new.content); END"
                )
                self._conn.execute(
                    "INSERT INTO messages_fts(messages_fts) VALUES ('rebuild')"
                )
        except sqlite3.Error:
            self._fts_available = False
            for trigger in _FTS_TRIGGERS:
                try:
                    self._conn.execute(f"DROP TRIGGER IF EXISTS {trigger}")
                except sqlite3.Error:
                    pass

    def close(self) -> None:
        """Close the underlying connection."""
        self._conn.close()

    def create_session(
        self,
        title: str,
        *,
        model: str | None = None,
        reply_mode: str | None = None,
    ) -> int:
        """Create a session and return its id."""
        now = _now()
        with self._conn:
            cursor = self._conn.execute(
                "INSERT INTO sessions(title, created_at, updated_at, model, reply_mode) "
                "VALUES (?, ?, ?, ?, ?)",
                (title, now, now, model, reply_mode),
            )
        return int(cursor.lastrowid or 0)

    def append_messages(
        self,
        session_id: int,
        messages: Sequence[Message],
        *,
        title: str | None = None,
    ) -> None:
        """Append messages to a session in order."""
        if not messages:
            return
        with self._conn:
            row = self._conn.execute(
                "SELECT COALESCE(MAX(seq), 0) AS last_seq FROM messages "
                "WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            seq = int(row["last_seq"])
            created_at = _now()
            for message in messages:
                seq += 1
                tool_calls = (
                    json.dumps(message.tool_calls, ensure_ascii=False)
                    if message.tool_calls
                    else None
                )
                self._conn.execute(
                    "INSERT INTO messages(session_id, seq, role, content, "
                    "tool_calls_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (session_id, seq, message.role, message.content, tool_calls, created_at),
                )
            if title is None:
                self._conn.execute(
                    "UPDATE sessions SET updated_at = ? WHERE id = ?",
                    (created_at, session_id),
                )
            else:
                self._conn.execute(
                    "UPDATE sessions SET title = ?, updated_at = ? WHERE id = ?",
                    (title, created_at, session_id),
                )

    def list_sessions(self, limit: int = 20) -> list[SessionInfo]:
        """Return recent sessions, newest first."""
        rows = self._conn.execute(
            "SELECT s.id, s.title, s.created_at, s.updated_at, "
            "(SELECT COUNT(*) FROM messages m WHERE m.session_id = s.id) AS message_count "
            "FROM sessions s ORDER BY s.updated_at DESC, s.id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            SessionInfo(
                id=int(row["id"]),
                title=str(row["title"]),
                created_at=str(row["created_at"]),
                updated_at=str(row["updated_at"]),
                message_count=int(row["message_count"]),
            )
            for row in rows
        ]

    def get_session(self, session_id: int) -> SessionInfo | None:
        """Return a session summary by id, if it exists."""
        row = self._conn.execute(
            "SELECT s.id, s.title, s.created_at, s.updated_at, "
            "(SELECT COUNT(*) FROM messages m WHERE m.session_id = s.id) AS message_count "
            "FROM sessions s WHERE s.id = ?",
            (session_id,),
        ).fetchone()
        if row is None:
            return None
        return SessionInfo(
            id=int(row["id"]),
            title=str(row["title"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
            message_count=int(row["message_count"]),
        )

    def load_messages(self, session_id: int) -> list[Message]:
        """Load all messages of a session in their original order."""
        rows = self._conn.execute(
            "SELECT role, content, tool_calls_json FROM messages "
            "WHERE session_id = ? ORDER BY seq",
            (session_id,),
        ).fetchall()
        messages: list[Message] = []
        for row in rows:
            tool_calls = (
                json.loads(row["tool_calls_json"])
                if row["tool_calls_json"]
                else None
            )
            messages.append(Message(row["role"], row["content"], tool_calls))
        return messages

    def search_messages(self, query: str, limit: int = 50) -> list[SearchHit]:
        """Find messages containing the query across all sessions."""
        needle = query.strip()
        if not needle or limit <= 0:
            return []
        if self._fts_available:
            terms = _TOKEN_RE.findall(needle.lower())
            if not terms:
                return []
            match = " AND ".join(f'"{term}"' for term in terms)
            rows = self._conn.execute(
                "SELECT m.seq, m.role, m.content, s.id AS session_id, "
                "s.title AS session_title FROM messages_fts "
                "JOIN messages m ON m.id = messages_fts.rowid "
                "JOIN sessions s ON s.id = m.session_id "
                "WHERE messages_fts MATCH ? ORDER BY bm25(messages_fts) LIMIT ?",
                (match, limit),
            ).fetchall()
        else:
            escaped = (
                needle.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            )
            rows = self._conn.execute(
                "SELECT m.seq, m.role, m.content, s.id AS session_id, "
                "s.title AS session_title FROM messages m "
                "JOIN sessions s ON s.id = m.session_id "
                "WHERE m.content LIKE ? ESCAPE '\\' ORDER BY m.id DESC LIMIT ?",
                (f"%{escaped}%", limit),
            ).fetchall()
        return [
            SearchHit(
                session_id=int(row["session_id"]),
                session_title=str(row["session_title"]),
                seq=int(row["seq"]),
                role=str(row["role"]),
                content=str(row["content"]),
            )
            for row in rows
        ]

    def export_session(self, session_id: int) -> str | None:
        """Render a session as Markdown, or None if it does not exist."""
        row = self._conn.execute(
            "SELECT title, created_at, updated_at, model, reply_mode "
            "FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        if row is None:
            return None
        lines = [f"# {row['title']}", ""]
        for label, value in (
            ("Created", row["created_at"]),
            ("Updated", row["updated_at"]),
            ("Model", row["model"]),
            ("Reply mode", row["reply_mode"]),
        ):
            if value:
                lines.append(f"- {label}: {value}")
        lines.append("")
        for message in self.load_messages(session_id):
            heading = message.role.capitalize() or "Message"
            lines.extend((f"## {heading}", "", message.content.strip(), ""))
        return "\n".join(lines).rstrip() + "\n"

    def delete_session(self, session_id: int) -> bool:
        """Delete a session and its messages. Returns True if it existed."""
        with self._conn:
            cursor = self._conn.execute(
                "DELETE FROM sessions WHERE id = ?", (session_id,)
            )
        return cursor.rowcount > 0

    def record_model_usage(self, provider: str, tokens: int = 0) -> None:
        """Count a request (and optional tokens) for a provider on the current day."""
        day = _now()[:10]
        with self._conn:
            self._conn.execute(
                "INSERT INTO model_usage(provider, day, requests, tokens) "
                "VALUES (?, ?, 1, ?) ON CONFLICT(provider, day) DO UPDATE SET "
                "requests = requests + 1, tokens = tokens + excluded.tokens",
                (provider, day, tokens),
            )

    def model_usage_today(self, provider: str) -> tuple[int, int]:
        """Return (requests, tokens) used by a provider today."""
        row = self._conn.execute(
            "SELECT requests, tokens FROM model_usage WHERE provider = ? AND day = ?",
            (provider, _now()[:10]),
        ).fetchone()
        if row is None:
            return (0, 0)
        return (int(row["requests"]), int(row["tokens"]))

    def add_note(self, title: str, content: str) -> Note:
        """Create a note and return it."""
        now = _now()
        with self._conn:
            cursor = self._conn.execute(
                "INSERT INTO notes(title, content, created_at, updated_at) "
                "VALUES (?, ?, ?, ?)",
                (title, content, now, now),
            )
        return Note(int(cursor.lastrowid or 0), title, content, now, now)

    def list_notes(self, limit: int = 20) -> list[Note]:
        """Return recent notes, newest first."""
        rows = self._conn.execute(
            "SELECT id, title, content, created_at, updated_at FROM notes "
            "ORDER BY updated_at DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            Note(
                int(row["id"]),
                str(row["title"]),
                str(row["content"]),
                str(row["created_at"]),
                str(row["updated_at"]),
            )
            for row in rows
        ]

    def get_note(self, note_id: int) -> Note | None:
        """Return a note by id, if it exists."""
        row = self._conn.execute(
            "SELECT id, title, content, created_at, updated_at FROM notes WHERE id = ?",
            (note_id,),
        ).fetchone()
        if row is None:
            return None
        return Note(
            int(row["id"]),
            str(row["title"]),
            str(row["content"]),
            str(row["created_at"]),
            str(row["updated_at"]),
        )

    def update_note(self, note_id: int, content: str) -> Note | None:
        """Replace a note's content and return the updated note."""
        note = self.get_note(note_id)
        if note is None:
            return None
        now = _now()
        with self._conn:
            self._conn.execute(
                "UPDATE notes SET content = ?, updated_at = ? WHERE id = ?",
                (content, now, note_id),
            )
        return Note(note.id, note.title, content, note.created_at, now)

    def delete_note(self, note_id: int) -> bool:
        """Delete a note. Returns True if it existed."""
        with self._conn:
            cursor = self._conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        return cursor.rowcount > 0
