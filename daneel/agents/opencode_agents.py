"""Compatibility facade over the zero-footprint profile loader."""

from __future__ import annotations

from typing import Any

from ..profiles import DEFAULT_PROFILE, profile_config

DEFAULT_AGENT = DEFAULT_PROFILE


def agent_config() -> dict[str, Any]:
    """Return the OpenCode v2 agent config built from loaded profiles."""
    return profile_config()
