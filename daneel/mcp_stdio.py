"""Stdio MCP server exposing Daneel's domain tools to OpenCode.

OpenCode spawns this module as a local MCP server. Running in a separate process
avoids background HTTP threads and extra asyncio loops inside the Textual app.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from .mcp_tools import build_domain_bridge
from .storage import SessionStore


def main() -> None:
    """Serve newline-delimited JSON-RPC requests on stdin/stdout."""
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    db_path = sys.argv[1] if len(sys.argv) > 1 else ":memory:"
    workspace = Path(sys.argv[2]) if len(sys.argv) > 2 else Path.cwd()
    store = SessionStore(db_path)
    bridge = build_domain_bridge(store, workspace)
    try:
        for line in sys.stdin:
            raw = line.strip()
            if not raw:
                continue
            try:
                request = json.loads(raw)
            except json.JSONDecodeError:
                response: Any = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": "Parse error"},
                }
            else:
                response = bridge.dispatch(request)
            sys.stdout.write(json.dumps(response, ensure_ascii=True) + "\n")
            sys.stdout.flush()
    finally:
        store.close()


if __name__ == "__main__":
    main()
