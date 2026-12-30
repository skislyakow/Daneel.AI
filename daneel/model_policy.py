"""Failover policy for free web models with local Ollama as the final fallback."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from . import config

DEFAULT_PROVIDER_PRIORITY = (
    "opencode",
    "openrouter",
    "google",
    "groq",
    "cerebras",
    "cloudflare",
)
FAILURE_COOLDOWNS = {
    "rate_limit": 900,
    "quota": 900,
    "auth": 3600,
    "unavailable": 300,
    "unknown": 120,
}
DEFAULT_DAILY_LIMIT = 50
FAILURE_KINDS = frozenset(FAILURE_COOLDOWNS)


@dataclass(frozen=True, slots=True)
class ModelCandidate:
    """A selectable provider/model pair."""

    provider: str
    model: str

    @property
    def id(self) -> str:
        return f"{self.provider}/{self.model}"


def _as_dict(item: Any) -> dict[str, Any]:
    if isinstance(item, dict):
        return item
    dump = getattr(item, "model_dump", None)
    return dump() if callable(dump) else {}


def _is_free(info: dict[str, Any]) -> bool:
    """Return True when the catalog explicitly lists zero input/output cost."""
    cost = info.get("cost")
    if isinstance(cost, list):
        if not cost or not isinstance(cost[0], dict):
            return False
        entry = cost[0]
    elif isinstance(cost, dict):
        entry = cost
    else:
        return False
    return entry.get("input") == 0 and entry.get("output") == 0


@dataclass(slots=True)
class ModelPolicy:
    """Build an ordered fallback chain and cool down exhausted providers."""

    local_provider: str = "ollama"
    local_model: str = config.DEFAULT_MODEL
    provider_priority: tuple[str, ...] = DEFAULT_PROVIDER_PRIORITY
    daily_limit: int = DEFAULT_DAILY_LIMIT
    store: Any = None
    clock: Callable[[], float] = field(default=time.monotonic, repr=False, compare=False)
    _cooldowns: dict[str, float] = field(default_factory=dict)
    _usage: dict[str, int] = field(default_factory=dict)

    def _provider(self, model_id: str) -> str:
        return model_id.partition("/")[0] if "/" in model_id else self.local_provider

    def _bare_local(self, desired: str) -> str:
        if desired.startswith(f"{self.local_provider}/"):
            return desired.split("/", 1)[1]
        return desired if "/" not in desired else self.local_model

    def is_local(self, desired: str) -> bool:
        """Return True for a local model name or an ollama/ identifier."""
        return "/" not in desired or desired.startswith(f"{self.local_provider}/")

    def local_candidate(self, desired: str = "") -> ModelCandidate:
        """Return the final local fallback candidate."""
        return ModelCandidate(self.local_provider, self._bare_local(desired))

    def web_candidates(self, models: list[Any]) -> list[ModelCandidate]:
        """Pick one free, tool-capable web model per available provider."""
        grouped: dict[str, list[tuple[dict[str, Any], str]]] = {}
        for item in models:
            info = _as_dict(item)
            provider = info.get("providerID")
            model_id = info.get("id")
            if not provider or not model_id or provider == self.local_provider:
                continue
            if info.get("enabled") is False or not _is_free(info):
                continue
            if not (info.get("capabilities") or {}).get("tools", False):
                continue
            grouped.setdefault(provider, []).append((info, model_id))

        ordered = sorted(
            grouped,
            key=lambda p: (
                self.provider_priority.index(p)
                if p in self.provider_priority
                else len(self.provider_priority),
                p,
            ),
        )
        candidates: list[ModelCandidate] = []
        for provider in ordered:
            options = grouped[provider]
            options.sort(
                key=lambda pair: (
                    pair[0].get("status") != "active",
                    not (pair[0].get("capabilities") or {}).get("tools", False),
                    "free" not in pair[1].lower(),
                    pair[1],
                )
            )
            candidates.append(ModelCandidate(provider, options[0][1]))
        return candidates

    def plan(self, desired: str, models: list[Any]) -> list[ModelCandidate]:
        """Build the failover chain for the requested model."""
        local = self.local_candidate(desired)
        if self.is_local(desired):
            return [local]
        web = self.web_candidates(models)
        desired_candidate = ModelCandidate(*desired.split("/", 1))
        chain = [desired_candidate]
        chain.extend(
            candidate for candidate in web if candidate.provider != desired_candidate.provider
        )
        chain.append(local)
        return chain

    def is_cooling(self, provider: str) -> bool:
        return self._cooldowns.get(provider, 0.0) > self.clock()

    def cooldown_remaining(self, provider: str) -> float:
        return max(0.0, self._cooldowns.get(provider, 0.0) - self.clock())

    def requests_today(self, provider: str) -> int:
        if self.store is not None:
            return self.store.model_usage_today(provider)[0]
        return self._usage.get(provider, 0)

    def record_failure(self, model_id: str, kind: str = "unknown") -> None:
        """Cool down the provider of a failed web model; never cool down local."""
        provider = self._provider(model_id)
        if provider == self.local_provider:
            return
        seconds = FAILURE_COOLDOWNS.get(kind, FAILURE_COOLDOWNS["unknown"])
        self._cooldowns[provider] = self.clock() + seconds

    def record_usage(self, model_id: str, tokens: int = 0) -> None:
        provider = self._provider(model_id)
        if self.store is not None:
            self.store.record_model_usage(provider, tokens)
        else:
            self._usage[provider] = self._usage.get(provider, 0) + 1

    def next_available(
        self, chain: list[ModelCandidate], *, exclude: tuple[str, ...] = ()
    ) -> ModelCandidate | None:
        """Return the next usable candidate, always allowing the local fallback."""
        for candidate in chain:
            if candidate.id in exclude:
                continue
            if candidate.provider == self.local_provider:
                return candidate
            if self.is_cooling(candidate.provider):
                continue
            if self.requests_today(candidate.provider) >= self.daily_limit:
                continue
            return candidate
        return None
