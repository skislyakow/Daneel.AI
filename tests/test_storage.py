from pathlib import Path

from daneel.core import Message
from daneel.storage import SessionStore


def test_create_list_and_load(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "sessions.sqlite3")

    first = store.create_session("First chat", model="qwen2.5:1.5b", reply_mode="auto")
    store.append_messages(
        first,
        [Message("user", "hi"), Message("assistant", "hello")],
        title="Привет",
    )
    second = store.create_session("Second chat")
    store.append_messages(second, [Message("user", "question")])

    sessions = store.list_sessions()
    assert [session.id for session in sessions] == [second, first]
    assert sessions[1].title == "Привет"
    assert sessions[1].message_count == 2

    assert [
        (message.role, message.content)
        for message in store.load_messages(first)
    ] == [("user", "hi"), ("assistant", "hello")]
    store.close()


def test_tool_calls_are_preserved(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "sessions.sqlite3")
    session_id = store.create_session("Tools")
    message = Message(
        "assistant",
        "",
        tool_calls=[{"name": "echo", "arguments": {"value": "hi"}}],
    )

    store.append_messages(session_id, [message])

    loaded = store.load_messages(session_id)
    assert loaded[0].tool_calls == message.tool_calls
    store.close()


def test_delete_session_cascades(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "sessions.sqlite3")
    session_id = store.create_session("To delete")
    store.append_messages(session_id, [Message("user", "hi")])

    assert store.delete_session(session_id) is True
    assert store.get_session(session_id) is None
    assert store.load_messages(session_id) == []
    assert store.delete_session(session_id) is False
    store.close()


def test_search_messages_finds_cyrillic_and_english(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "sessions.sqlite3")
    first = store.create_session("First")
    store.append_messages(
        first,
        [
            Message("user", "найди ошибки в логе"),
            Message("assistant", "Nothing here"),
        ],
    )
    second = store.create_session("Second")
    store.append_messages(second, [Message("assistant", "error in the log")])

    hits = store.search_messages("ошибки")
    assert [(hit.session_id, hit.seq) for hit in hits] == [(first, 1)]
    assert hits[0].session_title == "First"
    assert hits[0].role == "user"

    english = store.search_messages("ERROR log")
    assert {hit.session_id for hit in english} == {second}
    assert {hit.session_id for hit in store.search_messages("логе")} == {first}
    store.close()


def test_search_messages_handles_special_characters(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "sessions.sqlite3")
    session_id = store.create_session("Symbols")
    store.append_messages(
        session_id, [Message("user", "use OR -quoted* 100% value")]
    )

    assert len(store.search_messages("OR -quoted* 100%")) == 1
    assert [hit.content for hit in store.search_messages("quoted")] == [
        "use OR -quoted* 100% value"
    ]
    store.close()


def test_search_messages_survives_reopening_database(tmp_path: Path) -> None:
    path = tmp_path / "sessions.sqlite3"
    store = SessionStore(path)
    session_id = store.create_session("Persistent")
    store.append_messages(session_id, [Message("user", "secret phrase")])
    store.close()

    reopened = SessionStore(path)
    assert [hit.session_id for hit in reopened.search_messages("secret")] == [
        session_id
    ]
    reopened.close()


def test_search_messages_falls_back_to_like(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "sessions.sqlite3")
    session_id = store.create_session("Fallback")
    store.append_messages(session_id, [Message("user", "needle in haystack")])
    store._fts_available = False

    assert [hit.session_id for hit in store.search_messages("needle")] == [session_id]
    assert store.search_messages("100%") == []
    store.close()


def test_model_usage_counts_requests_and_tokens(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "sessions.sqlite3")

    assert store.model_usage_today("opencode") == (0, 0)
    store.record_model_usage("opencode", tokens=120)
    store.record_model_usage("opencode", tokens=80)

    assert store.model_usage_today("opencode") == (2, 200)
    assert store.model_usage_today("groq") == (0, 0)
    store.close()


def test_export_session_renders_markdown(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "sessions.sqlite3")
    session_id = store.create_session(
        "Report: Q1", model="qwen3.5:4b", reply_mode="ru"
    )
    store.append_messages(
        session_id,
        [Message("user", "question"), Message("assistant", "**answer**")],
    )

    markdown = store.export_session(session_id)
    assert markdown is not None
    assert markdown.startswith("# Report: Q1\n")
    assert "- Model: qwen3.5:4b" in markdown
    assert "- Reply mode: ru" in markdown
    assert "## User\n\nquestion" in markdown
    assert "## Assistant\n\n**answer**" in markdown
    assert store.export_session(999) is None
    store.close()
