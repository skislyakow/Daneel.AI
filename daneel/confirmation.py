"""Shared helpers for tool-call confirmation across interfaces."""

from __future__ import annotations

import json

from .core import Conversation
from .i18n import UILanguage, t
from .tools import Arguments, Confirm

PREVIEW_LIMIT = 400


def render_arguments(arguments: Arguments, lang: UILanguage = "en") -> str:
    """Return a readable representation of tool arguments for the user."""
    if "content" in arguments:
        path = str(arguments.get("path", ""))
        content = str(arguments.get("content", "")).replace("\r\n", "\n")
        truncated = len(content) > PREVIEW_LIMIT
        shown = content[:PREVIEW_LIMIT] if truncated else content
        lines = [
            t(lang, "confirm_path", path=path),
            t(lang, "confirm_content"),
            *shown.split("\n"),
        ]
        if truncated:
            lines.append(t(lang, "confirm_truncated"))
        return "\n".join(lines)
    return json.dumps(arguments, ensure_ascii=False)


def install_confirmation(conversation: Conversation, confirm: Confirm) -> None:
    """Install an interface callback unless one was supplied explicitly."""
    if conversation.confirm is None:
        conversation.set_confirmation(confirm)
