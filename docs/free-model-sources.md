# Бесплатные источники моделей

Каталог для тикета 06b. Daneel строит цепочку failover динамически из `client.model_list()` (`opencode-py`), поэтому новый провайдер появляется в автопереключении после добавления ключа и конфигурации в OpenCode — без правки кода Daneel.

## Правила цепочки

1. Старт — локальный `ollama/*` (неисчерпаемый).
2. При выборе веб-модели Daneel автоматически перебирает бесплатные веб-провайдеры по приоритету; внутри провайдера берётся одна лучшая модель с `cost=0/0` и поддержкой tools.
3. Кулдаун и дневной лимит (`DANEEL_WEB_DAILY_LIMIT`, по умолчанию 50) считаются **на провайдер**: все `opencode/*` делят одну квоту аккаунта.
4. При исчерпании внешних вариантов — локальный Ollama как финальный fallback.

## Доступно сейчас без ключей

| Источник | Условия | Нюанс |
|---|---|---|
| `ollama/*` | `ollama serve`, локальные модели | Без внешней квоты, финальный fallback |
| `opencode/*` | Аккаунт OpenCode Console, ~10 free-моделей | Общий пул с кодингом в OpenCode |

## Требуют аккаунта и ключа

| Провайдер | Бесплатный доступ | Подключение |
|---|---|---|
| OpenRouter | Модели с суффиксом `:free`, лимиты на аккаунт | `OPENROUTER_API_KEY`, встроенный `openrouter` |
| Google Gemini | AI Studio Free tier (RPM/TPM/RPD) | `GEMINI_API_KEY` / `/connect` |
| Groq | Free tier с ограничениями по запросам и токенам | `GROQ_API_KEY`, custom OpenAI-compatible provider |
| Cerebras | Free-аккаунт, 429 при превышении | `CEREBRAS_API_KEY`, custom provider |
| Cloudflare Workers AI | 10 000 Neurons/день на Workers Free | API token + Account ID, custom provider |
| Mistral La Plateforme | Бесплатный Experimental tier (проверить актуальность) | `MISTRAL_API_KEY`, custom provider |
| Together / Fireworks / DeepInfra / Novita / SiliconFlow / Chutes | Разовые free-кредиты или отдельные free-модели | Custom OpenAI-compatible provider |
| Pollinations | Pay-as-you-go + quest-баланс, постоянного free tier нет | `POLLINATIONS_API_KEY`, custom provider |

## Не подходят как постоянный бесплатный источник

- GitHub Models — закрыт 30 июля 2026.
- Hugging Face Inference Providers — у free-аккаунтов нет бесплатных кредитов ($2/мес только для PRO/Team).
- OpenAI, Anthropic, xAI, DeepSeek — постоянного бесплатного API-доступа нет.

## Как подключить нового провайдера

Добавить секцию в конфиг OpenCode с ключом из окружения (ключи не коммитятся):

```jsonc
{
  "providers": {
    "groq": {
      "package": "@opencode/ai/providers/openai-compatible",
      "settings": {
        "baseURL": "https://api.groq.com/openai/v1",
        "apiKey": "{env:GROQ_API_KEY}"
      },
      "models": { "llama-3.3-70b-versatile": {} }
    }
  }
}
```

После этого провайдер появится в `model_list()`, и `ModelPolicy` включит его в цепочку между `opencode` и `ollama` по приоритету.
