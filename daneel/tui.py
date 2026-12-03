"""Terminal interface for Daneel.AI, built with Textual."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import cast

from rich.markup import escape
from rich.style import Style as RichStyle
from rich.text import Text
from textual import events, on
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.events import MouseDown, MouseScrollDown, MouseScrollUp
from textual.message import Message
from textual.notifications import SeverityLevel
from textual.screen import ModalScreen
from textual.timer import Timer
from textual.widgets import Button, Header, OptionList, Static, TextArea
from textual.widgets._option_list import Option

from .clipboard import read_text
from .commands import COMMANDS, Command, MenuEntry, command_named, matching_commands
from .config import ModelMode, PreferencesStore
from .confirmation import install_confirmation, render_arguments
from .core import (
    Conversation,
    Message as ChatMessage,
    OllamaError,
    TextChunk,
    ToolCalls,
    ToolResultEvent,
)
from .router import ModelRouter
from .i18n import (
    ReplyLanguage,
    UILanguage,
    build_system_prompt,
    format_duration,
    resolve_router_argument,
    resolve_think_argument,
    t,
)
from .storage import SessionStore
from .theme import available_themes, register_themes
from .tools import Arguments
from .wttr import fetch_art

RIGHT_BUTTON = 3
SPINNER_FRAMES = ("◌", "◍", "◉", "●", "◉", "◍")


def assistant_text(value: str) -> Text:
    """Render common markdown emphasis from model output as rich text."""
    escaped = value.replace("[", "\\[")
    escaped = re.sub(r"\*\*(.+?)\*\*", r"[bold]\1[/]", escaped)
    escaped = re.sub(r"`([^`\n]+)`", r"[cyan]\1[/]", escaped)
    return Text.from_markup(escaped)


def safe_export_name(title: str, session_id: int) -> str:
    """Build a safe Markdown filename from a session title."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", title).strip(" .")
    cleaned = re.sub(r"-+", "-", cleaned)[:60].strip(" .-")
    if not cleaned or cleaned.upper() in {
        "CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }:
        cleaned = f"session-{session_id}"
    return f"{cleaned}.md"


def unique_path(directory: Path, name: str) -> Path:
    """Return a path that does not exist yet, adding a numeric suffix."""
    candidate = directory / name
    if not candidate.exists():
        return candidate
    stem, suffix = Path(name).stem, Path(name).suffix
    index = 2
    while True:
        candidate = directory / f"{stem}-{index}{suffix}"
        if not candidate.exists():
            return candidate
        index += 1


DELETE_ICON = "✕"


class PromptInput(TextArea):
    """Multiline chat input that grows with its content."""

    MIN_HEIGHT = 3
    MAX_HEIGHT = 12

    class Submitted(Message):
        """Sent when Enter is pressed without Shift."""

        def __init__(self, prompt: PromptInput, text: str) -> None:
            self.prompt = prompt
            self.text = text
            super().__init__()

        @property
        def control(self) -> PromptInput:
            """Widget that sent the message."""
            return self.prompt

    def on_mount(self) -> None:
        """Set the initial height."""
        self._resize()

    @on(TextArea.Changed)
    def handle_changed(self) -> None:
        """Grow or shrink with the content."""
        self._resize()

    def _resize(self) -> None:
        lines = max(1, self.text.count("\n") + 1)
        self.styles.height = min(self.MAX_HEIGHT, max(self.MIN_HEIGHT, lines + 2))

    @on(events.Key)
    async def handle_keys(self, event: events.Key) -> None:
        """Navigate the menu, or submit the input when no menu is active."""
        app = self.app
        if event.key in ("up", "down") and getattr(app, "has_suggestions", False):
            event.stop()
            event.prevent_default()
            app.move_suggestion(1 if event.key == "down" else -1)
            return
        if event.key == "escape" and getattr(app, "has_suggestions", False):
            event.stop()
            event.prevent_default()
            app.hide_suggestions()
            return
        if event.key == "delete":
            delete = getattr(app, "delete_highlighted_session", None)
            if callable(delete):
                event.stop()
                event.prevent_default()
                await delete()
                return
        if event.key != "enter":
            return
        event.stop()
        event.prevent_default()
        activate = getattr(app, "activate_suggestion", None)
        if callable(activate) and await activate():
            return
        self.post_message(self.Submitted(self, self.text))

    @on(MouseDown)
    async def handle_right_click(self, event: MouseDown) -> None:
        """Paste clipboard text at the cursor instead of copying a selection."""
        if event.button != RIGHT_BUTTON:
            return
        event.stop()
        text = read_text(self.app.clipboard)
        if text:
            self.insert(text)
            self.focus()


class ConfirmScreen(ModalScreen[bool]):
    """Modal dialog asking for a yes/no decision."""

    CSS = """
    ConfirmScreen {
        align: center middle;
    }
    #confirm-dialog {
        width: 70%;
        max-width: 80;
        height: auto;
        padding: 1 2;
        border: round $warning;
        background: $surface;
    }
    #confirm-actions {
        height: auto;
        align: center middle;
    }
    Button {
        margin: 1;
    }
    """

    def __init__(
        self,
        question: str,
        language: UILanguage,
        title_key: str = "confirm_title",
    ) -> None:
        super().__init__()
        self.question = question
        self.language = language
        self.title_key = title_key

    def compose(self) -> ComposeResult:
        """Build the question and the two decision buttons."""
        with Vertical(id="confirm-dialog"):
            yield Static(
                f"[bold]{t(self.language, self.title_key)}[/]",
                id="confirm-title",
            )
            yield Static(self.question, id="confirm-question")
            with Horizontal(id="confirm-actions"):
                yield Button(
                    t(self.language, "confirm_allow"),
                    id="allow",
                    variant="success",
                )
                yield Button(
                    t(self.language, "confirm_deny"),
                    id="deny",
                    variant="error",
                )

    def on_mount(self) -> None:
        """Localize bindings and focus Allow so that Enter approves."""
        deny = t(self.language, "confirm_deny")
        self._bindings.bind("escape", "deny", deny)
        self._bindings.bind("n", "deny", deny)
        self.refresh_bindings()
        self.query_one("#allow", Button).focus()

    @on(Button.Pressed, "#allow")
    def allow(self) -> None:
        """Approve the tool call."""
        self.dismiss(True)

    @on(Button.Pressed, "#deny")
    def deny(self) -> None:
        """Reject the tool call."""
        self.dismiss(False)

    def action_deny(self) -> None:
        """Reject from the keyboard."""
        self.deny()


class DaneelApp(App[None]):
    """Full-screen terminal chat with localized strings and local commands."""

    TITLE = "Daneel.AI"
    NOTIFICATION_TIMEOUT = 2.0
    CSS = """
    Screen {
        background: $surface;
    }
    #log {
        height: 1fr;
        padding: 1 2;
    }
    .message {
        margin: 0 0 1 0;
        width: 100%;
        min-height: 3;
        content-align: left middle;
    }
    .user {
        background: $footer-background;
        border: none;
        border-left: heavy $primary;
        padding: 1 1;
        color: $text;
    }
    .assistant {
        background: $panel-darken-1;
        border: none;
        padding: 1 1 1 2;
        color: $text;
    }
    .error {
        color: $error;
    }
    .note {
        color: $warning;
    }
    #composer {
        dock: bottom;
        height: auto;
    }
    #prompt {
        margin: 0 2;
        padding: 1 1;
        background: $footer-background;
        border: none;
        border-left: heavy $primary;
        content-align: left middle;
    }
    #prompt:focus {
        border: none;
        border-left: heavy $primary;
        background-tint: transparent;
    }
    #suggestions {
        display: none;
        height: auto;
        max-height: 8;
        margin: 0 2;
        background: $panel;
        border: none;
        border-left: vkey $menu-edge;
        border-right: vkey $menu-edge;
    }
    .thinking-summary {
        height: 1;
        margin: 0 0 1 2;
        color: $warning;
    }
    .file-view {
        width: 100%;
        height: auto;
        margin: 0 0 1 2;
        padding: 0 1;
        border: round $primary;
    }
    .file-view-title {
        height: 1;
        color: $primary;
        text-style: bold;
    }
    .file-view-body {
        height: auto;
    }
    .weather-view {
        width: 100%;
        height: auto;
        margin: 0 0 1 2;
        padding: 0 1;
        border: round $success;
    }
    .weather-view-title {
        height: 1;
        color: $success;
        text-style: bold;
    }
    .weather-view-body {
        height: auto;
    }
    #workspace {
        height: 1;
        margin: 0 2 1 2;
        color: $text-muted;
    }
    #textual-toastrack {
        dock: top;
        align: right top;
        margin-top: 1;
        margin-bottom: 0;
    }
    """

    def __init__(
        self,
        conversation: Conversation,
        ui_language: UILanguage = "en",
        reply_language: ReplyLanguage = "auto",
        theme_name: str = "daneel",
        store: SessionStore | None = None,
        preferences: PreferencesStore | None = None,
        workspace: Path | None = None,
        model_mode: ModelMode | None = None,
    ) -> None:
        super().__init__()
        self.conversation = conversation
        self.lang = ui_language
        self.reply_language = reply_language
        self.theme_name = theme_name
        self.store = store or SessionStore(":memory:")
        self.preferences = preferences
        self.workspace = workspace or Path.cwd()
        self.model_mode = model_mode or ModelMode(
            model=self.conversation.client.model
        )
        self.conversation.auto_route = self.model_mode.auto_route
        self.conversation.manual_model = self.conversation.client.model
        self.router = ModelRouter()
        self._model_choices: list[MenuEntry] | None = None
        self.current_session_id: int | None = None
        self._busy = False
        self._welcome: Static | None = None
        self._workspace: Static | None = None
        self._transcript: list[str] = []
        self._last_answer: str | None = None
        self._suggestions: list[Command] = []
        self._choices: list[MenuEntry] = []
        self._search_choices: list[MenuEntry] = []
        self._active_command: Command | None = None
        self._info_menu: bool = False
        self._thinking_started: float | None = None
        self._thinking_timer: Timer | None = None
        self._thinking_widget: Static | None = None
        self._thinking_frame = 0
        self._follow_output = True

    @property
    def think(self) -> bool:
        """Current reasoning mode."""
        return self.model_mode.think

    @property
    def auto_route(self) -> bool:
        """Current automatic routing mode."""
        return self.model_mode.auto_route

    def compose(self) -> ComposeResult:
        """Build the initial widget tree."""
        yield Header()
        with VerticalScroll(id="log"):
            self._welcome = Static(t(self.lang, "welcome"), classes="message")
            yield self._welcome
        with Vertical(id="composer"):
            yield OptionList(id="suggestions")
            yield PromptInput(
                placeholder=t(self.lang, "prompt_placeholder"), id="prompt"
            )
            self._workspace = Static("", id="workspace")
            yield self._workspace

    def get_theme_variable_defaults(self) -> dict[str, str]:
        """Provide a soft edge color for themes without a custom one."""
        color = "#3C5368" if self.current_theme.dark else "#B6C7D6"
        return {"menu-edge": color}

    def on_mount(self) -> None:
        """Register themes, apply the selected language, and focus the input."""
        register_themes(self)
        self.theme = self.theme_name
        self._apply_language()
        install_confirmation(self.conversation, self.confirm_tool_call)
        self.query_one("#prompt", PromptInput).focus()

    def on_unmount(self) -> None:
        """Close the session database when the app exits."""
        self.store.close()

    async def confirm_tool_call(self, name: str, arguments: Arguments) -> bool:
        """Ask the user in a modal whether the tool call may run."""
        rendered = render_arguments(arguments, self.lang)
        question = t(
            self.lang, "confirm_tool_question", name=name, arguments=rendered
        )

        async def ask() -> bool:
            return await self.push_screen_wait(
                ConfirmScreen(question, self.lang)
            )

        allowed = await self.run_worker(ask()).wait()
        if not allowed:
            self._toast(t(self.lang, "tool_denied", name=name), severity="warning")
        return allowed

    @on(MouseScrollUp, "#log")
    @on(MouseScrollDown, "#log")
    def user_scrolled_log(self) -> None:
        """Stop following the stream once the user scrolls the chat manually."""
        self._follow_output = False

    async def jump_to_latest(self) -> None:
        """Resume following the stream and scroll to the last message."""
        self._follow_output = True
        self.query_one("#log", VerticalScroll).scroll_end(animate=False)

    def _render_status(self) -> None:
        """Show the working directory and active model at the bottom."""
        if self._workspace is not None:
            self._workspace.update(
                t(
                    self.lang,
                    "workspace",
                    path=self.workspace,
                    model=self.conversation.client.model,
                    route=t(
                        self.lang,
                        "router_auto" if self.model_mode.auto_route else "router_manual",
                    ),
                    agent=self.conversation.active_agent.name,
                )
            )

    def _apply_language(self) -> None:
        """Update language-dependent widgets and key bindings."""
        if self._welcome is not None:
            self._welcome.update(t(self.lang, "welcome"))
        self._render_status()
        self.query_one("#prompt", PromptInput).placeholder = t(
            self.lang, "prompt_placeholder"
        )
        self._update_suggestions(
            self.query_one("#prompt", PromptInput).text
        )
        self.sub_title = ""

        clear = t(self.lang, "clear_binding")
        toggle = t(self.lang, "toggle_binding")
        quit_text = t(self.lang, "quit_binding")
        # Cyrillic aliases match the same physical keys under the Russian layout.
        self._bindings.bind("ctrl+l", "clear", clear)
        self._bindings.bind("ctrl+\u0434", "clear", clear)
        self._bindings.bind("ctrl+t", "toggle_language", toggle)
        self._bindings.bind("ctrl+\u0435", "toggle_language", toggle)
        self._bindings.bind("ctrl+c", "quit", quit_text, priority=True)
        self._bindings.bind("ctrl+\u0441", "quit", quit_text, priority=True)
        self.refresh_bindings()

    @on(MouseDown)
    async def handle_right_click(self, event: MouseDown) -> None:
        """Copy the current selection when the right mouse button is pressed.

        The selection has to be read on MouseDown: Textual clears it on the
        MouseUp that precedes the Click event for an in-place click.
        """
        if event.button != RIGHT_BUTTON:
            return
        selected = self.screen.get_selected_text()
        if selected:
            self.copy_to_clipboard(selected)
            self._toast(t(self.lang, "copied"))
        else:
            self._toast(t(self.lang, "nothing_selected"), severity="warning")

    def _remember(self, **changes: object) -> None:
        """Persist a preference changed from the interface."""
        if self.preferences is not None:
            self.preferences.update(**changes)

    def _toast(self, text: str, severity: SeverityLevel = "information") -> None:
        """Show a short-lived notification instead of a chat log line."""
        self.notify(
            text,
            title=t(self.lang, "notification_title"),
            severity=severity,
        )

    async def _render_history(self, messages: list[ChatMessage]) -> None:
        """Rebuild the visible chat log from stored messages."""
        self.conversation.messages = list(messages)
        self._transcript = []
        self._last_answer = None

        log = self.query_one("#log", VerticalScroll)
        for child in list(log.children):
            await child.remove()
        self._welcome = Static(t(self.lang, "welcome"), classes="message")
        await log.mount(self._welcome)

        for message in messages:
            if message.role == "user":
                await log.mount(
                    Static(escape(message.content), classes="message user")
                )
                self._transcript.append(message.content)
            elif message.role == "assistant" and message.content:
                await log.mount(
                    Static(assistant_text(message.content), classes="message assistant")
                )
                self._transcript.append(message.content)
                self._last_answer = message.content
        log.scroll_end(animate=False)

    @property
    def has_suggestions(self) -> bool:
        """Whether the command or argument menu is currently active."""
        return bool(self._suggestions or self._choices or self._info_menu)

    def _suggestion_list(self) -> OptionList:
        return self.query_one("#suggestions", OptionList)

    @staticmethod
    def _two_columns(left: str, right: str, width: int) -> Text:
        """Render a bright label and a dim description as aligned columns."""
        return Text.assemble(
            (left, "bold"),
            " " * (width - len(left) + 2),
            (right, "dim"),
        )

    def _render_menu(self, rows: list[tuple[str, str, str, str | None]]) -> None:
        """Display aligned rows with an optional delete icon on the right."""
        width = max((len(label) for _, label, _, _ in rows), default=0)
        option_list = self._suggestion_list()
        content_width = max(
            option_list.size.width - 2,
            width + max((len(description) + 4 for _, _, description, _ in rows), default=0),
        )
        options: list[Option] = []
        for option_id, label, description, delete_id in rows:
            prompt = self._two_columns(label, description, width)
            if delete_id is not None:
                prompt.append(" " * max(1, content_width - len(prompt.plain) - 1))
                prompt.append(
                    DELETE_ICON,
                    RichStyle(
                        color=self.current_theme.error, meta={"delete": delete_id}
                    ),
                )
            options.append(Option(prompt, id=option_id))
        option_list.set_options(options)
        option_list.highlighted = 0 if rows else None
        option_list.styles.display = "block"

    def _command_rows(self) -> list[tuple[str, str, str, str | None]]:
        """Build the two-column command list shown when `/` is typed."""
        width = max(len(f"/{command.name}") for command in COMMANDS)
        return [
            (
                f"cmd-{command.name}",
                f"/{command.name}",
                t(self.lang, command.description_key),
                None,
            )
            for command in COMMANDS
        ]

    async def _load_model_choices(self) -> list[MenuEntry]:
        """Fetch installed model names from Ollama."""
        names = await self.conversation.client.list_models()
        if not names:
            self._toast(t(self.lang, "models_unavailable"), severity="warning")
            return []
        self._model_choices = [MenuEntry(name, name) for name in names]
        return self._model_choices

    def show_info_menu(self, rows: list[tuple[str, str]]) -> None:
        """Show a read-only informational menu."""
        self._hide_suggestions()
        self._info_menu = True
        self._render_menu(
            [
                (f"info-{index}", label, description, None)
                for index, (label, description) in enumerate(rows)
            ]
        )

    @staticmethod
    def _snippet(content: str, length: int = 80) -> str:
        """Return a single-line preview of a stored message."""
        text = " ".join(content.split())
        return text if len(text) <= length else f"{text[: length - 1]}…"

    async def _show_search_results(self, query: str) -> None:
        """Show a palette of matching messages; Enter loads that session."""
        command = command_named("find")
        if command is None:
            return
        if not query or query.startswith("<"):
            self._toast(t(self.lang, "usage_find"), severity="warning")
            return
        hits = self.store.search_messages(query, limit=50)
        if not hits:
            self._toast(t(self.lang, "search_empty", query=query), severity="warning")
            return
        self._search_choices = [
            MenuEntry(
                str(hit.session_id),
                f"{hit.session_title} · {hit.seq}: {self._snippet(hit.content)}",
            )
            for hit in hits
        ]
        self._suggestions = []
        self._active_command = command
        self._choices = self._search_choices
        self._render_menu(
            [
                (f"find-{index}", entry.value, entry.label, None)
                for index, entry in enumerate(self._search_choices)
            ]
        )
        self.query_one("#prompt", PromptInput).clear()

    def _export_session(self, argument: str) -> None:
        """Write the chosen session to a Markdown file in the workspace."""
        if argument:
            try:
                session_id = int(argument.split()[0])
            except ValueError:
                self._toast(t(self.lang, "usage_export"), severity="warning")
                return
        else:
            if self.current_session_id is None:
                self._toast(t(self.lang, "usage_export"), severity="warning")
                return
            session_id = self.current_session_id
        session = self.store.get_session(session_id)
        if session is None:
            self._toast(t(self.lang, "session_not_found", id=session_id), severity="warning")
            return
        content = self.store.export_session(session_id)
        if content is None:
            self._toast(t(self.lang, "session_not_found", id=session_id), severity="warning")
            return
        path = unique_path(self.workspace, safe_export_name(session.title, session_id))
        try:
            path.write_text(content, encoding="utf-8")
        except OSError as exc:
            self._toast(
                t(self.lang, "export_failed", path=str(path), detail=str(exc)),
                severity="error",
            )
            return
        self._toast(t(self.lang, "export_written", id=session_id, path=str(path)))

    def _show_tools_menu(self) -> None:
        """List registered tools and whether they need confirmation."""
        rows = []
        for tool in self.conversation.tools.all():
            mode = t(
                self.lang,
                "status_confirmed" if tool.requires_confirmation else "status_immediate",
            )
            rows.append((tool.name, f"{tool.description} ({mode})"))
        self.show_info_menu(rows)

    def _show_status_menu(self) -> None:
        """Show the current language, model, routing, and workspace."""
        router = t(
            self.lang,
            "router_auto" if self.model_mode.auto_route else "router_manual",
        )
        think = t(self.lang, "think_on" if self.model_mode.think else "think_off")
        rows = [
            (t(self.lang, "status_model"), self.conversation.client.model),
            (t(self.lang, "status_router"), router),
            (t(self.lang, "status_think"), think),
            (t(self.lang, "status_language"), self.lang.upper()),
            (t(self.lang, "status_reply"), self.reply_language.upper()),
            (t(self.lang, "status_theme"), self.theme_name),
            (t(self.lang, "status_workspace"), str(self.workspace)),
            (t(self.lang, "status_tools"), str(len(self.conversation.tools.all()))),
        ]
        self.show_info_menu(rows)

    async def show_menu(self, name: str) -> None:
        """Open a command's argument list."""
        command = command_named(name)
        if command is None:
            return
        prompt = self.query_one("#prompt", PromptInput)
        if command.choices == "sessions" and not self.store.list_sessions(limit=20):
            prompt.clear()
            self._toast(t(self.lang, "sessions_empty"), severity="warning")
            return
        if command.choices == "models" and not await self._load_model_choices():
            prompt.clear()
            return
        self._suggestions = []
        self._active_command = command
        prompt.clear()
        prompt.insert(command.insert_text)
        prompt.cursor_location = (0, len(command.insert_text))
        self._update_suggestions(prompt.text)

    def _resolve_choices(self, command: Command) -> list[MenuEntry]:
        """Resolve fixed, theme, or session choices for an active command."""
        if command.choices == "themes":
            return [MenuEntry(name, name) for name in available_themes()]
        if command.choices == "sessions":
            return [
                MenuEntry(str(session.id), f"#{session.id} {session.title}")
                for session in self.store.list_sessions(limit=20)
            ]
        if command.choices == "models":
            return self._model_choices or []
        if command.choices == "search":
            return self._search_choices
        return [
            MenuEntry(choice.value, t(self.lang, choice.label_key))
            for choice in (command.choices or ())
        ]

    def _hide_suggestions(self) -> None:
        if not self.has_suggestions:
            return
        self._suggestions = []
        self._choices = []
        self._active_command = None
        self._info_menu = False
        option_list = self._suggestion_list()
        option_list.styles.display = "none"
        option_list.clear_options()

    def hide_suggestions(self) -> None:
        """Public wrapper used by the input widget."""
        self._hide_suggestions()

    def _update_suggestions(self, text: str) -> None:
        """Show command names or filter the choices of the active command."""
        if self._info_menu:
            return
        if self._active_command is not None:
            query = text.partition(" ")[2].lower()
            matches = [
                entry
                for entry in self._resolve_choices(self._active_command)
                if query in f"{entry.value} {entry.label}".lower()
            ]
            self._choices = matches
            option_list = self._suggestion_list()
            if matches:
                delete_ids = self._active_command.choices == "sessions"
                self._render_menu(
                    [
                        (
                            f"choice-{index}",
                            entry.value,
                            entry.label,
                            entry.value if delete_ids else None,
                        )
                        for index, entry in enumerate(matches)
                    ]
                )
            else:
                option_list.styles.display = "none"
                option_list.clear_options()
            return
        if not text.startswith("/") or " " in text:
            self._hide_suggestions()
            return
        matches = matching_commands(text)
        if not matches:
            self._hide_suggestions()
            return
        self._suggestions = matches
        self._render_menu(
            [
                (
                    f"cmd-{command.name}",
                    f"/{command.name}",
                    t(self.lang, command.description_key),
                    None,
                )
                for command in matches
            ]
        )

    def move_suggestion(self, delta: int) -> None:
        """Move the highlighted row, wrapping around."""
        if self._info_menu:
            count = self._suggestion_list().option_count
        elif self._active_command:
            count = len(self._choices)
        else:
            count = len(self._suggestions)
        if not count:
            return
        option_list = self._suggestion_list()
        current = option_list.highlighted or 0
        option_list.highlighted = (current + delta) % count

    async def activate_suggestion(self) -> bool:
        """Apply the highlighted choice, or open the highlighted command."""
        if self._info_menu:
            self._hide_suggestions()
            return True
        if self._active_command is not None:
            return await self.apply_choice()
        if not self._suggestions:
            return False
        option_list = self._suggestion_list()
        command = self._suggestions[option_list.highlighted or 0]
        prompt = self.query_one("#prompt", PromptInput)
        if command.choices is None:
            self._hide_suggestions()
            prompt.clear()
            await self.handle_command(f"/{command.name}")
            return True
        self._suggestions = []
        self._active_command = command
        prompt.clear()
        prompt.insert(command.insert_text)
        prompt.cursor_location = (0, len(command.insert_text))
        if command.choices == "models" and not self._model_choices:
            await self._load_model_choices()
        self._update_suggestions(prompt.text)
        return True

    async def apply_choice(self) -> bool:
        """Apply the highlighted argument immediately and close the menu."""
        if self._active_command is None or not self._choices:
            return False
        option_list = self._suggestion_list()
        entry = self._choices[option_list.highlighted or 0]
        command = self._active_command
        self._hide_suggestions()
        self.query_one("#prompt", PromptInput).clear()
        if command.name in ("sessions", "find"):
            await self._load_session(int(entry.value))
        else:
            await self.handle_command(f"/{command.name} {entry.value}")
        return True

    @on(TextArea.Changed, "#prompt")
    def prompt_changed(self, event: TextArea.Changed) -> None:
        """Keep the popup in sync with the input."""
        self._update_suggestions(self.query_one("#prompt", PromptInput).text)

    @on(OptionList.OptionSelected, "#suggestions")
    async def suggestion_selected(self) -> None:
        """Activate a command or argument picked with the mouse."""
        await self.activate_suggestion()

    async def delete_highlighted_session(self) -> bool:
        """Delete the session highlighted in the palette, if any."""
        if (
            self._active_command is None
            or self._active_command.choices != "sessions"
            or not self._choices
        ):
            return False
        highlighted = self._suggestion_list().highlighted or 0
        await self._delete_session(int(self._choices[highlighted].value))
        return True

    @on(events.MouseDown, "#suggestions")
    def delete_session_icon(self, event: events.MouseDown) -> None:
        """Handle a click on the delete icon shown next to a session."""
        session_id = event.style.meta.get("delete")
        if session_id is None:
            return
        event.stop()
        self.run_worker(self._delete_session(int(session_id)))

    async def _load_session(self, session_id: int) -> bool:
        """Load a stored session into the conversation and chat log."""
        if self.store.get_session(session_id) is None:
            self._toast(
                t(self.lang, "session_not_found", id=session_id),
                severity="warning",
            )
            return False
        self.current_session_id = session_id
        await self._render_history(self.store.load_messages(session_id))
        self._toast(t(self.lang, "session_loaded", id=session_id))
        return True

    async def _delete_session(self, session_id: int) -> None:
        """Ask for confirmation, then remove a stored session."""
        session = self.store.get_session(session_id)
        if session is None:
            self._toast(
                t(self.lang, "session_not_found", id=session_id),
                severity="warning",
            )
            return
        question = t(
            self.lang,
            "confirm_delete_question",
            id=session.id,
            title=session.title,
        )

        async def ask() -> bool:
            return await self.push_screen_wait(
                ConfirmScreen(question, self.lang, "confirm_delete_title")
            )

        if not await self.run_worker(ask()).wait():
            return
        self.store.delete_session(session_id)
        if self.current_session_id == session_id:
            await self.action_clear()
        self._toast(t(self.lang, "session_deleted", id=session_id))
        prompt = self.query_one("#prompt", PromptInput)
        prompt.focus()
        if self._active_command is not None:
            self._update_suggestions(prompt.text)

    @on(PromptInput.Submitted, "#prompt")
    async def handle_submit(self, event: PromptInput.Submitted) -> None:
        """Handle either a local command or a message for the agent."""
        if self._busy:
            return
        text = event.text.strip()
        if not text:
            return
        event.prompt.clear()
        if text.startswith("/"):
            await self.handle_command(text)
            return
        await self.send(text)

    async def handle_command(self, text: str) -> None:
        """Process a local slash command without contacting Ollama."""
        parts = text[1:].split()
        name = parts[0].lower() if parts else ""
        argument = parts[1].lower() if len(parts) > 1 else ""
        raw_argument = " ".join(parts[1:])

        if name == "lang":
            if argument in {"en", "ru"}:
                self.lang = cast(UILanguage, argument)
                self._apply_language()
                self._remember(ui_language=argument)
                self._toast(
                    t(self.lang, "lang_changed", language=argument.upper())
                )
            else:
                self._toast(t(self.lang, "usage_lang"), severity="warning")
        elif name == "reply":
            if argument in {"auto", "en", "ru"}:
                self.reply_language = cast(ReplyLanguage, argument)
                self.conversation.client.system_prompt = build_system_prompt(argument)
                self._remember(reply_language=argument)
                self._toast(
                    t(self.lang, "reply_changed", language=argument.upper())
                )
            else:
                self._toast(t(self.lang, "usage_reply"), severity="warning")
        elif name == "theme":
            if not argument:
                self._toast(
                    t(self.lang, "theme_list", themes=", ".join(available_themes()))
                )
            elif argument in available_themes():
                self.theme_name = argument
                self.theme = argument
                self._remember(theme=argument)
                self._toast(t(self.lang, "theme_changed", theme=argument))
            else:
                self._toast(
                    t(self.lang, "theme_unknown", theme=argument),
                    severity="warning",
                )
        elif name == "model":
            if not argument:
                await self.show_menu("model")
            elif argument.startswith("<"):
                self._toast(t(self.lang, "usage_model"), severity="warning")
            else:
                self.conversation.client.model = argument
                self.conversation.manual_model = argument
                self.conversation.auto_route = False
                self.model_mode = self.model_mode.with_overrides(
                    model=argument, auto_route=False
                )
                self._remember(model=argument, auto_route=False)
                self._render_status()
                self._toast(t(self.lang, "model_changed", model=argument))
        elif name == "think":
            enabled = resolve_think_argument(argument, self.lang)
            if enabled is None:
                self._toast(t(self.lang, "usage_think"), severity="warning")
            else:
                self.model_mode = self.model_mode.with_overrides(think=enabled)
                self.conversation.client.think = enabled
                self._remember(think=enabled)
                mode_key = "think_on" if enabled else "think_off"
                self._toast(
                    t(self.lang, "think_changed", mode=t(self.lang, mode_key))
                )
        elif name == "router":
            enabled = resolve_router_argument(argument, self.lang)
            if enabled is None:
                self._toast(t(self.lang, "usage_router"), severity="warning")
            else:
                self.model_mode = self.model_mode.with_overrides(auto_route=enabled)
                self.conversation.auto_route = enabled
                self._remember(auto_route=enabled)
                mode_key = "router_auto" if enabled else "router_manual"
                self._toast(
                    t(self.lang, "router_changed", mode=t(self.lang, mode_key))
                )
        elif name == "tools":
            self._show_tools_menu()
        elif name == "status":
            self._show_status_menu()
        elif name == "sessions":
            await self.show_menu("sessions")
        elif name == "find":
            await self._show_search_results(raw_argument)
        elif name == "export":
            self._export_session(raw_argument)
        elif name == "latest":
            await self.jump_to_latest()
        elif name == "new":
            await self.action_clear()
            self.current_session_id = None
            self._toast(t(self.lang, "session_new"))
        elif name == "copy":
            if argument == "all":
                argument = ""
            if argument not in ("", "last"):
                self._toast(t(self.lang, "usage_copy"), severity="warning")
            elif not self._transcript:
                self._toast(t(self.lang, "nothing_to_copy"), severity="warning")
            elif argument == "last":
                if self._last_answer is None:
                    self._toast(t(self.lang, "nothing_to_copy"), severity="warning")
                else:
                    self.copy_to_clipboard(self._last_answer)
                    self._toast(t(self.lang, "copied"))
            else:
                self.copy_to_clipboard("\n".join(self._transcript))
                self._toast(t(self.lang, "copied"))
        elif name == "clear":
            await self.action_clear()
        else:
            self._toast(
                t(self.lang, "unknown_command", command=name), severity="warning"
            )

    def _start_thinking(self, widget: Static) -> None:
        """Animate a live counter in the status line under the answer."""
        self._thinking_started = time.monotonic()
        self._thinking_widget = widget
        self._thinking_frame = 0
        self._render_thinking(0)
        self._thinking_timer = self.set_interval(0.1, self._update_thinking)

    def _render_thinking(self, elapsed: int) -> None:
        if self._thinking_widget is None:
            return
        spinner = SPINNER_FRAMES[self._thinking_frame]
        self._thinking_widget.update(
            t(
                self.lang,
                "thinking_elapsed",
                spinner=spinner,
                model=self.conversation.client.model,
                duration=format_duration(elapsed),
            )
        )

    def _update_thinking(self) -> None:
        if self._thinking_started is None:
            return
        elapsed = int((time.monotonic() - self._thinking_started) * 1000)
        self._thinking_frame = (self._thinking_frame + 1) % len(SPINNER_FRAMES)
        self._render_thinking(elapsed)

    def _stop_thinking(self) -> int:
        """Stop the animation and return the total elapsed milliseconds."""
        elapsed = 0
        if self._thinking_started is not None:
            elapsed = int((time.monotonic() - self._thinking_started) * 1000)
        if self._thinking_timer is not None:
            self._thinking_timer.stop()
            self._thinking_timer = None
        self._thinking_started = None
        self._thinking_widget = None
        return elapsed

    async def _render_weather_view(
        self, log: VerticalScroll, location: str, art: str
    ) -> None:
        """Show wttr.in ASCII art in a bordered panel."""
        container = Vertical(classes="weather-view")
        await log.mount(container)
        await container.mount(
            Static(
                t(self.lang, "weather_view_title", location=location),
                classes="weather-view-title",
            )
        )
        await container.mount(Static(art, classes="weather-view-body"))

    async def _render_file_view(
        self, log: VerticalScroll, tool_name: str, result: str, path: str
    ) -> None:
        """Show tool output as a bordered file or directory table."""
        key = "dir_view_title" if tool_name == "list_directory" else "file_view_title"
        body = Text()
        if tool_name == "list_directory":
            rows: list[tuple[str, str, str]] = []
            for line in result.splitlines():
                parts = line.split()
                if len(parts) >= 3 and parts[-1].isdigit():
                    rows.append((parts[0], " ".join(parts[1:-1]), parts[-1]))
                else:
                    rows.append(("", line, ""))
            kind_width = max(4, *(len(kind) for kind, _, _ in rows))
            name_width = min(40, max(4, *(len(name) for _, name, _ in rows)))
            size_width = max(4, *(len(size) for _, _, size in rows))
            header = (
                f"{'':>3} │ {t(self.lang, 'table_type'):<{kind_width}}  "
                f"{t(self.lang, 'table_name'):<{name_width}}  "
                f"{t(self.lang, 'table_size'):>{size_width}}"
            )
            body.append(header + "\n", style="bold")
            body.append("-" * len(header) + "\n", style="dim")
            for number, (kind, name, size) in enumerate(rows, start=1):
                body.append(
                    f"{number:>3} │ {kind:<{kind_width}}  "
                    f"{name[:name_width]:<{name_width}}  "
                    f"{size:>{size_width}}\n"
                )
        else:
            for number, line in enumerate(result.splitlines(), start=1):
                body.append(f"{number:>3} │ ", style="dim")
                body.append(line)
                body.append("\n")
        container = Vertical(classes="file-view")
        await log.mount(container)
        await container.mount(
            Static(t(self.lang, key, path=path), classes="file-view-title")
        )
        await container.mount(Static(body, classes="file-view-body"))

    async def send(self, text: str) -> None:
        """Send a message and render the streaming answer."""
        self.conversation.select_model(text)
        self._render_status()
        prompt = self.query_one("#prompt", PromptInput)
        log = self.query_one("#log", VerticalScroll)
        self._busy = True
        prompt.disabled = True
        self._follow_output = True
        start_len = len(self.conversation.messages)

        await log.mount(Static(escape(text), classes="message user"))
        self._transcript.append(text)
        answer = Static("", classes="message assistant")
        await log.mount(answer)
        status = Static("", classes="thinking-summary")
        await log.mount(status)
        self._start_thinking(status)
        log.scroll_end(animate=False)

        received = ""
        pending_paths: dict[str, str] = {}
        weather_location = ""
        file_panel_shown = False
        last_file_result = ""
        file_tools = {"read_file", "write_file", "append_file", "list_directory"}
        try:
            async for event in self.conversation.stream_events(text):
                if isinstance(event, TextChunk):
                    received += event.text
                    if not file_panel_shown:
                        answer.update(assistant_text(received))
                        if self._follow_output:
                            log.scroll_end(animate=False)
                elif isinstance(event, ToolCalls):
                    for call in event.calls:
                        name = str(call.get("name", ""))
                        arguments = call.get("arguments") or {}
                        if not isinstance(arguments, dict):
                            continue
                        if name in file_tools:
                            pending_paths[name] = str(
                                arguments.get("path", ".") or "."
                            )
                        elif name == "get_weather":
                            weather_location = str(arguments.get("location", "") or "")
                elif isinstance(event, ToolResultEvent) and event.name in file_tools:
                    await self._render_file_view(
                        log,
                        event.name,
                        event.result,
                        pending_paths.get(event.name, event.name),
                    )
                    file_panel_shown = True
                    last_file_result = event.result
                    answer.update("")
                    answer.styles.display = "none"
                    if self._follow_output:
                        log.scroll_end(animate=False)
                elif isinstance(event, ToolResultEvent) and event.name == "get_weather":
                    art = await fetch_art(weather_location, self.lang)
                    if art:
                        await self._render_weather_view(
                            log, weather_location or "current location", art
                        )
                        if self._follow_output:
                            log.scroll_end(animate=False)
        except OllamaError as exc:
            message = t(self.lang, exc.message_key, detail=exc.detail)
            answer.styles.display = "block"
            self._transcript.append(f"{t(self.lang, 'error_prefix')}: {message}")
            answer.update(
                f"[bold red]{t(self.lang, 'error_prefix')}:[/] {escape(message)}"
            )
            answer.set_class(True, "error")
        else:
            if file_panel_shown:
                self._last_answer = last_file_result
            else:
                self._transcript.append(received)
                self._last_answer = received
            if self.current_session_id is None:
                self.current_session_id = self.store.create_session(
                    text.replace("\n", " ")[:40],
                    model=self.conversation.client.model,
                    reply_mode=self.reply_language,
                )
            self.store.append_messages(
                self.current_session_id,
                self.conversation.messages[start_len:],
            )
        finally:
            self._busy = False
            prompt.disabled = False
            elapsed = self._stop_thinking()
            status.update(
                t(
                    self.lang,
                    "thinking_summary",
                    model=self.conversation.client.model,
                    duration=format_duration(elapsed),
                )
            )
            if self._follow_output:
                log.scroll_end(animate=False)
            else:
                self._toast(t(self.lang, "latest_ready"))
            prompt.focus()

    async def action_toggle_language(self) -> None:
        """Switch between English and Russian without restarting."""
        if self._busy:
            return
        self.lang = "ru" if self.lang == "en" else "en"
        self._apply_language()
        self._remember(ui_language=self.lang)
        self._toast(t(self.lang, "lang_changed", language=self.lang.upper()))

    async def action_clear(self) -> None:
        """Clear the conversation and reset the chat log."""
        if self._busy:
            return
        self.conversation.clear()
        self._transcript.clear()
        self._last_answer = None
        self.current_session_id = None
        log = self.query_one("#log", VerticalScroll)
        for child in list(log.children):
            await child.remove()
        self._welcome = Static(t(self.lang, "welcome"), classes="message")
        await log.mount(self._welcome)
