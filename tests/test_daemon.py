from pathlib import Path
from typing import Any

from daneel import daemon as daemon_module
from daneel.daemon import Daemon, TaskSpec, load_tasks


def test_load_tasks_reads_toml(tmp_path: Path) -> None:
    path = tmp_path / "tasks.toml"
    path.write_text(
        '[[tasks]]\nname = "morning"\nprompt = "Summarize open work"\ninterval = 120\n'
        '[[tasks]]\nname = "bad"\ninterval = 10\n',
        encoding="utf-8",
    )
    tasks = load_tasks(path)
    assert len(tasks) == 1
    assert tasks[0].name == "morning"
    assert tasks[0].interval == 120
    assert load_tasks(tmp_path / "missing.toml") == []


async def test_daemon_run_once_respects_interval_and_logs(
    monkeypatch: Any, tmp_path: Path
) -> None:
    (tmp_path / "tasks.toml").write_text(
        '[[tasks]]\nname = "ping"\nprompt = "Say ping"\ninterval = 60\n',
        encoding="utf-8",
    )
    calls: list[str] = []

    async def runner(task: TaskSpec) -> str:
        calls.append(task.name)
        return f"done: {task.prompt}"

    clock = [1000.0]
    daemon = Daemon(tmp_path, runner=runner, now=lambda: clock[0])

    assert await daemon.run_once() == ["done: Say ping"]
    assert calls == ["ping"]
    assert "done: Say ping" in (tmp_path / "daemon.log").read_text(encoding="utf-8")

    clock[0] += 30
    assert await daemon.run_once() == []
    assert calls == ["ping"]

    clock[0] += 60
    assert await daemon.run_once() == ["done: Say ping"]
    assert calls == ["ping", "ping"]


async def test_default_runner_uses_plan_mode(monkeypatch: Any, tmp_path: Path) -> None:
    captured: dict[str, Any] = {}

    class FakeBrain:
        def __init__(self, **kwargs: Any) -> None:
            captured.update(kwargs)

        async def aclose(self) -> None:
            pass

    class FakeConversation:
        def __init__(self, brain: Any) -> None:
            pass

        def stream_answer(self, text: str) -> Any:
            async def gen() -> Any:
                yield "read-only answer"

            return gen()

    monkeypatch.setattr(daemon_module, "OpencodeBrain", FakeBrain)
    monkeypatch.setattr(daemon_module, "Conversation", FakeConversation)
    daemon = Daemon(tmp_path)
    result = await daemon.run_task(TaskSpec(name="check", prompt="Inspect status"))

    assert result == "read-only answer"
    assert captured["mode"] == "plan"
