"""Repair classic UTF-8 bytes decoded as cp1251 on Windows."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

MOJIBAKE_MARKERS = frozenset("ЂЃЄЅІЇЈЉЊЋЌЎЏђѓєѕіїјљњћќўџ°")


def _cyrillic_stats(text: str) -> tuple[int, int, int]:
    upper = sum(1 for char in text if "\u0410" <= char <= "\u042f")
    lower = sum(1 for char in text if "\u0430" <= char <= "\u044f")
    rare = sum(1 for char in text if char in MOJIBAKE_MARKERS)
    return upper, lower, rare


def repair_mojibake(value: str) -> str:
    """Return repaired text when *value* looks like UTF-8 read as cp1251."""
    result = value
    for _ in range(2):
        try:
            candidate = result.encode("cp1251").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            break
        if candidate == result:
            break
        upper_before, lower_before, rare_before = _cyrillic_stats(result)
        upper_after, lower_after, rare_after = _cyrillic_stats(candidate)
        improved = (rare_before > rare_after and (lower_after > lower_before or upper_after < upper_before)) or (
            upper_before > 2 and upper_after < upper_before and lower_after > lower_before
        )
        if not improved:
            break
        result = candidate
    return result


def repair_arguments(arguments: Any) -> Any:
    """Recursively repair string values in MCP tool arguments."""
    if isinstance(arguments, str):
        return repair_mojibake(arguments)
    if isinstance(arguments, Mapping):
        return {key: repair_arguments(value) for key, value in arguments.items()}
    if isinstance(arguments, list):
        return [repair_arguments(item) for item in arguments]
    return arguments
