# Архитектура Daneel.AI

На текущем этапе проект придерживается **минималистичного процедурного стиля** для прозрачности отладки. Логика общения с моделью отделена от интерфейса: ядро не знает про TUI, а TUI не знает про HTTP.

## 🎯 Целевая архитектура (v2)

Принято решение ADR-0002: OpenCode становится рантаймом агента, Daneel остаётся оболочкой (TUI/CLI, локализация, история, поиск/экспорт) и политикой выбора модели. Доменные действия реализуются как MCP-инструменты через in-process `MCPToolBridge`; тестовые фичи раннего MVP удалены. План работ, карта тикетов и критерии готовности — в `.scratch/opencode-brain/spec.md` и `.scratch/opencode-brain/map.md`; пробелы SDK — в `docs/opencode-py-gaps.md`. Ниже описано legacy-ядро (`--brain legacy`), которое сохраняется для отката.

## 🗺️ Текущая схема (MVP, legacy)
`Пользователь` ➔ `daneel/tui.py (Textual: ввод, вывод, команды /lang и /reply)` ➔ `daneel/core.py (история + httpx-поток + цикл tool_calls)` ➔ `Ollama /api/chat` ➔ `Потоковый ответ в TUI`. Строки интерфейса и язык ответов задаёт `daneel/i18n.py`, настройки окружения — `daneel/config.py`, операции — `daneel/tools/`.

## 📈 План эволюции в Мультиагентную систему
В будущем архитектура разделится на независимые роли (скрипты в папке `agents/`):
1. **Daneel_Router** — анализирует запрос пользователя и решает, кому его передать (домашние дела или корпоративные задачи).
2. **Daneel_Worker_Home** — модуль для личного использования (заметки, напоминания).
3. **Daneel_Worker_Corp** — модуль для работы (анализ логов, парсинг документов, генерация писем).

Реализованы срезы corp-роли: профиль `CORP_AGENT`, инструменты логов `search_log`/`summarize_log` инструменты документов `search_doc`/`summarize_doc` и генератор черновиков `draft_email` (файлы в `workspace/drafts/`) в `daneel/agents/corp.py`.

Первый шаг сделан: `DaneelRouter` выбирает роль (`general`/`home`/`corp`), а `Daneel_Worker_Home` хранит заметки в таблице `notes` той же SQLite-БД.

## 🗂️ Структура папок (MVP)
* `main.py` — точка входа: запускает TUI или текстовый режим (`--cli`).
* `daneel/opencode_brain.py` — адаптер `Conversation` к `opencode-py` (включён при `DANEEL_BRAIN=opencode`).
* `daneel/model_policy.py` — цепочка бесплатных веб-моделей, кулдаун провайдеров и локальный fallback.
* `daneel/workflow.py` — оркестрация `AsyncDevWorkflow` (Planner → Coder → Reviewer) из `opencode-py>=1.8.0`; запускается командой `/workflow <задача>` в opencode-режиме, результаты этапов рендерятся в TUI отдельными бордер-панелями и сохраняются в SQLite.
* `daneel/review.py` — сборка git/GitLab MR diff и ревью через `AsyncCodeReviewer` (`opencode.workflows`); команда `/review`, панель вердикта и сохранение результата в SQLite.
* `daneel/memory.py` — сквозная память между проектами: `~/.daneel/MEMORY.md` + `~/.daneel/memory.sqlite3` (FTS5), MCP-инструменты `memory_save`/`memory_search`/`memory_forget`, команда `/memory`.
* `daneel/daemon.py`, `daneel/telegram.py` — фоновый read-only heartbeat (`daneel daemon`, `~/.daneel/tasks.toml`) и изолированный Telegram-шлюз (`daneel telegram`, whitelist `DANEEL_TELEGRAM_ALLOWED_USERS`).
* `daneel/mcp_tools.py` — единый in-process `MCPToolBridge` (доменные, файловые и плагин-инструменты), подключается через `mcp_servers=`.
* `daneel/core.py` — ядро: `OllamaClient` (потоковый `/api/chat`), `Conversation` (история) и цикл вызова инструментов.
* `daneel/agents/` — профили агентов (`Agent`), `DaneelRouter`, инструменты `Daneel_Worker_Home` и `Daneel_Worker_Corp`; `opencode_agents.py` — совместимая обёртка над загрузчиком профилей.
* `daneel/profiles.py`, `daneel/profiles_data/*.md` — Zero-Footprint профили (`general`, `home`, `corp`, `python-backend`) из ресурсов пакета с переопределением из `~/.daneel/profiles/`; передаются в `Opencode(config=...)` без создания `.opencode/` в `DANEEL_WORKSPACE`.
* `daneel/plugins.py` — пользовательские Python-плагины из `~/.daneel/plugins/*.py` (`@daneel_tool`),_hot-reload по mtime и команде `/plugins reload`.
* `daneel/clipboard.py` — чтение системного буфера с фолбэком на внутренний буфер приложения.
* `daneel/commands.py` — реестр слеш-команд и их аргументов; используется всплывающей палитрой.
* `daneel/storage.py` — SQLite-хранилище сессий: таблицы `sessions`, `messages` и `notes`, внешний ключ, индекс по порядку сообщений и FTS5-индекс текста сообщений.
* `daneel/config.py` — настройки из окружения с приоритетом CLI-флагов.
* `daneel/i18n.py` — локализация интерфейса, разрешение языка и сборка системного промпта.
* `daneel/router.py` — эвристический выбор между лёгкой и тяжёлой моделью.
* `daneel/theme.py` — фирменные темы, разрешение имени темы и регистрация в Textual.
* `daneel/tools/` — контракт инструмента и реестр с поддержкой подтверждения (у встроенных инструментов оно отключено).
* `daneel/tui.py` — терминальный интерфейс на Textual: многострочное поле ввода с динамической высотой, локализованные подсказки и команды.
* `tests/` — тесты ядра, конфигурации, локализации, тем, инструментов, хранилища и TUI с подставным HTTP-транспортом.
* `pyproject.toml` — метаданные проекта и зависимости (управляются через uv).
* `uv.lock` — зафиксированные версии зависимостей.
* `AGENTS.md` — постоянные инструкции для агентов разработки.
* `docs/agents/` — конвенции трекера задач и доменных документов.
* `.scratch/<feature>/` — спеки и тикеты фич в markdown (локальный трекер).
* `README.md` — описание проекта (на английском).
* `ARCHITECTURE.md` — архитектурный гайд.

## 🌐 Языки

Интерфейс по умолчанию английский (`--lang`, `DANEEL_LANG`, `/lang`, `Ctrl+T`). Язык ответов агента настраивается отдельно (`--reply`, `/reply`): `auto` — ответ на языке сообщения пользователя, `en`/`ru` — фиксированный язык. Код, комментарии и докстринги на английском; md-файлы, кроме README, — на русском.

Горячие клавиши дублируются алиасами для русской раскладки: `Ctrl+T`/`Ctrl+Е`, `Ctrl+L`/`Ctrl+Д`, `Ctrl+C`/`Ctrl+С`. Нижняя строка показывает рабочую директорию и активную модель; отдельной панели подсказок больше нет.

При вводе `/` над полем появляется popup со всеми командами из `daneel/commands.py`; дальше список фильтруется по префиксу. Стрелки двигают подсветку, Enter подставляет команду (следующий Enter запускает её), Escape скрывает меню, клик мышью тоже подставляет команду.

Тема интерфейса задаётся `--theme`, `DANEEL_THEME` или командой `/theme <имя>`; `/theme` без аргумента показывает список. Есть две фирменные темы (`daneel`, `daneel-light`) плюс встроенные темы Textual. Шрифт задаёт терминал, приложение его не меняет.

## 🌍 Глобальный запуск и настройки

Основной способ запуска — `uv tool install --editable .`, после чего `daneel` доступен из любого каталога. Настройки читаются из `OLLAMA_BASE_URL`, `DANEEL_MODEL`, `DANEEL_WORKSPACE`, `DANEEL_LANG`, `DANEEL_REPLY`, `DANEEL_THEME`, `DANEEL_SESSION_DB`, `DANEEL_ENABLE_FS_TOOLS`, `DANEEL_ENABLE_WRITE_TOOLS`, `DANEEL_THINK`, `DANEEL_ROUTER` и параметры запроса; CLI-флаги перекрывают окружение.

## 💾 История сессий

Сессии и сообщения хранятся в SQLite (`daneel/storage.py`), путь задаётся `DANEEL_SESSION_DB` или `platformdirs`. Автосохранение после каждого обмена; поиск по содержимому работает через FTS5-индекс сообщений (фолбэк на `LIKE`), экспорт сессии в Markdown пишется в workspace без перезаписи существующих файлов. `/sessions` открывает палитру сессий: Enter загружает выбранную, Delete или клик по значку ✕ удаляет с подтверждением. `/find <запрос>` открывает палитру найденных сообщений, `/export [id]` сохраняет сессию. `/new` начинает новую сессию, палитра команд открывается по `/`, Escape её закрывает. `Conversation` не знает про БД — Storage является адаптером уровня приложения.

## 🛠️ Инструменты

В ядре есть каркас function calling: Ollama возвращает `tool_calls`, реестр выполняет инструменты и добавляет результаты ролью `tool`. При `DANEEL_ENABLE_FS_TOOLS=1` добавляются `list_directory` и `read_file` из `daneel/tools/filesystem.py`: только чтение, пути резолвятся через `Path.resolve()` и проверяются на `is_relative_to(DANEEL_WORKSPACE)`, есть лимиты на число записей и размер файла. При `DANEEL_ENABLE_WRITE_TOOLS=1` добавляются `write_file` и `append_file`: те же границы workspace и лимит размера, и выполняются без окна подтверждения, как и остальные встроенные инструменты. Десктоп-интеграция (горячая клавиша/трей) остаётся будущим адаптером.
