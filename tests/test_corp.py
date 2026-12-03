from pathlib import Path

from daneel.agents.corp import create_corp_tools
from daneel.tools import ToolRegistry


def registry_for(workspace: Path) -> ToolRegistry:
    return ToolRegistry(create_corp_tools(workspace))


async def test_search_log_finds_matching_lines(tmp_path: Path) -> None:
    (tmp_path / "app.log").write_text(
        "start\nERROR disk full\nwarn retry\nERROR done\n", encoding="utf-8"
    )

    result = await registry_for(tmp_path).call(
        "search_log", {"path": "app.log", "pattern": "error"}
    )

    assert "2: ERROR disk full" in result
    assert "4: ERROR done" in result


async def test_summarize_log_reports_counts(tmp_path: Path) -> None:
    (tmp_path / "app.log").write_text(
        "ERROR one\nwarn two\nall good\n", encoding="utf-8"
    )

    result = await registry_for(tmp_path).call("summarize_log", {"path": "app.log"})

    assert "Lines: 3" in result
    assert "ERROR lines: 1" in result
    assert "WARN lines: 1" in result


async def test_log_tools_reject_paths_outside_workspace(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside.log"
    outside.write_text("secret", encoding="utf-8")

    result = await registry_for(tmp_path).call(
        "search_log", {"path": str(outside), "pattern": "secret"}
    )

    assert result == f"Path outside workspace: {outside}"


async def test_search_doc_finds_matching_lines(tmp_path: Path) -> None:
    (tmp_path / "notes.md").write_text(
        "# Plan\nFirst task\nAnother task with TODO\n", encoding="utf-8"
    )

    result = await registry_for(tmp_path).call(
        "search_doc", {"path": "notes.md", "pattern": "task"}
    )

    assert "2: First task" in result
    assert "3: Another task with TODO" in result


async def test_summarize_doc_reports_headings_and_tasks(tmp_path: Path) -> None:
    (tmp_path / "notes.md").write_text(
        "# Plan\nIntro\n\n## Done\n- [x] first\n- [ ] second\n", encoding="utf-8"
    )

    result = await registry_for(tmp_path).call("summarize_doc", {"path": "notes.md"})

    assert "Lines: 6" in result
    assert "Headings: 2" in result
    assert "Tasks: 1 done of 2" in result
    assert "Headings preview: # Plan | ## Done" in result
    assert "First: # Plan" in result
    assert "Last: - [ ] second" in result


async def test_doc_tools_reject_unsupported_extensions(tmp_path: Path) -> None:
    (tmp_path / "data.bin").write_text("binary text", encoding="utf-8")

    result = await registry_for(tmp_path).call(
        "search_doc", {"path": "data.bin", "pattern": "binary"}
    )

    assert result.startswith("Unsupported file type:")


async def test_doc_tools_reject_paths_outside_workspace(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside.md"
    outside.write_text("secret", encoding="utf-8")

    result = await registry_for(tmp_path).call(
        "summarize_doc", {"path": str(outside)}
    )

    assert result == f"Path outside workspace: {outside}"
