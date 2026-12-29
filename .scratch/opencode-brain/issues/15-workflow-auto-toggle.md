Status: ready-for-human
Type: task

# 15 — Интерфейсный переключатель авто-воркфлоу

## Цель

Дать пользователю включать маршрутизацию всех сообщений через воркфлоу без изменения кода и без принудительного «всегда по умолчанию».

## Решение

- `daneel/config.py`: `DEFAULT_WORKFLOW_AUTO`, поле `workflow_auto` в `Preferences`/`Settings`, `DANEEL_WORKFLOW_AUTO`, `--workflow-auto`, защита сохранённого значения от `.env`.
- `daneel/tui.py`: `/workflow auto|on|вкл`, `/workflow off|выкл`, `Ctrl+P`/`Ctrl+З` (Textual command palette отключена, чтобы не перехватывать `Ctrl+P`); индикатор `· Workflow` в нижней строке; локализованные уведомления на en/ru; при включённом авто-режиме обычные сообщения идут в `_run_workflow`, а в `Plan` авто-режим приостанавливается с уведомлением и сообщение уходит в обычный чат.
- `daneel/workflow.py`: `_workflow_model` проверяет дневной лимит и кулдаун `ModelPolicy` и при исчерпании уходит на локальный Ollama; `counted_stage` учитывает расход через `policy.record_usage()` на каждом этапе.
- `daneel/i18n.py`, `AGENTS.md`, `README.md`: строки и документация.

## Проверка

`uv run pytest -q` → 205 passed (тесты переключателя, маршрутизации, паузы в Plan, сохранения настройки и учёта квоты). Awaiting user eye-check.
