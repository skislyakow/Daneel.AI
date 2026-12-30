Status: ready-for-human
Type: task

# 17 — Спринт 1: чистка MVP, in-process MCP, Zero-Footprint профили, hot-reload плагины

## Что сделано

1. **Чистка:** удалены статические `.opencode/agents/{general,home,corp}.md`; устаревшие упоминания погоды/ASCII в `AGENTS.md` и `ARCHITECTURE.md` убраны (код и тесты погоды были удалены ранее тикетом 01, исторические спеки `.scratch/` сохранены).
2. **In-process MCPToolBridge:** `daneel/mcp_tools.py` собирает один бридж с доменными, файловыми (с границей `DANEEL_WORKSPACE`) и плагин-инструментами; `OpencodeBrain(mcp_bridge=...)` передаёт его через `AsyncOpencode(mcp_servers=...)`, без stdio-процесса `mcp_stdio.py` в основном пути. Бридж пробрасывается также в `/workflow` и `/review`.
3. **Zero-Footprint профили:** `daneel/profiles.py` + `daneel/profiles_data/{general,home,corp,python-backend}.md` (ресурсы пакета), переопределение/дополнение из `~/.daneel/profiles/` (MD/YAML/TOML); конфиг агентов передаётся программно через `config` — в `DANEEL_WORKSPACE` ничего не пишется. Добавлены `--profile` / `DANEEL_PROFILE` и `/profile <name>` с палитрой.
4. **Hot-reload плагины:** `daneel/plugins.py` (`@daneel_tool`, `~/.daneel/plugins/*.py`, отслеживание mtime/size перед запросом и `/plugins reload`).
5. **Локализация и качество:** строки en/ru, тесты `test_profiles.py`, `test_plugins.py`, обновлённые `test_opencode_agents.py`, `test_mcp_tools.py`, `test_config.py`, `test_tui.py`. `uv run pytest -q` → 228 passed; `uv run ruff check` и `uv run mypy daneel main.py` чистые.

## Проверка вживую

`AsyncOpencode(mcp_servers={"daneel": bridge}, config=opencode_settings(..., profile="python-backend"))` зарегистрировал бридж, создал сессию с агентом `python-backend` и не создал `.opencode/` в рабочей директории. Awaiting user eye-check.
