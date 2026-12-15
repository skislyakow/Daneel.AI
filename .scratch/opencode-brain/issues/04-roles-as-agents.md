Status: ready-for-agent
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
