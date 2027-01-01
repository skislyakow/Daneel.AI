"""Autonomous read-only heartbeat daemon driven by ~/.daneel/tasks.toml."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from . import config
from .config import TASKS_FILENAME, default_home_dir
from .core import Conversation
from .opencode_brain import OpencodeBrain

log = logging.getLogger(__name__)


@dataclass(slots=True)
class TaskSpec:
    """One periodic heartbeat task."""

    name: str
    prompt: str
    interval: int = 3600
    workspace: Path | None = None
    kind: str = "prompt"


def load_tasks(path: Path) -> list[TaskSpec]:
    """Parse [[tasks]] entries from a TOML file."""
    if not path.exists():
        return []
    try:
        import tomllib
    except ModuleNotFoundError as exc:  # pragma: no cover - Python 3.10 fallback
        raise RuntimeError("Daemon tasks require Python 3.11+ TOML support") from exc
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    tasks: list[TaskSpec] = []
    for item in data.get("tasks") or []:
        name = str(item.get("name") or "").strip()
        prompt = str(item.get("prompt") or "").strip()
        if not name or not prompt:
            continue
        workspace = item.get("workspace")
        tasks.append(
            TaskSpec(
                name=name,
                prompt=prompt,
                interval=max(1, int(item.get("interval", 3600))),
                workspace=Path(workspace).expanduser() if workspace else None,
                kind=str(item.get("kind") or "prompt"),
            )
        )
    return tasks


class Daemon:
    """Execute periodic tasks strictly in Plan / read-only mode."""

    def __init__(
        self,
        home_dir: Path | None = None,
        *,
        runner: Callable[[TaskSpec], Awaitable[str]] | None = None,
        now: Callable[[], float] = time.time,
    ) -> None:
        self.home_dir = Path(home_dir).expanduser() if home_dir else default_home_dir()
        self.tasks_path = self.home_dir / TASKS_FILENAME
        self.state_path = self.home_dir / "daemon_state.json"
        self.log_path = self.home_dir / "daemon.log"
        self._runner = runner or self._default_runner
        self._now = now

    def _load_state(self) -> dict[str, float]:
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            return {str(k): float(v) for k, v in data.items()} if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_state(self, state: dict[str, float]) -> None:
        self.home_dir.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

    async def _default_runner(self, task: TaskSpec) -> str:
        """Run a task through a Plan-mode OpencodeBrain without write rights."""
        from daneel.cli import cli_plan_notice
        from daneel.model_policy import ModelPolicy

        workspace = task.workspace or Path.cwd()
        brain = OpencodeBrain(
            mode="plan",
            workspace=workspace,
            policy=ModelPolicy(local_model=config.DEFAULT_MODEL),
            confirm=cli_plan_notice("en"),
        )
        try:
            chunks: list[str] = []
            async for event in Conversation(brain).stream_answer(task.prompt):
                chunks.append(event)
            return "".join(chunks).strip()
        finally:
            await brain.aclose()

    async def run_task(self, task: TaskSpec) -> str:
        result = await self._runner(task)
        self.home_dir.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"[{time.strftime('%Y-%m-%dT%H:%M:%S')}] {task.name}: {result}\n")
        log.info("Daemon task %s completed", task.name)
        return result

    async def run_once(self) -> list[str]:
        """Run all due tasks from tasks.toml once and persist last-run times."""
        tasks = load_tasks(self.tasks_path)
        state = self._load_state()
        current = self._now()
        results: list[str] = []
        for task in tasks:
            if current - state.get(task.name, 0.0) < task.interval:
                continue
            results.append(await self.run_task(task))
            state[task.name] = current
        if any(task.name in state for task in tasks):
            self._save_state(state)
        return results

    async def run_forever(self, poll_seconds: int = 60) -> None:
        """Poll tasks.toml periodically until cancelled."""
        while True:
            await self.run_once()
            await asyncio.sleep(max(1, poll_seconds))
