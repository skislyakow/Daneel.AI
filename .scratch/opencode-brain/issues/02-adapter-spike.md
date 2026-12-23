Status: resolved
Type: research
Blocked by: 01

# 02 — Spike: opencode-py + локальный Ollama

## Comments

- 2026-12-15 — claimed on C:\Code\Daneel.AI (branch feature/opencode-brain-02) after ticket 01 eye-check.
- 2026-12-15 — spike done, findings below, `uv run pytest -q` → 160 passed.
- 2026-12-15 — user reviewed the findings; ticket resolved. SDK gaps are tracked separately in `docs/opencode-py-gaps.md` and do not block ticket 03.

## Answer

### Окружение

- Локальный `opencode` v2.1.4 уже есть на PATH, бинарник скачивать не пришлось.
- Ollama на `127.0.0.1:11434`, модели `qwen2.5:1.5b`, `qwen3.5:4b` и большая DeepSeek доступны.
- PyPI `opencode-py==0.8.0` **не работает** с v2: `session_create` падает с HTTP 405. Нужен master из git (`0.9.0`, коммит `d2494eb6`). Зависимость в `pyproject.toml` переведена на git-URL.
- Конфиг `{"update": "disable"}` принимается. Каталог моделей всё равно обновляется асинхронно: сразу после старта Ollama-моделей нет, через ~5 с появляются три модели с `providerID=ollama`.

### Управление моделью

- `Opencode(model=...)` и `config.model` на v2 не определяют модель сессии: запросы уходили на `opencode/big-pickle`.
- `Session.prompt(..., model=...)` и `Session.ask(..., model=...)` на v2 тоже игнорируются.
- Работает только низкоуровневый вызов:
  `client.v2_api_session_switch_model(session.id, {"model": {"id": "qwen2.5:1.5b", "providerID": "ollama"}})`
  после появления модели в `v2_api_model_list()`. Проверено: в `session.step.started` стоит `ollama/qwen2.5:1.5b`.
- `client.session_update()` на v2 даёт 404 (v1-путь).

### События

- `Session.prompt(collect=True)` возвращает `events=[]` — для адаптера не годится.
- `ask_stream(collect=True)` отдаёт текст + 30–90 событий, но это сырые dict, а не Pydantic-модели: поля `type` и `data` (не `properties`).
- Полезные типы: `session.text.delta`, `session.text.ended`, `session.reasoning.delta/ended`, `session.step.started/ended`, `session.inbox.enqueued/delivered`, `session.usage.updated`, `session.execution.failed`, `session.renamed`.
- Tool events есть: `session.tool.input.started/ended`, `session.tool.called`, `session.tool.success`, `session.tool.progress`. Этого достаточно, чтобы собрать `ToolCalls`/`ToolResultEvent`.
- `session.execution.failed` содержит структурированную ошибку, например `provider.no-route: Model unavailable: ollama/qwen2.5:1.5b`.
- `session.usage.updated` даёт `cost` и `tokens`, но не «остаток бесплатных токенов».

### Инструменты и права

- `Session.ask(..., tool_executor=ToolExecutor(...), quiet=True, collect=True)` реально выполняет встроенные инструменты (`glob`, `shell`) и возвращает их результаты в events.
- Права `allow/deny` работают; `ask` по-прежнему требует консольного подтверждения — для TUI нужен свой callback.

### Выводы

- Адаптер возможен: текст и tool events берём из `ask_stream(collect=True)` через низкоуровневую подписку.
- Модель надо переключать явно через `v2_api_session_switch_model` после ожидания discovery.
- В `opencode-py` нужно как минимум: events для `prompt`, wrapper switch_model, TUI-совместимый confirm, offline-флаг, релиз 0.9.0 на PyPI вместо git-зависимости.

## Цель

Проверить на живом стеке, хватает ли API `opencode-py` для замены ядра, и собрать факты для тикета 03.

## Шаги

1. Установить `opencode-py` в dev-окружение, поднять сервер с локальным бинарником и моделью `ollama/*`.
2. Отправить один запрос через `AsyncOpendcode`/сессию с `collect=True`, сохранить raw-события SSE.
3. Проверить, какие события есть для текста, tool call и tool result; достаточно ли их для наших панелей и статуса.
4. Проверить время старта сервера, поведение при отсутствии бинарника и настройки автономного режима.
5. Записать выводы в `map.md` → Decisions-so-far и обновить `docs/opencode-py-gaps.md` новыми GAP.

## Критерии готовности

- Есть конкретный список событий и методов, которых не хватает.
- Решено, нужен ли отдельный MCP-сервер или bridge в SDK.
- Известно, как запускать сервер без загрузки бинарника и проверки обновлений.
