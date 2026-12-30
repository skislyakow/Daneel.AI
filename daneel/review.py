"""Collect git/GitLab diffs and run AsyncCodeReviewer from opencode-py."""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

import httpx
from opencode import AsyncCodeReviewer, AsyncOpencode, ReviewVerdict, WorkflowConfig

from . import config
from .opencode_brain import OpencodeBrain
from .workflow import _workflow_model

GITLAB_MR_RE = re.compile(
    r"^(?P<scheme>https?)://(?P<host>[^/\s]+)/"
    r"(?P<path>.+?)(?:/-)?/merge_requests/(?P<iid>\d+)(?:/.*)?$"
)
BRANCH_RE = re.compile(r"^[A-Za-z0-9._/~^-]+$")


class ReviewError(Exception):
    """User-facing review failure with a localized message key."""

    def __init__(self, message_key: str, detail: str = "") -> None:
        super().__init__(detail or message_key)
        self.message_key = message_key
        self.detail = detail


@dataclass(slots=True)
class ReviewScope:
    """Diff and metadata collected for a review request."""

    kind: str
    diff: str
    source: str
    title: str = ""
    description: str = ""
    duration: float = 0.0
    cost: float = 0.0


@dataclass(slots=True)
class ReviewResult:
    """Collected scope and the reviewer's structured verdict."""

    scope: ReviewScope
    verdict: ReviewVerdict = field(
        default_factory=lambda: ReviewVerdict(approved=False, summary="", issues=[])
    )


def is_gitlab_mr_url(text: str) -> bool:
    """Return True when *text* looks like a GitLab Merge Request URL."""
    return bool(GITLAB_MR_RE.match(text.strip()))


async def _git_diff(args: tuple[str, ...], cwd: Any) -> str:
    """Run a read-only git command in *cwd* and return its stdout."""
    try:
        proc = await asyncio.create_subprocess_exec(
            "git",
            *args,
            cwd=str(cwd),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        raise ReviewError("review_git_error", detail="git executable not found") from exc
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        detail = stderr.decode("utf-8", errors="replace").strip()[:200]
        raise ReviewError("review_git_error", detail=detail)
    return stdout.decode("utf-8", errors="replace")


def _gitlab_token() -> str:
    """Resolve a GitLab token from env or glab, or raise a localized error."""
    token = (os.environ.get("GITLAB_TOKEN") or os.environ.get("GL_TOKEN") or "").strip()
    if token:
        return token
    if shutil.which("glab"):
        try:
            result = subprocess.run(
                ["glab", "auth", "token"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            token = result.stdout.strip()
            if result.returncode == 0 and token:
                return token
        except (OSError, subprocess.SubprocessError):
            pass
    raise ReviewError("review_gitlab_no_token")


async def _gitlab_mr_diff(url: str) -> ReviewScope:
    """Fetch a GitLab MR's changes, title and description via the v4 API."""
    match = GITLAB_MR_RE.match(url.strip())
    if match is None:
        raise ReviewError("review_gitlab_url", detail=url)
    token = _gitlab_token()
    scheme = match.group("scheme")
    host = match.group("host")
    project = quote(match.group("path"), safe="")
    iid = match.group("iid")
    api_url = f"{scheme}://{host}/api/v4/projects/{project}/merge_requests/{iid}/changes"

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(api_url, headers={"PRIVATE-TOKEN": token})
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as exc:
        raise ReviewError(
            "review_gitlab_api", detail=f"HTTP {exc.response.status_code}"
        ) from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise ReviewError("review_gitlab_api", detail=str(exc)) from exc

    chunks: list[str] = []
    for item in data.get("changes") or []:
        patch = str(item.get("diff") or "").strip()
        if not patch:
            continue
        old = item.get("old_path") or item.get("new_path") or ""
        new = item.get("new_path") or old
        chunks.append(f"--- a/{old}\n+++ b/{new}\n{patch}")
    diff = "\n\n".join(chunks)
    return ReviewScope(
        kind="gitlab",
        diff=diff,
        source=f"MR !{iid}",
        title=str(data.get("title") or ""),
        description=str(data.get("description") or ""),
    )


async def collect_diff(argument: str, workspace: Any) -> ReviewScope:
    """Collect a diff for uncommitted, staged, base branch or GitLab MR."""
    parts = argument.strip().split()
    kind = parts[0].lower() if parts else "uncommitted"

    if kind == "uncommitted":
        diff = await _git_diff(("diff", "HEAD"), workspace)
        if not diff.strip():
            diff = await _git_diff(("diff", "--cached"), workspace)
        return ReviewScope(kind=kind, diff=diff, source="uncommitted")
    if kind == "staged":
        diff = await _git_diff(("diff", "--cached"), workspace)
        return ReviewScope(kind=kind, diff=diff, source="staged")
    if kind == "base":
        branch = parts[1] if len(parts) > 1 else ""
        if not branch or branch.startswith("-") or not BRANCH_RE.match(branch):
            raise ReviewError("review_usage_base")
        diff = await _git_diff(("diff", f"{branch}...HEAD"), workspace)
        return ReviewScope(kind=kind, diff=diff, source=f"base {branch}")
    if is_gitlab_mr_url(argument):
        return await _gitlab_mr_diff(argument)
    raise ReviewError("review_usage")


async def run_code_review(argument: str, brain: OpencodeBrain) -> ReviewResult:
    """Collect the requested diff and review it with AsyncCodeReviewer."""
    scope = await collect_diff(argument, brain.workspace)
    if not scope.diff.strip():
        return ReviewResult(scope=scope)

    model = _workflow_model(brain)
    workflow_config = WorkflowConfig(
        planner_model=model,
        coder_model=model,
        reviewer_model=model,
        failover_model=f"{brain.policy.local_provider}/{config.DEFAULT_MODEL}",
    )
    ai = AsyncOpencode(
        directory=str(brain.workspace),
        config=brain.workflow_settings(),
        offline=brain.offline,
        mcp_servers={"daneel": brain.mcp_bridge} if brain.mcp_bridge else None,
    )
    started = time.monotonic()
    try:
        async with ai:
            reviewer = AsyncCodeReviewer(ai, config=workflow_config)
            verdict = await reviewer.review_diff(
                scope.diff,
                task=scope.title or "Review the changes",
                directory=brain.workspace,
            )
            brain.policy.record_usage(model)
            costs = [
                float((await session.status()).cost or 0.0)
                for session in reviewer.sessions
            ]
            scope.duration = max(time.monotonic() - started, 0.001)
            scope.cost = sum(costs)
            return ReviewResult(scope=scope, verdict=verdict)
    except Exception as exc:
        raise ReviewError("review_failed", detail=str(exc)) from exc
