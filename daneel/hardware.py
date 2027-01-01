"""Async adapter for llmfit hardware diagnostics and local model recommendations."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
from dataclasses import dataclass, field
from typing import Any

INSTALL_HINTS = (
    "winget install --exact --id AlexsJones.llmfit · "
    "brew install llmfit · "
    "uv tool install llmfit"
)
WARNING_FIT_LEVELS = frozenset({"Marginal", "Too Tight", "marginal", "too_tight"})
USE_CASES = frozenset({"coding", "general", "reasoning", "chat", "multimodal"})


@dataclass(frozen=True, slots=True)
class HardwareSummary:
    """Detected CPU/RAM/GPU profile."""

    cpu: str = ""
    ram_gb: float = 0.0
    gpu: str = ""
    vram_gb: float | None = None
    backend: str = ""
    raw: dict[str, Any] = field(default_factory=dict, repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class ModelFit:
    """One ranked model recommendation from llmfit."""

    name: str
    fit: str
    memory_required_gb: float = 0.0
    estimated_tps: float = 0.0
    ollama_name: str | None = None
    score: float = 0.0
    raw: dict[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @property
    def pull_tag(self) -> str:
        return self.ollama_name or self.name


@dataclass(frozen=True, slots=True)
class Recommendation:
    """Hardware summary plus ranked model fits."""

    system: HardwareSummary
    models: list[ModelFit]


@dataclass(frozen=True, slots=True)
class ModelCheck:
    """Compatibility check for one model."""

    model: str
    fit: str
    memory_required_gb: float = 0.0
    estimated_tps: float = 0.0
    ollama_name: str | None = None
    warning: str | None = None


def _as_float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _summary(data: dict[str, Any]) -> HardwareSummary:
    return HardwareSummary(
        cpu=str(data.get("cpu_name") or data.get("cpu") or ""),
        ram_gb=_as_float(data.get("total_ram_gb") or data.get("ram_gb")),
        gpu=str(data.get("gpu_name") or data.get("gpu") or ""),
        vram_gb=(
            _as_float(data["gpu_vram_gb"])
            if data.get("gpu_vram_gb") is not None
            else (
                _as_float(data["vram_gb"])
                if data.get("vram_gb") is not None
                else None
            )
        ),
        backend=str(data.get("backend") or ""),
        raw=data,
    )


def _model_fit(data: dict[str, Any]) -> ModelFit:
    return ModelFit(
        name=str(data.get("name") or data.get("ollama_name") or ""),
        fit=str(data.get("fit_level") or data.get("fit_label") or data.get("fit") or ""),
        memory_required_gb=_as_float(data.get("memory_required_gb")),
        estimated_tps=_as_float(data.get("estimated_tps")),
        ollama_name=(
            str(data["ollama_name"]) if data.get("ollama_name") else None
        ),
        score=_as_float(data.get("score")),
        raw=data,
    )


class HardwareAdvisor:
    """Run llmfit commands without blocking Daneel on missing or slow binaries."""

    def __init__(self, binary: str | None = None, *, timeout: float = 20.0) -> None:
        configured = binary or os.environ.get("DANEEL_LLMFIT_BIN")
        self.binary = configured or shutil.which("llmfit")
        self.timeout = timeout
        self.available = bool(self.binary)

    async def _run(self, *args: str) -> dict[str, Any] | None:
        if not self.binary:
            return None
        try:
            proc = await asyncio.create_subprocess_exec(
                self.binary,
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=self.timeout)
        except (OSError, asyncio.TimeoutError):
            return None
        if proc.returncode != 0:
            return None
        try:
            payload = json.loads(stdout.decode("utf-8", errors="replace"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        return payload if isinstance(payload, dict) else None

    async def recommend(
        self, use_case: str = "coding", limit: int = 8
    ) -> Recommendation | None:
        """Return ranked local models for *use_case*."""
        case = use_case.strip().lower()
        if case not in USE_CASES:
            case = "coding"
        payload = await self._run(
            "recommend", "--json", "--use-case", case, "--limit", str(max(1, min(limit, 50)))
        )
        if payload is None:
            return None
        system = _summary(payload.get("system") or {})
        models = [
            _model_fit(item)
            for item in (payload.get("models") or [])
            if isinstance(item, dict)
        ]
        return Recommendation(system=system, models=models)

    async def check_model(self, model_name: str) -> ModelCheck | None:
        """Check a single model's fit; strips the `ollama/` prefix for llmfit."""
        bare = model_name.strip()
        if bare.startswith("ollama/"):
            bare = bare[len("ollama/") :]
        if not bare:
            return None
        payload = await self._run("info", bare, "--json")
        if payload is None:
            return None
        candidate = payload.get("model")
        data: dict[str, Any] = candidate if isinstance(candidate, dict) else payload
        fit_item = _model_fit(data)
        fit = fit_item.fit or str(data.get("fit") or "")
        warning = None
        if fit in WARNING_FIT_LEVELS:
            warning = (
                f"{fit} · ~{fit_item.memory_required_gb:.1f} GB · "
                f"~{fit_item.estimated_tps:.1f} tok/s"
            )
        return ModelCheck(
            model=bare,
            fit=fit,
            memory_required_gb=fit_item.memory_required_gb,
            estimated_tps=fit_item.estimated_tps,
            ollama_name=fit_item.ollama_name,
            warning=warning,
        )

    async def doctor(self) -> HardwareSummary | None:
        """Return the detected hardware summary from `llmfit doctor --json`."""
        payload = await self._run("doctor", "--json")
        if payload is None:
            return None
        system_data = payload.get("system")
        data: dict[str, Any] = system_data if isinstance(system_data, dict) else payload
        return _summary(data)
