from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import httpx
import pytest
from opencode import ReviewIssue, ReviewVerdict

from daneel import review as review_module
from daneel.model_policy import ModelPolicy
from daneel.opencode_brain import OpencodeBrain
from daneel.review import ReviewError, collect_diff, is_gitlab_mr_url, run_code_review

MR_URL = "https://gitlab.com/group/subgroup/project/-/merge_requests/42"


class FakeResponse:
    def __init__(self, data: dict[str, Any], status: int = 200) -> None:
        self._data = data
        self.status_code = status

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                f"HTTP {self.status_code}",
                request=httpx.Request("GET", "https://gitlab.com"),
                response=httpx.Response(self.status_code),
            )

    def json(self) -> dict[str, Any]:
        return self._data


class FakeAsyncClient:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.url = ""
        self.headers: dict[str, str] = {}

    async def __aenter__(self) -> FakeAsyncClient:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    async def get(self, url: str, headers: dict[str, str] | None = None) -> FakeResponse:
        self.url = url
        self.headers = headers or {}
        return self.response


def test_is_gitlab_mr_url() -> None:
    assert is_gitlab_mr_url(MR_URL)
    assert is_gitlab_mr_url("https://gitlab.example.org/a/b/-/merge_requests/7/diffs")
    assert not is_gitlab_mr_url("https://gitlab.com/group/project")
    assert not is_gitlab_mr_url("staged")


async def test_collect_diff_uncommitted_falls_back_to_cached(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[tuple[str, ...]] = []

    async def fake_git(args: tuple[str, ...], cwd: Any) -> str:
        calls.append(args)
        return "+cached" if args == ("diff", "--cached") else ""

    monkeypatch.setattr(review_module, "_git_diff", fake_git)

    scope = await collect_diff("", tmp_path)

    assert calls == [("diff", "HEAD"), ("diff", "--cached")]
    assert scope.diff == "+cached"
    assert scope.kind == "uncommitted"


async def test_collect_diff_staged_and_base(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[tuple[str, ...]] = []

    async def fake_git(args: tuple[str, ...], cwd: Any) -> str:
        calls.append(args)
        return "+line"

    monkeypatch.setattr(review_module, "_git_diff", fake_git)

    staged = await collect_diff("staged", tmp_path)
    base = await collect_diff("base main", tmp_path)

    assert staged.diff == "+line" and staged.source == "staged"
    assert base.source == "base main"
    assert calls == [("diff", "--cached"), ("diff", "main...HEAD")]
    with pytest.raises(ReviewError) as exc:
        await collect_diff("base", tmp_path)
    assert exc.value.message_key == "review_usage_base"
    with pytest.raises(ReviewError):
        await collect_diff("base --evil", tmp_path)


async def test_gitlab_mr_diff_with_nested_groups(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GITLAB_TOKEN", "secret-token")
    fake_client = FakeAsyncClient(
        FakeResponse(
            {
                "title": "Fix parser",
                "description": "Closes #1",
                "changes": [
                    {"old_path": "a.py", "new_path": "a.py", "diff": "+fixed"},
                    {"old_path": "", "new_path": "b.py", "diff": "+new"},
                ],
            }
        )
    )
    monkeypatch.setattr(review_module.httpx, "AsyncClient", lambda **kwargs: fake_client)

    scope = await collect_diff(MR_URL, Path.cwd())

    assert fake_client.url == (
        "https://gitlab.com/api/v4/projects/group%2Fsubgroup%2Fproject"
        "/merge_requests/42/changes"
    )
    assert fake_client.headers == {"PRIVATE-TOKEN": "secret-token"}
    assert scope.title == "Fix parser"
    assert scope.source == "MR !42"
    assert "+++ b/a.py\n+fixed" in scope.diff
    assert "+++ b/b.py\n+new" in scope.diff


async def test_gitlab_token_and_api_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITLAB_TOKEN", raising=False)
    monkeypatch.delenv("GL_TOKEN", raising=False)
    monkeypatch.setattr(review_module.shutil, "which", lambda name: None)
    with pytest.raises(ReviewError) as missing:
        await collect_diff(MR_URL, Path.cwd())
    assert missing.value.message_key == "review_gitlab_no_token"

    monkeypatch.setenv("GL_TOKEN", "from-gl-token")
    fake_client = FakeAsyncClient(FakeResponse({"message": "404"}, status=404))
    monkeypatch.setattr(review_module.httpx, "AsyncClient", lambda **kwargs: fake_client)
    with pytest.raises(ReviewError) as failed:
        await collect_diff(MR_URL, Path.cwd())
    assert failed.value.message_key == "review_gitlab_api"
    assert "404" in failed.value.detail


class FakeAI:
    async def __aenter__(self) -> FakeAI:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None


async def test_run_code_review_uses_async_code_reviewer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    captured: dict[str, Any] = {}

    class FakeReviewer:
        def __init__(self, client: Any, *, config: Any) -> None:
            captured["config"] = config
            self.sessions: list[Any] = []

        async def review_diff(
            self, diff: str, *, task: str = "", directory: Any = None
        ) -> ReviewVerdict:
            captured["diff"] = diff
            captured["task"] = task
            captured["directory"] = directory
            return ReviewVerdict(
                approved=False,
                summary="Needs fix",
                issues=[
                    ReviewIssue(
                        severity="critical",
                        file="a.py",
                        line=3,
                        description="Bug",
                        suggestion="Fix it",
                    )
                ],
            )

    monkeypatch.setattr(review_module, "AsyncOpencode", lambda **kwargs: FakeAI())
    monkeypatch.setattr(review_module, "AsyncCodeReviewer", FakeReviewer)

    async def fake_collect(argument: str, workspace: Any) -> review_module.ReviewScope:
        return review_module.ReviewScope(
            kind="uncommitted", diff="+line", source="uncommitted", title="Fix parser"
        )

    monkeypatch.setattr(review_module, "collect_diff", fake_collect)
    brain = OpencodeBrain(
        model="qwen3.5:4b",
        workspace=tmp_path,
        policy=ModelPolicy(local_model="qwen3.5:4b", daily_limit=5),
        opencode_factory=lambda: FakeAI(),
    )

    result = await run_code_review("", brain)

    assert result.verdict.approved is False
    assert result.verdict.issues[0].severity == "critical"
    assert captured["diff"] == "+line"
    assert captured["task"] == "Fix parser"
    assert captured["directory"] == tmp_path
    assert captured["config"].reviewer_model == "ollama/qwen3.5:4b"
    assert result.scope.duration > 0
    assert brain.policy.requests_today("ollama") >= 1


async def test_empty_diff_skips_llm(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    called: list[str] = []

    class ForbiddenReviewer:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            called.append("init")

    monkeypatch.setattr(review_module, "AsyncCodeReviewer", ForbiddenReviewer)

    async def fake_collect(argument: str, workspace: Any) -> review_module.ReviewScope:
        return review_module.ReviewScope(kind="uncommitted", diff="", source="uncommitted")

    monkeypatch.setattr(review_module, "collect_diff", fake_collect)
    brain = OpencodeBrain(model="qwen3.5:4b", opencode_factory=lambda: FakeAI())

    result = await run_code_review("", brain)

    assert called == []
    assert result.verdict.summary == ""
