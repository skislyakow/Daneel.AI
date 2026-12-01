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

    def route(self, text: str) -> Agent:
        """Return the home agent for note requests, otherwise the general agent."""
        value = text.lower()
        if any(marker in value for marker in HOME_MARKERS):
            return self.home
        return self.general
