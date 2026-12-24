Status: ready-for-human
Type: task
Blocked by: 03, 05

## Comments

- 2026-12-24 — implementation done: async `ToolExecutor.confirm` bridged to Textual `ConfirmScreen` (Enter/Allow, Escape/n/Deny) and CLI confirmation; tool results shown as toasts; `/tools` lists MCP tools; `/status` shows active model and failover reason.
- 2026-12-24 — first eye-check showed `write`/`edit` happened without a prompt: OpenCode server permission rules must also declare `effect: "ask"`, not only `ToolExecutor`. Added `permissions` to `opencode_settings()`; live self-check verified `permission.asked` (`edit`, `hello_check.txt`) → deny leaves no file, allow creates it. `uv run pytest -q` → 187 passed. Awaiting final user eye-check.

# 07 — UI, панели и подтверждения

## Цель

Перестроить TUI под события и права OpenCode, сохранив локализацию и историю.

## Шаги

1. Заменить панели legacy-инструментов на панели MCP-результатов по их именам.
2. Подключить подтверждения OpenCode (`permissions: allow/ask/deny`) к TUI-диалогам вместо консольного запроса (GAP-05).
3. Обновить статус: агент, модель, провайдер, причина failover, рабочая директория.
4. Обновить палитры команд: убрать команды удалённых тестовых фич, добавить управление моделью/агентом.
5. Тесты через `App.run_test()` и документация.

## Критерии готовности

- Пользователь видит, какое действие собирается выполнить агент, и может разрешить/запретить его в TUI.
- Ни один диалог не падает из-за несовместимости прав OpenCode и Textual.
- Удалённые команды больше не предлагаются.
