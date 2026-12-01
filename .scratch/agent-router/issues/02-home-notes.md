Status: resolved

# Chunk 2 — Daneel_Worker_Home и заметки в SQLite

## Цель

Добавить таблицу `notes` и инструменты заметок, зарегистрированные в общем реестре.

## Шаги

1. `SessionStore`: таблица `notes` и методы add/list/get/delete с updated_at.
2. `daneel/agents/home.py`: `create_home_tools(store)`.
3. Регистрация инструментов в `main.py`.
4. Тесты CRUD через `ToolRegistry.call()`.

## Критерии готовности

- Заметка создаётся, читается, обновляется и удаляется.
- Инструменты не требуют подтверждения и работают только с этой БД.
