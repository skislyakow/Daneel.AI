Status: needs-triage
Type: task
Blocked by: 07

# 09 — Telegram как первый канал (из бенчмарка OpenClaw)

## Источник

`.scratch/agent-bench/openclaw/notes.md`: у OpenClaw Telegram — один из базовых каналов с pairing, allowlist, streaming previews, inline-кнопками и exec approvals.

## Цель

Позволить общаться с Daneel из Telegram: получать ответы, отправлять задачи и подтверждать действия агента вне TUI.

## Шаги (после блокирующих тикетов)

1. Выбрать транспорт: long polling (проще для локального Windows-запуска) или webhook.
2. Добавить канал как клиент control plane сессий, а не как отдельный чат-цикл.
3. Pairing/allowlist: неизвестный отправитель не получает доступа без подтверждения.
4. Подтверждения (`shell`/`edit`/`write`) доставляются в Telegram и возвращают ответ в `ToolExecutor.confirm`.
5. Тесты с моком Bot API, документация по токену (без коммита секретов).

## Критерии готовности

- Сообщение из Telegram проходит через тот же рантайм и ту же историю, что и TUI.
- Нет доступа для неподтверждённого отправителя.
- Токен берётся только из окружения/`.env`.
