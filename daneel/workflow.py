"""Orchestration of the Planner -> Coder -> Reviewer workflow via opencode-py."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from opencode import AsyncDevWorkflow, AsyncOpencode, WorkflowConfig, WorkflowResult

from . import config
from .opencode_brain import OpencodeBrain

StageHook = Callable[[str, int], Any]


def build_workflow_config(brain: OpencodeBrain) -> WorkflowConfig:
    """Keep the selected model across stages with local Ollama as final failover."""
    model = brain._opencode_model()
    return WorkflowConfig(
        planner_model=model,
        coder_model=model,
        reviewer_model=model,
        failover_model=f"{brain.policy.local_provider}/{config.DEFAULT_MODEL}",
    )


async def run_dev_workflow(
    task: str,
    brain: OpencodeBrain,
    *,
    on_stage: StageHook | None = None,
    workflow_config: WorkflowConfig | None = None,
) -> WorkflowResult:
    """Run AsyncDevWorkflow in the brain's workspace and return its result."""
    ai = AsyncOpencode(
        directory=str(brain.workspace),
        config=brain.workflow_settings(),
        offline=brain.offline,
    )
    async with ai:
        workflow = AsyncDevWorkflow(
            ai,
            directory=brain.workspace,
            config=workflow_config or build_workflow_config(brain),
            on_stage=on_stage,
        )
        return await workflow.run(task)
