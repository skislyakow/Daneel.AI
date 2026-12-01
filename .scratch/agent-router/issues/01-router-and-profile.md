Status: resolved

# Chunk 1 — профиль агента и Daneel_Router

## Цель

Ввести `Agent` и детерминированный `DaneelRouter`, интегрировать выбор агента в `Conversation` и статус TUI.

## Шаги

1. `daneel/agents/base.py`: `Agent` (name, description, system_prompt).
2. `daneel/agents/router.py`: `GENERAL_AGENT`, `HOME_AGENT`, `DaneelRouter.route(text)`.
3. `Conversation` хранит базовый system prompt, применяет промпт агента и открывает `active_agent`.
4. Статус TUI показывает активного агента.

## Критерии готовности

- «Запомни…» → home, обычный вопрос → general.
- Активный агент виден внизу окна.
