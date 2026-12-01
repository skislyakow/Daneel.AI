from daneel.config import HEAVY_MODEL, LIGHT_MODEL
from daneel.router import ModelRouter, listing_path


def test_router_prefers_light_model_for_simple_chat() -> None:
    router = ModelRouter()

    assert router.choose("Привет!") == LIGHT_MODEL
    assert router.choose("Скажи коротко, что такое Python") == LIGHT_MODEL


def test_listing_path_extraction() -> None:
    assert listing_path("Покажи содержимое Downloads") == "downloads"
    assert listing_path("что в текущей директории?") == "."


def test_router_prefers_heavy_model_for_tools_and_complex_tasks() -> None:
    router = ModelRouter()

    assert router.choose("Какая погода в Москве?") == HEAVY_MODEL
    assert router.choose("Прочитай README.md") == HEAVY_MODEL
    assert router.choose("Сравни эти два подхода и объясни подробно") == HEAVY_MODEL
    assert router.choose("Напиши функцию:\ndef foo(): pass") == HEAVY_MODEL
    assert router.choose("x" * 300) == HEAVY_MODEL
    assert router.choose("что в текущей директории?") == HEAVY_MODEL
    assert router.choose("где мы находимся?") == HEAVY_MODEL
    assert router.choose("pwd") == HEAVY_MODEL
    assert router.choose("еще раз покажи") == HEAVY_MODEL
    assert router.choose("а теперь ck.txt") == HEAVY_MODEL
    assert router.choose("еще раз содержимое") == HEAVY_MODEL
    assert router.choose("у тебя есть функционал смены модели?") == HEAVY_MODEL


def test_router_detects_tool_requests() -> None:
    router = ModelRouter()

    assert router.requires_tools("forecast?") is True
    assert router.requires_tools("Прогноз погоды на завтра") is True
    assert router.requires_tools("list files") is True
    assert router.requires_tools("read file README.md") is True
    assert router.requires_tools("Привет!") is False

    assert router.choose("forecast?") == HEAVY_MODEL


def test_choose_respects_manual_model_and_tool_requests() -> None:
    router = ModelRouter()

    assert (
        router.choose("forecast?", auto_route=False, manual_model=LIGHT_MODEL)
        == HEAVY_MODEL
    )
    assert (
        router.choose("Привет!", auto_route=False, manual_model=LIGHT_MODEL)
        == LIGHT_MODEL
    )


def test_router_ignores_generic_verbs_for_short_chat() -> None:
    router = ModelRouter()

    assert router.choose("покажи стих") == LIGHT_MODEL
    assert router.choose("открой разговор") == LIGHT_MODEL
    assert router.choose("в какой стране живут тигры?") == LIGHT_MODEL
    assert router.choose("что в этом слове?") == LIGHT_MODEL

    assert router.choose("покажи файлы проекта") == HEAVY_MODEL
    assert router.choose("что в текущей директории?") == HEAVY_MODEL
