"""Terminal interface for Daneel.AI, built with Textual."""

from __future__ import annotations

import os
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any, cast

from opencode import WorkflowResult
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
from textual.widgets import Button, OptionList, Static, TextArea
from textual.widgets._option_list import Option

from .clipboard import read_text
from .commands import COMMANDS, Command, MenuEntry, command_named, matching_commands
from .config import AgentMode, ModelMode, PreferencesStore, resolve_mode
from .confirmation import install_confirmation, render_arguments
from .core import (
    Conversation,
    OllamaError,
    TextChunk,
    ToolResultEvent,
)
from .core import Message as ChatMessage
from .hardware import INSTALL_HINTS, HardwareAdvisor, Recommendation
from .i18n import (
    STRINGS,
    ReplyLanguage,
    UILanguage,
    build_system_prompt,
    format_duration,
    format_uptime,
    resolve_router_argument,
    resolve_think_argument,
    t,
)
from .mcp_tools import build_domain_bridge
from .memory import MemoryEntry, MemoryStore
from .opencode_brain import OpencodeBrain
from .plugins import PluginManager
from .profiles import (
    DEFAULT_PROFILE,
    available_profiles,
    load_profiles,
    resolve_profile,
)
from .review import ReviewError, ReviewResult, is_gitlab_mr_url, run_code_review
from .router import ModelRouter
from .storage import SessionStore
from .theme import available_themes, register_themes
from .tools import Arguments
from .workflow import run_dev_workflow

RIGHT_BUTTON = 3
SPINNER_FRAMES = ("◌", "◍", "◉", "●", "◉", "◍")


def assistant_text(value: str) -> Text:
    """Render common markdown emphasis from model output as rich text."""
    escaped = value.replace("[", "\\[")
    escaped = re.sub(r"\*\*(.+?)\*\*", r"[bold]\1[/]", escaped)
    escaped = re.sub(r"`([^`\n]+)`", r"[cyan]\1[/]", escaped)
    return Text.from_markup(escaped)


def _workflow_diff_text(diff: str, language: UILanguage) -> Text:
    """Colorize patch lines for the Coder panel."""
    body = Text()
    if not diff.strip():
        body.append(t(language, "workflow_diff_empty") + "\n", style="dim")
        return body
    for line in diff.splitlines()[:300]:
        style = (
            "green"
            if line.startswith("+")
            else "red"
            if line.startswith("-")
            else "dim"
            if line.startswith(("--- ", "+++ ", "@@"))
            else ""
        )
        body.append(line + "\n", style=style)
    return body


def workflow_plan_panel(plan: Any, language: UILanguage) -> Static:
    """Build the bordered Planner panel from an ImplementationPlan."""
    body = Text()
    body.append(t(language, "workflow_plan_title") + "\n", style="bold")
    body.append(t(language, "workflow_plan_summary", text=plan.summary) + "\n")
    if plan.files_to_modify:
        body.append(
            t(language, "workflow_plan_files", files=", ".join(plan.files_to_modify))
            + "\n"
        )
    body.append(t(language, "workflow_plan_steps") + "\n", style="bold")
    for index, step in enumerate(plan.steps, 1):
        line = f"  {index}. {step.description}"
        if step.target_files:
            line += f" [{', '.join(step.target_files)}]"
        body.append(line + "\n")
    if plan.verification_commands:
        body.append(
            t(
                language,
                "workflow_plan_verify",
                commands=", ".join(plan.verification_commands),
            )
            + "\n"
        )
    return Static(body, classes="workflow-panel workflow-plan")


def workflow_code_panel(diff: str, iteration: int, language: UILanguage) -> Static:
    """Build the bordered Coder panel with a colorized diff."""
    body = Text()
    body.append(
        t(language, "workflow_code_title", iteration=iteration) + "\n", style="bold"
    )
    body.append_text(_workflow_diff_text(diff, language))
    return Static(body, classes="workflow-panel workflow-code")


def workflow_review_panel(verdict: Any, approved: bool, language: UILanguage) -> Static:
    """Build the bordered Reviewer panel with a verdict and issues."""
    body = Text()
    body.append(t(language, "workflow_review_title") + "\n", style="bold")
    verdict_key = (
        "workflow_review_approved" if approved else "workflow_review_rejected"
    )
    body.append(
        t(language, verdict_key) + "\n",
        style="bold green" if approved else "bold red",
    )
    body.append(verdict.summary + "\n")
    if verdict.issues:
        body.append(t(language, "workflow_review_issues") + "\n", style="bold")
        for issue in verdict.issues:
            location = f"{issue.file}:{issue.line}" if issue.line else issue.file
            line = f"  [{issue.severity}] {location} — {issue.description}"
            if issue.suggestion:
                line += f" ({issue.suggestion})"
            body.append(line + "\n")
    return Static(body, classes="workflow-panel workflow-review")


def workflow_stage_panels(result: WorkflowResult, language: UILanguage) -> list[Static]:
    """Build bordered Planner, Coder and Reviewer panels in stage order."""
    return [
        workflow_plan_panel(result.plan, language),
        workflow_code_panel(result.diff, result.iterations, language),
        workflow_review_panel(result.review, result.approved, language),
    ]


def review_panel(result: ReviewResult, language: UILanguage) -> Static:
    """Build the bordered ReviewVerdict panel with severity counts and issues."""
    scope = result.scope
    verdict = result.verdict
    counts = Counter(issue.severity for issue in verdict.issues)
    approved = verdict.approved or not any(
        issue.severity in ("critical", "major") for issue in verdict.issues
    )
    body = Text()
    body.append(t(language, "review_title", source=scope.source) + "\n", style="bold")
    body.append(
        t(language, "review_approved" if approved else "review_changes_required") + "\n",
        style="bold green" if approved else "bold red",
    )
    body.append(
        t(
            language,
            "review_counts",
            critical=counts["critical"],
            major=counts["major"],
            minor=counts["minor"],
        )
        + "\n",
        style="dim",
    )
    body.append(
        t(language, "review_meta", duration=format_uptime(scope.duration), cost=scope.cost)
        + "\n",
        style="dim",
    )
    if scope.title:
        body.append(scope.title + "\n", style="bold")
    if verdict.summary:
        body.append(verdict.summary + "\n")
    if verdict.issues:
        body.append(t(language, "review_issues") + "\n", style="bold")
        for issue in verdict.issues:
            location = f"{issue.file}:{issue.line}" if issue.line else issue.file
            style = (
                "red"
                if issue.severity == "critical"
                else "yellow"
                if issue.severity == "major"
                else "dim"
            )
            body.append(
                t(
                    language,
                    "review_issue_line",
                    severity=issue.severity,
                    location=location,
                    description=issue.description,
                )
                + "\n",
                style=style,
            )
            if issue.suggestion:
                body.append(
                    "  " + t(language, "review_suggestion", text=issue.suggestion) + "\n",
                    style="dim",
                )
    return Static(body, classes="workflow-panel workflow-review review-panel")


def memory_panel(entries: list[MemoryEntry], source: str, language: UILanguage) -> Static:
    """Build the bordered panel displaying global memory entries."""
    body = Text()
    body.append(t(language, "memory_title", source=source) + "\n", style="bold")
    for entry in entries:
        body.append(entry.as_text() + "\n")
    return Static(body, classes="workflow-panel memory-panel")


def recommend_panel(result: Recommendation, use_case: str, language: UILanguage) -> Static:
    """Build the bordered hardware recommendation table."""
    system = result.system
    vram = f"{system.vram_gb:g} GB VRAM" if system.vram_gb is not None else ""
    body = Text()
    body.append(t(language, "recommend_title", use_case=use_case) + "\n", style="bold")
    body.append(
        t(
            language,
            "recommend_system",
            cpu=system.cpu or "CPU",
            ram=f"{system.ram_gb:g}",
            gpu=system.gpu or "GPU",
            vram=vram,
        )
        + "\n",
        style="dim",
    )
    body.append(t(language, "recommend_header") + "\n", style="bold")
    for model in result.models:
        body.append(
            t(
                language,
                "recommend_row",
                name=model.name,
                fit=model.fit,
                memory=model.memory_required_gb,
                tps=model.estimated_tps,
                pull=model.pull_tag,
            )
            + "\n"
        )
    return Static(body, classes="workflow-panel recommend-panel")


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
        app = cast("DaneelApp", self.app)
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
        align: center top;
        padding-top: 4;
    }
    #confirm-dialog {
        width: 60;
        max-width: 96%;
        height: auto;
        padding: 1 3;
        border: none;
        border-left: wide $primary;
        background: $panel;
    }
    #confirm-header {
        height: 1;
        align: left middle;
    }
    #confirm-title {
        width: 1fr;
    }
    #confirm-esc {
        width: auto;
        color: $text-muted;
        text-align: right;
    }
    #confirm-question {
        height: auto;
        margin: 1 0;
    }
    #confirm-actions {
        height: auto;
        background: $panel-darken-1;
        padding: 0;
        align: left middle;
    }
    .confirm-hints {
        width: 1fr;
        overflow: hidden;
        color: $text-muted;
    }
    #confirm-actions Button {
        margin: 0 1;
        min-width: 8;
        border: none;
        background: transparent;
        color: $text-muted;
    }
    #confirm-actions Button:focus {
        background: $primary;
        color: $text;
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
            with Horizontal(id="confirm-header"):
                yield Static(
                    f"[bold]{t(self.language, self.title_key)}[/]",
                    id="confirm-title",
                )
                yield Static("esc", id="confirm-esc")
            yield Static(self.question, id="confirm-question")
            with Horizontal(id="confirm-actions"):
                yield Static(
                    t(self.language, "confirm_hint"),
                    classes="confirm-hints",
                )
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
        allow = t(self.language, "confirm_allow")
        deny = t(self.language, "confirm_deny")
        self._bindings.bind("y", "allow", allow)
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

    def action_allow(self) -> None:
        """Approve from the keyboard."""
        self.allow()

    def action_deny(self) -> None:
        """Reject from the keyboard."""
        self.deny()


class DaneelApp(App[None]):
    """Full-screen terminal chat with localized strings and local commands."""

    TITLE = "Daneel.AI"
    NOTIFICATION_TIMEOUT = 2.0
    ENABLE_COMMAND_PALETTE = False
    CSS = """
    Screen {
        background: $surface;
    }
    #log {
        height: 1fr;
        padding: 1 3;
    }
    .message {
        margin: 0 0 1 0;
        width: 100%;
        min-height: 3;
        content-align: left middle;
    }
    .user {
        background: $panel-darken-1;
        border: none;
        border-left: heavy $primary;
        padding: 1 2;
        margin: 0;
        color: $text;
    }
    .assistant {
        background: transparent;
        border: none;
        border-left: wide $border;
        padding: 1 2;
        margin: 0;
        color: $text;
    }
    .error {
        color: $error;
    }
    .note {
        color: $warning;
    }
    .workflow-panel {
        width: 100%;
        border: round $border;
        background: $panel;
        padding: 1 2;
        margin: 0 0 1 3;
    }
    .workflow-plan {
        border-left: heavy $primary;
    }
    .workflow-code {
        border-left: heavy $success;
    }
    .workflow-review {
        border-left: heavy $warning;
    }
    .workflow-live {
        width: 100%;
        border: round $border;
        background: $panel-darken-1;
        padding: 0 2;
        margin: 0 0 1 3;
        max-height: 8;
        color: $text-muted;
    }
    #composer {
        height: auto;
        background: $surface;
    }
    #palette-hints {
        display: none;
        height: 1;
        margin: 0 3;
        color: $text-muted;
    }
    #suggestions {
        display: none;
        height: auto;
        max-height: 10;
        margin: 0 3;
        padding: 0 1;
        background: $panel;
        border: none;
    }
    #suggestions .option-list--highlight {
        background: $primary-darken-3;
        color: $text;
    }
    #prompt {
        margin: 0 3;
        padding: 1 1;
        background: $panel-darken-1;
        border: none;
        border-left: heavy $primary;
        content-align: left middle;
    }
    #prompt:focus {
        border: none;
        border-left: heavy $primary;
        background-tint: transparent;
    }
    .thinking-summary {
        height: 1;
        margin: 0 0 1 3;
        color: $warning;
    }
    #workspace {
        height: 1;
        margin: 0 3;
        color: $text-muted;
    }
    #mode-status {
        height: 1;
        margin: 0 3 1 3;
        color: $text-muted;
    }
    #hints {
        height: 1;
        margin: 0 3 1 3;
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
        mode: AgentMode | str | None = None,
        workflow_auto: bool = False,
        profile: str = DEFAULT_PROFILE,
        plugin_manager: PluginManager | None = None,
        memory: MemoryStore | None = None,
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
        default_mode = (
            self.conversation.client.mode
            if isinstance(self.conversation.client, OpencodeBrain)
            else "build"
        )
        self.mode: AgentMode = resolve_mode(mode if mode is not None else default_mode)
        self.workflow_auto = workflow_auto
        self.profile = resolve_profile(profile)
        self.plugin_manager = plugin_manager
        self.memory = memory or MemoryStore()
        self._started_at = time.monotonic()
        self._output_tokens = 0
        self._answer_seconds = 0.0
        self._tok_s: float | None = None
        self._workspace: Static | None = None
        self._mode_status: Static | None = None
        self._transcript: list[str] = []
        self._last_answer: str | None = None
        self._suggestions: list[Any] = []
        self._choices: list[MenuEntry] = []
        self._search_choices: list[MenuEntry] = []
        self._active_command: Command | None = None
        self._info_menu: bool = False
        self._thinking_started: float | None = None
        self._thinking_timer: Timer | None = None
        self._thinking_widget: Static | None = None
        self._thinking_frame = 0
        self._workflow_phase: str | None = None
        self._workflow_live: Static | None = None
        self._workflow_live_text: dict[str, str] = {}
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
        yield VerticalScroll(id="log")
        with Vertical(id="composer"):
            yield Static(t(self.lang, "palette_hints"), id="palette-hints")
            yield OptionList(id="suggestions")
            yield PromptInput(
                placeholder=t(self.lang, "prompt_placeholder"), id="prompt"
            )
            yield Static(t(self.lang, "footer_hints"), id="hints")
            self._workspace = Static("", id="workspace")
            yield self._workspace
            self._mode_status = Static("", id="mode-status")
            yield self._mode_status

    def get_theme_variable_defaults(self) -> dict[str, str]:
        """Provide a soft edge color for themes without a custom one."""
        color = "#3C5368" if self.current_theme.dark else "#B6C7D6"
        return {"menu-edge": color}

    def on_mount(self) -> None:
        """Register themes, apply the selected language, and focus the input."""
        register_themes(self)
        self.theme = self.theme_name
        self._apply_language()
        if isinstance(self.conversation.client, OpencodeBrain):
            self.conversation.client.set_mode(self.mode)
            self.conversation.client.set_profile(self.profile)
            self.conversation.client.confirm = self.confirm_opencode_permission
            self._sync_plugins()
        else:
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

    async def confirm_opencode_permission(
        self, action: str, request: Arguments
    ) -> str:
        """Block mutating actions in Plan mode with a chat notice; never prompt."""
        if self.mode != "plan":
            return "once"
        resources = ", ".join(str(item) for item in (request.get("resources") or []))
        label = f"{action}: {resources}" if resources else action
        notice = t(self.lang, "plan_blocked", action=label)
        log = self.query_one("#log", VerticalScroll)
        await log.mount(Static(f"  {notice}", classes="note"))
        if self._follow_output:
            log.scroll_end(animate=False)
        return "reject"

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
        """Show the workspace path and the OpenCode-style mode/metrics line."""
        client = self.conversation.client
        if self._workspace is not None:
            self._workspace.update(str(self.workspace))
        if self._mode_status is not None:
            model = (
                client.display_model
                if isinstance(client, OpencodeBrain)
                else getattr(client, "active_model", "") or client.model
            )
            tps = f"{self._tok_s:.1f} tok/s" if self._tok_s is not None else "— tok/s"
            agent = (
                (getattr(client, "last_agent", "") or getattr(client, "agent", ""))
                if isinstance(client, OpencodeBrain)
                else self.conversation.active_agent.name
            )
            auto = f" · {t(self.lang, 'workflow_auto_label')}" if self.workflow_auto else ""
            self._mode_status.update(
                Text.assemble(
                    (t(self.lang, f"mode_{self.mode}"), "bold"),
                    (
                        f" · {model} · {format_uptime(time.monotonic() - self._started_at)}"
                        f" · {tps} · {agent}{auto}",
                        "dim",
                    ),
                )
            )

    def _apply_language(self) -> None:
        """Update language-dependent widgets and key bindings."""
        self.query_one("#hints", Static).update(t(self.lang, "footer_hints"))
        self.query_one("#palette-hints", Static).update(t(self.lang, "palette_hints"))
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
        mode_binding = t(self.lang, "toggle_mode_binding")
        workflow_binding = t(self.lang, "workflow_auto_binding")
        quit_text = t(self.lang, "quit_binding")
        # Cyrillic aliases match the same physical keys under the Russian layout.
        self._bindings.bind("ctrl+l", "clear", clear)
        self._bindings.bind("ctrl+\u0434", "clear", clear)
        self._bindings.bind("ctrl+t", "toggle_language", toggle)
        self._bindings.bind("ctrl+\u0435", "toggle_language", toggle)
        self._bindings.bind("tab", "toggle_mode", mode_binding, priority=True)
        self._bindings.bind(
            "ctrl+p", "toggle_workflow_auto", workflow_binding, priority=True
        )
        self._bindings.bind(
            "ctrl+\u0437", "toggle_workflow_auto", workflow_binding, priority=True
        )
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
        self.query_one("#palette-hints", Static).styles.display = "block"

    def _command_rows(self) -> list[tuple[str, str, str, str | None]]:
        """Build the two-column command list shown when `/` is typed."""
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
        """List tools available in the active runtime and their permission mode."""
        client = self.conversation.client
        if isinstance(client, OpencodeBrain):
            bridge = client.mcp_bridge or build_domain_bridge(self.store, self.workspace)
            result = cast(
                "dict[str, Any]",
                bridge.dispatch({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}),
            )
            rows = []
            for tool in result["result"]["tools"]:
                mode = t(
                    self.lang,
                    "status_confirmed"
                    if client.permissions.get(tool["name"], "allow")
                    == "ask"
                    else "status_immediate",
                )
                rows.append((tool["name"], f"{tool.get('description', '')} ({mode})"))
            self.show_info_menu(rows)
            return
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
        client = self.conversation.client
        rows = [
            (t(self.lang, "status_model"), getattr(client, "active_model", "") or client.model),
            (t(self.lang, "status_router"), router),
            (t(self.lang, "status_mode"), t(self.lang, f"mode_{self.mode}")),
            (t(self.lang, "status_think"), think),
            (t(self.lang, "status_language"), self.lang.upper()),
            (t(self.lang, "status_reply"), self.reply_language.upper()),
            (t(self.lang, "status_theme"), self.theme_name),
            (t(self.lang, "status_workspace"), str(self.workspace)),
        ]
        if isinstance(client, OpencodeBrain):
            if client.failover_reason:
                rows.append((t(self.lang, "status_failover"), client.failover_reason))
            rows.append((t(self.lang, "status_tools"), "MCP"))
        else:
            rows.append(
                (t(self.lang, "status_tools"), str(len(self.conversation.tools.all())))
            )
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
        if command.choices == "review":
            return [
                MenuEntry("uncommitted", t(self.lang, "review_arg_uncommitted")),
                MenuEntry("staged", t(self.lang, "review_arg_staged")),
            ]
        if command.choices == "profile":
            return [MenuEntry(name, name) for name in available_profiles()]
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
        self.query_one("#palette-hints", Static).styles.display = "none"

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
                self.query_one("#palette-hints", Static).styles.display = "none"
            return
        if not text.startswith("/") or " " in text:
            self._hide_suggestions()
            return
        commands = matching_commands(text)
        if not commands:
            self._hide_suggestions()
            return
        self._suggestions = commands
        self._render_menu(
            [
                (
                    f"cmd-{command.name}",
                    f"/{command.name}",
                    t(self.lang, command.description_key),
                    None,
                )
                for command in commands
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
        command = cast("Command", self._suggestions[option_list.highlighted or 0])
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
        self._render_status()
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
        self._sync_plugins()
        if self.workflow_auto:
            if self.mode == "plan":
                self._toast(t(self.lang, "workflow_auto_plan_paused"))
                await self.send(text)
            else:
                await self._run_workflow(text)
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
                self.reply_language = cast("ReplyLanguage", argument)
                self.conversation.client.system_prompt = build_system_prompt(
                    self.reply_language
                )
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
                await self._warn_model_fit(argument)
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
        elif name == "mode":
            if argument in {"build", "action", "действие", "plan", "план"}:
                self._set_mode(argument)
            else:
                self._toast(t(self.lang, "usage_mode"), severity="warning")
        elif name == "workflow":
            argument = raw_argument.strip()
            lowered = argument.lower()
            if lowered in {"auto", "on", "вкл", "включить"}:
                self._set_workflow_auto(True)
            elif lowered in {"off", "выкл", "выключить"}:
                self._set_workflow_auto(False)
            elif not argument or argument.startswith("<"):
                self._toast(t(self.lang, "usage_workflow"), severity="warning")
            else:
                self._sync_plugins()
                await self._run_workflow(argument)
        elif name == "review":
            self._sync_plugins()
            await self._run_review(raw_argument.strip())
        elif name == "profile":
            argument = raw_argument.strip()
            if argument:
                self._set_profile(argument)
            else:
                await self.show_menu("profile")
        elif name == "memory":
            await self._run_memory(raw_argument.strip())
        elif name == "recommend":
            await self._run_recommend(argument)
        elif name == "plugins":
            if argument != "reload":
                self._toast(t(self.lang, "usage_plugins"), severity="warning")
            elif self.plugin_manager is None:
                self._toast(t(self.lang, "plugins_unavailable"), severity="warning")
            else:
                self._sync_plugins(force=True)
                count = len(self.plugin_manager._tools)
                self._toast(t(self.lang, "plugins_reloaded", count=count))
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
        key = "workflow_thinking" if self._workflow_phase else "thinking_elapsed"
        self._thinking_widget.update(
            t(
                self.lang,
                key,
                spinner=spinner,
                phase=self._workflow_phase or "",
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

        client = self.conversation.client
        if isinstance(client, OpencodeBrain):
            client.last_output_tokens = 0
            client.last_answer_seconds = 0.0
        received = ""
        first_chunk_at: float | None = None
        try:
            async for event in self.conversation.stream_events(text):
                if isinstance(event, TextChunk):
                    if first_chunk_at is None:
                        first_chunk_at = time.monotonic()
                    received += event.text
                    answer.update(assistant_text(received))
                    span = max(time.monotonic() - first_chunk_at, 0.05)
                    self._tok_s = max(1, round(len(received) / 4)) / span
                    self._render_status()
                    if self._follow_output:
                        log.scroll_end(animate=False)
                elif isinstance(event, ToolResultEvent) and event.name:
                    self._toast(
                        t(self.lang, "tool_result_notice", name=event.name)
                    )
        except OllamaError as exc:
            message = t(self.lang, exc.message_key, detail=exc.detail)
            answer.styles.display = "block"
            self._transcript.append(f"{t(self.lang, 'error_prefix')}: {message}")
            answer.update(
                f"[bold red]{t(self.lang, 'error_prefix')}:[/] {escape(message)}"
            )
            answer.set_class(True, "error")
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
            self._render_status()
        finally:
            self._busy = False
            prompt.disabled = False
            if isinstance(client, OpencodeBrain) and client.last_answer_seconds > 0:
                self._output_tokens += client.last_output_tokens
                self._answer_seconds += client.last_answer_seconds
            elif first_chunk_at is not None:
                self._output_tokens += max(1, round(len(received) / 4))
                self._answer_seconds += max(time.monotonic() - first_chunk_at, 0.05)
            if self._answer_seconds > 0:
                self._tok_s = self._output_tokens / self._answer_seconds
            self._render_status()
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

    async def _run_workflow(self, task: str) -> None:
        """Run StreamingDevWorkflow with live progress and stage panels."""
        brain = self.conversation.client
        if not isinstance(brain, OpencodeBrain):
            self._toast(t(self.lang, "workflow_requires_opencode"), severity="warning")
            return
        if self.mode == "plan":
            await self.confirm_opencode_permission("workflow", {})
            return

        prompt = self.query_one("#prompt", PromptInput)
        log = self.query_one("#log", VerticalScroll)
        self._busy = True
        prompt.disabled = True
        self._follow_output = True
        self._workflow_phase = t(self.lang, "workflow_phase_planning")
        self._workflow_live_text = {}
        panel_texts: list[str] = []
        iteration = 0
        start_len = len(self.conversation.messages)

        await log.mount(Static(escape(f"/workflow {task}"), classes="message user"))
        status = Static("", classes="thinking-summary")
        await log.mount(status)
        self._workflow_live = Static("", classes="workflow-live")
        await log.mount(self._workflow_live)
        self._start_thinking(status)
        log.scroll_end(animate=False)

        def render_live(stage: str, step: int = 0) -> None:
            live = self._workflow_live
            if live is None:
                return
            header = t(self.lang, f"workflow_phase_{stage}")
            if step:
                header += f" · {step}"
            tail = self._workflow_live_text.get(stage, "")[-1200:]
            live.update(Text.assemble((header + "\n", "bold"), (tail, "dim")))
            if self._follow_output:
                log.scroll_end(animate=False)

        async def on_stage(name: str, step: int) -> None:
            nonlocal iteration
            iteration = step
            key = f"workflow_phase_{name}"
            self._workflow_phase = t(self.lang, key) if key in STRINGS[self.lang] else name
            self._workflow_live_text.setdefault(name, "")
            render_live(name, step if name != "planning" else 0)
            self._render_thinking(0)

        async def on_delta(stage: str, text: str) -> None:
            self._workflow_live_text[stage] = (
                self._workflow_live_text.get(stage, "") + text
            )
            render_live(stage, iteration if stage != "planning" else 0)

        async def mount_panel(panel: Static) -> None:
            await log.mount(panel)
            panel_texts.append(str(panel.content))
            if self._follow_output:
                log.scroll_end(animate=False)

        async def on_result(stage: str, payload: Any) -> None:
            if stage == "planning":
                await mount_panel(workflow_plan_panel(payload, self.lang))
            elif stage == "coding":
                diff, step = payload
                await mount_panel(workflow_code_panel(diff, step, self.lang))
            elif stage == "reviewing":
                approved = payload.approved or not any(
                    issue.severity in ("critical", "major")
                    for issue in payload.issues
                )
                await mount_panel(workflow_review_panel(payload, approved, self.lang))

        try:
            result = await run_dev_workflow(
                task,
                brain,
                on_stage=on_stage,
                on_delta=on_delta,
                on_result=on_result,
            )
            self._transcript.extend(panel_texts)
            self._last_answer = "\n\n".join(panel_texts)
            self.conversation.messages.append(ChatMessage("user", f"/workflow {task}"))
            self.conversation.messages.append(
                ChatMessage("assistant", self._last_answer)
            )
            if self.current_session_id is None:
                self.current_session_id = self.store.create_session(
                    f"/workflow {task}"[:40],
                    model=brain.model,
                    reply_mode=self.reply_language,
                )
            self.store.append_messages(
                self.current_session_id,
                self.conversation.messages[start_len:],
            )
            self._toast(
                t(
                    self.lang,
                    "workflow_done",
                    approved=str(result.approved).lower(),
                    iterations=result.iterations,
                )
            )
        except Exception as exc:  # noqa: BLE001 - report workflow failures in chat
            detail = t(self.lang, "workflow_failed", detail=str(exc))
            await log.mount(
                Static(
                    f"[bold red]{t(self.lang, 'error_prefix')}:[/] {escape(detail)}",
                    classes="message error",
                )
            )
            self._toast(detail, severity="error")
        finally:
            self._busy = False
            prompt.disabled = False
            elapsed = self._stop_thinking()
            phase = self._workflow_phase or t(self.lang, "workflow_phase_reviewing")
            status.update(
                t(
                    self.lang,
                    "workflow_summary",
                    phase=phase,
                    model=brain.model,
                    duration=format_duration(elapsed),
                )
            )
            self._workflow_phase = None
            self._workflow_live.styles.display = "none"
            self._workflow_live = None
            self._workflow_live_text = {}
            self._render_status()
            if self._follow_output:
                log.scroll_end(animate=False)
            else:
                self._toast(t(self.lang, "latest_ready"))
            prompt.focus()

    async def _warn_model_fit(self, model_name: str) -> None:
        """Warn about Marginal/Too Tight local models without blocking selection."""
        if "/" in model_name and not model_name.startswith("ollama/"):
            return
        advisor = HardwareAdvisor()
        if not advisor.available:
            return
        check = await advisor.check_model(model_name)
        if check is not None and check.warning is not None:
            self._toast(
                t(self.lang, "model_fit_warning", detail=check.warning),
                severity="warning",
            )

    async def _run_recommend(self, use_case: str) -> None:
        """Show llmfit hardware recommendations in a bordered panel."""
        case = use_case.strip().lower() or "coding"
        if case not in {"coding", "general", "reasoning"}:
            self._toast(t(self.lang, "usage_recommend"), severity="warning")
            return
        advisor = HardwareAdvisor()
        log = self.query_one("#log", VerticalScroll)
        if not advisor.available:
            hint = t(self.lang, "recommend_not_installed", hints=INSTALL_HINTS)
            await log.mount(Static(hint, classes="note"))
            self._toast(hint, severity="warning")
            return
        result = await advisor.recommend(case, limit=8)
        if result is None:
            self._toast(t(self.lang, "recommend_failed"), severity="warning")
            return
        if not result.models:
            self._toast(t(self.lang, "recommend_empty"), severity="warning")
            return
        await log.mount(recommend_panel(result, case, self.lang))
        if self._follow_output:
            log.scroll_end(animate=False)

    async def _run_memory(self, argument: str) -> None:
        """Show, search, forget or open global long-term memory."""
        parts = argument.split(maxsplit=1)
        action = parts[0].lower() if parts else "list"
        payload = parts[1].strip() if len(parts) > 1 else ""
        log = self.query_one("#log", VerticalScroll)

        if action == "list" and not payload:
            entries = self.memory.list(limit=50)
            if not entries:
                self._toast(t(self.lang, "memory_empty"), severity="warning")
                return
            await log.mount(memory_panel(entries, "list", self.lang))
        elif action in ("search", "find"):
            if not payload:
                self._toast(t(self.lang, "usage_memory"), severity="warning")
                return
            entries = self.memory.search(payload, limit=10)
            if not entries:
                self._toast(t(self.lang, "memory_not_found"), severity="warning")
                return
            await log.mount(memory_panel(entries, f"search: {payload}", self.lang))
        elif action in ("forget", "delete"):
            if not payload:
                self._toast(t(self.lang, "usage_memory"), severity="warning")
                return
            removed = self.memory.forget(payload)
            self._toast(t(self.lang, "memory_forgot", count=removed))
        elif action == "edit":
            path = self.memory.sync_markdown()
            opener = getattr(os, "startfile", None)
            if callable(opener):
                try:
                    opener(path)
                except OSError:
                    self._toast(t(self.lang, "memory_edit_path", path=path))
                else:
                    self._toast(t(self.lang, "memory_edit_opened"))
            else:
                self._toast(t(self.lang, "memory_edit_path", path=path))
        else:
            self._toast(t(self.lang, "usage_memory"), severity="warning")
        if self._follow_output:
            log.scroll_end(animate=False)

    async def _run_review(self, argument: str) -> None:
        """Run a git/GitLab code review and render the verdict panel."""
        brain = self.conversation.client
        if not isinstance(brain, OpencodeBrain):
            self._toast(t(self.lang, "review_requires_opencode"), severity="warning")
            return
        parts = argument.split()
        kind = parts[0].lower() if parts else "uncommitted"
        if kind not in {"uncommitted", "staged", "base"} and not is_gitlab_mr_url(argument):
            self._toast(t(self.lang, "usage_review"), severity="warning")
            return
        if kind == "base" and len(parts) < 2:
            self._toast(t(self.lang, "usage_review_base"), severity="warning")
            return

        prompt = self.query_one("#prompt", PromptInput)
        log = self.query_one("#log", VerticalScroll)
        self._busy = True
        prompt.disabled = True
        self._follow_output = True
        self._workflow_phase = t(self.lang, "workflow_phase_reviewing")
        start_len = len(self.conversation.messages)
        command_text = f"/review {argument}".strip()

        await log.mount(Static(escape(command_text), classes="message user"))
        status = Static("", classes="thinking-summary")
        await log.mount(status)
        self._start_thinking(status)
        log.scroll_end(animate=False)

        try:
            result = await run_code_review(argument, brain)
            if not result.scope.diff.strip():
                self._toast(t(self.lang, "review_empty_diff"), severity="warning")
            else:
                panel = review_panel(result, self.lang)
                await log.mount(panel)
                text = str(panel.content)
                self._transcript.append(text)
                self._last_answer = text
                self.conversation.messages.append(ChatMessage("user", command_text))
                self.conversation.messages.append(ChatMessage("assistant", text))
                if self.current_session_id is None:
                    self.current_session_id = self.store.create_session(
                        command_text[:40],
                        model=brain.model,
                        reply_mode=self.reply_language,
                    )
                self.store.append_messages(
                    self.current_session_id,
                    self.conversation.messages[start_len:],
                )
                self._toast(
                    t(
                        self.lang,
                        "review_done",
                        approved=str(
                            result.verdict.approved
                            or not any(
                                issue.severity in ("critical", "major")
                                for issue in result.verdict.issues
                            )
                        ).lower(),
                    )
                )
        except ReviewError as exc:
            key = exc.message_key if exc.message_key in STRINGS[self.lang] else "review_failed"
            self._toast(t(self.lang, key, detail=exc.detail), severity="error")
        except Exception as exc:  # noqa: BLE001 - report unexpected failures in UI
            self._toast(t(self.lang, "review_failed", detail=str(exc)), severity="error")
        finally:
            self._busy = False
            prompt.disabled = False
            elapsed = self._stop_thinking()
            status.update(
                t(
                    self.lang,
                    "workflow_summary",
                    phase=self._workflow_phase,
                    model=brain.model,
                    duration=format_duration(elapsed),
                )
            )
            self._workflow_phase = None
            self._render_status()
            if self._follow_output:
                log.scroll_end(animate=False)
            prompt.focus()

    def _set_mode(self, mode: AgentMode | str) -> None:
        """Apply Build/Plan permissions, remember the choice and refresh status."""
        self.mode = resolve_mode(mode)
        client = self.conversation.client
        if isinstance(client, OpencodeBrain):
            client.set_mode(self.mode)
        self._remember(mode=self.mode)
        self._render_status()
        hint = "mode_build_hint" if self.mode == "build" else "mode_plan_hint"
        self._toast(t(self.lang, "mode_changed", mode=t(self.lang, hint)))
        if self.mode == "plan" and self.workflow_auto:
            self._toast(t(self.lang, "workflow_auto_plan_paused"))

    def _set_workflow_auto(self, enabled: bool) -> None:
        """Persist and announce the automatic workflow toggle."""
        self.workflow_auto = enabled
        self._remember(workflow_auto=enabled)
        self._render_status()
        key = "workflow_auto_on" if enabled else "workflow_auto_off"
        self._toast(t(self.lang, key))

    def _sync_plugins(self, *, force: bool = False) -> None:
        """Hot-reload user plugins into the live MCP bridge before a request."""
        client = self.conversation.client
        if self.plugin_manager is None or not isinstance(client, OpencodeBrain):
            return
        if client.mcp_bridge is None:
            return
        errors = self.plugin_manager.sync_bridge(client.mcp_bridge, force=force)
        for detail in errors:
            self._toast(t(self.lang, "plugins_error", detail=detail), severity="warning")

    def _set_profile(self, name: str) -> None:
        """Switch the default agent profile without writing to the workspace."""
        if name not in load_profiles():
            self._toast(t(self.lang, "profile_unknown", name=name), severity="warning")
            return
        self.profile = name
        client = self.conversation.client
        if isinstance(client, OpencodeBrain):
            client.set_profile(name)
        self._remember(profile=name)
        self._render_status()
        self._toast(t(self.lang, "profile_changed", name=name))

    async def action_toggle_workflow_auto(self) -> None:
        """Toggle automatic workflow routing with Ctrl+P / Ctrl+З."""
        self._set_workflow_auto(not self.workflow_auto)

    async def action_toggle_mode(self) -> None:
        """Toggle Build / Plan mode with Tab, as in OpenCode."""
        if self.has_suggestions or self.screen is not self.screen_stack[0]:
            self.screen.focus_next()
            return
        self._set_mode("plan" if self.mode == "build" else "build")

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
