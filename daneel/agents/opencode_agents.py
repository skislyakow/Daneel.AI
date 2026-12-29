"""Native OpenCode agent definitions for Daneel's general, home and corp roles."""

from __future__ import annotations

from typing import Any

from ..i18n import BASE_SYSTEM_PROMPT, REPLY_INSTRUCTIONS

DEFAULT_AGENT = "general"
DENY_WRITE_RULES: list[dict[str, str]] = [
    {"action": "edit", "resource": "*", "effect": "deny"},
    {"action": "shell", "resource": "*", "effect": "deny"},
    {"action": "bash", "resource": "*", "effect": "deny"},
]
ALLOW_DOMAIN_TOOLS: dict[str, str] = {"action": "daneel_*", "resource": "*", "effect": "allow"}

BASE_INSTRUCTIONS = f"{BASE_SYSTEM_PROMPT} {REPLY_INSTRUCTIONS['auto']}"

AGENT_DEFINITIONS: dict[str, dict[str, Any]] = {
    "general": {
        "description": "General assistant for chat, files and tools",
        "mode": "primary",
        "system": (
            f"{BASE_INSTRUCTIONS} You are Daneel's general assistant. Use the "
            "available tools for questions about files, directories and notes "
            "instead of answering from memory."
        ),
    },
    "home": {
        "description": "Personal notes and reminders",
        "mode": "primary",
        "system": (
            f"{BASE_INSTRUCTIONS} You are Daneel_Worker_Home. When the user asks "
            "to remember something, keep a note, or recall a note, use the note "
            "tools (add_note, list_notes, get_note, update_note, delete_note). "
            "Do not edit project files."
        ),
        "permissions": [*DENY_WRITE_RULES, ALLOW_DOMAIN_TOOLS],
    },
    "corp": {
        "description": "Work tasks: log analysis and documents",
        "mode": "primary",
        "system": (
            f"{BASE_INSTRUCTIONS} You are Daneel_Worker_Corp. For log and "
            "document questions, use search_log/summarize_log and "
            "search_doc/summarize_doc instead of reading a whole file. For "
            "email requests, use draft_email to save a Markdown draft in the "
            "workspace. Do not edit other project files."
        ),
        "permissions": [*DENY_WRITE_RULES, ALLOW_DOMAIN_TOOLS],
    },
}


def agent_config() -> dict[str, Any]:
    """Return the OpenCode v2 config section defining Daneel's agents."""
    return {
        "default_agent": DEFAULT_AGENT,
        "agents": {
            name: {key: value for key, value in definition.items()}
            for name, definition in AGENT_DEFINITIONS.items()
        },
    }
