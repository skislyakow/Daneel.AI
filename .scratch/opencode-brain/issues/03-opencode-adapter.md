Status: ready-for-agent
Type: task
Blocked by: 02

# 03 — Адаптер событий и флаг ядра

## Цель

Подключить OpenCode как альтернативный рантайм, сохранив старое ядро для отката.

## Шаги

1. Добавить зависимость `opencode-py` в `pyproject.toml` и `uv.lock`.
2. Создать `daneel/opencode_brain.py` с интерфейсом, совместимым с `Conversation`: запуск/остановка сервера, сессия, streaming, tool events.
3. Преобразовать события OpenCode в `TextChunk`/`ToolCalls`/`ToolResultEvent`.
4. Добавить `DANEEL_BRAIN=legacy|opencode`, по умолчанию `legacy`.
5. Перенести конфигурацию OpenCode в `opencode.jsonc` (локальный Ollama, отключение обновлений, права).
6. Тесты на адаптере с подставным сервером/SSE; `uv run pytest -q`.

## Критерии готовности

- При `DANEEL_BRAIN=opencode` простой диалог идёт через OpenCode, при `legacy` — как раньше.
- События не теряются, TUI показывает текст и результаты инструментов.
- Старое ядро не сломано.
