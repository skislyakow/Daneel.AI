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

async def test_draft_email_writes_markdown_with_source_facts(tmp_path: Path) -> None:
    (tmp_path / "report.md").write_text(
        "Release is ready\nERROR disk full\n", encoding="utf-8"
    )

    result = await registry_for(tmp_path).call(
        "draft_email",
        {
            "subject": "Report: Q1",
            "recipient": "team@example.com",
            "purpose": "Send the status update",
            "source_path": "report.md",
        },
    )

    assert result.startswith("Draft saved:")
    draft = (tmp_path / "drafts" / "Report- Q1.md").read_text(encoding="utf-8")
    assert "To: team@example.com" in draft
    assert "Subject: Report: Q1" in draft
    assert "Send the status update" in draft
    assert "- Release is ready" in draft
    assert "- ERROR disk full" in draft
    assert "Best regards," in draft


async def test_draft_email_supports_friendly_tone(tmp_path: Path) -> None:
    await registry_for(tmp_path).call(
        "draft_email",
        {
            "subject": "Weekly update",
            "recipient": "Alex",
            "purpose": "Share progress",
            "tone": "friendly",
        },
    )

    draft = (tmp_path / "drafts" / "Weekly update.md").read_text(encoding="utf-8")
    assert "Kind regards," in draft


async def test_draft_email_does_not_overwrite_existing_draft(tmp_path: Path) -> None:
    arguments = {
        "subject": "Weekly",
        "recipient": "team@example.com",
        "purpose": "Status",
    }

    await registry_for(tmp_path).call("draft_email", arguments)
    second = await registry_for(tmp_path).call("draft_email", arguments)

    assert "Weekly-2.md" in second
    assert (tmp_path / "drafts" / "Weekly.md").exists()
    assert (tmp_path / "drafts" / "Weekly-2.md").exists()


async def test_draft_email_rejects_bad_source(tmp_path: Path) -> None:
    outside = tmp_path.parent / "secret.md"
    outside.write_text("secret", encoding="utf-8")
    (tmp_path / "data.bin").write_text("binary", encoding="utf-8")

    registry = registry_for(tmp_path)
    arguments = {
        "subject": "Report",
        "recipient": "team@example.com",
        "purpose": "Status",
    }

    outside_result = await registry.call(
        "draft_email", {**arguments, "source_path": str(outside)}
    )
    assert outside_result == f"Path outside workspace: {outside}"

    binary_result = await registry.call(
        "draft_email", {**arguments, "source_path": "data.bin"}
    )
    assert binary_result.startswith("Unsupported file type:")
