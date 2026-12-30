from __future__ import annotations

from pathlib import Path
from typing import Any

from opencode import (
    ImplementationPlan,
    PlanStep,
    ReviewIssue,
    ReviewVerdict,
    WorkflowResult,
)

from daneel import workflow as workflow_module
from daneel.model_policy import ModelPolicy
from daneel.opencode_brain import OpencodeBrain
from daneel.workflow import build_workflow_config, run_dev_workflow


class FakeAI:
    async def __aenter__(self) -> FakeAI:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None


def sample_result() -> WorkflowResult:
    """Build a representative Planner/Coder/Reviewer result for tests."""
    return WorkflowResult(
        approved=True,
        plan=ImplementationPlan(
            summary="Add a greeting helper",
            files_to_modify=["daneel/greeting.py"],
            steps=[PlanStep(description="Create helper", target_files=["daneel/greeting.py"])],
            verification_commands=["uv run pytest -q"],
        ),
        diff="--- daneel/greeting.py\n+def greet() -> str:\n+    return 'hi'\n",
        review=ReviewVerdict(
            approved=True,
            summary="Looks good",
            issues=[ReviewIssue(severity="minor", file="daneel/greeting.py", line=1, description="Add docstring")],
        ),
        iterations=1,
        total_cost=0.0,
    )


def test_build_workflow_config_uses_selected_model() -> None:
    brain = OpencodeBrain(model="opencode/hy4-flash-free", opencode_factory=lambda: FakeAI())

    config = build_workflow_config(brain)

    assert config.planner_model == "opencode/hy4-flash-free"
    assert config.coder_model == "opencode/hy4-flash-free"
    assert config.reviewer_model == "opencode/hy4-flash-free"
    assert config.failover_model == "ollama/qwen3.5:4b"


async def test_run_dev_workflow_forwards_task_directory_and_stage_hook(
    monkeypatch: Any, tmp_path: Path
) -> None:
    captured: dict[str, Any] = {}
    stages: list[tuple[str, int]] = []

    class FakeWorkflow:
        def __init__(
            self,
            client: Any,
            *,
            directory: Any,
            config: Any,
            on_stage: Any,
            on_delta: Any = None,
            on_result: Any = None,
        ) -> None:
            captured["client"] = client
            captured["directory"] = Path(directory)
            captured["config"] = config
            captured["on_stage"] = on_stage
            captured["on_delta"] = on_delta
            captured["on_result"] = on_result

        async def run(self, task: str) -> WorkflowResult:
            captured["task"] = task
            for name, iteration in (("planning", 0), ("coding", 1), ("reviewing", 1)):
                stages.append((name, iteration))
                captured["on_stage"](name, iteration)
            return sample_result()

    class FakeOpencode:
        def __init__(
            self, *, directory: Any, config: Any, offline: bool, mcp_servers: Any = None
        ) -> None:
            captured["directory_arg"] = directory
            captured["server_config"] = config

        async def __aenter__(self) -> FakeOpencode:
            return self

        async def __aexit__(self, *args: object) -> None:
            captured["closed"] = True

    monkeypatch.setattr(workflow_module, "AsyncOpencode", FakeOpencode)
    monkeypatch.setattr(workflow_module, "StreamingDevWorkflow", FakeWorkflow)
    brain = OpencodeBrain(
        model="opencode/hy4-flash-free",
        workspace=tmp_path,
        opencode_factory=lambda: FakeAI(),
    )

    result = await run_dev_workflow(
        "add greeting helper",
        brain,
        on_stage=lambda n, i: None,
        on_delta=lambda s, t: None,
        on_result=lambda s, p: None,
    )

    assert result.approved is True
    assert captured["task"] == "add greeting helper"
    assert captured["directory"] == tmp_path.resolve()
    assert Path(captured["directory_arg"]) == tmp_path.resolve()
    assert isinstance(captured["client"], FakeOpencode)
    assert "permissions" not in captured["server_config"]
    assert captured.get("closed") is True
    assert stages == [("planning", 0), ("coding", 1), ("reviewing", 1)]
    assert captured["config"].planner_model == "opencode/hy4-flash-free"
    assert captured["on_delta"] is not None
    assert captured["on_result"] is not None


async def test_workflow_honors_daily_web_limit_and_records_usage(
    monkeypatch: Any, tmp_path: Path
) -> None:
    seen_configs: list[Any] = []

    class FakeWorkflow:
        def __init__(self, client: Any, *, directory: Any, config: Any, on_stage: Any, **kwargs: Any) -> None:
            seen_configs.append(config)
            self.on_stage = on_stage

        async def run(self, task: str) -> WorkflowResult:
            for name, iteration in (("planning", 0), ("coding", 1), ("reviewing", 1)):
                self.on_stage(name, iteration)
            return sample_result()

    class FakeOpencode:
        def __init__(self, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> FakeOpencode:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

    monkeypatch.setattr(workflow_module, "AsyncOpencode", FakeOpencode)
    monkeypatch.setattr(workflow_module, "StreamingDevWorkflow", FakeWorkflow)
    brain = OpencodeBrain(
        model="opencode/hy4-flash-free",
        workspace=tmp_path,
        policy=ModelPolicy(local_model="qwen3.5:4b", daily_limit=1),
        opencode_factory=lambda: FakeAI(),
    )

    await run_dev_workflow("first task", brain)
    assert brain.policy.requests_today("opencode") >= 3

    await run_dev_workflow("second task", brain)
    assert seen_configs[-1].planner_model == "ollama/qwen3.5:4b"


def test_filesystem_diff_captures_created_and_modified_files(tmp_path: Path) -> None:
    target = tmp_path / "hello.txt"
    target.write_text("old line\n", encoding="utf-8")
    before = workflow_module._snapshot_files(tmp_path)

    target.write_text("old line\nnew line\n", encoding="utf-8")
    created = tmp_path / "new.txt"
    created.write_text("created\n", encoding="utf-8")

    diff = workflow_module._filesystem_diff(tmp_path, before)

    assert " old line" in diff
    assert "+new line" in diff
    assert "+++ new.txt" in diff
    assert "+created" in diff


def test_delta_text_extracts_progress_from_events() -> None:
    class Event:
        def __init__(self, type_: str, props: dict[str, Any]) -> None:
            self.type = type_
            self.properties = props

    assert workflow_module._delta_text(Event("session.text.delta", {"delta": "plan"})) == "plan"
    assert "[tool write]" in workflow_module._delta_text(
        Event("session.tool.input.started", {"name": "write"})
    )
    assert workflow_module._delta_text(Event("session.step.started", {})) == ""
