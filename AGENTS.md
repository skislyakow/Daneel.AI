## Agent skills

### Issue tracker

Задачи и спеки хранятся как markdown в `.scratch/<feature>/`. См. `docs/agents/issue-tracker.md`.

Активный план перехода на OpenCode как рантайм агента: `.scratch/opencode-brain/spec.md` и `.scratch/opencode-brain/map.md`, решение — `docs/adr/0002-opencode-agent-runtime.md`, пробелы SDK — `docs/opencode-py-gaps.md`. Тестовые фичи раннего MVP удалены; доменные инструменты отдаются через in-process MCPToolBridge. Перед работой взять первый незаблокированный тикет из карты. После реализации тикет переводится в `ready-for-human`: пользователь проводит глаз-чек, и только после его подтверждения тикет становится `resolved`.

### Domain docs

Один контекст: `GLOSSARY.md` и `docs/adr/` в корне репозитория. См. `docs/agents/domain.md`.

## Команды

- `uv run pytest` — запускать после изменений в `daneel/`.
- `uv run daneel` — TUI; `uv run daneel --cli` — простой текстовый режим.
- `uv run daneel --lang ru --reply ru` — русский интерфейс и русские ответы агента.
- `uv run daneel --theme dracula` — выбрать тему; в TUI — `/theme <имя>` или `/theme` для списка.
- В TUI: `/sessions` открывает палитру сессий; Enter загружает выбранную, Delete или клик по значку ✕ справа удаляет с подтверждением. `/find <запрос>` ищет по всем сообщениям и открывает палитру результатов (Enter загружает сессию); `/export [id]` пишет Markdown в рабочую директорию, не перезаписывая файлы. `/new` — новая сессия; `/tools` и `/status` открывают read-only палитры инструментов и настроек; палитра команд открывается по `/`, Escape её закрывает. Сайдбара нет, отдельных команд `/load` и `/help` нет.
- `uv tool install --editable .` — глобальная команда `daneel` из любого каталога.

## Архитектура

- Интерфейс живёт в `daneel/tui.py`, логика Ollama и история — в `daneel/core.py`. Не переноси HTTP-код в TUI.
- Строки интерфейса, разрешение языка и системный промпт находятся в `daneel/i18n.py`.
- Ответы Ollama потоковые (`stream: true`); новые адаптеры должны потреблять `Conversation.stream_answer()`.
- Настройки окружения (`OLLAMA_BASE_URL`, `DANEEL_MODEL`, `DANEEL_WORKSPACE`, `DANEEL_LANG`, `DANEEL_REPLY`, `DANEEL_THEME`, `DANEEL_SESSION_DB`, `DANEEL_ENABLE_FS_TOOLS`, `DANEEL_ENABLE_WRITE_TOOLS`, `DANEEL_THINK`, `DANEEL_ROUTER`, `DANEEL_NUM_CTX`, `DANEEL_NUM_PREDICT`, `DANEEL_TEMPERATURE`, `DANEEL_KEEP_ALIVE`) собираются в `daneel/config.py`; CLI-флаги имеют приоритет. Локальный `.env` в корне проекта загружается автоматически, но реальные переменные окружения его перекрывают; `.env` в git не коммитится; в нём намеренно не задаётся `DANEEL_WORKSPACE`, чтобы рабочая директория была каталогом запуска. Язык интерфейса, язык ответов, тема, модель, режим думания и режим роутера сохраняются в `settings.json` из user config dir (`platformdirs`); изменения из TUI и явные env/CLI-значения перезаписывают файл. Модель, думание и роутер сгруппированы в `ModelMode` из `daneel/config.py`.
- `DANEEL_BRAIN=legacy|opencode` (или `--brain`) выбирает рантайм: legacy `OllamaClient` или `daneel/opencode_brain.py` поверх `opencode-py>=1.8.0`. По умолчанию `opencode` (`--brain legacy` возвращает старое ядро). В режиме `opencode` модель не переключается правилами роутера/ролей и запоминается между запусками (сохранённый `/model` важнее дефолта из `.env`); при выборе веб-модели работает автоматический failover по бесплатным провайдерам (`daneel/model_policy.py`, `DANEEL_WEB_DAILY_LIMIT`, кулдаун на провайдер, локальная модель — финальный fallback); каталог источников — `docs/free-model-sources.md`. Доменные инструменты (заметки, логи, документы, письма) отдаются OpenCode через единый in-process `MCPToolBridge` (`daneel/mcp_tools.py`, `mcp_servers=`). Вместо подтверждений действуют режимы `Build` (без ограничений) и `Plan` (только чтение, `Tab` или `/mode build|plan`); `/workflow <задача>` запускает `AsyncDevWorkflow` (Planner → Coder → Reviewer) из `daneel/workflow.py` с потоковым прогрессом и тремя панелями этапов в чате; `/workflow auto|off` или `Ctrl+P`/`Ctrl+З` переключает авто-маршрутизацию всех сообщений через воркфлоу (в `Plan` приостанавливается), состояние сохраняется в `settings.json`, `DANEEL_WORKFLOW_AUTO` и `--workflow-auto`, расход веб-квоты учитывается `ModelPolicy`. Роли `general`/`home`/`corp`/`python-backend` заданы Zero-Footprint профилями (`daneel/profiles.py`, `daneel/profiles_data/*.md`, `~/.daneel/profiles/`, `--profile`/`DANEEL_PROFILE`/`/profile`); `DaneelRouter` в opencode-режиме лишь передаёт имя агента в сессию, не меняя выбранную модель. `/review` (через `daneel/review.py` и `AsyncCodeReviewer`) проверяет `git diff`, базовую ветку или GitLab MR (`GITLAB_TOKEN`/`GL_TOKEN`/`glab`) и выводит панель вердикта в чат.
- История сессий — в `daneel/storage.py` (SQLite); SQL только в этом модуле, автосохранение после каждого обмена. Там же FTS5-индекс сообщений (с фолбэком на LIKE) и экспорт сессии в Markdown.
- Доменные, файловые и плагин-инструменты отдаются единым in-process `MCPToolBridge` (`daneel/mcp_tools.py`) через `mcp_servers=`; профили агентов (`daneel/profiles.py`, `daneel/profiles_data/*.md`, `~/.daneel/profiles/`) передаются через `config` без создания `.opencode/` в `DANEEL_WORKSPACE`; плагины из `~/.daneel/plugins/*.py` (`@daneel_tool` в `daneel/plugins.py`) подхватываются hot-reload по mtime или `/plugins reload`.

- Сквозная память хранится в `~/.daneel/MEMORY.md` и `~/.daneel/memory.sqlite3` (FTS5, `DANEEL_HOME`), отдаётся агенту через `memory_save`/`memory_search`/`memory_forget` и команду `/memory`; фоновый read-only контур — `daneel daemon` (`tasks.toml`), удалённый доступ — `daneel telegram` строго по `DANEEL_TELEGRAM_ALLOWED_USERS`.

Темы описаны в `daneel/theme.py`: фирменные `daneel`/`daneel-light` плюс встроенные Textual. Шрифт задаёт терминал — приложение его не меняет.
- Инструменты описаны в `daneel/tools/`; при `DANEEL_ENABLE_FS_TOOLS=1` добавляются `tools/filesystem.py` (`list_directory`, `read_file`) — только чтение в границах workspace; при `DANEEL_ENABLE_WRITE_TOOLS=1` — `write_file` и `append_file`. Все встроенные инструменты выполняются без подтверждения (`requires_confirmation=False`); реестр сохраняет поддержку обязательного подтверждения для будущих инструментов. Реестр отклоняет вызов без подтверждения, если инструмент сам этого требует.
- `DANEEL_WORKSPACE` — граница для файловых операций; по умолчанию это каталог запуска (`Path.cwd()`), а не папка с исходниками. Инструменты обязаны проверять `is_relative_to(workspace)` после `resolve()`.
- Код, комментарии и докстринги — на английском; `README.md` — на английском, остальные md-файлы — на русском.
- Язык интерфейса по умолчанию английский, язык ответов — `auto` (ответ на языке сообщения пользователя). Переключение: `/lang`, `/reply`, `Ctrl+T`.
- Слеш-меню строится из реестра `daneel/commands.py`: при `/` показываются все команды в две колонки (команда + приглушённое описание), фильтр по префиксу; Enter/клик открывает палитру аргументов, а для команд без аргументов — сразу выполняет команду. В палитре аргументов набор буквы фильтрует значения, Enter применяет выбранное сразу, Escape скрывает панель. В палитре сессий справа рисуется значок ✕ (удаление по клику или по Delete, всегда с подтверждением). Рамки у панелей нет: боковые полосы задаёт переменная темы `menu-edge` из `daneel/theme.py`, для встроенных тем есть фолбэк в `DaneelApp`.
- Горячие клавиши имеют алиасы для русской раскладки (`Ctrl+Е/Д/С`), нижняя панель подсказок удалена. Во время работы под строкой ответа в логе показывается анимированный золотистый счётчик «◌ Thinking · <model> · 2s / ◌ Думаю · <model> · 2с», после ответа та же строка меняется на «● Thought · <model> · 2s / ● Думал · <model> · 2с»; текущая рабочая директория постоянно видна внизу (`#workspace`).

## Стандарты кода

Полный свод правил — `CODING_STANDARDS.md`. При расхождении с этой шпаргалкой приоритет у него.

- Запросы уходят с `think: false`, `options(num_ctx=4096, num_predict=512, temperature=0.4)` и `keep_alive=30m`; это ускоряет отклик.
- `/model` — палитра моделей из `/api/tags`, `/think on|off` — рассуждения, `/router auto|manual` — эвристический выбор между `qwen2.5:1.5b` и `qwen3.5:4b`. Ручной `/model` отключает авто-роутер до `/router auto`. Инструменты всегда идут на тяжёлую модель.

- Лог автоматически следует за выводом, пока пользователь не прокрутил его вручную; после ручной прокрутки авто-следование выключается, `/latest` возвращает к последнему сообщению.

- `**жирный**` в ответах рендерится как жирный текст; результаты инструментов урезаются для модели, но остаются в истории.

- `daneel/agents/` содержит профили агентов: `DaneelRouter` выбирает `general`, `home` или `corp`, `Daneel_Worker_Home` работает с заметками в таблице `notes`, `Daneel_Worker_Corp` — с поиском и сводкой логов и документов (`search_log`, `summarize_log`, `search_doc`, `summarize_doc`, `draft_email`); черновики писем пишутся в `drafts/` рабочей директории. Активный агент показывается в нижней строке.

