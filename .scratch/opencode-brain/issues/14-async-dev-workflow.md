Status: resolved
Type: task

# 14 — Мультиагентный воркфлоу AsyncDevWorkflow в TUI

## Цель

Интегрировать `AsyncDevWorkflow` (Planner → Coder → Reviewer) из `opencode-py>=1.8.0` через слэш-команду `/workflow <задача>` с отображением этапов в ленте чата.

## Решение

- Зависимость обновлена до `opencode-py>=1.8.0` (`uv sync`, `uv.lock`).
- `daneel/workflow.py`: `build_workflow_config` (все три стадии на выбранной модели, `failover_model` — локальный Ollama) и `run_dev_workflow(task, brain, on_stage)` поверх `AsyncDevWorkflow(ai, directory=brain.workspace, ...)`. Код не знает про TUI и SQLite.
- `daneel/commands.py`, `daneel/i18n.py`: `/workflow <task>`, локализованные строки en/ru для фаз, панелей, ошибок и вердикта.
- `daneel/tui.py`: валидация пустого аргумента и `--brain legacy`, блокировка в `Plan` с подсказкой `Tab`, три бордер-панели (Planner / Coder / Reviewer), фаза в индикаторе Thinking, сохранение итога в SQLite через `SessionStore`. Безопасность изменений обеспечивает `ToolExecutor.safe_dev(workspace)` из SDK (внутри `AsyncDevWorkflow`).
- Заменён устаревший псевдоним `AsyncOpendcode` на `AsyncOpencode` (убраны DeprecationWarning от `opencode-py` 1.8.0).

## Проверка

`uv run pytest -q` → 199 passed; `uv lock --check` и `compileall` чистые.

- 2026-12-29 — первый живой тест: `Permission request not found: per_...` на этапе Coder. Причина — гонка в сервере OpenCode между `permission.asked` и `session_permission_reply` из-за глобальных `effect: "ask"`-правил из тикета 07, которые наследовали сессии воркфлоу. Исправлено: `run_dev_workflow` поднимает отдельный `AsyncOpencode` с `brain.workflow_settings()` без `ask`-правил; безопасность обеспечивает `ToolExecutor.safe_dev`. Коммит `28449b1`.
- 2026-12-29 — второй живой тест (вне git-репозитория): файл создался, но `session.diff()` вернул пустой diff → 3 итерации и «Empty diff», и весь результат выплевывался разом в конце. Исправлено: `daneel/workflow.py` defines `StreamingDevWorkflow(AsyncDevWorkflow)` с потоковыми `on_delta`/`on_result` и фолбэком diff по снимку файловой системы (`difflib.unified_diff`) когда сервер не отдаёт diff; `daneel/tui.py` показывает живую `.workflow-live` панель с ходом мыслей/вызовами инструментов и монтирует панель каждого этапа сразу по его завершении. `uv run pytest -q` → 201 passed.
- 2026-12-29 — пользователь подтвердил глаз-чек вживую: Coder показал `+привет` в созданном `hello_workflow2.txt`, Reviewer вынес «Одобрено», прогресс выводился по этапам без тишины и ложного `Empty diff`. Тикет `resolved`, ветка влита в `main`.
