"""Deterministic routing between Daneel agent roles."""

from __future__ import annotations

from dataclasses import dataclass

from .base import Agent

GENERAL_AGENT = Agent(
    name="general",
    description="General assistant for chat, files and tools",
    system_prompt="",
)
HOME_AGENT = Agent(
    name="home",
    description="Personal notes and reminders",
    system_prompt=(
        "You are Daneel_Worker_Home. When the user asks to remember something, "
        "keep a note, or recall a note, use the note tools."
    ),
)
CORP_AGENT = Agent(
    name="corp",
    description="Work tasks: log analysis and documents",
    system_prompt=(
        "You are Daneel_Worker_Corp. For log and document questions, use the "
        "log and document tools instead of reading a whole file. For email "
        "requests, use draft_email to save a Markdown draft in the workspace."
    ),
)

CORP_MARKERS = (
    "лог",
    "log",
    "журнал",
    "ошибк",
    "error",
    "warn",
    "документ",
    "doc",
    "readme",
    "markdown",
    "письмо",
    "email",
    "e-mail",
    "черновик",
)

HOME_MARKERS = (
    "запомни",
    "запомнить",
    "заметк",
    "напомни",
    "напомина",
    "todo",
    "список дел",
    "remember",
    "remind",
)


@dataclass(frozen=True, slots=True)
class DaneelRouter:
    """Choose an agent profile from the user's message."""

    general: Agent = GENERAL_AGENT
    home: Agent = HOME_AGENT
    corp: Agent = CORP_AGENT

    def route(self, text: str) -> Agent:
        """Return the role matching the message, or the general agent."""
        value = text.lower()
        if any(marker in value for marker in CORP_MARKERS):
            return self.corp
        if any(marker in value for marker in HOME_MARKERS):
            return self.home
        return self.general
