# Карта работ: Daneel v2 на базе OpenCode

## Notes

Источник истины для разработки с разных машин: этот файл, `spec.md`, `docs/adr/0002-opencode-agent-runtime.md` и `docs/opencode-py-gaps.md`.

Порядок захвата тикетов: 01 → 02 → 03 → (04, 05, 06 — параллельно после 03) → 07 → 08. Перед захватом прочитать `Blocked by` в тикете. Поиск frontiers: первым берётся незаблокированный тикет с минимальным номером и статусом `ready-for-agent`.

Каждый тикет: отдельная ветка `feature/opencode-brain-<NN>`, коммит с тестами и документацией. После реализации статус → `ready-for-human`: пользователь обязан провести глаз-чек вживую. Только после его подтверждения статус → `resolved` и результат заносится в `Decisions-so-far`. Вопросы без ответа переводятся в `needs-info` и перечисляются в разделе Fog.

## Decisions-so-far

- ADR-0002 принят: OpenCode — рантайм агента, Daneel — оболочка и политика моделей.
- Тестовые фичи подлежат удалению (тикет 01); доменные прототипы переносятся в MCP (тикет 05).
- Failover реактивный: по ошибкам 402/429 и заголовкам rate-limit; переключение на границе сессии с replay истории.
- Источник истины истории — SQLite Daneel; сессии OpenCode хранят только идентификатор и служебные данные.
- Пробелы `opencode-py` ведутся отдельно в `docs/opencode-py-gaps.md`.
- Тикет 01 реализован и подтверждён пользователем 2026-12-15: тестовые фичи удалены, `uv run pytest -q` → 160 passed. Глаз-чек пройден, статус `resolved`.
- Тикет 02 (spike) выполнен и принят пользователем 2026-12-15.
- 2026-12-23: в `opencode-py` 1.3.0 закрыты все GAP из `docs/opencode-py-gaps.md`: typed events, `use_model`, failover `on_event`/`classify_failure`, async `ToolExecutor.confirm`, `MCPToolBridge`, `offline=True`, v2-only API. Зависимость переведена на PyPI `opencode-py>=1.3.0`.
- Тикет 03 реализован и подтверждён пользователем 2026-12-23: локальный старт и ручное переключение на `opencode/*` работают, коммит `d366a06`.
- Решение по политике моделей (2026-12-23): старт с локального Ollama; при задействовании веб-модели переключение между бесплатными веб-провайдерами автоматическое; локальная Ollama — финальный fallback. Кулдаун и дневной бюджет считаются на провайдер, не на модель (все `opencode/*` делят одну квоту).
- Тикет 06a реализован в ветке `feature/opencode-brain-06`, ожидает глаз-чека пользователя; каталог источников — `docs/free-model-sources.md`.
- Тикет 05 реализован и подтверждён пользователем 2026-12-24: доменные инструменты работают через локальный stdio MCP (`mcp_stdio.py`), `add_note`/`list_notes`/`summarize_doc`/`draft_email` проверены в живом диалоге. Остаточная кодировка выведена в отдельный тикет 10.
- Тикет 07 реализован в ветке `feature/opencode-brain-07`, ожидает глаз-чека пользователя: права `shell`/`edit`/`write` переведены в `ask` с модальным подтверждением в TUI.
- Тикет 11 (полный редизайн TUI в стиле OpenCode) реализован в ветке `feature/opencode-brain-11`, ожидает глаз-чека пользователя, включая кнопки диалога: бенчмарк в `.scratch/agent-bench/opencode-tui/notes.md`.
- Тикет 12 (точная раскладка OpenCode) в ветке `feature/opencode-brain-12`: убраны дублирующие приветствие и верхняя строка, нижняя строка без меток; попытка диалога разрешений (`PermissionScreen`) не прошла глаз-чек и закрыта как `wontfix`.
- 2026-12-25: `opencode` стал рантаймом по умолчанию (`DEFAULT_BRAIN="opencode"`); legacy доступен через `--brain legacy`.
- 2026-12-28: тикет 12 (`PermissionScreen`) и UI-часть тикета 07 закрыты как `wontfix` после неудачного глаз-чека (кнопки/клавиши не доходили в живом терминале). Вместо подтверждений введены режимы `Build`/`Plan` (тикет 13): `Tab` и `/mode build|plan` переключают unrestricted Build и read-only Plan с сообщением в чат при попытке изменения; нижняя строка — `Build · <модель> · <аптайм> · <tok/s> · <агент>`, путь без метки строкой выше. Пользователь подтвердил живой стек 01..13 2026-12-28; тикеты 06, 06b, 11, 13 `resolved`, вся цепочка `feature/opencode-brain-01..13` влита в `main` (ff-only, `943f77a`).
- 2026-12-30: тикет 18 (Global Memory + daemon + Telegram) реализован в ветке `feature/global-memory-daemon`: `DANEEL_HOME`, `daneel/memory.py` (MEMORY.md + SQLite FTS5), MCP `memory_save/search/forget`, `/memory`, `daneel/daemon.py` (Plan/read-only heartbeat), `daneel/telegram.py` (long-polling с whitelist). `uv run pytest -q` → 243 passed; ruff и mypy чистые. Влит в `main` по решению пользователя без глаз-чека, тикет `resolved`.
- 2026-12-30: тикет 10 (кодировка MCP на Windows) закрыт: добавлены `daneel/encoding.py` (`repair_mojibake`/`repair_arguments`) и очистка аргументов всех MCP-инструментов в `daneel/mcp_tools.py`, заметка #3 в пользовательской БД восстановлена в UTF-8. `uv run pytest -q`, ruff и mypy чистые.
- 2026-12-30: спринт 1 (тикет 17, ветка `feature/sprint1-refactor`) — чистка рудиментов MVP, единый in-process `MCPToolBridge` через `mcp_servers=`, Zero-Footprint профили (`daneel/profiles.py`, `daneel/profiles_data/`, `--profile`/`DANEEL_PROFILE`/`/profile`) без создания `.opencode/` в workspace, hot-reload Python-плагинов (`daneel/plugins.py`, `@daneel_tool`, `/plugins reload`). `uv run pytest -q` → 228 passed; ruff и mypy чистые. Визуальный чек пройден 2026-12-30; удалены `.scratch/wttr-weather/`, stdio-мост и неиспользуемые ключи i18n; тикет `resolved`, влит в `main`.
- 2026-12-30: тикет 16 (`/review` — git diff и GitLab MR) реализован в ветке `feature/opencode-brain-16`: `daneel/review.py` (сборка диффов + `AsyncCodeReviewer` из `opencode.workflows`; модуля `opencode.review` в opencode-py 1.8.x нет), палитра аргументов, бордер-панель вердикта, сохранение в SQLite. `uv run pytest -q` → 219 passed. Подтверждён пользователем 2026-12-30, влит в `main`, тикет `resolved`.
- 2026-12-29: тикет 04 (роли как агенты OpenCode) реализован в ветке `feature/opencode-brain-04` по варианту А: `DaneelRouter` выбирает имя нативного агента `general`/`home`/`corp` (описания в `daneel/agents/opencode_agents.py`, `.opencode/agents/*.md` и конфиге сервера), модель не переопределяется, воркфлоу не затронут, статус показывает `last_agent` из `session.step.started`. `uv run pytest -q` → 209 passed. Подтверждён пользователем 2026-12-29, влит в `main`, тикет `resolved`.
- 2026-12-29: тикет 15 (переключатель авто-воркфлоу) реализован в ветке `feature/opencode-brain-15`: `/workflow auto|off` и `Ctrl+P`/`Ctrl+З`, сохранение в `settings.json`/`DANEEL_WORKFLOW_AUTO`/`--workflow-auto`, индикатор `Workflow` в нижней строке, пауза в `Plan`, учёт веб-квоты через `ModelPolicy`. `uv run pytest -q` → 205 passed. Подтверждён пользователем 2026-12-29, влит в `main`, тикет `resolved`.
- 2026-12-29: тикет 14 (`/workflow <задача>`) реализован и подтверждён пользователем: `opencode-py>=1.8.0`, `StreamingDevWorkflow(AsyncDevWorkflow)` в `daneel/workflow.py` с фолбэк-diff по снимку файловой системы (работает вне git), живой панелью прогресса и тремя бордер-панелями этапов в чате, фазой в Thinking и сохранением итога в SQLite. `uv run pytest -q` → 201 passed. Ветка `feature/opencode-brain-14` влита в `main`, тикет `resolved`.
- 2026-12-24 уточнение по поведению моделей: в opencode-режиме отключено любое авто-переключение по роутеру/ролям; выбранная модель сохраняется и переживает перезапуск (приоритет над `.env`); локальный Ollama вызывается только как финальный fallback цепочки. Для локальных моделей в конфиг передаётся `options.num_ctx=32768` и `limit.context=32768`.

## Приоритет следующего шага (2026-12-23)

После разбора OpenClaw (`.scratch/agent-bench/openclaw/notes.md`) порядок для ближайших тикетов:

1. **Тикет 05 (MCP-инструменты через `MCPToolBridge`)** — самый нужный следующий шаг: без него opencode-режим не умеет ничего из того, что уже умеет legacy Daneel (заметки, логи, документы, письма).
2. **Тикет 07 (UI и подтверждения)** — снимает запрет на `shell`/`edit`/`write` и открывает «любые команды» и уборку ПК без риска.
3. **Тикет 04 (роли как агенты OpenCode)** — корректный system prompt для ролей после появления инструментов.
4. **Тикет 09 (Telegram-канал)** — первый пользовательский функционал из бенчмарка OpenClaw.

## Fog

- Как именно OpenCode сообщает об остатке квоты бесплатной модели — требует проверки на живом провайдере (тикет 06).
- Достаточно ли typed SSE-событий для панелей TUI — ответ после тикета 02.
- Нужен ли MCP-сервер как отдельный процесс или хватит bridge из `opencode-py` — зависит от GAP-04.
- Какое действие реализовать первым после миграции (Telegram, отправка письма, веб, уборка ПК) — решает пользователь (тикет 08).
