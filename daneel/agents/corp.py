"""Tools for Daneel_Worker_Corp: logs, documents and email drafts in the workspace."""

from __future__ import annotations

import re
from pathlib import Path

from ..tools.base import Arguments, FunctionTool
from ..tools.filesystem import DEFAULT_MAX_FILE_BYTES, _resolve_within

MAX_MATCHES = 50
SUMMARY_LINES = 200
HEADING_PREVIEW = 10
DOC_SUFFIXES = frozenset({".md", ".txt"})
EMAIL_SOURCE_SUFFIXES = frozenset({".md", ".txt", ".log"})
DRAFT_FACTS = 10
_INVALID_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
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


def _safe_draft_name(subject: str, index: int = 0) -> str:
    """Build a safe filename from an email subject."""
    cleaned = _INVALID_FILENAME_RE.sub("-", subject).strip(" .-")
    cleaned = re.sub(r"-+", "-", cleaned)[:60].strip(" .-")
    if not cleaned or cleaned.upper() in _RESERVED_NAMES:
        cleaned = "email"
    suffix = f"-{index + 1}" if index else ""
    return f"{cleaned}{suffix}.md"


def _unique_draft_path(directory: Path, subject: str) -> Path:
    """Return a draft path that does not exist yet."""
    index = 0
    while True:
        candidate = directory / _safe_draft_name(subject, index)
        if not candidate.exists():
            return candidate
        index += 1


def _compose_email(
    subject: str, recipient: str, purpose: str, source: str, tone: str
) -> str:
    """Render a plain-text email draft with optional facts from a source file."""
    friendly = tone.lower() in {"friendly", "casual", "дружелюбно"}
    lines = [
        f"To: {recipient}",
        f"Subject: {subject}",
        "",
        f"Hello {recipient},",
        "",
        purpose or "Please find the key information below.",
        "",
    ]
    facts = [line.strip() for line in source.splitlines() if line.strip()][:DRAFT_FACTS]
    if facts:
        lines.append("Key points:")
        lines.extend(f"- {fact[:200]}" for fact in facts)
        lines.append("")
    lines.append("Kind regards," if friendly else "Best regards,")
    lines.append("Daneel")
    return "\n".join(lines).rstrip() + "\n"


def create_corp_tools(workspace: Path) -> list[FunctionTool]:
    """Build log, document and email-draft tools for the corp agent."""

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

    async def draft_email(arguments: Arguments) -> str:
        subject = str(arguments.get("subject", "") or "").strip()
        recipient = str(arguments.get("recipient", "") or "").strip()
        purpose = str(arguments.get("purpose", "") or "").strip()
        source_path = str(arguments.get("source_path", "") or "").strip()
        tone = str(arguments.get("tone", "") or "").strip()
        if not subject or not recipient:
            return "Invalid draft: subject and recipient are required"
        source = ""
        if source_path:
            content = _read_text(source_path, workspace, EMAIL_SOURCE_SUFFIXES)
            if _is_error(content):
                return str(content)
            source = str(content)
        drafts = workspace / "drafts"
        try:
            drafts.mkdir(parents=True, exist_ok=True)
            path = _unique_draft_path(drafts, subject)
            path.write_text(
                _compose_email(subject, recipient, purpose, source, tone),
                encoding="utf-8",
            )
        except OSError as exc:
            return f"Cannot write draft: {exc}"
        return f"Draft saved: {path}"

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
    email_parameters = {
        "type": "object",
        "properties": {
            "subject": {"type": "string", "description": "Email subject"},
            "recipient": {
                "type": "string",
                "description": "Recipient name or email address",
            },
            "purpose": {"type": "string", "description": "What the email should say"},
            "source_path": {
                "type": "string",
                "description": "Optional workspace .md, .txt or .log file with facts",
            },
            "tone": {
                "type": "string",
                "description": "formal (default) or friendly",
            },
        },
        "required": ["subject", "recipient", "purpose"],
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
        FunctionTool(
            name="draft_email",
            description="Write an email draft to workspace/drafts as Markdown.",
            parameters=email_parameters,
            runner=draft_email,
            requires_confirmation=False,
        ),
    ]
