from daneel.encoding import repair_arguments, repair_mojibake


def test_repair_mojibake_restores_utf8_read_as_cp1251() -> None:
    assert repair_mojibake("РџСЂРѕРІРµСЂРєР° MCP РІ TUI") == "Проверка MCP в TUI"
    assert (
        repair_mojibake("Р’СЃС‚СЂРµС‡Р° РЅР° РќРѕРІС‹Р№ РіРѕРґ")
        == "Встреча на Новый год"
    )


def test_repair_mojibake_keeps_clean_text() -> None:
    for text in ("Проверка MCP в TUI", "Купить каптоприл", "Hello, world", ""):
        assert repair_mojibake(text) == text


def test_repair_arguments_walks_nested_structures() -> None:
    payload = {
        "title": "РџСЂРѕРІРµСЂРєР° MCP РІ TUI",
        "tags": ["РљСѓРїРёС‚СЊ", "plain"],
        "count": 3,
    }
    assert repair_arguments(payload) == {
        "title": "Проверка MCP в TUI",
        "tags": ["Купить", "plain"],
        "count": 3,
    }
