from daneel.agents import CORP_AGENT, DaneelRouter, GENERAL_AGENT, HOME_AGENT
from daneel.config import HEAVY_MODEL
from daneel.core import Conversation, OllamaClient


def test_router_routes_notes_to_home() -> None:
    router = DaneelRouter()

    assert router.route("Запомни, что у меня встреча в среду") == HOME_AGENT
    assert router.route("напомни мне купить молоко") == HOME_AGENT
    assert router.route("где мои заметки?") == HOME_AGENT


def test_home_agent_forces_heavy_model() -> None:
    conversation = Conversation(OllamaClient())

    conversation.select_model("запомни встречу")

    assert conversation.active_agent == HOME_AGENT
    assert conversation.client.model == HEAVY_MODEL


def test_router_routes_log_questions_to_corp() -> None:
    router = DaneelRouter()

    assert router.route("найди ошибки в app.log") == CORP_AGENT
    assert router.route("покажи warnings в журнале") == CORP_AGENT
    assert router.route("сделай сводку документа notes.md") == CORP_AGENT
    assert router.route("напиши письмо команде") == CORP_AGENT


def test_router_routes_other_messages_to_general() -> None:
    router = DaneelRouter()

    assert router.route("Привет!") == GENERAL_AGENT
    assert router.route("что в текущей директории?") == GENERAL_AGENT
    assert router.route("покажи файл note.txt") == GENERAL_AGENT
