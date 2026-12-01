"""Heuristic routing between a light and a heavy chat model."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .config import HEAVY_MODEL, LIGHT_MODEL

TOOL_MARKERS = (
    "погод",
    "прогноз",
    "weather",
    "forecast",
    "файл",
    "file",
    "прочитай",
    "содержим",
    "content",
    ".txt",
    ".md",
    ".py",
    ".json",
    ".html",
    ".yaml",
    ".yml",
    ".csv",
    ".log",
    "покажи файл",
    "покажи содержимое",
    "покажи текст",
    "еще раз покажи",
    "ещё раз покажи",
    "read ",
    "список",
    "list ",
    "directory",
    "директор",
    "текущ",
    "pwd",
    "getcwd",
    "где мы",
    "папк",
    "каталог",
)
COMPLEX_MARKERS = (
    "проанализируй",
    "analyze",
    "сравни",
    "compare",
    "подробно",
    "in detail",
    "объясни",
    "explain",
    "почему",
    "why",
    "архитектур",
    "architecture",
    "рефактор",
    "refactor",
    "умеешь",
    "функционал",
    "возможност",
    "модель",
    "model",
    "capab",
)
CODE_MARKERS = ("```", "def ", "class ", "import ", "select ")
COMPLEX_LENGTH = 240


LISTING_MARKERS = (
    "текущ",
    "директор",
    "каталог",
    "папк",
    "содержимое",
    "список файл",
    "list files",
    "ls ",
)


def is_directory_listing(text: str) -> bool:
    """Return whether the message asks to list a directory."""
    value = text.lower()
    return any(marker in value for marker in LISTING_MARKERS)


def listing_path(text: str) -> str:
    """Extract a target directory name from a listing request."""
    match = re.search(
        r"(?:содержимое|каталог|папк|directory)\s+([\w.\-/]+)", text.lower()
    )
    return match.group(1) if match else "."


@dataclass(frozen=True, slots=True)
class ModelRouter:
    """Choose a model from the user's message without an extra LLM call."""

    light_model: str = LIGHT_MODEL
    heavy_model: str = HEAVY_MODEL

    def requires_tools(self, text: str) -> bool:
        """Return whether the message asks for a tool-backed operation."""
        value = text.lower()
        return any(marker in value for marker in TOOL_MARKERS)

    def choose(
        self, text: str, *, auto_route: bool = True, manual_model: str | None = None
    ) -> str:
        """Return the model for a message, honoring manual selection and tools."""
        value = text.lower()
        if self.requires_tools(text):
            return self.heavy_model
        if not auto_route:
            return manual_model or self.heavy_model
        if any(marker in value for marker in COMPLEX_MARKERS):
            return self.heavy_model
        if any(marker in value for marker in CODE_MARKERS):
            return self.heavy_model
        if len(text) >= COMPLEX_LENGTH:
            return self.heavy_model
        return self.light_model
