"""Profile contract for Daneel agents."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Agent:
    """A role that shapes the system prompt and available tools."""

    name: str
    description: str
    system_prompt: str
