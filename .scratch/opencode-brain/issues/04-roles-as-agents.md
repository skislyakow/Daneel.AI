Status: resolved
Type: task
Blocked by: 03

# 04 — Роли как агенты OpenCode

## Цель

Заменить `DaneelRouter`/профили `daneel/agents/` на агентов OpenCode.

## Шаги

1. Создать `.opencode/agents/general.md`, `home.md`, `corp.md` с описанием, system-промптом и моделью по умолчанию.
2. Перенести инструкции из `daneel/i18n.py` и `daneel/agents/router.py` в эти файлы.
3. Настроить `default_agent` и права (`permissions`) так, чтобы роли не имели лишнего доступа.
4. Показать активного агента в нижней строке TUI, используя событие сессии OpenCode.
5. Тесты на выбор роли и отображение; обновить документацию.

## Критерии готовности

- Запрос про заметки уходит агенту `home`, про письма/документы — `corp`, остальное — `general`.
- В статусе видно выбранного агента, legacy-роутер не используется при `DANEEL_BRAIN=opencode`.

## Comments

- 2026-12-29 — реализовано (вариант А): `DaneelRouter` остаётся детерминированным выбором имени роли, но в opencode-режиме вызывает `OpencodeBrain.set_agent()` вместо подстановки `system_prompt` и не меняет выбранную модель. Агенты описаны в `daneel/agents/opencode_agents.py` (единый источник), зеркально вынесены в `.opencode/agents/{general,home,corp}.md` и передаются в конфиг сервера через `opencode_settings()` (`default_agent: general`, `agents` с `system` и минимальными правами: `home`/`corp` запрещают `edit`/`shell` и разрешают `daneel_*`). Воркфлоу использует отдельный клиент без агентов (`include_agents=False`), как и требовал пользователь. Нижняя строка показывает `last_agent` из события `session.step.started`. `uv run pytest -q` → 209 passed.
- 2026-12-29 — пользователь подтвердил и попросил влить в `main`. Тикет `resolved`, ветка влита fast-forward.

