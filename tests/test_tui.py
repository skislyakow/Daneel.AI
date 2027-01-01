import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
import pyperclip
import pytest
from opencode import ReviewIssue, ReviewVerdict
from rich.text import Text
from textual.containers import VerticalScroll
from textual.events import MouseScrollUp
from textual.widgets import OptionList, Static

from daneel import clipboard
from daneel import tui as tui_module
from daneel.commands import COMMANDS
from daneel.config import (
    HEAVY_MODEL,
    LIGHT_MODEL,
    ModelMode,
    Preferences,
    PreferencesStore,
)
from daneel.core import Conversation, Message, OllamaClient
from daneel.i18n import STRINGS, build_system_prompt
from daneel.opencode_brain import OpencodeBrain
from daneel.plugins import PluginManager
from daneel.review import ReviewError, ReviewResult, ReviewScope
from daneel.storage import SessionStore
from daneel.theme import available_themes
from daneel.tools import FunctionTool, ToolRegistry
from daneel.tools.filesystem import create_filesystem_tools
from daneel.tui import (
    SPINNER_FRAMES,
    DaneelApp,
    PromptInput,
    safe_export_name,
)
from tests.test_workflow import sample_result


def mock_http() -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.dumps(
            {"message": {"role": "assistant", "content": "Привет!"}},
            ensure_ascii=False,
        )
        return httpx.Response(200, text=body + "\n")

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def capture_notifications(monkeypatch: pytest.MonkeyPatch, app: DaneelApp) -> list[str]:
    """Collect notification messages before they expire."""
    messages: list[str] = []
    original = app.notify

    def notify(message: str, **kwargs: Any) -> None:
        messages.append(str(message))
        original(message, **kwargs)

    monkeypatch.setattr(app, "notify", notify)
    return messages


async def test_tui_submits_prompt_and_stores_answer() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        assert app.lang == "en"
        assert app.query_one("#prompt", PromptInput).placeholder == STRINGS["en"][
            "prompt_placeholder"
        ]

        await pilot.press(*"привет")
        await pilot.press("enter")
        await pilot.pause(0.2)

        assert [(m.role, m.content) for m in app.conversation.messages] == [
            ("user", "привет"),
            ("assistant", "Привет!"),
        ]
        assert app.query_one("#prompt", PromptInput).text == ""

    await http.aclose()


async def test_chat_messages_have_no_speaker_labels() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"привет")
        await pilot.press("enter")
        await pilot.pause(0.2)

        assert app.query_one(".message.user", Static).content == "привет"
        assert str(app.query_one(".message.assistant", Static).content.plain) == "Привет!"

    await http.aclose()


async def test_assistant_markdown_bold_is_rendered() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.dumps(
            {
                "message": {
                    "role": "assistant",
                    "content": "**жирный** текст",
                },
                "done": True,
            },
            ensure_ascii=False,
        )
        return httpx.Response(200, text=body + "\n")

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"привет")
        await pilot.press("enter")
        await pilot.pause(0.2)

        content = app.query_one(".message.assistant", Static).content
        assert "**" not in content.plain
        assert "жирный" in content.plain
        assert any("bold" in str(span.style) for span in content.spans if span.style)

    await http.aclose()


async def test_language_change_notifies_without_chat_note(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))
    notified = capture_notifications(monkeypatch, app)

    async with app.run_test() as pilot:
        await pilot.press(*"/lang ru")
        await pilot.press("enter")
        await pilot.pause()

        assert "Язык интерфейса: RU" in notified
        app.screen.text_select_all()
        assert "Язык интерфейса: RU" not in (app.screen.get_selected_text() or "")

    await http.aclose()


async def test_tui_language_and_reply_commands() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"/lang ru")
        await pilot.press("enter")
        await pilot.pause()
        assert app.lang == "ru"
        assert app.query_one("#prompt", PromptInput).placeholder == STRINGS["ru"][
            "prompt_placeholder"
        ]

        await pilot.press(*"/reply ru")
        await pilot.press("enter")
        await pilot.pause()
        assert app.reply_language == "ru"
        assert app.conversation.client.system_prompt == build_system_prompt("ru")

        await pilot.press("ctrl+t")
        await pilot.pause()
        assert app.lang == "en"

    await http.aclose()


async def test_cyrillic_key_aliases() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)), ui_language="ru")

    async with app.run_test() as pilot:
        await pilot.press("ctrl+\u0435")  # Cyrillic ye, same key as T
        await pilot.pause()
        assert app.lang == "en"

        await pilot.press("ctrl+t")
        await pilot.pause()
        assert app.lang == "ru"

        await pilot.press(*"привет")
        await pilot.press("enter")
        await pilot.pause(0.2)
        assert app.conversation.messages

        await pilot.press("ctrl+\u0434")  # Cyrillic de, same key as L
        await pilot.pause()
        assert app.conversation.messages == []

    await http.aclose()


async def test_cyrillic_ctrl_c_quits() -> None:
    app = DaneelApp(Conversation(OllamaClient()))

    async with app.run_test() as pilot:
        await pilot.press("ctrl+\u0441")  # Cyrillic es, same key as C
        await pilot.pause()

    assert not app.is_running


def tool_call_app(
    ui_language: str = "en",
) -> tuple[httpx.AsyncClient, DaneelApp, list[dict]]:
    executed: list[dict] = []
    requests: list[dict] = []

    async def runner(arguments: dict) -> str:
        executed.append(arguments)
        return "ok"

    tool = FunctionTool(
        name="echo",
        description="Echo a value",
        parameters={
            "type": "object",
            "properties": {"value": {"type": "string"}},
            "required": ["value"],
        },
        runner=runner,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            body = json.dumps(
                {
                    "message": {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {
                                "id": "call",
                                "function": {
                                    "index": 0,
                                    "name": "echo",
                                    "arguments": {"value": "hi"},
                                },
                            }
                        ],
                    },
                    "done": True,
                }
            )
        else:
            body = json.dumps(
                {"message": {"role": "assistant", "content": "Готово"}, "done": True},
                ensure_ascii=False,
            )
        return httpx.Response(200, text=body + "\n")

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    conversation = Conversation(OllamaClient(client=http), tools=ToolRegistry([tool]))
    return http, DaneelApp(conversation, ui_language=ui_language), executed


async def test_tui_runs_filesystem_tool_without_confirmation(tmp_path: Path) -> None:
    (tmp_path / "note.txt").write_text("secret content", encoding="utf-8")
    read_file = create_filesystem_tools(tmp_path)[1]
    requests: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            body = json.dumps(
                {
                    "message": {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {
                                "id": "call",
                                "function": {
                                    "name": "read_file",
                                    "arguments": {"path": "note.txt"},
                                },
                            }
                        ],
                    },
                    "done": True,
                }
            )
        else:
            body = json.dumps(
                {"message": {"role": "assistant", "content": "Готово"}, "done": True},
                ensure_ascii=False,
            )
        return httpx.Response(200, text=body + "\n")

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    conversation = Conversation(
        OllamaClient(client=http), tools=ToolRegistry([read_file])
    )
    app = DaneelApp(conversation)

    async with app.run_test():
        send_task = asyncio.create_task(app.send("read the file"))
        await send_task

        results = [m.content for m in app.conversation.messages if m.role == "tool"]
        assert "secret content" in results

    await http.aclose()


async def test_tui_confirmation_allows_tool_with_yes_key() -> None:
    http, app, executed = tool_call_app()

    async with app.run_test() as pilot:
        send_task = asyncio.create_task(app.send("привет"))
        await asyncio.sleep(0.2)

        await pilot.press("enter")
        await send_task

        assert executed == [{"value": "hi"}]

    await http.aclose()


@pytest.mark.parametrize("key", ["escape", "n"])
async def test_tui_confirmation_denial_keys(key: str) -> None:
    http, app, executed = tool_call_app()

    async with app.run_test() as pilot:
        send_task = asyncio.create_task(app.send("привет"))
        await asyncio.sleep(0.2)
        await pilot.press(key)
        await send_task

        assert executed == []
        results = [m.content for m in app.conversation.messages if m.role == "tool"]
        assert results and "denied" in results[0]

    await http.aclose()


async def test_tui_confirmation_enter_approves() -> None:
    http, app, executed = tool_call_app("ru")

    async with app.run_test() as pilot:
        send_task = asyncio.create_task(app.send("привет"))
        await asyncio.sleep(0.2)

        await pilot.press("enter")
        await send_task

        assert executed == [{"value": "hi"}]

    await http.aclose()


async def test_tui_confirmation_tab_then_enter_denies() -> None:
    http, app, executed = tool_call_app()

    async with app.run_test() as pilot:
        send_task = asyncio.create_task(app.send("привет"))
        for _ in range(20):
            await pilot.pause(0.05)
            if len(app.screen_stack) > 1 and app.focused is not None:
                break
        await pilot.pause(0.05)

        await pilot.press("tab")
        await pilot.press("enter")
        await send_task

        assert executed == []

    await http.aclose()


async def test_copy_command_copies_visible_transcript(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))
    notified = capture_notifications(monkeypatch, app)

    async with app.run_test() as pilot:
        await pilot.press(*"привет")
        await pilot.press("enter")
        await pilot.pause(0.2)
        await pilot.press(*"/lang en")
        await pilot.press("enter")
        await pilot.pause()
        await pilot.press(*"/copy")
        await pilot.press("enter")
        await pilot.press("enter")

        assert "привет" in app.clipboard
        assert "Привет!" in app.clipboard
        assert "running offline" not in app.clipboard
        assert "Interface language: EN" in notified
        assert STRINGS["en"]["copied"] in notified

    await http.aclose()


async def test_copy_last_copies_only_the_answer() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"привет")
        await pilot.press("enter")
        await pilot.pause(0.2)
        await pilot.press(*"/copy last")
        await pilot.press("enter")

        assert app.clipboard == "Привет!"

    await http.aclose()


async def test_copy_last_uses_the_most_recent_answer() -> None:
    answers = ["First", "Second"]
    calls = [0]

    def handler(request: httpx.Request) -> httpx.Response:
        content = answers[min(calls[0], len(answers) - 1)]
        calls[0] += 1
        body = json.dumps(
            {"message": {"role": "assistant", "content": content}, "done": True}
        )
        return httpx.Response(200, text=body + "\n")

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        for message in ("one", "two"):
            await pilot.press(*message)
            await pilot.press("enter")
            await pilot.pause(0.2)
        await pilot.press(*"/copy last")
        await pilot.press("enter")

        assert app.clipboard == "Second"

    await http.aclose()


@pytest.mark.parametrize("language", ["en", "ru"])
async def test_slash_palette_lists_commands_without_help(language: str) -> None:
    http = mock_http()
    app = DaneelApp(
        Conversation(OllamaClient(client=http)), ui_language=language
    )

    async with app.run_test() as pilot:
        await pilot.press(*"/")
        await pilot.pause()

        popup = app.query_one("#suggestions", OptionList)
        assert popup.styles.display == "block"
        assert popup.option_count == len(COMMANDS)
        assert any(
            "/copy" in popup.get_option_at_index(index).prompt.plain
            for index in range(popup.option_count)
        )
        assert all(
            "/help" not in popup.get_option_at_index(index).prompt.plain
            for index in range(popup.option_count)
        )

        await pilot.press("escape")
        await pilot.pause()
        assert popup.styles.display == "none"

    await http.aclose()


async def test_copy_command_with_empty_chat_reports_note(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))
    notified = capture_notifications(monkeypatch, app)

    async with app.run_test() as pilot:
        await pilot.press(*"/copy")
        await pilot.press("enter")
        await pilot.press("enter")

        assert app.clipboard == ""
        assert STRINGS["en"]["nothing_to_copy"] in notified

    await http.aclose()


async def test_copy_command_reports_note_in_russian(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = mock_http()
    app = DaneelApp(
        Conversation(OllamaClient(client=http)), ui_language="ru"
    )
    notified = capture_notifications(monkeypatch, app)

    async with app.run_test() as pilot:
        await pilot.press(*"/copy")
        await pilot.press("enter")
        await pilot.press("enter")

        assert STRINGS["ru"]["nothing_to_copy"] in notified

    await http.aclose()


async def test_clear_resets_the_copy_transcript(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))
    notified = capture_notifications(monkeypatch, app)

    async with app.run_test() as pilot:
        await pilot.press(*"привет")
        await pilot.press("enter")
        await pilot.pause(0.2)
        await pilot.press("ctrl+l")
        await pilot.pause()
        await pilot.press(*"/copy")
        await pilot.press("enter")
        await pilot.press("enter")

        assert app.clipboard == ""
        assert STRINGS["en"]["nothing_to_copy"] in notified

    await http.aclose()


async def test_right_click_copies_selected_text(monkeypatch: pytest.MonkeyPatch) -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))
    notified = capture_notifications(monkeypatch, app)

    async with app.run_test() as pilot:
        with monkeypatch.context() as patch:
            patch.setattr(app.screen, "get_selected_text", lambda: "selected text")
            await pilot.click("#log", button=3)

        assert app.clipboard == "selected text"
        assert STRINGS["en"]["copied"] in notified

    await http.aclose()


async def test_right_click_copies_real_selection() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"привет")
        await pilot.press("enter")
        await pilot.pause(0.2)
        app.screen.text_select_all()
        expected = app.screen.get_selected_text()
        assert expected

        await pilot.click("#log", button=3)

        assert app.clipboard == expected

    await http.aclose()


async def test_right_click_without_selection_does_not_copy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = mock_http()
    app = DaneelApp(
        Conversation(OllamaClient(client=http)), ui_language="ru"
    )
    notified = capture_notifications(monkeypatch, app)

    async with app.run_test() as pilot:
        with monkeypatch.context() as patch:
            patch.setattr(app.screen, "get_selected_text", lambda: None)
            await pilot.click("#log", button=3)

        assert app.clipboard == ""
        assert STRINGS["ru"]["nothing_selected"] in notified

    await http.aclose()


def test_notifications_expire_quickly() -> None:
    assert DaneelApp.NOTIFICATION_TIMEOUT == 2.0


async def test_exchange_is_saved_to_current_session() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"привет")
        await pilot.press("enter")
        await pilot.pause(0.2)

        sessions = app.store.list_sessions()
        assert len(sessions) == 1
        assert [
            (message.role, message.content)
            for message in app.store.load_messages(sessions[0].id)
        ] == [("user", "привет"), ("assistant", "Привет!")]

    await http.aclose()


async def test_sessions_palette_loads_selected_session() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))
    old_id = app.store.create_session("Old chat")
    app.store.append_messages(
        old_id, [Message("user", "old question"), Message("assistant", "old answer")]
    )

    async with app.run_test() as pilot:
        await pilot.press(*"/sessions")
        await pilot.press("enter")
        await pilot.pause()

        popup = app.query_one("#suggestions", OptionList)
        assert popup.styles.display == "block"
        assert popup.option_count == 1
        assert "Old chat" in popup.get_option_at_index(0).prompt.plain

        await pilot.press("enter")
        await pilot.pause()

        assert app.current_session_id == old_id
        assert [
            (message.role, message.content)
            for message in app.conversation.messages
        ] == [("user", "old question"), ("assistant", "old answer")]
        app.screen.text_select_all()
        assert "old question" in (app.screen.get_selected_text() or "")

    await http.aclose()


async def test_find_palette_loads_session_on_enter() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))
    old_id = app.store.create_session("Old chat")
    app.store.append_messages(old_id, [Message("user", "secret phrase")])

    async with app.run_test() as pilot:
        await pilot.press(*"/find secret")
        await pilot.press("enter")
        await pilot.pause()

        popup = app.query_one("#suggestions", OptionList)
        assert popup.styles.display == "block"
        assert popup.option_count == 1
        assert "Old chat" in popup.get_option_at_index(0).prompt.plain

        await pilot.press("enter")
        await pilot.pause()

        assert app.current_session_id == old_id
        assert [
            (message.role, message.content) for message in app.conversation.messages
        ] == [("user", "secret phrase")]

    await http.aclose()


async def test_find_palette_handles_multiple_hits_from_one_session() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))
    session_id = app.store.create_session("Many hits")
    app.store.append_messages(
        session_id,
        [Message("user", "needle one"), Message("assistant", "needle two")],
    )

    async with app.run_test() as pilot:
        await app.handle_command("/find needle")
        await pilot.pause()

        popup = app.query_one("#suggestions", OptionList)
        assert popup.option_count == 2

        await pilot.press("down")
        await pilot.press("enter")
        await pilot.pause()

        assert app.current_session_id == session_id

    await http.aclose()


async def test_export_command_writes_markdown_without_overwriting(
    tmp_path: Path,
) -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)), workspace=tmp_path)
    session_id = app.store.create_session("Report: Q1")
    app.store.append_messages(session_id, [Message("user", "question")])
    app.current_session_id = session_id

    async with app.run_test() as pilot:
        await app.handle_command("/export")
        await pilot.pause()

        expected = tmp_path / safe_export_name("Report: Q1", session_id)
        assert expected.exists()
        first = expected.read_text(encoding="utf-8")
        assert first.startswith("# Report: Q1\n")
        assert "## User\n\nquestion" in first

        expected.write_text("changed", encoding="utf-8")
        await app.handle_command("/export")
        await pilot.pause()

        assert expected.read_text(encoding="utf-8") == "changed"
        second = tmp_path / f"{expected.stem}-2{expected.suffix}"
        assert second.exists()
        assert second.read_text(encoding="utf-8") == first

    await http.aclose()


async def test_session_delete_key_asks_confirmation_and_refreshes_palette(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))
    notified = capture_notifications(monkeypatch, app)
    old_id = app.store.create_session("Old chat")

    async with app.run_test() as pilot:
        await pilot.press(*"/sessions")
        await pilot.press("enter")
        await pilot.pause()

        popup = app.query_one("#suggestions", OptionList)
        assert popup.option_count == 1

        delete_task = asyncio.create_task(pilot.press("delete"))
        await asyncio.sleep(0.2)
        await pilot.press("enter")
        await delete_task
        await pilot.pause()

        assert app.store.get_session(old_id) is None
        assert f"Session #{old_id} deleted." in notified
        assert popup.option_count == 0

    await http.aclose()


async def test_session_delete_icon_asks_confirmation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))
    notified = capture_notifications(monkeypatch, app)
    old_id = app.store.create_session("Old chat")

    async with app.run_test() as pilot:
        await pilot.press(*"/sessions")
        await pilot.press("enter")
        await pilot.pause()

        popup = app.query_one("#suggestions", OptionList)
        icon_x = popup.get_option_at_index(0).prompt.plain.index("✕") + 1
        delete_task = asyncio.create_task(
            pilot.click("#suggestions", offset=(icon_x, 0))
        )
        await asyncio.sleep(0.2)
        await pilot.press("enter")
        await delete_task
        await pilot.pause()

        assert app.store.get_session(old_id) is None
        assert f"Session #{old_id} deleted." in notified
        assert app.current_session_id is None

    await http.aclose()


async def test_new_command_starts_fresh_session() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"привет")
        await pilot.press("enter")
        await pilot.pause(0.2)
        assert app.current_session_id is not None

        await pilot.press(*"/new")
        await pilot.press("enter")
        await pilot.press("enter")
        await pilot.pause()

        assert app.current_session_id is None
        assert app.conversation.messages == []

    await http.aclose()


async def test_slash_shows_and_hides_command_suggestions() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"/")
        await pilot.pause()

        popup = app.query_one("#suggestions", OptionList)
        assert popup.styles.display == "block"
        assert popup.option_count == len(COMMANDS)

        await pilot.press("escape")
        await pilot.pause()
        assert popup.styles.display == "none"

    await http.aclose()


async def test_command_suggestions_filter_and_accept() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"/c")
        await pilot.pause()

        popup = app.query_one("#suggestions", OptionList)
        assert popup.option_count == 2
        assert popup.highlighted == 0

        await pilot.press("down")
        await pilot.pause()
        assert popup.highlighted == 1

        await pilot.press("enter")
        await pilot.pause()

        prompt = app.query_one("#prompt", PromptInput)
        assert prompt.text == "/copy "
        assert popup.styles.display == "block"
        assert popup.option_count == 2

    await http.aclose()


async def test_command_suggestion_click_accepts() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"/lang")
        await pilot.press("enter")
        await pilot.pause()
        await pilot.click("#suggestions", offset=(2, 1))
        await pilot.pause()

        assert app.lang == "ru"
        assert app.query_one("#prompt", PromptInput).text == ""

    await http.aclose()


async def test_typing_space_hides_command_suggestions() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"/lang")
        await pilot.pause()
        assert app.query_one("#suggestions", OptionList).styles.display == "block"

        await pilot.press(" ")
        await pilot.pause()
        assert app.query_one("#suggestions", OptionList).styles.display == "none"

    await http.aclose()


async def test_thinking_counter_and_answer_placeholder() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.25)
        body = json.dumps(
            {"message": {"role": "assistant", "content": "Готово"}, "done": True},
            ensure_ascii=False,
        )
        return httpx.Response(200, text=body + "\n")

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        task = asyncio.create_task(app.send("привет"))
        status = None
        for _ in range(30):
            await pilot.pause(0.02)
            matches = app.query(".thinking-summary")
            if matches and str(matches[0].content):
                status = matches[0]
                break
        assert status is not None
        text = str(status.content)
        assert "Thinking" in text
        assert "·" in text
        assert app.conversation.client.model in text
        assert any(frame in text for frame in SPINNER_FRAMES)
        answer = app.query_one(".message.assistant", Static)
        assert str(answer.content) == ""

        await task
        assert str(answer.content) == "Готово"
        assert str(status.content).startswith("● Thought")
        assert app.conversation.client.model in str(status.content)

    await http.aclose()


async def test_manual_scroll_disables_follow_and_latest_restores() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.2)
        body = json.dumps(
            {"message": {"role": "assistant", "content": "Готово"}, "done": True},
            ensure_ascii=False,
        )
        return httpx.Response(200, text=body + "\n")

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        task = asyncio.create_task(app.send("привет"))
        await asyncio.sleep(0.05)
        log = app.query_one("#log", VerticalScroll)
        app.post_message(MouseScrollUp(log, 0, 0, 0, -1, 0, False, False, False))
        await pilot.pause()

        assert app._follow_output is False
        await task
        assert app._follow_output is False

        await pilot.press(*"/latest")
        await pilot.press("enter")
        await pilot.pause()
        assert app._follow_output is True
        assert log.is_vertical_scroll_end

    await http.aclose()


async def test_active_agent_is_visible_in_status() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"запомни встречу")
        await pilot.press("enter")
        await pilot.pause(0.2)

        assert app.conversation.active_agent.name == "home"
        assert "home" in str(app.query_one("#mode-status", Static).content)

    await http.aclose()


async def test_corp_agent_is_visible_in_status() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"найди ошибки в app.log")
        await pilot.press("enter")
        await pilot.pause(0.2)

        assert app.conversation.active_agent.name == "corp"
        assert "corp" in str(app.query_one("#mode-status", Static).content)

    await http.aclose()


async def test_workspace_is_always_visible(tmp_path: Path) -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)), workspace=tmp_path)

    async with app.run_test() as pilot:
        status = app.query_one("#workspace", Static)
        assert str(tmp_path) in str(status.content)
        await pilot.press(*"/lang ru")
        await pilot.press("enter")
        await pilot.pause()
        assert str(status.content) == str(tmp_path)
        assert "Рабочая директория" not in str(status.content)
        assert str(app.query_one("#mode-status").content).startswith("Build · ")

    await http.aclose()


def mock_http_with_models() -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"name": "qwen2.5:1.5b"},
                        {"name": "qwen3.5:4b"},
                    ]
                },
            )
        body = json.dumps(
            {"message": {"role": "assistant", "content": "Готово"}, "done": True},
            ensure_ascii=False,
        )
        return httpx.Response(200, text=body + "\n")

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_model_palette_applies_choice(monkeypatch: pytest.MonkeyPatch) -> None:
    http = mock_http_with_models()
    app = DaneelApp(
        Conversation(OllamaClient(client=http)),
        model_mode=ModelMode(auto_route=True),
    )
    notified = capture_notifications(monkeypatch, app)

    async with app.run_test() as pilot:
        await pilot.press(*"/model")
        await pilot.press("enter")
        await pilot.pause()

        popup = app.query_one("#suggestions", OptionList)
        assert popup.option_count == 2

        await pilot.press(*"qwen2")
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()

        assert app.conversation.client.model == "qwen2.5:1.5b"
        assert app.auto_route is False
        assert "qwen2.5:1.5b" in str(app.query_one("#mode-status", Static).content)
        assert "Model: qwen2.5:1.5b" in notified

    await http.aclose()


async def test_think_and_router_commands() -> None:
    http = mock_http_with_models()
    app = DaneelApp(
        Conversation(OllamaClient(client=http)),
        model_mode=ModelMode(think=True, auto_route=False),
    )

    async with app.run_test() as pilot:
        await pilot.press(*"/think off")
        await pilot.press("enter")
        await pilot.pause()
        assert app.conversation.client.think is False

        await pilot.press(*"/router auto")
        await pilot.press("enter")
        await pilot.pause()
        assert app.auto_route is True

        await pilot.press(*"Привет")
        await pilot.press("enter")
        await pilot.pause(0.2)
        assert app.conversation.client.model == "qwen2.5:1.5b"

    await http.aclose()


async def test_localized_think_and_router_arguments() -> None:
    http = mock_http()
    app = DaneelApp(
        Conversation(OllamaClient(client=http)), ui_language="ru"
    )

    async with app.run_test() as pilot:
        await pilot.press(*"/think вкл")
        await pilot.press("enter")
        await pilot.pause()
        assert app.conversation.client.think is True

        await pilot.press(*"/router авто")
        await pilot.press("enter")
        await pilot.pause()
        assert app.auto_route is True

    await http.aclose()


async def test_manual_mode_still_routes_tool_requests_to_heavy_model() -> None:
    http = mock_http_with_models()
    app = DaneelApp(
        Conversation(OllamaClient(model=LIGHT_MODEL, client=http)),
        model_mode=ModelMode(auto_route=False),
    )

    async with app.run_test() as pilot:
        await pilot.press(*"read file README.md")
        await pilot.press("enter")
        await pilot.pause(0.2)

        assert app.auto_route is False
        assert app.conversation.client.model == HEAVY_MODEL

    await http.aclose()


async def test_tools_command_lists_enabled_tools() -> None:
    http = mock_http()

    async def runner(arguments: dict) -> str:
        return "ok"

    tool = FunctionTool(
        name="echo",
        description="Echo a value",
        parameters={"type": "object", "properties": {}},
        runner=runner,
    )
    app = DaneelApp(
        Conversation(OllamaClient(client=http), tools=ToolRegistry([tool]))
    )

    async with app.run_test() as pilot:
        await pilot.press(*"/tools")
        await pilot.press("enter")
        await pilot.pause()

        popup = app.query_one("#suggestions", OptionList)
        assert popup.styles.display == "block"
        assert popup.option_count == 1
        assert "echo" in popup.get_option_at_index(0).prompt.plain
        assert "Echo a value" in popup.get_option_at_index(0).prompt.plain

        await pilot.press("escape")
        await pilot.pause()
        assert popup.styles.display == "none"

    await http.aclose()


async def test_status_command_shows_active_settings() -> None:
    http = mock_http()
    app = DaneelApp(
        Conversation(OllamaClient(client=http)),
        model_mode=ModelMode(model="qwen3.5:4b"),
        workspace=Path("C:/work"),
    )

    async with app.run_test() as pilot:
        await pilot.press(*"/status")
        await pilot.press("enter")
        await pilot.pause()

        popup = app.query_one("#suggestions", OptionList)
        assert popup.styles.display == "block"
        rows = [
            popup.get_option_at_index(index).prompt.plain
            for index in range(popup.option_count)
        ]
        assert any("qwen3.5:4b" in row for row in rows)
        assert any(str(Path("C:/work")) in row for row in rows)

    await http.aclose()


async def test_tui_theme_command() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        assert app.current_theme.name == "daneel"

        await pilot.press(*"/theme dracula")
        await pilot.press("enter")
        await pilot.pause()
        assert app.current_theme.name == "dracula"

        await pilot.press(*"/theme")
        await pilot.press("enter")
        await pilot.pause()
        assert app.current_theme.name == "dracula"

    await http.aclose()


async def test_prompt_grows_with_multiline_content() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        prompt = app.query_one("#prompt", PromptInput)
        assert prompt.styles.height.value == PromptInput.MIN_HEIGHT

        prompt.load_text("line one\nline two\nline three")
        await pilot.pause()

        assert prompt.styles.height.value == 5

    await http.aclose()


async def test_prompt_submits_multiline_text_on_enter() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        prompt = app.query_one("#prompt", PromptInput)
        prompt.load_text("first line\nsecond line\nthird line")
        await pilot.pause()

        await pilot.press("enter")
        await pilot.pause(0.2)

        assert app.conversation.messages[0].content == (
            "first line\nsecond line\nthird line"
        )
        assert prompt.text == ""

    await http.aclose()


async def test_right_click_in_input_pastes_system_clipboard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))
    notified = capture_notifications(monkeypatch, app)
    monkeypatch.setattr(clipboard.pyperclip, "paste", lambda: "system text")

    async with app.run_test() as pilot:
        await pilot.click("#prompt", button=3)

        assert app.query_one("#prompt", PromptInput).text == "system text"
        assert notified == []

    await http.aclose()


async def test_right_click_in_input_falls_back_to_app_clipboard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    def unavailable() -> str:
        raise pyperclip.PyperclipException("no clipboard utility")

    monkeypatch.setattr(clipboard.pyperclip, "paste", unavailable)
    app.copy_to_clipboard("internal text")

    async with app.run_test() as pilot:
        await pilot.click("#prompt", button=3)

        assert app.query_one("#prompt", PromptInput).text == "internal text"

    await http.aclose()


async def test_right_click_in_input_with_empty_clipboard_is_noop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))
    notified = capture_notifications(monkeypatch, app)
    monkeypatch.setattr(clipboard.pyperclip, "paste", lambda: "")

    async with app.run_test() as pilot:
        await pilot.click("#prompt", button=3)

        assert app.query_one("#prompt", PromptInput).text == ""
        assert notified == []

    await http.aclose()


async def test_suggestion_rows_have_two_columns_and_flat_surface() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"/")
        await pilot.pause()

        popup = app.query_one("#suggestions", OptionList)
        row = popup.get_option_at_index(0).prompt
        assert isinstance(row, Text)
        assert row.plain.startswith("/lang")
        assert "switch interface language" in row.plain
        assert any(
            "dim" in str(span.style) for span in row.spans if span.style
        )

        assert popup.styles.border_top[0] in ("", "none")
        assert popup.styles.border_left[0] in ("", "none")
        assert popup.styles.border_right[0] in ("", "none")
        assert popup.region.x == 3

    await http.aclose()


async def test_lang_choices_apply_immediately(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))
    notified = capture_notifications(monkeypatch, app)

    async with app.run_test() as pilot:
        await pilot.press(*"/lang")
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()

        popup = app.query_one("#suggestions", OptionList)
        prompt = app.query_one("#prompt", PromptInput)
        assert popup.styles.display == "block"
        assert popup.option_count == 2
        assert prompt.text == "/lang "
        assert popup.get_option_at_index(0).prompt.plain.startswith("en")

        await pilot.press("down")
        await pilot.pause()
        assert popup.highlighted == 1

        await pilot.press("enter")
        await pilot.pause()

        assert app.lang == "ru"
        assert prompt.text == ""
        assert popup.styles.display == "none"
        assert "Язык интерфейса: RU" in notified

    await http.aclose()


async def test_lang_choices_filter_by_typed_letter() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"/lang")
        await pilot.press("enter")
        await pilot.press("r")
        await pilot.pause()

        popup = app.query_one("#suggestions", OptionList)
        assert popup.option_count == 1
        assert popup.get_option_at_index(0).prompt.plain.startswith("ru")

        await pilot.press("enter")
        await pilot.pause()
        assert app.lang == "ru"

    await http.aclose()


async def test_reply_choices_apply_immediately() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"/reply")
        await pilot.press("enter")
        await pilot.pause()

        popup = app.query_one("#suggestions", OptionList)
        assert popup.option_count == 3

        await pilot.press(*"ru")
        await pilot.pause()
        assert popup.option_count == 1

        await pilot.press("enter")
        await pilot.pause()
        assert app.reply_language == "ru"
        assert app.conversation.client.system_prompt == build_system_prompt("ru")

    await http.aclose()


async def test_tui_settings_changes_are_saved(tmp_path: Path) -> None:
    http = mock_http()
    path = tmp_path / "settings.json"
    app = DaneelApp(
        Conversation(OllamaClient(client=http)),
        preferences=PreferencesStore(path),
    )

    async with app.run_test() as pilot:
        await pilot.press(*"/lang ru")
        await pilot.press("enter")
        await pilot.press(*"/reply ru")
        await pilot.press("enter")
        await pilot.press(*"/theme dracula")
        await pilot.press("enter")
        await pilot.pause()

    assert PreferencesStore.load(path).preferences == Preferences(
        ui_language="ru", reply_language="ru", theme="dracula"
    )

    await http.aclose()


async def test_language_toggle_is_saved(tmp_path: Path) -> None:
    http = mock_http()
    path = tmp_path / "settings.json"
    app = DaneelApp(
        Conversation(OllamaClient(client=http)),
        preferences=PreferencesStore(path),
    )

    async with app.run_test() as pilot:
        await pilot.press("ctrl+t")
        await pilot.pause()

    assert PreferencesStore.load(path).preferences.ui_language == "ru"

    await http.aclose()


async def test_empty_choice_filter_hides_menu_and_backspace_restores_it() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"/lang")
        await pilot.press("enter")
        await pilot.press(*"zz")
        await pilot.pause()

        popup = app.query_one("#suggestions", OptionList)
        assert popup.styles.display == "none"

        await pilot.press("backspace")
        await pilot.press("backspace")
        await pilot.pause()
        assert popup.styles.display == "block"
        assert popup.option_count == 2

    await http.aclose()


async def test_theme_choices_filter_and_apply() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"/theme")
        await pilot.press("enter")
        await pilot.pause()

        popup = app.query_one("#suggestions", OptionList)
        assert popup.option_count == len(available_themes())

        await pilot.press(*"dra")
        await pilot.pause()
        assert popup.option_count == 1

        await pilot.press("enter")
        await pilot.pause()
        assert app.current_theme.name == "dracula"

    await http.aclose()


@pytest.mark.parametrize("name", ["load", "help"])
async def test_removed_commands_are_reported_as_unknown(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))
    notified = capture_notifications(monkeypatch, app)

    async with app.run_test() as pilot:
        await pilot.press(*f"/{name} 1")
        await pilot.press("enter")
        await pilot.pause()

        assert STRINGS["en"]["unknown_command"].format(command=name) in notified

    await http.aclose()


async def test_argumentless_command_runs_from_menu() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"привет")
        await pilot.press("enter")
        await pilot.pause(0.2)
        assert app.current_session_id is not None

        await pilot.press(*"/new")
        await pilot.press("enter")
        await pilot.pause()

        assert app.current_session_id is None
        assert app.conversation.messages == []
        assert app.query_one("#prompt", PromptInput).text == ""

    await http.aclose()


async def test_escape_closes_choice_menu() -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))

    async with app.run_test() as pilot:
        await pilot.press(*"/lang")
        await pilot.press("enter")
        await pilot.pause()
        popup = app.query_one("#suggestions", OptionList)
        assert popup.styles.display == "block"

        await pilot.press("escape")
        await pilot.pause()
        assert popup.styles.display == "none"
        assert app.lang == "en"

    await http.aclose()


async def test_tui_build_and_plan_modes_without_prompts() -> None:
    brain = OpencodeBrain(model="qwen3.5:4b", opencode_factory=lambda: None)
    app = DaneelApp(Conversation(brain))

    async with app.run_test(size=(80, 24)) as pilot:
        assert brain.confirm == app.confirm_opencode_permission
        assert app.mode == "build"
        assert brain.permissions["shell"] == "allow"
        assert brain.permissions["edit"] == "allow"
        assert await app.confirm_opencode_permission(
            "write", {"resources": ["hello.txt"]}
        ) == "once"
        assert len(app.query_one("#log").children) == 0
        assert str(app.query_one("#mode-status").content).startswith("Build · ")

        await pilot.press("tab")
        await pilot.pause()
        assert app.mode == "plan"
        assert brain.permissions["shell"] == "ask"
        assert brain.permissions["edit"] == "ask"
        assert str(app.query_one("#mode-status").content).startswith("Plan · ")

        decision = await app.confirm_opencode_permission(
            "edit", {"resources": ["hello.txt"]}
        )
        await pilot.pause()
        assert decision == "reject"
        notes = [str(child.content) for child in app.query_one("#log").children]
        assert any("Tab" in note and "edit: hello.txt" in note for note in notes)

        await pilot.press(*"/mode build")
        await pilot.press("enter")
        await pilot.pause()
        assert app.mode == "build"
        assert brain.permissions["edit"] == "allow"

        await pilot.press(*"/mode plan")
        await pilot.press("enter")
        await pilot.pause()
        assert app.mode == "plan"

        await pilot.press(*"/mode invalid")
        await pilot.press("enter")
        await pilot.pause()
        assert app.mode == "plan"


async def test_tui_status_line_shows_mode_model_uptime_and_tps() -> None:
    http = mock_http()
    app = DaneelApp(
        Conversation(OllamaClient(client=http)),
        model_mode=ModelMode(auto_route=False),
    )

    async with app.run_test() as pilot:
        await pilot.press(*"привет")
        await pilot.press("enter")
        await pilot.pause(0.2)

        status = str(app.query_one("#mode-status", Static).content)
        assert status.startswith("Build · qwen3.5:4b · ")
        assert "tok/s" in status
        assert "Рабочая директория" not in status
        assert "Модель" not in status
        assert "Агент" not in status

    await http.aclose()


async def test_tui_plan_notice_is_localized() -> None:
    brain = OpencodeBrain(model="qwen3.5:4b", opencode_factory=lambda: None)
    app = DaneelApp(Conversation(brain), ui_language="ru", mode="plan")

    async with app.run_test() as pilot:
        assert str(app.query_one("#mode-status").content).startswith("Plan · ")
        decision = await app.confirm_opencode_permission(
            "write", {"resources": ["note.txt"]}
        )
        await pilot.pause()
        assert decision == "reject"
        notes = [str(child.content) for child in app.query_one("#log").children]
        assert any("Нажмите Tab" in note and "write: note.txt" in note for note in notes)


async def test_workflow_command_validates_argument_and_legacy_brain(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = mock_http()
    app = DaneelApp(Conversation(OllamaClient(client=http)))
    notices = capture_notifications(monkeypatch, app)

    async with app.run_test() as pilot:
        await pilot.press(*"/workflow")
        await pilot.press("enter")
        await pilot.pause()
        assert any("Usage: /workflow" in text for text in notices)

        await pilot.press(*"/workflow build something")
        await pilot.press("enter")
        await pilot.pause()
        assert any("requires --brain opencode" in text for text in notices)

    await http.aclose()


async def test_workflow_renders_stage_panels_and_saves_history(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    brain = OpencodeBrain(model="qwen3.5:4b", opencode_factory=lambda: None)
    store = SessionStore(tmp_path / "workflow.sqlite3")
    app = DaneelApp(Conversation(brain), store=store, workspace=tmp_path)
    notices = capture_notifications(monkeypatch, app)
    phases: list[str] = []
    live_updates: list[str] = []

    async def fake_workflow(
        task: str,
        client: Any,
        *,
        on_stage: Any = None,
        on_delta: Any = None,
        on_result: Any = None,
        workflow_config: Any = None,
    ) -> Any:
        assert task == "add greeting helper"
        assert client is brain
        result = sample_result()
        await on_stage("planning", 0)
        await on_delta("planning", "Analyzing files... ")
        await on_delta("planning", "plan ready")
        live_updates.append(str(app._workflow_live.content))
        phases.append(app._workflow_phase or "")
        await on_result("planning", result.plan)
        await on_stage("coding", 1)
        await on_delta("coding", "Writing helper")
        phases.append(app._workflow_phase or "")
        await on_result("coding", (result.diff, 1))
        await on_stage("reviewing", 1)
        await on_delta("reviewing", "Checking diff")
        phases.append(app._workflow_phase or "")
        await on_result("reviewing", result.review)
        return result

    monkeypatch.setattr(tui_module, "run_dev_workflow", fake_workflow)

    async with app.run_test() as pilot:
        await pilot.press(*"/workflow add greeting helper")
        await pilot.press("enter")
        await pilot.pause(0.2)

        assert phases == ["Planner", "Coder", "Reviewer"]
        assert any("Analyzing files" in text for text in live_updates)
        panels = list(app.query(".workflow-panel"))
        assert len(panels) == 3
        assert "workflow-plan" in panels[0].classes
        assert "workflow-code" in panels[1].classes
        assert "workflow-review" in panels[2].classes
        assert "Add a greeting helper" in str(panels[0].content)
        assert "+def greet()" in str(panels[1].content)
        assert "Approved" in str(panels[2].content)
        assert "Add docstring" in str(panels[2].content)
        assert any("Workflow finished" in text for text in notices)
        assert "/workflow add greeting helper" in str(app.query_one("#log").children[0].content)

        sessions = store.list_sessions()
        assert len(sessions) == 1
        messages = store.load_messages(sessions[0].id)
        assert len(messages) == 2
        assert messages[0].role == "user"
        assert "Add a greeting helper" in messages[1].content
        assert "Approved" in messages[1].content

    store.close()


async def test_workflow_blocked_in_plan_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    brain = OpencodeBrain(model="qwen3.5:4b", opencode_factory=lambda: None)
    app = DaneelApp(Conversation(brain), mode="plan")
    called: list[str] = []

    async def forbidden(*args: Any, **kwargs: Any) -> Any:
        called.append("run")
        return sample_result()

    monkeypatch.setattr(tui_module, "run_dev_workflow", forbidden)

    async with app.run_test() as pilot:
        await pilot.press(*"/workflow add feature")
        await pilot.press("enter")
        await pilot.pause(0.1)

        assert called == []
        notes = [str(child.content) for child in app.query_one("#log").children]
        assert any("Tab" in note and "workflow" in note for note in notes)


async def test_workflow_reports_failure_in_chat(monkeypatch: pytest.MonkeyPatch) -> None:
    brain = OpencodeBrain(model="qwen3.5:4b", opencode_factory=lambda: None)
    app = DaneelApp(Conversation(brain))

    async def failed(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("provider down")

    monkeypatch.setattr(tui_module, "run_dev_workflow", failed)

    async with app.run_test() as pilot:
        await pilot.press(*"/workflow add feature")
        await pilot.press("enter")
        await pilot.pause(0.1)

        messages = [str(child.content) for child in app.query_one("#log").children]
        assert any("provider down" in item for item in messages)
        assert app.query_one("#prompt", PromptInput).disabled is False


async def test_workflow_auto_toggle_routes_messages_and_shows_in_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    brain = OpencodeBrain(model="qwen3.5:4b", opencode_factory=lambda: None)
    app = DaneelApp(Conversation(brain))
    notices = capture_notifications(monkeypatch, app)
    runs: list[str] = []

    async def fake_workflow(task: str, client: Any, **kwargs: Any) -> Any:
        runs.append(task)
        result = sample_result()
        for stage, payload in (
            ("planning", result.plan),
            ("coding", (result.diff, 1)),
            ("reviewing", result.review),
        ):
            step = 0 if stage == "planning" else 1
            await kwargs["on_stage"](stage, step)
            await kwargs["on_delta"](stage, f"{stage} progress")
            await kwargs["on_result"](stage, payload)
        return result

    monkeypatch.setattr(tui_module, "run_dev_workflow", fake_workflow)

    async with app.run_test() as pilot:
        assert "Workflow" not in str(app.query_one("#mode-status").content)
        await pilot.press("ctrl+p")
        await pilot.pause()
        assert app.workflow_auto is True
        assert "Workflow" in str(app.query_one("#mode-status").content)
        assert any("Workflow auto enabled" in text for text in notices)

        await pilot.press(*"создай файл")
        await pilot.press("enter")
        await pilot.pause(0.1)
        assert runs == ["создай файл"]

        await pilot.press(*"/workflow off")
        await pilot.press("enter")
        await pilot.pause()
        assert app.workflow_auto is False
        assert any("Workflow auto disabled" in text for text in notices)
        assert "Workflow" not in str(app.query_one("#mode-status").content)

        await pilot.press(*"/workflow auto")
        await pilot.press("enter")
        await pilot.pause()
        assert app.workflow_auto is True


async def test_workflow_auto_paused_in_plan_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = mock_http()
    app = DaneelApp(
        Conversation(OllamaClient(client=http)), mode="plan", workflow_auto=True
    )
    notices = capture_notifications(monkeypatch, app)
    runs: list[str] = []

    async def fake_workflow(task: str, *args: Any, **kwargs: Any) -> Any:
        runs.append(task)
        return sample_result()

    monkeypatch.setattr(tui_module, "run_dev_workflow", fake_workflow)

    async with app.run_test() as pilot:
        await pilot.press(*"привет")
        await pilot.press("enter")
        await pilot.pause(0.2)
        assert runs == []
        assert any("paused in Plan mode" in text for text in notices)

    await http.aclose()


async def test_review_command_palette_and_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http = mock_http()
    legacy_app = DaneelApp(Conversation(OllamaClient(client=http)))
    legacy_notices = capture_notifications(monkeypatch, legacy_app)

    async with legacy_app.run_test() as pilot:
        await pilot.press(*"/review ")
        await pilot.press("enter")
        await pilot.pause()
        assert any("requires --brain opencode" in text for text in legacy_notices)
    await http.aclose()

    brain = OpencodeBrain(model="qwen3.5:4b", opencode_factory=lambda: None)
    app = DaneelApp(Conversation(brain))
    notices = capture_notifications(monkeypatch, app)

    async with app.run_test() as pilot:
        await pilot.press(*"/review")
        await pilot.press("enter")
        await pilot.pause()
        values = [entry.value for entry in app._choices]
        assert "uncommitted" in values and "staged" in values

        await pilot.press("escape")
        await pilot.press("ctrl+u")
        await pilot.press(*"/review base")
        await pilot.press("enter")
        await pilot.pause()
        assert any("Usage: /review base" in text for text in notices)

        await pilot.press("ctrl+u")
        await pilot.press(*"/review nonsense")
        await pilot.press("enter")
        await pilot.pause()
        assert any("Usage: /review [" in text for text in notices)


async def test_review_renders_panel_and_saves_history(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    brain = OpencodeBrain(model="qwen3.5:4b", opencode_factory=lambda: None)
    store = SessionStore(tmp_path / "review.sqlite3")
    app = DaneelApp(Conversation(brain), store=store, workspace=tmp_path)
    notices = capture_notifications(monkeypatch, app)
    seen: list[str] = []

    async def fake_review(argument: str, client: Any) -> ReviewResult:
        seen.append(argument)
        return ReviewResult(
            scope=ReviewScope(
                kind="uncommitted",
                diff="+fixed",
                source="uncommitted",
                duration=12.0,
                cost=0.0123,
            ),
            verdict=ReviewVerdict(
                approved=False,
                summary="Needs fix",
                issues=[
                    ReviewIssue(
                        severity="critical",
                        file="a.py",
                        line=3,
                        description="Bug",
                        suggestion="Fix it",
                    )
                ],
            ),
        )

    monkeypatch.setattr(tui_module, "run_code_review", fake_review)

    async with app.run_test() as pilot:
        await pilot.press(*"/review ")
        await pilot.press("enter")
        await pilot.pause(0.2)

        assert seen == [""]
        panels = list(app.query(".review-panel"))
        assert len(panels) == 1
        text = str(panels[0].content)
        assert "Needs fix" in text
        assert "critical: 1" in text
        assert "a.py:3" in text
        assert "Fix it" in text
        assert "0.0123" in text
        assert any("Review finished" in notice for notice in notices)

        sessions = store.list_sessions()
        assert len(sessions) == 1
        messages = store.load_messages(sessions[0].id)
        assert [m.role for m in messages] == ["user", "assistant"]
        assert "Needs fix" in messages[1].content

    store.close()


async def test_review_empty_diff_and_api_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    brain = OpencodeBrain(model="qwen3.5:4b", opencode_factory=lambda: None)
    app = DaneelApp(Conversation(brain))
    notices = capture_notifications(monkeypatch, app)
    calls: list[str] = []

    async def empty_review(argument: str, client: Any) -> ReviewResult:
        calls.append(argument)
        return ReviewResult(
            scope=ReviewScope(kind="staged", diff="", source="staged")
        )

    monkeypatch.setattr(tui_module, "run_code_review", empty_review)

    async with app.run_test() as pilot:
        await pilot.press(*"/review staged")
        await pilot.press("enter")
        await pilot.pause(0.1)
        assert calls == ["staged"]
        assert list(app.query(".review-panel")) == []
        assert any("Diff is empty" in text for text in notices)

        async def failed_review(argument: str, client: Any) -> ReviewResult:
            raise ReviewError("review_gitlab_no_token")

        monkeypatch.setattr(tui_module, "run_code_review", failed_review)
        await pilot.press(*"/review https://gitlab.com/g/p/-/merge_requests/42")
        await pilot.press("enter")
        await pilot.pause(0.1)
        assert any("GITLAB_TOKEN" in text for text in notices)


async def test_profile_palette_and_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    brain = OpencodeBrain(model="qwen3.5:4b", opencode_factory=lambda: None)
    app = DaneelApp(Conversation(brain))
    notices = capture_notifications(monkeypatch, app)

    async with app.run_test() as pilot:
        await pilot.press(*"/profile")
        await pilot.press("enter")
        await pilot.pause()
        values = [entry.value for entry in app._choices]
        assert "general" in values and "python-backend" in values and "corp" in values

        await pilot.press("escape")
        await pilot.press("ctrl+u")
        await pilot.press(*"/profile python-backend")
        await pilot.press("enter")
        await pilot.pause()
        assert app.profile == "python-backend"
        assert brain.agent == "python-backend"
        assert any("Profile: python-backend" in text for text in notices)

        await pilot.press("ctrl+u")
        await pilot.press(*"/profile unknown-role")
        await pilot.press("enter")
        await pilot.pause()
        assert any("Unknown profile" in text for text in notices)
        assert app.profile == "python-backend"


async def test_plugins_reload_registers_tools(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from opencode import MCPToolBridge

    from daneel.agents.home import create_home_tools
    from daneel.mcp_tools import register_tool

    bridge = MCPToolBridge("daneel")
    for tool in create_home_tools(SessionStore(":memory:")):
        register_tool(bridge, tool)
    manager = PluginManager(tmp_path / "plugins")
    manager.ensure_dir()
    (manager.directory / "hello.py").write_text(
        "from daneel.plugins import daneel_tool\n\n"
        "@daneel_tool\ndef hello_plugin() -> str:\n"
        "    return 'hi'\n",
        encoding="utf-8",
    )
    brain = OpencodeBrain(
        model="qwen3.5:4b", mcp_bridge=bridge, opencode_factory=lambda: None
    )
    app = DaneelApp(Conversation(brain), plugin_manager=manager)
    notices = capture_notifications(monkeypatch, app)

    async with app.run_test() as pilot:
        await pilot.press(*"/plugins reload")
        await pilot.press("enter")
        await pilot.pause()
        assert "hello_plugin" in manager.collect_tools()
        assert any("Plugins reloaded: 1 tools" in text for text in notices)

        (manager.directory / "hello.py").write_text(
            "from daneel.plugins import daneel_tool\n\n"
            "@daneel_tool\ndef hello_v2() -> str:\n"
            "    return 'hi2'\n",
            encoding="utf-8",
        )
        await pilot.press("ctrl+u")
        await pilot.press(*"/plugins reload")
        await pilot.press("enter")
        await pilot.pause()
        assert "hello_v2" in manager.collect_tools()
        assert "hello_plugin" not in manager.collect_tools()


async def test_memory_command_list_search_and_forget(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from daneel.memory import MemoryStore

    memory = MemoryStore(tmp_path / "home")
    memory.save("Prefer local-first tools", tags=["preference"])
    memory.save("OpenCode is the default runtime", tags=["architecture"])
    brain = OpencodeBrain(model="qwen3.5:4b", opencode_factory=lambda: None)
    app = DaneelApp(Conversation(brain), memory=memory)
    notices = capture_notifications(monkeypatch, app)

    async with app.run_test() as pilot:
        await pilot.press(*"/memory list")
        await pilot.press("enter")
        await pilot.pause()
        panels = list(app.query(".memory-panel"))
        assert len(panels) == 1
        assert "Prefer local-first tools" in str(panels[0].content)

        await pilot.press("ctrl+u")
        await pilot.press(*"/memory search OpenCode")
        await pilot.press("enter")
        await pilot.pause()
        panels = list(app.query(".memory-panel"))
        assert len(panels) == 2
        assert "OpenCode is the default runtime" in str(panels[1].content)

        await pilot.press("ctrl+u")
        await pilot.press(*"/memory forget 1")
        await pilot.press("enter")
        await pilot.pause()
        assert any("Forgot 1" in text or "Удалено записей: 1" in text for text in notices)
        assert len(memory.list()) == 1

    memory.close()
