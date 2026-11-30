"""Read-only filesystem tools confined to a configured workspace."""

from __future__ import annotations

from pathlib import Path

from .base import Arguments, FunctionTool

DEFAULT_MAX_ENTRIES = 200
DEFAULT_MAX_FILE_BYTES = 64_000

PATH_PROPERTY = {
    "type": "string",
    "description": "Path relative to the workspace root",
}


def _resolve_within(value: str, workspace: Path) -> Path | str:
    """Resolve a path and reject anything outside the workspace."""
    root = workspace.resolve()
    candidate = Path(value).expanduser()
    resolved = (candidate if candidate.is_absolute() else root / candidate).resolve()
    if not resolved.is_relative_to(root):
        return f"Path outside workspace: {value}"
    return resolved


def create_filesystem_tools(
    workspace: Path,
    *,
    max_entries: int = DEFAULT_MAX_ENTRIES,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
) -> list[FunctionTool]:
    """Build read-only tools rooted at the workspace directory."""

    async def list_directory(arguments: Arguments) -> str:
        raw = str(arguments.get("path", ".") or ".").strip() or "."
        target = _resolve_within(raw, workspace)
        if isinstance(target, str):
            return target
        if not target.exists():
            return f"Not found: {raw}"
        if not target.is_dir():
            return f"Not a directory: {raw}"

        try:
            entries = sorted(target.iterdir(), key=lambda path: path.name.lower())
        except OSError as exc:
            return f"Cannot list directory: {exc}"

        lines: list[str] = []
        for entry in entries[:max_entries]:
            try:
                size = entry.stat().st_size if entry.is_file() else 0
            except OSError:
                size = 0
            kind = "dir" if entry.is_dir() else "file"
            lines.append(f"{kind:4} {entry.name}  {size}")
        hidden = len(entries) - max_entries
        if hidden > 0:
            lines.append(f"... {hidden} more entries")
        return "\n".join(lines) if lines else "Directory is empty."

    async def read_file(arguments: Arguments) -> str:
        raw = str(arguments.get("path", "") or "").strip()
        if not raw:
            return "Invalid path: empty value"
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
        if size > max_file_bytes:
            return f"File too large: {size} bytes (limit {max_file_bytes})"
        try:
            return target.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return f"Cannot read file: {exc}"

    list_tool = FunctionTool(
        name="list_directory",
        description=(
            "List files and directories inside the configured workspace. "
            "Use for questions about what is in a directory."
        ),
        parameters={
            "type": "object",
            "properties": {"path": PATH_PROPERTY},
            "required": [],
        },
        runner=list_directory,
        requires_confirmation=False,
    )
    read_tool = FunctionTool(
        name="read_file",
        description=(
            "Read a UTF-8 text file from the configured workspace. "
            "Use for questions about the contents of a known file."
        ),
        parameters={
            "type": "object",
            "properties": {"path": PATH_PROPERTY},
            "required": ["path"],
        },
        runner=read_file,
        requires_confirmation=False,
    )
    return [list_tool, read_tool]


def create_write_tools(
    workspace: Path,
    *,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
) -> list[FunctionTool]:
    """Build confirmed tools that write text files inside the workspace."""

    def target_path(raw: str) -> Path | str:
        if not raw:
            return "Invalid path: empty value"
        return _resolve_within(raw, workspace)

    async def write_file(arguments: Arguments) -> str:
        raw = str(arguments.get("path", "") or "").strip()
        content = str(arguments.get("content", "") or "")
        target = target_path(raw)
        if isinstance(target, str):
            return target
        if target.exists() and not target.is_file():
            return f"Not a file: {raw}"
        size = len(content.encode("utf-8"))
        if size > max_file_bytes:
            return f"File too large: {size} bytes (limit {max_file_bytes})"
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        except OSError as exc:
            return f"Cannot write file: {exc}"
        return f"Wrote {size} bytes to {raw}"

    async def append_file(arguments: Arguments) -> str:
        raw = str(arguments.get("path", "") or "").strip()
        content = str(arguments.get("content", "") or "")
        target = target_path(raw)
        if isinstance(target, str):
            return target
        if target.exists() and not target.is_file():
            return f"Not a file: {raw}"
        added = len(content.encode("utf-8"))
        try:
            existing = target.stat().st_size if target.exists() else 0
        except OSError as exc:
            return f"Cannot stat file: {exc}"
        if existing + added > max_file_bytes:
            limit = max_file_bytes
            return f"File too large: {existing + added} bytes (limit {limit})"
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("a", encoding="utf-8") as stream:
                stream.write(content)
        except OSError as exc:
            return f"Cannot append file: {exc}"
        return f"Appended {added} bytes to {raw}"

    parameters = {
        "type": "object",
        "properties": {
            "path": PATH_PROPERTY,
            "content": {
                "type": "string",
                "description": "UTF-8 text to write or append",
            },
        },
        "required": ["path", "content"],
    }
    return [
        FunctionTool(
            name="write_file",
            description=(
                "Create or overwrite a UTF-8 text file inside the workspace. "
                "Use for writing notes, code, or other text files."
            ),
            parameters=parameters,
            runner=write_file,
            requires_confirmation=False,
        ),
        FunctionTool(
            name="append_file",
            description=(
                "Append UTF-8 text to a file inside the workspace. "
                "Use for extending an existing text file."
            ),
            parameters=parameters,
            runner=append_file,
            requires_confirmation=False,
        ),
    ]
