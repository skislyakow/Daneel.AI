Status: resolved
Type: task
Blocked by: 02

# 03 — Адаптер событий и флаг ядра

## Comments

- 2026-12-23 — claimed on C:\Code\Daneel.AI (branch feature/opencode-brain-03). SDK 1.3.0 closed all GAP, dependency switched to PyPI `opencode-py>=1.3.0`.
- 2026-12-23 — implementation done: `daneel/opencode_brain.py`, `DANEEL_BRAIN`/`--brain`, lazy SDK import, config passed via SDK dict (not `opencode.jsonc` to avoid overriding global config), `uv run pytest -q` → 165 passed. Live CLI and TUI smoke with `ollama/qwen2.5:1.5b` passed.
- 2026-12-23 — user eye-check passed: local start with `--brain opencode`, manual `/model opencode/hy4-flash-free` switched provider in the same session. Ticket resolved; web auto-failover moved to ticket 06a.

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
