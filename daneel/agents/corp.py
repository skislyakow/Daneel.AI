"""Tools for Daneel_Worker_Corp: log and document analysis in the workspace."""

from __future__ import annotations

import re
from pathlib import Path

from ..tools.base import Arguments, FunctionTool
from ..tools.filesystem import DEFAULT_MAX_FILE_BYTES, _resolve_within

MAX_MATCHES = 50
SUMMARY_LINES = 200
HEADING_PREVIEW = 10
DOC_SUFFIXES = frozenset({".md", ".txt"})
_ERROR_PREFIXES = (
    "Path outside",
    "Not found",
    "Not a file",
    "Unsupported file type",
    "Cannot ",
    "File too large",
)
_HEADING_RE = re.compile(r"^#{1,6}\s+\S")
_TASK_RE = re.compile(r"^\s*[-*]\s+\[([ xX])\]")


def _read_text(
    raw: str, workspace: Path, suffixes: frozenset[str] | None = None
) -> str | Path:
    """Read a workspace file as UTF-8, optionally restricting its extension."""
    target = _resolve_within(raw, workspace)
    if isinstance(target, str):
        return target
    if not target.exists():
        return f"Not found: {raw}"
    if not target.is_file():
        return f"Not a file: {raw}"
    if suffixes is not None and target.suffix.lower() not in suffixes:
        expected = ", ".join(sorted(suffixes))
        return f"Unsupported file type: {target.suffix or '<none>'} (expected {expected})"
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


def _is_error(result: str | Path) -> bool:
    """Return True when a read result is an error message."""
    return isinstance(result, str) and result.startswith(_ERROR_PREFIXES)


def _find_lines(content: str, pattern: str) -> str:
    """Return matching lines with their numbers, bounded by MAX_MATCHES."""
    needle = pattern.lower()
    lines = content.splitlines()
    matches = [
        f"{number}: {line}"
        for number, line in enumerate(lines, start=1)
        if needle in line.lower()
    ][:MAX_MATCHES]
    if not matches:
        return f"No matches for '{pattern}'"
    suffix = "\n... more matches omitted" if len(matches) == MAX_MATCHES else ""
    return "\n".join(matches) + suffix


def create_corp_tools(workspace: Path) -> list[FunctionTool]:
    """Build read-only log and document tools for the corp agent."""

    async def search_log(arguments: Arguments) -> str:
        raw = str(arguments.get("path", "") or "").strip()
        pattern = str(arguments.get("pattern", "") or "").strip()
        if not raw or not pattern:
            return "Invalid search: path and pattern are required"
        content = _read_text(raw, workspace)
        if _is_error(content):
            return str(content)
        return _find_lines(str(content), pattern)

    async def summarize_log(arguments: Arguments) -> str:
        raw = str(arguments.get("path", "") or "").strip()
        if not raw:
            return "Invalid path: empty value"
        content = _read_text(raw, workspace)
        if _is_error(content):
            return str(content)
        lines = str(content).splitlines()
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

    async def search_doc(arguments: Arguments) -> str:
        raw = str(arguments.get("path", "") or "").strip()
        pattern = str(arguments.get("pattern", "") or "").strip()
        if not raw or not pattern:
            return "Invalid search: path and pattern are required"
        content = _read_text(raw, workspace, DOC_SUFFIXES)
        if _is_error(content):
            return str(content)
        return _find_lines(str(content), pattern)

    async def summarize_doc(arguments: Arguments) -> str:
        raw = str(arguments.get("path", "") or "").strip()
        if not raw:
            return "Invalid path: empty value"
        content = _read_text(raw, workspace, DOC_SUFFIXES)
        if _is_error(content):
            return str(content)
        lines = str(content).splitlines()
        headings = [line.strip() for line in lines if _HEADING_RE.match(line.strip())]
        tasks = [_TASK_RE.match(line) for line in lines]
        done = sum(1 for match in tasks if match and match.group(1).lower() == "x")
        total_tasks = sum(1 for match in tasks if match)
        non_empty = [line.strip() for line in lines if line.strip()]
        preview = headings[:HEADING_PREVIEW]
        return (
            f"Document: {raw}\n"
            f"Lines: {len(lines)}\n"
            f"Headings: {len(headings)}\n"
            f"Tasks: {done} done of {total_tasks}\n"
            f"First: {non_empty[0] if non_empty else '<empty>'}\n"
            f"Last: {non_empty[-1] if non_empty else '<empty>'}\n"
            f"Headings preview: {' | '.join(preview) if preview else '<none>'}"
        )

    log_path = {
        "type": "string",
        "description": "Log file path relative to the workspace",
    }
    doc_path = {
        "type": "string",
        "description": "Markdown or text file path relative to the workspace",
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
                "properties": {"path": log_path, "pattern": pattern_property},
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
                "properties": {"path": log_path},
                "required": ["path"],
            },
            runner=summarize_log,
            requires_confirmation=False,
        ),
        FunctionTool(
            name="search_doc",
            description="Find lines matching a substring in a Markdown or text document.",
            parameters={
                "type": "object",
                "properties": {"path": doc_path, "pattern": pattern_property},
                "required": ["path", "pattern"],
            },
            runner=search_doc,
            requires_confirmation=False,
        ),
        FunctionTool(
            name="summarize_doc",
            description="Summarize a document: line count, headings, tasks and edges.",
            parameters={
                "type": "object",
                "properties": {"path": doc_path},
                "required": ["path"],
            },
            runner=summarize_doc,
            requires_confirmation=False,
        ),
    ]
