Status: resolved

# Chunk 2 — роутинг и документация

## Цель

Направить запросы про документы в corp-роль и обновить документацию.

## Шаги

1. Маркеры `документ`, `doc`, `readme`, `markdown` в `CORP_MARKERS`.
2. Обновить системный промпт `CORP_AGENT`.
3. Тест роутинга.
4. Обновить README, AGENTS.md, ARCHITECTURE.md, CODING_STANDARDS.md.

## Критерии готовности

- «Сделай сводку документа notes.md» → corp.
- `uv run pytest -q` зелёный.
