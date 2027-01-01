Status: resolved
Type: task

# 18 — Global Memory, heartbeat-демон и Telegram-шлюз

## Решение

### Часть 1 · Сквозная долговременная память
- `DANEEL_HOME` (по умолчанию `~/.daneel`) — единая глобальная директория; профили и плагины тоже переведены на неё.
- `daneel/memory.py`: `MemoryStore` держит человекочитаемый `~/.daneel/MEMORY.md` и `~/.daneel/memory.sqlite3` с FTS5 (`content`, `tags`, `workspace`, scope), триггерами, фолбэком LIKE и идемпотентным импортом заметок из `sessions.sqlite3`. Методы: `save`, `search`, `forget`, `list`, `sync_markdown`, `import_notes`.
- `daneel/mcp_tools.py`: MCP-инструменты `memory_save`, `memory_search`, `memory_forget` зарегистрированы в едином bridge; инструкции добавлены во все профили `daneel/profiles_data/*.md`.
- TUI: `/memory [list|search <query>|edit|forget <id>]` с бордер-панелью `.memory-panel`, опциональным открытием `MEMORY.md` и локализацией en/ru.

### Часть 2 · Автономный контур
- `daneel/daemon.py`: `daneel daemon` / `daneel --daemon` (и `--daemon-once`) читает `~/.daneel/tasks.toml`, выполняет задачи строго в `Plan`/read-only через `OpencodeBrain(mode="plan")` и `cli_plan_notice`, ведёт `daemon_state.json` и `daemon.log`.
- `daneel/telegram.py`: `daneel telegram` — long-polling на `httpx`, жёсткая проверка `DANEEL_TELEGRAM_ALLOWED_USERS` (без whitelist/токена отказывается стартовать), `/status`, `/memory`, `/review` и вопросы в read-only режиме, ответы до 4000 символов.

## Проверка

`uv run pytest -q` → 243 passed (новые `tests/test_memory.py`, `test_daemon.py`, `test_telegram.py` + тесты MCP/TUI); `ruff` и `mypy` чистые.
- 2026-12-30 — пользователь попросил влить без глаз-чека: «не хочу пока глаз чек, вливай в main». Тикет `resolved`, ветка влита fast-forward.
