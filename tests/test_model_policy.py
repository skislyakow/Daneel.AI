from pathlib import Path

from daneel.model_policy import ModelCandidate, ModelPolicy
from daneel.storage import SessionStore


def _entry(provider: str, name: str, *, free: bool = True, tools: bool = True) -> dict:
    return {
        "providerID": provider,
        "id": name,
        "enabled": True,
        "status": "active",
        "capabilities": {"tools": tools},
        "cost": [{"input": 0, "output": 0}] if free else [{"input": 1, "output": 2}],
    }


def _catalog() -> list[dict]:
    return [
        _entry("opencode", "big-pickle"),
        _entry("opencode", "hy4-flash-free"),
        _entry("groq", "llama-3.3-70b-versatile"),
        _entry("groq", "paid-model", free=False),
        _entry("openrouter", "no-tools", tools=False),
        _entry("ollama", "qwen3.5:4b", free=False),
    ]


def test_local_desired_produces_single_local_candidate() -> None:
    policy = ModelPolicy(local_model="qwen3.5:4b")

    assert policy.plan("qwen2.5:1.5b", _catalog()) == [
        ModelCandidate("ollama", "qwen2.5:1.5b")
    ]


def test_web_desired_builds_provider_grouped_chain_ending_with_local() -> None:
    policy = ModelPolicy(local_model="qwen3.5:4b")

    chain = policy.plan("opencode/hy4-flash-free", _catalog())

    assert [candidate.id for candidate in chain] == [
        "opencode/hy4-flash-free",
        "groq/llama-3.3-70b-versatile",
        "ollama/qwen3.5:4b",
    ]


def test_provider_cooldown_skips_all_models_of_provider() -> None:
    policy = ModelPolicy(local_model="qwen3.5:4b")
    chain = policy.plan("opencode/hy4-flash-free", _catalog())

    policy.record_failure("opencode/hy4-flash-free", "quota")

    assert policy.is_cooling("opencode") is True
    assert policy.next_available(chain) == ModelCandidate(
        "groq", "llama-3.3-70b-versatile"
    )


def test_all_web_cooling_leaves_local_fallback() -> None:
    policy = ModelPolicy(local_model="qwen3.5:4b")
    chain = policy.plan("opencode/hy4-flash-free", _catalog())

    policy.record_failure("opencode/hy4-flash-free", "rate_limit")
    policy.record_failure("groq/llama-3.3-70b-versatile", "quota")

    assert policy.next_available(chain) == ModelCandidate("ollama", "qwen3.5:4b")


def test_daily_budget_from_storage_limits_provider(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "sessions.sqlite3")
    policy = ModelPolicy(local_model="qwen3.5:4b", daily_limit=2, store=store)
    chain = policy.plan("opencode/hy4-flash-free", _catalog())

    policy.record_usage("opencode/hy4-flash-free")
    policy.record_usage("opencode/big-pickle")
    assert store.model_usage_today("opencode") == (2, 0)

    assert policy.next_available(chain) == ModelCandidate(
        "groq", "llama-3.3-70b-versatile"
    )
    store.close()
