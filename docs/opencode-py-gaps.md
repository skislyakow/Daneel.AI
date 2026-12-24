# Пробелы функционала opencode-py

Живой бэклог того, чего не хватает в проекте [opencode-py](https://github.com/skislyakow/opencode-py) для архитектуры из ADR-0002. Файл лежит в этом репозитории как точка входа; при работе над SDK отдельные пункты переносятся в его собственный трекер.

Статусы: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`.

| ID | Пробел | Зачем | Статус | Связанный тикет |
|---|---|---|---|---|
| GAP-01 | `prompt(collect=True)` возвращает `events=[]`; `ask_stream(collect=True)` даёт сырые dict вместо Pydantic-событий | Нужны события `ToolCalls`/`ToolResultEvent` для панелей и статуса TUI | resolved | 02, 03 |
| GAP-02 | `Opencode(model=...)`, `config.model` и `Session.prompt(model=...)` игнорируются на v2; работает только `v2_api_session_switch_model` с телом `{"model":{"id":...,"providerID":...}}`; `session_update()` даёт 404 | Failover на границе сессии без потери контекста | resolved | 02, 03, 06 |
| GAP-03 | Есть `session.usage.updated` (cost/tokens) и `session.execution.failed`, но нет нормализованного «остатка квоты» и hook для failover | Автопереключение между бесплатными провайдерами | resolved | 02, 06 |
| GAP-04 | Нет bridge «Python-callable → MCP-инструмент» без отдельного процесса | Перенос доменных инструментов Daneel без лишнего сервиса | resolved | 02, 05 |
| GAP-05 | `ToolExecutor` подтверждает в консоли; нет TUI-совместимого колбэка | Диалоги разрешения/запрета прямо в Textual | resolved | 07 |
| GAP-06 | Нет offline-флага: бинарник скачивается, каталог моделей обновляется | Жёсткий офлайн с локальным Ollama | resolved | 02, 03 |
| GAP-07 | PyPI 0.8.0 несовместим с OpenCode v2 (405/404); нужен master 0.9.0 из git; v1-хелперы и v2-методы имеют разные тела запросов | Меньше ломки при выходе новых версий OpenCode, стабильная зависимость | resolved | 02, 03 |
| GAP-08 | Нет единого способа читать активного агента/модель сессии как событие | Статусная строка Daneel | resolved | 04, 07 |
| GAP-09 | Headless Textual `App.run_test()` на Windows зависает, когда в сессии OpenCode подключены MCP-инструменты; прямой `OpencodeBrain` путь работает | Надёжная интеграция MCP в TUI | needs-info | 05 |

## Порядок работы

1. Перед началом тикета Daneel сверить таблицу с фактами тикета 02 и уточнить статусы.
2. Пункт, который нужен для текущего тикета, перевести в `ready-for-agent`, создать ветку в `opencode-py` и ссылку на неё добавить в Comments.
3. После реализации в SDK указать версию пакета и вернуть ссылку в связанный тикет Daneel.
4. Пункты, которые оказались ненужными после спайка, перевести в `wontfix` с причиной.

## Факты тикета 02 (2026-12-15)

- OpenCode v2.1.4 на PATH, Ollama discovery появляется в `v2_api_model_list()` примерно через 5 секунд после старта сервера.
- `ask_stream(collect=True)` отдаёт текст и сырые SSE-события с полями `type`/`data`; tool-события (`session.tool.*`) присутствуют.
- `Session.ask()` с `ToolExecutor` реально выполняет встроенные инструменты; `allow`/`deny` работают, `ask` требует консоли.
- Модель сессии переключается только через `v2_api_session_switch_model`; модель из `Opencode(model=...)` и `config.model` на v2 не применяется.
- Проверено с локальными `ollama/qwen2.5:1.5b` и `ollama/qwen3.5:4b`; `uv run pytest -q` → 160 passed.

## Обновление 2026-12-23: opencode-py 1.3.0

Все пункты GAP закрыты в upstream-проекте, зависимость Daneel переведена с git-коммита на PyPI `opencode-py>=1.3.0`:

- GAP-01: `prompt(collect=True)` возвращает typed `StreamEvent`; есть `ToolCallEvent`/`ToolResultEvent` и `iter_tool_events()`.
- GAP-02: `create_session(model=...)`, `Session.use_model()`, `create_session()` с ожиданием discovery.
- GAP-03: `on_event`, `classify_failure()`, `ExecutionFailure.kind` (`rate_limit`, `quota`, `auth`, `unavailable`, `unknown`); «остаток квоты» по-прежнему не раскрывается провайдерами, политика остаётся реактивной.
- GAP-04: `MCPToolBridge` — in-process MCP tools без отдельного процесса.
- GAP-05: async `ToolExecutor.confirm` для Textual-модалок.
- GAP-06: `offline=True`, `models_path`, `disable_models_fetch`.
- GAP-07: v2-only API, релиз 1.3.0 на PyPI.
