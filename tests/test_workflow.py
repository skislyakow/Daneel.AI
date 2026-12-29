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
        ) -> None:
            captured["client"] = client
            captured["directory"] = Path(directory)
            captured["config"] = config
            captured["on_stage"] = on_stage

        async def run(self, task: str) -> WorkflowResult:
            captured["task"] = task
            for name, iteration in (("planning", 0), ("coding", 1), ("reviewing", 1)):
                stages.append((name, iteration))
                captured["on_stage"](name, iteration)
            return sample_result()

    class FakeOpencode:
        def __init__(self, *, directory: Any, config: Any, offline: bool) -> None:
            captured["directory_arg"] = directory
            captured["server_config"] = config

        async def __aenter__(self) -> FakeOpencode:
            return self

        async def __aexit__(self, *args: object) -> None:
            captured["closed"] = True

    monkeypatch.setattr(workflow_module, "AsyncOpencode", FakeOpencode)
    monkeypatch.setattr(workflow_module, "AsyncDevWorkflow", FakeWorkflow)
    brain = OpencodeBrain(
        model="opencode/hy4-flash-free",
        workspace=tmp_path,
        opencode_factory=lambda: FakeAI(),
    )

    result = await run_dev_workflow("add greeting helper", brain, on_stage=lambda n, i: None)

    assert result.approved is True
    assert captured["task"] == "add greeting helper"
    assert captured["directory"] == tmp_path.resolve()
    assert Path(captured["directory_arg"]) == tmp_path.resolve()
    assert isinstance(captured["client"], FakeOpencode)
    assert "permissions" not in captured["server_config"]
    assert captured.get("closed") is True
    assert stages == [("planning", 0), ("coding", 1), ("reviewing", 1)]
    assert captured["config"].planner_model == "opencode/hy4-flash-free"
