Status: resolved
Type: task
Blocked by: 06

# 06b — Подключение бесплатных провайдеров

## Цель

Зафиксировать каталог бесплатных источников и порядок подключения ключей, при появлении которых они автоматически попадут в цепочку тикета 06a.

## Источники

- Уже доступны без ключей: локальный `ollama/*`, `opencode/*` (общий аккаунт с кодингом).
- Требуют аккаунта/ключа: OpenRouter `:free`, Google Gemini Free (AI Studio), Groq Free, Cerebras Free, Cloudflare Workers AI (10 000 Neurons/день), Mistral Free (проверить актуальность), разовые free-кредиты Together/Fireworks/DeepInfra/Novita/SiliconFlow/Chutes.
- Не подходят: GitHub Models (закрыт 30.07.2026), Hugging Face Inference Providers у free-аккаунтов, постоянный free tier OpenAI/Anthropic/xAI/DeepSeek.

## Шаги

1. Создать `docs/free-model-sources.md` с каталогом и ссылками.
2. Для выбранных пользователем провайдеров добавить `providers` в конфиг OpenCode с `{env:...}` и проверить появление в `model_list()`.
3. Порядок приоритета зафиксировать в `map.md` → Decisions-so-far.

## Критерии готовности

- Новый провайдер появляется в `/status` и в цепочке failover без правки кода Daneel.
- Ключи не коммитятся, берутся из окружения.
## Comments

- 2026-12-28 — пользователь подтвердил итоговый живой стек 01..13 («проверил, работает — можно вливать в main»); тикет закрыт как `resolved`, изменения влиты в `main`.
