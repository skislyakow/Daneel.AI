import pytest

from daneel.cli import cli_confirmation
from daneel.confirmation import install_confirmation, render_arguments
from daneel.core import Conversation


def test_write_arguments_render_as_readable_preview() -> None:
    rendered = render_arguments(
        {"path": "notes.txt", "content": "line one\nline two"}, "en"
    )

    assert "Path: notes.txt" in rendered
    assert "Content preview:" in rendered
    assert "line one\nline two" in rendered
    assert "\\n" not in rendered


def test_long_preview_is_truncated() -> None:
    rendered = render_arguments(
        {"path": "notes.md", "content": "x" * 500}, "ru"
    )

    assert "Путь: notes.md" in rendered
    assert "обрезано" in rendered
    assert rendered.count("x") == 400


def test_non_write_arguments_stay_as_json() -> None:
    assert '"value": "hi"' in render_arguments({"value": "hi"}, "en")


@pytest.mark.parametrize(
    ("answer", "expected"),
    [("", True), ("y", True), ("yes", True), ("да", True), ("n", False), ("нет", False)],
)
async def test_cli_confirmation_decides_from_answer(answer: str, expected: bool) -> None:
    prompts: list[str] = []
    output: list[str] = []

    def input_fn(prompt: str) -> str:
        prompts.append(prompt)
        return answer

    confirm = cli_confirmation(
        "en", input_fn=input_fn, output_fn=output.append
    )

    assert await confirm("echo", {"value": "hi"}) is expected
    assert "echo" in prompts[0]
    assert '"value": "hi"' in prompts[0]
    assert "[Y/n]" in prompts[0]


async def test_cli_confirmation_reports_denial_in_interface_language() -> None:
    output: list[str] = []
    confirm = cli_confirmation(
        "ru", input_fn=lambda _: "n", output_fn=output.append
    )

    assert await confirm("echo", {"value": "hi"}) is False
    assert any("отклонён" in line for line in output)


async def test_install_confirmation_keeps_injected_callback() -> None:
    async def custom(name: str, arguments: dict) -> bool:
        return True

    conversation = Conversation(confirm=custom)
    install_confirmation(conversation, cli_confirmation("en"))
    assert conversation.confirm is custom

    conversation = Conversation()
    install_confirmation(conversation, cli_confirmation("en"))
    assert conversation.confirm is not None
