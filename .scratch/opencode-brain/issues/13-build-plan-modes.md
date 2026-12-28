Status: resolved
Type: task

# 13 — Режимы Build / Plan вместо подтверждений

## Проблема

Живой тест тикета 12 показал, что модальная панель разрешений в Textual на машине пользователя не принимает клики и клавиши: модель продолжает думать, запрос висит. Подтверждения как UX не работают.

## Решение

Подтверждения в opencode-рантайме убираются полностью. Вместо них два режима, переключаемые `Tab` (как в OpenCode) и командой `/mode build|plan`:

- `Build` (Действие) — все действия разрешены (`allow`), диалогов нет.
- `Plan` (План) — редактирование/создание и shell заблокированы (`ask` + мгновенный `reject`), при попытке такого действия в чат выводится сообщение с подсказкой переключить режим клавишей `Tab`. Модель дополнительно получает инструкцию не изменять файлы в режиме `Plan`.

Нижняя строка чата приводится к формату OpenCode:
`Build · <модель> · <время сессии> · <tok/s>` (без меток), путь к рабочей директории остаётся отдельной приглушённой строкой выше.

## Шаги

1. `daneel/config.py`: `AgentMode`, `resolve_mode`, сохранение режима в `Preferences` / `Settings` (`DANEEL_MODE`, `--mode`).
2. `daneel/opencode_brain.py`: `BUILD_PERMISSIONS` / `PLAN_PERMISSIONS`, `mode`, `set_mode`, инструкция Plan в промпте, имя модели из каталога, `last_output_tokens` / `last_answer_seconds` из `session.step.ended`.
3. `daneel/tui.py`: удалить `PermissionScreen`; `confirm_opencode_permission` пишет заметку в чат и возвращает `reject` в Plan; `Tab` переключает режим; виджет `#mode-status`; подсчёт `tok/s`.
4. `daneel/commands.py`, `daneel/i18n.py`, `daneel/cli.py`, `main.py`: команда `/mode`, строки, CLI-режим, проводка настроек.
5. Тесты: `uv run pytest -q`.

## Comments

- 2026-12-25 — заведено после того, как пользователь предложил заменить подтверждения режимами Build/Plan и показать строку `Build · Hy4.1 flash Free · 7m 31s · 18.9 tok/s`.
- 2026-12-28 — реализовано: `PermissionScreen` удалён; `Build` разрешает все действия, `Plan` блокирует `shell`/`bash`/`write`/`edit`/`patch` с заметкой в чат и подсказкой `Tab`; режим сохраняется в `settings.json`, переключается `Tab` и `/mode build|plan`, задаётся `DANEEL_MODE`/`--mode`; нижняя строка `#mode-status` показывает `Build · <имя модели из каталога> · <аптайм> · <tok/s> · <агент>`, `#workspace` — только путь. `tok/s` считается по `session.step.ended` (`tokens.output`) с фолбэком на оценку по тексту. `uv run pytest -q` → 193 passed.
- 2026-12-28 — пользователь провёл глаз-чек вживую: «проверил, работает — можно вливать в main». Тикет `resolved`, стек `01..13` влит в `main`.
