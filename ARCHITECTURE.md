# Архитектура Daneel.AI

Проект придерживается **минималистичного процедурного стиля**: ядро не знает про TUI, TUI не знает про HTTP, а SQL живёт только в модулях хранилища (`daneel/storage.py`, `daneel/memory.py`). Daneel — оболочка, политика моделей и экзокортекс поверх `opencode-py>=1.8.0` (рантайм по умолчанию) с откатом на legacy Ollama-ядро.

## 🎯 Архитектурные решения

* **ADR-0002:** OpenCode — рантайм агента, Daneel — интерфейс, локализация, история, политика выбора модели и доменные инструменты (`docs/adr/0002-opencode-agent-runtime.md`).
* **Eager-загрузка профилей через `config`:** профили агента передаются программно при запуске `Opencode(config=...)`, без создания `.opencode/` в `DANEEL_WORKSPACE` (Zero-Footprint).
* **Единый in-process MCP:** доменные, файловые, памяти и плагин-инструменты отдаются одним `MCPToolBridge` через `mcp_servers=`.
* **Режимы вместо подтверждений:** `Build` (все действия) и `Plan` (только чтение), переключаются `Tab` / `/mode`.
* **Глобальная память:** человекочитаемый `MEMORY.md` + SQLite FTS5 в `DANEEL_HOME`, доступный из всех проектов.
* **Read-only автономный контур:** демон и Telegram-шлюз используют тот же рантайм строго в `Plan`.

План работ и карта тикетов — `.scratch/opencode-brain/spec.md` и `.scratch/opencode-brain/map.md`; пробелы SDK — `docs/opencode-py-gaps.md`.

## 🗺️ Схема потоков

### Основной раунт (`DANEEL_BRAIN=opencode`, по умолчанию)

```
Пользователь → daneel/tui.py (Textual, команды, бордер-панели)
  → daneel/core.py (Conversation, история)
  → daneel/opencode_brain.py (AsyncOpencode, active agent, Build/Plan, failover)
  → OpenCode 2.x сервер → модель (opencode/* web или ollama/*)
       ↕  in-process MCPToolBridge (mcp_servers=)
         доменные + файловые + memory_* + @daneel_tool плагины
```

* `DaneelRouter` (`daneel/agents/router.py`) в opencode-режиме выбирает только имя профиля (`general`/`home`/`corp`), **не меняя выбранную модель**; `OpencodeBrain.set_agent()` подставляет активный `--profile` для общих сообщений и переключает агента сессии при смене роли.
* `ModelPolicy` (`daneel/model_policy.py`) ведёт цепочку бесплатных веб-провайдеров, кулдауны, дневной лимит `DANEEL_WEB_DAILY_LIMIT` и локальный Ollama как финальный fallback. Расход учитывается и для воркфлоу, и для ревью.
* Если `/workflow auto` включён (или запущена команда `/workflow`), сообщение идёт мимо `Conversation` в `daneel/workflow.py`; результат сохраняется в SQLite через `SessionStore`.

### Legacy-ядро (`--brain legacy`)

`Пользователь → daneel/tui.py → daneel/core.py (история + httpx-поток + цикл tool_calls) → Ollama /api/chat`. Эвристический роутер `daneel/router.py` (`qwen2.5:1.5b` / `qwen3.5:4b`) используется **только** здесь.

## 🔌 In-process MCPToolBridge

`daneel/mcp_tools.py` собирает один `MCPToolBridge("daneel")`:

* доменные инструменты `daneel/agents/home.py` (заметки) и `daneel/agents/corp.py` (логи, документы, `draft_email`);
* файловые инструменты `daneel/tools/filesystem.py` с границей `DANEEL_WORKSPACE` (запись — только при `DANEEL_ENABLE_WRITE_TOOLS=1`);
* инструменты памяти `memory_save`, `memory_search`, `memory_forget` (`daneel/memory.py`);
* пользовательские плагины из `~/.daneel/plugins/*.py` (`daneel/plugins.py`).

`OpencodeBrain(mcp_bridge=...)` передаёт бридж в `AsyncOpencode(mcp_servers=...)`; SDK сам запускает его HTTP-сервер и регистрирует у OpenCode через `mcp_add`. Тот же бридж пробрасывается в изолированные клиенты `/workflow` и `/review`. Все аргументы проходят через `daneel/encoding.py::repair_arguments()` (восстановление UTF-8→cp1251 на Windows) перед вызовом обработчика.

## 🧬 Zero-Footprint профили и плагины

* `daneel/profiles.py` загружает встроенные профили из ресурсов пакета `daneel/profiles_data/*.md` (`general`, `home`, `corp`, `python-backend`) и объединяет их с переопределениями из `~/.daneel/profiles/*.md|*.yaml|*.toml`.
* `profile_config()` формирует `default_agent` + `agents` для `Opencode(config=...)`, не записывая ничего в `DANEEL_WORKSPACE`.
* `--profile` / `DANEEL_PROFILE` / `/profile <name>` выбирают профиль по умолчанию и сохраняют его в `settings.json` (`DANEEL_HOME`).
* `daneel/plugins.py::PluginManager` сканирует `~/.daneel/plugins/*.py`, регистрирует функции с `@daneel_tool` и перезагружает изменённые файлы по `(mtime_ns, size)` перед каждым запросом или по `/plugins reload`. Плагины — доверенный локальный Python-код пользователя.

## 🔄 Мультиагентный воркфлоу и ревью

* `daneel/workflow.py::StreamingDevWorkflow` (на базе `AsyncDevWorkflow` из `opencode.workflows`) выполняет `Planner → Coder → Reviewer` с потоковыми дельтами (`on_delta`) и результатами этапов (`on_result`). Безопасность Coder обеспечивает `ToolExecutor.safe_dev(directory)`; если серверный `session.diff()` пуст (вне git), строится diff по снимку файловой системы (FTS/difflib).
* `daneel/review.py` собирает дифф для `/review` (`git diff HEAD` → `--cached`, `staged`, `base <branch>...HEAD`, GitLab MR через `/api/v4/projects/.../merge_requests/<iid>/changes` с `GITLAB_TOKEN`/`GL_TOKEN`/`glab`) и вызывает `AsyncCodeReviewer` из `opencode.workflows`. `ReviewVerdict` рендерится в бордер-панель и сохраняется в SQLite-сессию.
* Оба клиента поднимаются на отдельном `AsyncOpencode` без глобальных `ask`-правил (иначе сервер удаляет запрос разрешения до ответа SDK → `Permission request not found`).

## 🧠 Глобальная память (Global Exocortex)

`daneel/memory.py::MemoryStore` (в `DANEEL_HOME`, по умолчанию `~/.daneel`):

* `MEMORY.md` — человекочитаемый список фактов, предпочтений и решений (генерируется из SQLite при каждом изменении);
* `memory.sqlite3` — таблица `memory` + `memory_fts` (FTS5 по `content`, `tags`, `workspace`, с триггерами и фолбэком на `LIKE`);
* `save` / `search` / `forget` / `list` / `import_notes` (идемпотентный импорт заметок из `sessions.sqlite3` по `source_key`);
* MCP-инструменты и команда `/memory [list|search <query>|forget <id>|edit]`; все профили инструктируют агента искать прошлый контекст и предлагать сохранять важные решения.

## ⏱️ Фоновый контур и Telegram

* `daneel/daemon.py`: `daneel daemon` / `--daemon` / `--daemon-once` читает `[[tasks]]` из `~/.daneel/tasks.toml`, выполняет задачи через `OpencodeBrain(mode="plan")` + `cli_plan_notice` (read-only), хранит времена запуска в `daemon_state.json` и вывод в `daemon.log`.
* `daneel/telegram.py`: `daneel telegram` — long-polling на `httpx` (`getUpdates`/`sendMessage`) поверх того же ядра в `Plan`. Жёсткая проверка whitelist `DANEEL_TELEGRAM_ALLOWED_USERS` (без токена и непустого списка запуск запрещён); команды `/status`, `/memory`, `/review` и вопросы; ответ ограничен 4000 символами.

## 🗂️ Структура репозитория

* `main.py` — точка входа: TUI, `--cli`, `--brain`, `--profile`, `--workflow-auto`, `--daemon`, `--telegram`.
* `daneel/core.py`, `daneel/router.py`, `daneel/tools/` — legacy-ядро, контракт инструментов и реестр.
* `daneel/opencode_brain.py`, `daneel/model_policy.py` — адаптер OpenCode, режимы, failover, квота.
* `daneel/mcp_tools.py`, `daneel/encoding.py` — MCP-бридж и починка кодировки.
* `daneel/profiles.py`, `daneel/profiles_data/`, `daneel/plugins.py` — профили и плагины.
* `daneel/workflow.py`, `daneel/review.py` — воркфлоу и ревью.
* `daneel/memory.py`, `daneel/storage.py` — глобальная память и SQLite-сессии/заметки.
* `daneel/daemon.py`, `daneel/telegram.py` — фоновый контур и шлюз.
* `daneel/agents/`, `daneel/cli.py`, `daneel/confirmation.py`, `daneel/clipboard.py` — доменные инструменты и CLI-хелперы.
* `daneel/config.py`, `daneel/i18n.py`, `daneel/commands.py`, `daneel/theme.py`, `daneel/tui.py` — настройки, локализация, реестр команд и тонкий Textual-слой.
* `.github/workflows/ci.yml`, `pyproject.toml`, `uv.lock`, `LICENSE`, `scripts/generate_screenshots.py`, `tests/`.

## 🌐 Интерфейс и настройки

Интерфейс по умолчанию английский (`--lang`, `DANEEL_LANG`, `/lang`, `Ctrl+T`), язык ответов — `auto` (`--reply`, `/reply`). Горячие клавиши дублируются алиасами для русской раскладки (`Ctrl+Е`/`Д`/`С`/`З`). Нижняя строка показывает путь · модель · аптайм · `tok/s` · агент · индикатор `Workflow`. Палитра команд открывается по `/`, `Escape` её закрывает. Темы: `daneel`, `daneel-light` и встроенные Textual.

Настройки собираются в `daneel/config.py`; CLI-флаги приоритетнее env, а изменения из TUI и явные env/CLI сохраняются в `settings.json` (`DANEEL_HOME`). Полный список переменных — в `README.md` и `.env`.

## 💾 История сессий

`daneel/storage.py` — единственный модуль с SQL для сессий: таблицы `sessions`, `messages`, `notes`, `model_usage`, FTS5-индекс сообщений (фолбэк `LIKE`), поиск `/find`, экспорт `/export` в Markdown без перезаписи. `Conversation` не знает про БД — `SessionStore` подключается на уровне приложения.

## ✅ Качество

`uv run pytest`, `uv run ruff check .`, `uv run mypy daneel` выполняются локально и в GitHub Actions на каждый push/PR.
