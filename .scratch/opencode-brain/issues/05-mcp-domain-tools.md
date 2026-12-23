Status: ready-for-human
Type: task
Blocked by: 03

## Comments

- 2026-12-23 — implementation done in `daneel/mcp_tools.py`: in-process `MCPToolBridge("daneel")` with `oauth: false`, `codemode: false`, registering all `create_home_tools()` and `create_corp_tools()`. Passed to `AsyncOpendcode(mcp_servers=...)`; `uv run pytest -q` → 176 passed. Live smoke: `opencode/big-pickle` called `add_note` via MCP, note saved in SQLite. Awaiting user eye-check.

# 05 — MCP-инструменты для доменных действий

## Цель

Перенести прототипы доменных инструментов в MCP-сервер с теми же границами workspace.

## Шаги

1. Выбрать вариант: отдельный MCP-процесс (`mcp.servers`) или bridge из `opencode-py` (GAP-04); записать решение в `map.md`.
2. Реализовать инструменты: заметки, поиск/сводка логов, поиск/сводка документов, черновик письма.
3. Сохранить проверки `is_relative_to(workspace)`, лимиты размера и числа совпадений, безопасные имена файлов.
4. Зарегистрировать сервер в `opencode.jsonc`, настроить права доступа без лишних подтверждений.
5. Тесты через публичный интерфейс инструментов и smoke-диалог.

## Критерии готовности

- Агент OpenCode вызывает инструменты по просьбе пользователя и получает те же результаты, что legacy-прототипы.
- Ни один инструмент не выходит за workspace.
- Дальнейшие действия (Telegram, веб, уборка ПК) добавляются этим же способом, отдельными тикетами.
