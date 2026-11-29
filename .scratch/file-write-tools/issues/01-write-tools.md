Status: resolved

# Chunk 1 — инструменты записи с подтверждением

## Цель

Реализовать `write_file` и `append_file` в `daneel/tools/filesystem.py`, ограничить пути рабочей директорией, потребовать подтверждение и покрыть поведение тестами через реестр.

## Шаги

1. Фабрика `create_write_tools(workspace, *, max_file_bytes=64_000)`.
2. Переиспользовать `_resolve_within()` и проверку `is_relative_to(workspace.resolve())`.
3. `write_file`: создать/перезаписать UTF-8 файл, при необходимости создать родительские каталоги.
4. `append_file`: добавить текст в конец файла, при необходимости создать файл.
5. Лимит размера содержимого и отказ на путь вне workspace.
6. Оба инструмента с `requires_confirmation=True`.
7. `Settings.enable_write_tools` и регистрация в `main.py` при `DANEEL_ENABLE_WRITE_TOOLS=1`.

## Критерии готовности

- Запись и добавление работают внутри workspace.
- Путь вне workspace и слишком большой текст отклоняются.
- Без подтверждения вызов отклоняется.
- `uv run pytest -q` зелёный.

## Comments

- 2026-11-29: все шаги выполнены. `write_file`/`append_file` переиспользуют `_resolve_within()`, создают родительские каталоги внутри workspace и отклоняют содержимое больше лимита до записи. Подтверждение обязательно: без колбэка `ToolRegistry.call()` бросает `ToolDenied`.
