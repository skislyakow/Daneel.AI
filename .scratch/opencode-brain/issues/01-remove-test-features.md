Status: resolved
Type: task

# 01 — Удалить тестовые фичи

## Comments

- 2026-12-15 — claimed on C:\Code\Daneel.AI (branch feature/opencode-brain-01).
- 2026-12-15 — implementation done: weather/wttr modules and tests deleted, panels and direct listing removed, docs updated, `uv run pytest -q` → 160 passed. Awaiting user eye-check.
- 2026-12-15 — user eye-check passed: TUI starts, no `get_weather` in `/tools`, no ASCII panel, file tools work as plain text, local models answer normally. Ticket resolved.

## Цель

Убрать из Daneel всё, что создавалось только для проверки возможностей: погоду, ASCII-картинки, панели файлов и обход листинга каталога.

## Шаги

1. Удалить `daneel/tools/weather.py`, `daneel/wttr.py` и регистрацию погоды в `main.py`.
2. Удалить строки i18n погоды, стили и обработку `get_weather` в `daneel/tui.py`.
3. Удалить панели `read_file`/`list_directory`/write-инструментов, таблицу TYPE/NAME/SIZE и прямой вызов `list_directory` без модели.
4. Удалить соответствующие тесты, поправить README/AGENTS/ARCHITECTURE/CODING_STANDARDS.
5. Прототипы доменных инструментов (заметки, логи, документы, письма) оставить до тикета 05 — только перестать называть их целевой архитектурой.

## Критерии готовности

- `uv run pytest -q` зелёный, упоминаний погоды/wttr и файловых панелей в коде и актуальной документации (README, AGENTS.md, ARCHITECTURE.md, CODING_STANDARDS.md) нет. Исторические спеки в `.scratch/` сохраняются.
- Доменные прототипы ещё работают либо явно помечены как ожидающие миграции.
