Status: resolved

# Daneel_Router и первый воркер Daneel_Worker_Home

## Проблема

Все запросы сейчас обрабатываются одним агентом с общим набором инструментов. В `ARCHITECTURE.md` запланировано разделение на роли: роутер решает, кому отдать задачу, а воркеры covering личные и рабочие задачи. Нужен первый минимальный шаг: интерфейс агента, детерминированный роутер и воркер для заметок.

## Решение

1. `daneel/agents/base.py` — простой профиль `Agent` (имя, описание, дополнение к system prompt).
2. `daneel/agents/router.py` — `DaneelRouter.route(text)`: `home` для просьб запомнить/напомнить/вести заметки, `general` для остального.
3. `daneel/agents/home.py` — инструменты `add_note`, `list_notes`, `get_note`, `delete_note`, работающие с таблицей `notes` в SQLite.
4. `Conversation` перед каждым запросом выбирает агента, добавляет его промпт к системному и регистрирует инструменты; активный агент виден в статусе TUI.

## Истории пользователей

1. As a user, I want to say «запомни…» and have the note stored without extra commands.
2. As a user, I want to ask «what did I note about X?» and get the stored note.
3. As a user, I want ordinary questions handled by the general agent.
4. As a user, I want to see which agent handled the last message.
5. As a developer, I want routing to be deterministic and testable without a model.

## Решения по реализации

- Роутер — эвристический, без вызова LLM.
- Профиль агента задаёт только имя/описание/дополнение к промпту; цикл вызова инструментов остаётся в `Conversation`.
- Заметки хранятся в таблице `notes` существующей SQLite-БД: `id`, `title`, `content`, `created_at`, `updated_at`.
- Инструменты заметок выполняются без подтверждения, как и остальные встроенные инструменты.

## Решения по тестированию

- Табличные тесты роутера.
- CRUD заметок через `ToolRegistry.call()` на `tmp_path`.
- TUI-тест: активный агент отображается в нижней строке.

## Вне скоупа

- Реальный `Daneel_Worker_Corp`, мультиагентный parallel dispatch.
- Выбор агента моделью или отдельным LLM-вызовом.
- Синхронизация заметок между устройствами.

## Дополнительные заметки

Это foundation-слой: текущий `daneel/router.py` выбирает модель, новый `DaneelRouter` выбирает роль/агента. Они независимы и работают вместе.
