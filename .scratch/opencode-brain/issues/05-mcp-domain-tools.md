Status: resolved
Type: task
Blocked by: 03

## Comments

- 2026-12-23 — initial implementation: `MCPToolBridge("daneel")` with `oauth: false`, `codemode: false`, registering all `create_home_tools()` and `create_corp_tools()`.
- 2026-12-24 — self-check found and fixed two real issues: Windows `localhost`→IPv6 discovery (now Ollama `/api/tags` read explicitly with `package` for every installed model), and background asyncio loop / HTTP thread in Textual process (now `daneel/mcp_stdio.py` spawned by OpenCode as a local stdio MCP server; main process has no MCP threads).
- 2026-12-24 — end-to-end verified via `OpencodeBrain` + stdio MCP with `opencode/big-pickle`: `add_note`, `list_notes`, `summarize_doc`, `draft_email` all executed, note in SQLite and `drafts/Report.md` created. `uv run pytest -q` → 178 passed.
- 2026-12-24 — **open issue:** headless Textual pilot (`App.run_test()`) hangs on Windows when the OpenCode session has MCP tools, while the direct `OpencodeBrain` path and real TUI work. Recorded as GAP-09.
- 2026-12-24 — user eye-check in real TUI: startup and chat on `opencode/hy4-flash-free` worked, no hang. Then «запомни: проверка MCP в TUI» revealed two bugs: `home` role reset model to `qwen3.5:4b` and explicit Ollama model lacked `limit.context` → context overflow. Fixed both (`force_heavy_for_roles = False` in `OpencodeBrain`, `limit.context` from `/api/tags`), `uv run pytest -q` → 180 passed.
- 2026-12-24 — final user eye-check passed: note #3 saved via `add_note`, recalled via `list_notes`, model stayed `opencode/hy4-flash-free`. User noticed mojibake in one MCP response on Windows; `mcp_stdio.py` now explicitly forces UTF-8 on stdin/stdout + `ensure_ascii=True`, covered by `test_stdio_mcp_preserves_cyrillic` (`uv run pytest -q` → 181 passed). Residual display encoding tracked in ticket 10. Ticket resolved.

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
