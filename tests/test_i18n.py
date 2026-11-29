from daneel.i18n import (
    STRINGS,
    build_system_prompt,
    format_duration,
    resolve_reply_language,
    resolve_router_argument,
    resolve_think_argument,
    resolve_ui_language,
    t,
)


def test_locales_have_the_same_keys() -> None:
    assert set(STRINGS["en"]) == set(STRINGS["ru"])


def test_localized_toggle_arguments() -> None:
    assert resolve_think_argument("on", "en") is True
    assert resolve_think_argument("OFF", "en") is False
    assert resolve_think_argument("вкл", "ru") is True
    assert resolve_think_argument("выкл", "ru") is False
    assert resolve_think_argument("maybe", "en") is None

    assert resolve_router_argument("auto", "en") is True
    assert resolve_router_argument("manual", "en") is False
    assert resolve_router_argument("авто", "ru") is True
    assert resolve_router_argument("вручную", "ru") is False
    assert resolve_router_argument("unknown", "ru") is None


def test_format_duration() -> None:
    assert format_duration(2_340) == "2s"
    assert format_duration(65_000) == "1:05"
    assert format_duration(0) == "0s"


def test_resolve_ui_language() -> None:
    assert resolve_ui_language() == "en"
    assert resolve_ui_language("ru") == "ru"
    assert resolve_ui_language(None, "RU") == "ru"
    assert resolve_ui_language("fr") == "en"


def test_resolve_reply_language() -> None:
    assert resolve_reply_language() == "auto"
    assert resolve_reply_language("ru") == "ru"
    assert resolve_reply_language("invalid") == "auto"


def test_build_system_prompt_appends_reply_instruction() -> None:
    assert build_system_prompt("auto").endswith(
        "Reply in the same language as the user's message."
    )
    assert build_system_prompt("en").endswith("Reply in English.")
    assert build_system_prompt("ru").endswith("Reply in Russian.")


def test_translation_substitutes_placeholders() -> None:
    assert t("en", "lang_changed", language="RU") == "Interface language: RU"
    assert (
        t("ru", "unknown_command", command="foo")
        == "Неизвестная команда: foo. Введите / для списка."
    )
