from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from daneel import hardware as hardware_module
from daneel.core import Conversation
from daneel.hardware import (
    HardwareAdvisor,
    HardwareSummary,
    ModelCheck,
    ModelFit,
    Recommendation,
)
from daneel.mcp_tools import build_domain_bridge
from daneel.opencode_brain import OpencodeBrain
from daneel.storage import SessionStore
from daneel.tui import DaneelApp
from tests.test_mcp_tools import _call
from tests.test_tui import capture_notifications

RECOMMEND_JSON = {
    "system": {
        "cpu_name": "AMD Ryzen 9",
        "total_ram_gb": 32.0,
        "gpu_name": "NVIDIA RTX 4070",
        "gpu_vram_gb": 12.0,
        "backend": "CUDA",
    },
    "models": [
        {
            "name": "Qwen/Qwen3-8B",
            "fit_level": "Good",
            "memory_required_gb": 6.4,
            "estimated_tps": 42.5,
            "ollama_name": "qwen3:8b",
            "score": 88.0,
        }
    ],
}
INFO_JSON = {
    "name": "qwen3.5:4b",
    "fit_level": "Marginal",
    "memory_required_gb": 14.2,
    "estimated_tps": 8.3,
    "ollama_name": "qwen3.5:4b",
}
DOCTOR_JSON = {
    "cpu_name": "AMD Ryzen 9",
    "total_ram_gb": 32.0,
    "gpu_name": "NVIDIA RTX 4070",
    "gpu_vram_gb": 12.0,
    "backend": "CUDA",
}


class FakeProcess:
    def __init__(self, stdout: dict[str, Any], returncode: int = 0) -> None:
        self._stdout = json.dumps(stdout).encode("utf-8")
        self.returncode = returncode

    async def communicate(self) -> tuple[bytes, bytes]:
        return self._stdout, b""

    def kill(self) -> None:
        return None


def _install_fake_subprocess(
    monkeypatch: Any, calls: list[tuple[str, ...]], *, timeout: bool = False
) -> None:
    async def fake_exec(binary: str, *args: str, **kwargs: Any) -> FakeProcess:
        calls.append(args)
        if timeout:
            raise asyncio.TimeoutError
        subcommand = args[0]
        payload = {
            "recommend": RECOMMEND_JSON,
            "info": INFO_JSON,
            "doctor": DOCTOR_JSON,
        }[subcommand]
        return FakeProcess(payload)

    monkeypatch.setattr(hardware_module.asyncio, "create_subprocess_exec", fake_exec)


def test_advisor_graceful_when_llmfit_missing(monkeypatch: Any) -> None:
    monkeypatch.delenv("DANEEL_LLMFIT_BIN", raising=False)
    monkeypatch.setattr(hardware_module.shutil, "which", lambda name: None)
    advisor = HardwareAdvisor()
    assert advisor.available is False
    assert asyncio.run(advisor.recommend()) is None
    assert asyncio.run(advisor.check_model("qwen3.5:4b")) is None
    assert asyncio.run(advisor.doctor()) is None


async def test_recommend_info_doctor_parse_json(monkeypatch: Any) -> None:
    calls: list[tuple[str, ...]] = []
    _install_fake_subprocess(monkeypatch, calls)
    advisor = HardwareAdvisor("/usr/bin/llmfit")

    rec = await advisor.recommend("coding", limit=8)
    assert rec is not None
    assert rec.system.cpu == "AMD Ryzen 9"
    assert rec.system.vram_gb == 12.0
    assert rec.models[0].pull_tag == "qwen3:8b"
    assert calls[0] == ("recommend", "--json", "--use-case", "coding", "--limit", "8")

    check = await advisor.check_model("ollama/qwen3.5:4b")
    assert check is not None
    assert calls[1] == ("info", "qwen3.5:4b", "--json")
    assert check.fit == "Marginal"
    assert check.warning and "14.2 GB" in check.warning

    doctor = await advisor.doctor()
    assert doctor is not None and doctor.backend == "CUDA"


async def test_subprocess_timeout_is_handled(monkeypatch: Any) -> None:
    _install_fake_subprocess(monkeypatch, [], timeout=True)
    advisor = HardwareAdvisor("/usr/bin/llmfit", timeout=0.01)
    assert await advisor.doctor() is None


async def test_mcp_hardware_recommend_models(monkeypatch: Any, tmp_path: Path) -> None:
    calls: list[tuple[str, ...]] = []
    _install_fake_subprocess(monkeypatch, calls)
    advisor = HardwareAdvisor("/usr/bin/llmfit")
    store = SessionStore(tmp_path / "sessions.sqlite3")
    bridge = build_domain_bridge(store, tmp_path, hardware=advisor)

    result = _call(bridge, "hardware_recommend_models", {"use_case": "coding"})
    assert "AMD Ryzen 9" in result
    assert "qwen3:8b" in result
    assert "42.5 tok/s" in result
    store.close()


async def test_tui_recommend_panel(monkeypatch: Any) -> None:
    from daneel import tui as tui_module

    recommendation = Recommendation(
        system=HardwareSummary(cpu="AMD Ryzen 9", ram_gb=32.0, gpu="RTX 4070", vram_gb=12.0),
        models=[
            ModelFit(
                name="Qwen/Qwen3-8B",
                fit="Good",
                memory_required_gb=6.4,
                estimated_tps=42.5,
                ollama_name="qwen3:8b",
            )
        ],
    )

    async def fake_recommend(self: Any, use_case: str = "coding", limit: int = 8) -> Recommendation:
        return recommendation

    monkeypatch.setattr(
        tui_module.HardwareAdvisor,
        "__init__",
        lambda self, *args, **kwargs: setattr(self, "available", True),
    )
    monkeypatch.setattr(tui_module.HardwareAdvisor, "recommend", fake_recommend)
    brain = OpencodeBrain(model="qwen3.5:4b", opencode_factory=lambda: None)
    app = DaneelApp(Conversation(brain))

    async with app.run_test() as pilot:
        await pilot.press(*"/recommend coding")
        await pilot.press("enter")
        await pilot.pause()
        panels = list(app.query(".recommend-panel"))
        assert len(panels) == 1
        assert "qwen3:8b" in str(panels[0].content)


async def test_tui_recommend_missing_hint(monkeypatch: Any) -> None:
    from daneel import tui as tui_module

    class MissingAdvisor:
        available = False

    monkeypatch.setattr(tui_module, "HardwareAdvisor", MissingAdvisor)
    app2 = DaneelApp(Conversation(OpencodeBrain(model="qwen3.5:4b", opencode_factory=lambda: None)))
    notices = capture_notifications(monkeypatch, app2)
    async with app2.run_test() as pilot:
        await pilot.press(*"/recommend")
        await pilot.press("enter")
        await pilot.pause()
        assert any("winget install" in text for text in notices)


async def test_tui_model_warns_on_marginal_fit(monkeypatch: Any) -> None:
    from daneel import tui as tui_module

    async def fake_check(self: Any, model_name: str) -> ModelCheck | None:
        return ModelCheck(
            model=model_name,
            fit="Marginal",
            memory_required_gb=14.2,
            estimated_tps=8.3,
            warning="Marginal · ~14.2 GB · ~8.3 tok/s",
        )

    monkeypatch.setattr(tui_module.HardwareAdvisor, "__init__", lambda self, *a, **k: None)
    monkeypatch.setattr(tui_module.HardwareAdvisor, "available", True, raising=False)
    monkeypatch.setattr(tui_module.HardwareAdvisor, "check_model", fake_check)

    brain = OpencodeBrain(model="qwen3.5:4b", opencode_factory=lambda: None)
    app = DaneelApp(Conversation(brain))
    notices = capture_notifications(monkeypatch, app)

    async with app.run_test() as pilot:
        await pilot.press(*"/model qwen3.5:4b")
        await pilot.press("enter")
        await pilot.pause()
        assert brain.model == "qwen3.5:4b"
        assert any("Marginal" in text and "14.2 GB" in text for text in notices)
