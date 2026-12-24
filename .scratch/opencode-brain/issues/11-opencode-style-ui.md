Status: ready-for-human
Type: task

# 11 — Интерфейс Daneel в стиле TUI OpenCode

## Источник

`.scratch/agent-bench/opencode-tui/notes.md` (разбор `packages/tui/src/ui/dialog.tsx`, `theme/system.ts`, `component/dialog-model.tsx`).

## Цель

Перерисовать Textual TUI Daneel под визуальный язык OpenCode, сохранив все функции Daneel и исправив неудобное окно подтверждения.

## Шаги

1. **Диалог подтверждения:** плоская поверхность без тяжёлой рамки, inset 3, приподнятый футер с подсказками слева и компактными кнопками справа, `Enter`/`y` и `Esc`/`n`.
2. **Палитры команд/аргументов/сессий/моделей:** плоский список, inset 3, подсветка выбранной строки, приглушённая правая колонка, увеличенная max-height.
3. **Сообщения и ввод:** выровнять отступы к 3 ячейкам, сохранить левую полосу-акцент.
4. **Статус:** активная модель, failover, workspace в приглушённой строке.

## Comments

- 2026-12-24 — first redesign pass done: `ConfirmScreen` in OpenCode dialog style (flat 60-wide surface, inset 3, header + `esc`, raised footer band with key hints and compact Allow/Deny buttons), `#suggestions` flat palette with inset 3 and highlighted row, messages/composer/status aligned to 3 cells. `uv run pytest -q` → 187 passed. Awaiting user eye-check.

## Критерии готовности

- Окно подтверждения и палитры визуально соответствуют OpenCode (плоские, отступ 3, футер с подсказками).
- Клавиши `Enter`/`y`/`Esc`/`n` и клики по кнопкам работают.
- Все существующие тесты TUI проходят; пользователь подтвердил глаз-чек.
