"""Tools for Daneel_Worker_Corp: log analysis inside the workspace."""

from __future__ import annotations

from pathlib import Path

from ..tools.base import Arguments, FunctionTool
from ..tools.filesystem import DEFAULT_MAX_FILE_BYTES, _resolve_within

MAX_MATCHES = 50
SUMMARY_LINES = 200


def _read_log(raw: str, workspace: Path) -> str | Path:
    target = _resolve_within(raw, workspace)
    if isinstance(target, str):
        return target
    if not target.exists():
        return f"Not found: {raw}"
    if not target.is_file():
        return f"Not a file: {raw}"
    try:
        size = target.stat().st_size
    except OSError as exc:
        return f"Cannot stat file: {exc}"
    if size > DEFAULT_MAX_FILE_BYTES:
        return f"File too large: {size} bytes (limit {DEFAULT_MAX_FILE_BYTES})"
    try:
        return target.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return f"Cannot read file: {exc}"


def create_corp_tools(workspace: Path) -> list[FunctionTool]:
    """Build read-only log analysis tools for the corp agent."""

    async def search_log(arguments: Arguments) -> str:
        raw = str(arguments.get("path", "") or "").strip()
        pattern = str(arguments.get("pattern", "") or "").strip()
        if not raw or not pattern:
            return "Invalid search: path and pattern are required"
        content = _read_log(raw, workspace)
        if not isinstance(content, str) or content.startswith(
            ("Path outside", "Not found", "Not a file", "Cannot ", "File too large")
        ):
            return str(content)

        needle = pattern.lower()
        lines = content.splitlines()
        matches = [
            f"{number}: {line}"
            for number, line in enumerate(lines, start=1)
            if needle in line.lower()
        ][:MAX_MATCHES]
        if not matches:
            return f"No matches for '{pattern}'"
        suffix = f"\n... more matches omitted" if len(matches) == MAX_MATCHES else ""
        return "\n".join(matches) + suffix

    async def summarize_log(arguments: Arguments) -> str:
        raw = str(arguments.get("path", "") or "").strip()
        if not raw:
            return "Invalid path: empty value"
        content = _read_log(raw, workspace)
        if not isinstance(content, str) or content.startswith(
            ("Path outside", "Not found", "Not a file", "Cannot ", "File too large")
        ):
            return str(content)

        lines = content.splitlines()
        errors = sum(1 for line in lines if "error" in line.lower())
        warnings = sum(1 for line in lines if "warn" in line.lower())
        sample = lines[:SUMMARY_LINES]
        return (
            f"Log: {raw}\n"
            f"Lines: {len(lines)}\n"
            f"ERROR lines: {errors}\n"
            f"WARN lines: {warnings}\n"
            f"First: {sample[0] if sample else '<empty>'}\n"
            f"Last: {lines[-1] if lines else '<empty>'}\n"
            f"Shown: {len(sample)} of {len(lines)} lines"
        )

    path_property = {
        "type": "string",
        "description": "Log file path relative to the workspace",
    }
    pattern_property = {
        "type": "string",
        "description": "Case-insensitive substring to find",
    }

    return [
        FunctionTool(
            name="search_log",
            description="Find lines matching a substring in a log file.",
            parameters={
                "type": "object",
                "properties": {"path": path_property, "pattern": pattern_property},
                "required": ["path", "pattern"],
            },
            runner=search_log,
            requires_confirmation=False,
        ),
        FunctionTool(
            name="summarize_log",
            description="Summarize a log file: line count, ERROR/WARN counts and edges.",
            parameters={
                "type": "object",
                "properties": {"path": path_property},
                "required": ["path"],
            },
            runner=summarize_log,
            requires_confirmation=False,
        ),
    ]
