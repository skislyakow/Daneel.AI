Status: ready-for-human
Type: task
Blocked by: 03

# 06a — Автоматическая веб-цепочка и локальный fallback

## Цель

Автоматически переключать бесплатные веб-модели при исчерпании квоты/лимита, заканчивая локальным Ollama. Старт остаётся локальным; ручной выбор веб-модели включает цепочку.

## Решения

- Кандидаты строятся динамически из `client.model_list()` (бесплатные модели с `cost=0/0`, поддержкой tools), группируются по `providerID`.
- Кулдаун и дневной бюджет — **на провайдер**, а не на отдельную модель: 11 моделей `opencode/*` делят один аккаунт, перебор их при 429 бессмыслен.
- Триггер failover: `on_event` + `classify_failure()` (`rate_limit`, `quota`, `unavailable`, `auth`) и SDK `RateLimitError`/402.
- При переключении повторяется то же сообщение пользователя в той же сессии через `use_model()`; локальный Ollama — последнее звено.

## Шаги

1. `daneel/model_policy.py`: построение цепочки, кулдаун, выбор следующего кандидата, дневной бюджет.
2. `daneel/storage.py`: таблица `model_usage` и методы учёта (SQL только здесь).
3. Интеграция в `daneel/opencode_brain.py`: retry при отказе провайдера, `active_model`, `failover_reason`.
4. Тесты политики и адаптера; обновление документации.

## Comments

- 2026-12-23 — implementation done: `daneel/model_policy.py`, `model_usage` in SQLite, integrated failover/retry in `OpencodeBrain`, `DANEEL_WEB_DAILY_LIMIT`, catalog in `docs/free-model-sources.md`, `uv run pytest -q` → 171 passed. Awaiting user eye-check.

## Критерии готовности

- При выборе веб-модели и ошибке 429/402/квоты Daneel сам переходит к следующему провайдеру, затем к `ollama/*`, не теряя сообщение.
- Провайдер на кулдауне не выбирается повторно.
- Старт по умолчанию остаётся локальным; legacy-режим не затронут.
