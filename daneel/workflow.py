"""Orchestration of the Planner -> Coder -> Reviewer workflow via opencode-py."""

from __future__ import annotations

import difflib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from opencode import (
    AsyncDevWorkflow,
    AsyncOpencode,
    ImplementationPlan,
    ReviewIssue,
    ReviewVerdict,
    ToolExecutor,
    WorkflowConfig,
    WorkflowResult,
)

from . import config
from .opencode_brain import OpencodeBrain

StageHook = Callable[[str, int], Any]
DeltaHook = Callable[[str, str], Any]
ResultHook = Callable[[str, Any], Any]

PLAN_PROMPT = (
    "You are the Planner. Break down the task into a concrete implementation "
    "plan. Only inspect files; do not modify anything.\n\nTask:\n{task}"
)
CODE_PROMPT = (
    "You are the Coder. Implement the plan in the working directory and run "
    "verification checks. Do not modify files outside the project directory.\n\n"
    "Task:\n{task}\n\nImplementation plan (JSON):\n{plan}"
)
REVIEW_PROMPT = (
    "You are the Reviewer. Inspect the diff below and return a verdict. "
    "Flag critical/major issues that must be fixed; minor issues are advisory.\n\n"
    "Task:\n{task}\n\nDiff:\n{diff}"
)
SKIP_DIRS = frozenset({".git", ".venv", "__pycache__", "node_modules", ".mypy_cache"})
MAX_SNAPSHOT_BYTES = 100_000
MAX_SNAPSHOT_FILES = 300
BLOCKING_SEVERITIES = frozenset({"critical", "major"})


def _workflow_model(brain: OpencodeBrain) -> str:
    """Respect the daily web limit and provider cooldowns before starting."""
    policy = brain.policy
    desired = brain._opencode_model()
    provider = desired.partition("/")[0] if "/" in desired else policy.local_provider
    if provider != policy.local_provider and (
        policy.is_cooling(provider)
        or policy.requests_today(provider) >= policy.daily_limit
    ):
        return f"{policy.local_provider}/{config.DEFAULT_MODEL}"
    return desired


def build_workflow_config(brain: OpencodeBrain) -> WorkflowConfig:
    """Keep the selected model across stages with local Ollama as final failover."""
    model = _workflow_model(brain)
    return WorkflowConfig(
        planner_model=model,
        coder_model=model,
        reviewer_model=model,
        failover_model=f"{brain.policy.local_provider}/{config.DEFAULT_MODEL}",
    )


def _session_kwargs(model: str | None, directory: Path) -> dict[str, Any]:
    kwargs: dict[str, Any] = {"model": model}
    if directory is not None:
        kwargs["directory"] = str(directory)
    return kwargs


def _snapshot_files(root: Path) -> dict[Path, str]:
    """Capture readable text files so diffs work outside git repositories."""
    result: dict[Path, str] = {}
    for path in root.rglob("*"):
        if len(result) >= MAX_SNAPSHOT_FILES:
            break
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if not path.is_file() or path.stat().st_size > MAX_SNAPSHOT_BYTES:
            continue
        try:
            result[path.resolve()] = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
    return result


def _filesystem_diff(root: Path, before: dict[Path, str]) -> str:
    """Build a unified diff from a snapshot taken before the coder ran."""
    after = _snapshot_files(root)
    chunks: list[str] = []
    for path in sorted(set(before) | set(after)):
        rel = path.relative_to(root.resolve()).as_posix()
        old = before.get(path)
        new = after.get(path)
        if old == new:
            continue
        if old is None and new is not None:
            body = "\n".join(f"+{line}" for line in new.splitlines())
            chunks.append(f"--- /dev/null\n+++ {rel}\n{body}")
        elif new is None and old is not None:
            body = "\n".join(f"-{line}" for line in old.splitlines())
            chunks.append(f"--- {rel}\n+++ /dev/null\n{body}")
        elif old is not None and new is not None:
            body = "\n".join(
                difflib.unified_diff(
                    old.splitlines(),
                    new.splitlines(),
                    fromfile=f"a/{rel}",
                    tofile=f"b/{rel}",
                    lineterm="",
                )
            )
            if body:
                chunks.append(body)
    return "\n\n".join(chunks)


def _empty_diff_verdict() -> ReviewVerdict:
    return ReviewVerdict(
        approved=False,
        summary="Empty diff",
        issues=[
            ReviewIssue(
                severity="critical",
                file="",
                description="No changes were produced by the coder.",
            )
        ],
    )


def _delta_text(event: Any) -> str:
    """Extract user-visible progress text from a typed OpenCode event."""
    props = getattr(event, "properties", None) or {}
    event_type = getattr(event, "type", "")
    if event_type in ("session.text.delta", "session.reasoning.delta"):
        return str(props.get("delta") or "")
    if event_type == "session.tool.input.started":
        return f"\n[tool {props.get('name', '')}] "
    if event_type == "session.tool.input.delta":
        return str(props.get("delta") or "")
    return ""


class StreamingDevWorkflow(AsyncDevWorkflow):
    """AsyncDevWorkflow with live deltas and a filesystem diff fallback."""

    def __init__(
        self,
        client: AsyncOpencode,
        *,
        directory: str | Path,
        config: WorkflowConfig | None = None,
        on_stage: StageHook | None = None,
        on_delta: DeltaHook | None = None,
        on_result: ResultHook | None = None,
    ) -> None:
        super().__init__(client, directory=directory, config=config, on_stage=on_stage)
        self.on_delta = on_delta
        self.on_result = on_result

    async def _emit_delta(self, stage: str, event: Any) -> None:
        text = _delta_text(event)
        if text and self.on_delta is not None:
            await self.on_delta(stage, text)

    async def _emit_result(self, stage: str, payload: Any) -> None:
        if self.on_result is not None:
            await self.on_result(stage, payload)

    async def run(self, task: str) -> WorkflowResult:
        """Execute Planner -> Coder -> Reviewer with streaming and diff fallback."""
        await self._stage("planning", 0)
        planner_session = await self._client.create_session(
            **_session_kwargs(self.config.planner_model, self.directory)
        )
        plan = await planner_session.prompt_structured(
            PLAN_PROMPT.format(task=task),
            ImplementationPlan,
            tool_executor=ToolExecutor.read_only(self.directory),
            failover_model=self.config.failover_model,
            on_event=lambda event: self._emit_delta("planning", event),
        )
        await self._emit_result("planning", plan)

        coder = await self._client.create_session(
            **_session_kwargs(self.config.coder_model, self.directory)
        )
        issues: list[ReviewIssue] = []
        diff = ""
        verdict = _empty_diff_verdict()
        approved = False
        iterations = 0
        sessions: list[Any] = [planner_session, coder]
        base_snapshot = _snapshot_files(self.directory)

        for iteration in range(self.config.max_iterations + 1):
            iterations = iteration + 1
            await self._stage("coding", iteration)
            plan_json = json.dumps(
                {
                    "summary": plan.summary,
                    "files_to_modify": plan.files_to_modify,
                    "steps": [step.model_dump() for step in plan.steps],
                    "verification_commands": plan.verification_commands,
                },
                indent=2,
            )
            prompt = CODE_PROMPT.format(task=task, plan=plan_json)
            if issues:
                prompt += "\n\nFix these blocking issues:\n" + json.dumps(
                    [issue.model_dump() for issue in issues], indent=2
                )
            await coder.prompt(
                prompt,
                tool_executor=ToolExecutor.safe_dev(self.directory),
                failover_model=self.config.failover_model,
                on_event=lambda event: self._emit_delta("coding", event),
            )
            diff = await coder.diff()
            if isinstance(diff, (list, tuple)):
                chunks = []
                for item in diff:
                    data = (
                        item
                        if isinstance(item, dict)
                        else {
                            "file": getattr(item, "file", ""),
                            "patch": getattr(item, "patch", ""),
                        }
                    )
                    if data.get("patch"):
                        chunks.append(
                            f"--- {data.get('file', '')}\n{str(data['patch']).strip()}"
                        )
                diff = "\n\n".join(chunks)
            if not str(diff).strip():
                diff = _filesystem_diff(self.directory, base_snapshot)
            diff = str(diff)
            await self._emit_result("coding", (diff, iteration))

            await self._stage("reviewing", iteration)
            if not diff.strip():
                verdict = _empty_diff_verdict()
            else:
                reviewer = await self._client.create_session(
                    **_session_kwargs(self.config.reviewer_model, self.directory)
                )
                sessions.append(reviewer)
                verdict = await reviewer.prompt_structured(
                    REVIEW_PROMPT.format(task=task, diff=diff),
                    ReviewVerdict,
                    tool_executor=ToolExecutor.read_only(self.directory),
                    failover_model=self.config.failover_model,
                    on_event=lambda event: self._emit_delta("reviewing", event),
                )
            await self._emit_result("reviewing", verdict)
            if verdict.approved or not any(
                issue.severity in BLOCKING_SEVERITIES for issue in verdict.issues
            ):
                approved = True
                break
            issues = [
                issue
                for issue in verdict.issues
                if issue.severity in BLOCKING_SEVERITIES
            ]

        total_cost = 0.0
        for session in sessions:
            try:
                total_cost += float((await session.status()).cost or 0.0)
            except Exception:  # noqa: BLE001 - cost is optional telemetry
                continue
        return WorkflowResult(
            approved=approved,
            plan=plan,
            diff=diff,
            review=verdict,
            iterations=iterations,
            total_cost=total_cost,
        )


async def run_dev_workflow(
    task: str,
    brain: OpencodeBrain,
    *,
    on_stage: StageHook | None = None,
    on_delta: DeltaHook | None = None,
    on_result: ResultHook | None = None,
    workflow_config: WorkflowConfig | None = None,
) -> WorkflowResult:
    """Run StreamingDevWorkflow in an isolated client without ask-permission races."""
    ai = AsyncOpencode(
        directory=str(brain.workspace),
        config=brain.workflow_settings(),
        offline=brain.offline,
        mcp_servers={"daneel": brain.mcp_bridge} if brain.mcp_bridge else None,
    )
    cfg = workflow_config or build_workflow_config(brain)
    model = cfg.planner_model or _workflow_model(brain)

    def counted_stage(name: str, iteration: int) -> Any:
        brain.policy.record_usage(model)
        return on_stage(name, iteration) if on_stage is not None else None

    async with ai:
        workflow = StreamingDevWorkflow(
            ai,
            directory=brain.workspace,
            config=cfg,
            on_stage=counted_stage,
            on_delta=on_delta,
            on_result=on_result,
        )
        return await workflow.run(task)
